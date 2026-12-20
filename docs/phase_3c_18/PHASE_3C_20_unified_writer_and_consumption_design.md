# PHASE 3C.20 — Unified question writer and consumption design

**Status:** design/audit only — NOT approved for execution  
**Target branch:** `feature/phase-3c-18-immutable-rpc-sandbox-prep`  
**Baseline source:** `main` at the audited source files listed below  
**Production project:** `untfrsdjedtybhsnsdqc` (read-only inspection only)  
**Sandbox:** `dvexohzbrpsxakfcqkkg` (no schema/data changes)

## 1. Scope and safety boundary

This phase reconciles the canonical save path, AI-specific writers, classroom/exam consumers, and the user's confirmed product rule: there is no human approval workflow for individual questions. A teacher may edit a saved question; every genuine edit creates a new immutable version; newly saved teacher- or AI-authored questions enter the bank and are immediately usable in teaching workflows.

No SQL was applied, no data was changed, no function ACL was changed, no app source was edited, and no deployment or merge was performed. The only repository change in this phase is this design document on the existing feature branch.

## 2. Corrected status semantics in current source

An important source reconciliation: do not assume that AI questions saved through the current shared editor remain `AI_PROPOSED`.

Migration `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql` explicitly states that question entries are immediately usable and that `APPROVED` is retained as an internal compatibility value for existing exam assembly RPCs. Its current implementation sets `version_status_value := 'APPROVED'` for both new and edited saves and sets `locked_at` on the stored version. The UI still sends `AI_PROPOSED` as `target_initial_status` for AI-originated content, but the migration's save function maps that input to the internal `APPROVED` compatibility state.

Therefore:
- `APPROVED` on an individual question is currently a technical compatibility/eligibility marker, not evidence of human approval.
- `locked_at` should mean that this version is immutable, not that the teacher cannot edit the question; editing creates a new version.
- Blueprint approval/locking remains a separate governance process and is not removed by this design.
- Exam approval/publication remains separate from question-bank save.

This interpretation is directly supported by the comment and function body in the migration; it should be preserved and made explicit in future naming/documentation.

## 3. Current writer map

| Entry point | Current source route | Live DB evidence | Design disposition |
|---|---|---|---|
| Question Studio / teacher-authored | `render_question_editor` → `save_assessment_question_draft` | Current migration defines shared SECURITY INVOKER RPC | Keep UI contract; route to immutable core |
| AI blueprint-slot drafts | Candidate is edited in shared Question Studio editor → `save_assessment_question_draft` | Current source does not call live `create_ai_question_from_blueprint_slot` | Keep slot metadata/ownership validation; save through canonical core |
| AI textbook/content drafts | Candidate is edited in shared editor → `save_assessment_question_draft`; edit path uses same RPC | Current source does not call live `create_ai_content_question` | Keep textbook/unit scope validation; save through canonical core |
| Legacy live `create_ai_content_question` | No callsite found in inspected current-main source | Live SECURITY INVOKER; directly inserts item/version/children | Treat as legacy independent writer; do not drop until provenance and runtime callers are verified |
| Legacy live `create_ai_question_from_blueprint_slot` | No callsite found in inspected current-main source | Live SECURITY DEFINER; directly inserts item/version/children; anon EXECUTE granted | Treat as legacy independent privileged writer; isolate and remediate only after caller/provenance verification |
| Blueprint slot materialization | AI blueprint page invokes `materialize_assessment_blueprint_question_slots` before authoring if slots are absent | Live function matches migration `202609230002_assessment_blueprint_question_slots.sql` | Keep separate; it creates deterministic blueprint positions, not question items or versions |

The source UI callsites are:
- `src/portal_v2/ui/question_studio_streamlit.py`
- `src/portal_v2/ui/assessment_ai_question_drafts_streamlit.py`
- `src/portal_v2/ui/assessment_content_question_streamlit.py`

GitHub code-search returned no results for the legacy writer names. Because code-search indexing can be incomplete, this is not proof that no runtime caller exists. The current-main files above were directly inspected; the live database definitions are confirmed separately in PHASE 3C.19.

## 4. Current consumer eligibility

### 4.1 Teacher classroom

`src/portal_v2/ui/teacher_classroom_streamlit.py` builds the teacher's current question list from owned question items where the item lifecycle is ACTIVE and the version number matches `current_version_number`. The Python selection path does not itself filter `review_status` or `locked_at`.

The database classroom workflow in `20261211110815_assessment_teacher_classroom_sessions.sql` applies stricter checks at session creation and append:
- version must be `APPROVED`;
- `locked_at` must be non-null;
- item must be ACTIVE;
- question must be owned by the teacher and match Math/grade/session constraints;
- the selected version ID is stored explicitly with ON DELETE RESTRICT.

Implication: the UI can display a current ACTIVE version that the database later rejects if it is not technically APPROVED and locked. The canonical save path must establish the compatibility state consistently, and UI filtering/error feedback should eventually match the database eligibility rule.

### 4.2 Exam assembly

`202608250010_assessment_exam_assembly_foundation.sql` requires an ACTIVE, APPROVED, locked blueprint for assembly. Its question alignment trigger independently requires the selected question version to be:
- `APPROVED`;
- locked;
- parent item ACTIVE;
- subject, education level, grade, question type and cognitive level aligned to the blueprint cell;
- assigned score equal to the question's default score;
- aligned with the required topic/requirement constraints.

This is a question-consumer eligibility contract, not a human question-review workflow. Exam blueprint approval is still an independent gate.

### 4.3 Lesson creation and practice/revision

The inspected question-bank UI and consumer files establish Question Studio, AI question authoring, teacher classroom and exam-generation paths. They do **not** establish a complete direct integration contract from the canonical question bank into every lesson-planning or practice/revision workflow. Do not claim that all such consumers already use this bank. A separate callsite audit is required before designing their adapters.

## 5. Recommended target architecture

### 5.1 One immutable write core

Create one internal transactional write core, conceptually `save_assessment_question_immutable`, with the following responsibilities:
1. Authenticate the actor and enforce ownership/RLS.
2. Validate grade, subject, question type, cognitive level, score and candidate structure.
3. Validate optional curriculum requirement/competency links.
4. Validate source-specific metadata without allowing the source to override canonical fields:
   - teacher/manual authoring;
   - AI blueprint-slot authoring;
   - AI textbook/content authoring;
   - import authoring, if still supported.
5. Resolve create vs edit using the item ID and expected source version ID.
6. For a new item, create version 1; for a genuine edit, lock the parent item row, verify the expected current version, and create version N+1.
7. Insert all version children (options, statements, answers, solutions, scoring steps, requirement and competency links) in the same transaction.
8. Advance the item's current-version pointer only after the full new version is valid.
9. Preserve prior version rows and all child rows. No UPDATE/DELETE of historical version content.
10. Return the exact new/current `question_version_id` and a stable operation result.

Keep a compatibility wrapper named `save_assessment_question_draft` with its existing named argument contract until all current application callsites have been migrated and tested. The wrapper must delegate to the immutable core; it must not retain the current edit-in-place implementation.

### 5.2 Source-specific validation, not source-specific writers

AI content scope validation and blueprint slot binding should be extracted into validators or performed within the same core transaction. They must not create independent question items or versions.

For blueprint-slot generation:
- verify the authenticated user owns the approved, active, locked blueprint;
- verify slot belongs to that blueprint and is READY_FOR_GENERATION;
- enforce slot's canonical requirement, topic, cognitive level, question type and score;
- store blueprint/slot provenance in version metadata;
- do not let AI-supplied payload override the slot's canonical constraints.

For textbook/content generation:
- verify textbook, unit IDs, grade, subject, active status and scope consistency;
- retain CONTENT_ONLY versus CONTENT_ALIGNED semantics;
- CONTENT_ONLY must not acquire curriculum links implicitly;
- CONTENT_ALIGNED must have valid requirement and competency links.

### 5.3 Idempotency contract

Use a durable operation key scoped to the actor and operation domain, plus a canonical payload hash.

| Situation | Required result |
|---|---|
| Same actor + same operation key + same canonical payload hash | Return the original saved version ID; do not create another version |
| Same actor + same operation key + different payload hash | Reject with a stable idempotency conflict; do not silently return old content |
| New operation key + expected current source version matches | Create the next immutable version |
| Expected source version is stale | Reject with `STALE_QUESTION_VERSION` |
| Concurrent saves against the same item | Serialize on parent item row; exactly one expected-current-version update succeeds |
| Retried create after timeout | Return the first created item/version, not a duplicate |

The hash must cover all semantically relevant normalized fields: prompt/instruction/stimulus, answer, options/statements, solutions/scoring steps, score/time, question type, cognitive level, grade/subject, primary/secondary curriculum links, source scope, and relevant provenance. Exclude transport-only fields and timestamps. Canonicalization rules must be deterministic (Unicode normalization, whitespace policy, stable JSON key ordering, numeric normalization).

### 5.4 Technical state versus human approval

Retain current consumer-compatible technical values only as compatibility state:
- newly saved valid version becomes current and immutable;
- set technical `review_status='APPROVED'` and `locked_at` only if the schema/consumers still require them;
- do not show a teacher approval queue or require a second confirmation click;
- do not imply a human reviewer approved an individual question;
- keep blueprint review/approval and exam review/publication independent.

Longer term, replace overloaded question `review_status` checks with explicit eligibility fields or a single shared eligibility predicate (for example, active/current/validated/immutable) and migrate consumers deliberately. Do not change exam/classroom triggers in the same step as the immutable writer unless the consumer tests prove the replacement contract.

### 5.5 Classroom and exam snapshots

Continue pinning explicit `question_version_id` values:
- classroom session stores the exact selected version;
- exam assembly stores the exact selected version and blueprint cell;
- later edits create a new version and must not rewrite existing classroom/exam references;
- preserve the current 188 historical exam/classroom references found in the earlier live audit.

Do not auto-upgrade an existing session or exam to a later question version.

## 6. Permission and legacy-writer disposition

The live `create_ai_question_from_blueprint_slot` is SECURITY DEFINER and has an anon EXECUTE grant. Recommended order:
1. Confirm current deployed app SHA and all RPC callers (source, logs, external clients).
2. Confirm whether any service-role/background workflow calls it.
3. Implement and validate canonical replacement in the sandbox.
4. Move all verified callers to the canonical save path.
5. Only then propose revoking anon EXECUTE and eventually retiring the legacy writer. Do not drop the function while provenance is unresolved.

For `create_ai_content_question`, confirm callers and payload behavior before retiring. Its SECURITY INVOKER mode is less privileged, but it remains a second writer and bypasses immutable versioning.

No ACL, function, or schema changes were made in this phase.

## 7. Test plan required before executable migration

### Writer and integrity
- teacher creates a new question → version 1, current pointer 1;
- AI blueprint creates a question → version 1, exact slot provenance, slot constraints preserved;
- AI content creates CONTENT_ONLY and CONTENT_ALIGNED questions with correct link behavior;
- teacher edits an existing question → version N+1; old version and every child row unchanged;
- concurrent edit with same source version → one success, one stale conflict;
- same idempotency key/hash retry → same version ID;
- same key/different hash → conflict;
- transaction failure in any child insert → no partial item/version/pointer advancement;
- ownership, RLS, grade/type/score/catalog validation;
- all relevant functions use fixed search_path and least-privilege EXECUTE grants.

### Consumers
- classroom picker only offers versions that the classroom RPC will accept;
- classroom session pins the selected version and remains unchanged after later edits;
- exam trigger accepts a technically eligible immutable question version only when all blueprint alignment rules pass;
- exam trigger rejects wrong subject/grade/type/cognitive level/score/requirement;
- existing exam and classroom references remain pinned to historical versions;
- blueprint approval remains required for exam assembly and slot materialization;
- question save does not trigger a human approval workflow.

### Regression and deployment
- preserve existing 122 items, 122 versions, 99 historical review rows, 20 exam references and 168 classroom references as recorded in the prior live audit;
- verify every current-version pointer and every existing version reference;
- test on sandbox with disposable Auth users/JWT claims, not only postgres role;
- verify the deployed Streamlit commit SHA before rollout;
- staged rollout with a reversible migration plan and no automatic production apply.

## 8. Open gates before implementation

1. **Runtime provenance:** verify deployed Streamlit commit and inspect recent Postgres logs for invocations of the two legacy AI writers. Source search alone is insufficient.
2. **Lesson/practice consumers:** identify the exact modules and data contracts that should read the question bank for lesson creation and practice/revision; current inspected files do not prove complete integration.
3. **Idempotency storage:** decide whether to add a dedicated operation table (recommended for durable key/hash/result tracking) or extend existing metadata with unique constraints. Metadata-only lookup is weaker under concurrency.
4. **Status migration:** preserve technical APPROVED/locked compatibility while documenting no human approval; later replace overloaded status checks only with a separately tested consumer migration.
5. **Sandbox schema:** the sandbox preflight previously found no assessment question tables. A complete prerequisite/bootstrap plan is needed before executing integration tests there.

## 9. Phase conclusion

**PHASE 3C.20 design is prepared, but implementation is NOT READY.** The canonical architecture and tests are specified. The remaining blockers are runtime caller provenance, lesson/practice consumer inventory, durable idempotency storage choice, and a fully reproducible sandbox schema/bootstrap plan.

This document does not authorize source edits, migration execution, live permission changes, merge, or deployment.
