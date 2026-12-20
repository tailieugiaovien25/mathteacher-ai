# PHASE 3C.21 — runtime callsite and sandbox test audit

**Status:** read-only audit; no implementation or execution authorized  
**Branch:** `feature/phase-3c-18-immutable-rpc-sandbox-prep`  
**Audited main SHA:** `81a93d8173df9e78d8bc9505bf462191902d9140`  
**Main commit date:** 2026-12-16T01:34:18Z  
**Live Supabase:** `untfrsdjedtybhsnsdqc` (read-only log inspection)  
**Sandbox Supabase:** `dvexohzbrpsxakfcqkkg` (not modified)

## 1. Scope and safety

This phase checked current-main application callsites for the legacy AI writers, inventoried lesson/classroom question-bank consumers, reviewed current database eligibility predicates, and inspected the last 24 hours of available Postgres logs.

No DDL/DML was executed. No functions or ACLs were changed. No sandbox schema was installed. No app source was edited. No merge or deployment was performed.

## 2. Runtime provenance of the two legacy AI writers

### Source callsite search

The current-main source tree at SHA `81a93d8173df9e78d8bc9505bf462191902d9140` was inspected. The relevant AI drafting routes are:

- `src/portal_v2/ui/assessment_ai_question_drafts_streamlit.py`: generated candidates are converted to working state and saved through `render_question_editor`.
- `src/portal_v2/ui/assessment_content_question_streamlit.py`: generated content candidates and later edits use `render_question_editor` / `save_assessment_question_draft`.
- `src/portal_v2/ui/question_studio_streamlit.py`: the shared editor invokes `client.rpc("save_assessment_question_draft", ...)`.

No direct current-main callsite was found for:
- `create_ai_content_question`
- `create_ai_question_from_blueprint_slot`

The current-main source therefore routes the visible teacher/AI editor flows through the shared RPC, not through the two live legacy AI writers. This does not exclude external clients, old deployed revisions, scripts, or background jobs.

### Deployed revision

The audited GitHub `main` SHA is known, but the exact Streamlit Community Cloud deployed commit SHA was not available through the connected read-only tools. Do not assume the live app is running this main SHA. The legacy function runtime-caller question remains unresolved until the deployment SHA and/or Streamlit/Postgres request telemetry is confirmed.

### Supabase Postgres log inspection

A read-only query inspected the available unified logs for the default last-24-hour window. The log stream contained 51 Postgres log rows and 75 edge log rows in the queried period. A targeted search for the two legacy RPC names and the shared save RPC found no explicit invocation record. The visible Postgres entries were primarily management API catalog/data inspection queries. The logs do not expose a sufficiently complete request/caller trace to prove the RPCs were unused.

**Conclusion:** no current-main source callsites were found, but runtime inactivity is NOT proven. Keep both legacy functions intact until deployed SHA, external callers, and relevant telemetry are verified.

## 3. Lesson and practice consumer inventory

### 3.1 Lesson activity QUICK_CHECK — direct question-bank consumer

`src/portal_v2/ui/lesson_activity_card_authoring.py` contains `load_approved_questions(...)`, which:
- selects question items owned by the current teacher and matching grade;
- loads versions only when `review_status='APPROVED'`;
- filters metadata to the selected textbook and lesson/unit scope;
- returns exact `question_version_id` and prompt text.

`load_question_display(...)` independently requires `review_status='APPROVED'` and reads the version's options or statements. The UI explicitly says QUICK_CHECK keeps the approved question wording unchanged; the teacher must edit the question in the question bank.

`src/portal_v2/ui/lesson_activity_card_ai.py` constrains AI QUICK_CHECK proposals to an exact ID in the supplied approved-question set. It does not let the AI invent or paraphrase the assessment question.

This is a direct lesson-authoring integration, but it is narrow: the question must be teacher-owned, grade-matched, approved by the technical status predicate, and tagged to the selected textbook/unit metadata. It is not a universal question picker for all lesson types.

### 3.2 Lesson classroom tools — indirect consumer through a pinned session

`src/portal_v2/ui/lesson_classroom_tools.py` does not select arbitrary question-bank rows. It reopens a teacher-owned classroom session and reads its stored `question_version_id` entries. It then revalidates that each question is still in the teacher's bank, ACTIVE, Math and grades 6–9 before building a presentation/wheel/gameshow.

This is an indirect consumer of the bank through the classroom-session workflow. It preserves the session's pinned version IDs.

### 3.3 Teacher classroom / practice session — direct consumer

`src/portal_v2/ui/teacher_classroom_streamlit.py` loads teacher-owned active items and current versions, plus requirement links, options, statements, answers and solutions. It creates sessions through `create_teacher_classroom_session` and appends through `append_teacher_classroom_questions`, passing exact version IDs.

The corresponding database migration `20261211110815_assessment_teacher_classroom_sessions.sql` requires selected versions to be APPROVED, locked, ACTIVE, owned, Math and grade-matched. It stores explicit version IDs with delete restriction.

### 3.4 General practice/revision workflows — integration not established

`src/ai_kernel/teaching_classroom.py` defines a `PRACTICE` activity value, but the inspected teaching-classroom kernel, executor and surface did not show references to `assessment_question_items`, `assessment_question_versions`, or `question_version_id`.

The audited files therefore do not prove that the general AI practice/revision workflow draws from the canonical question bank. This remains a separate integration requirement; do not claim universal question-bank coverage.

## 4. Eligibility semantics reconciled

The current source migration `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql` explicitly states:
- questions are immediately usable from the bank;
- `APPROVED` is retained only as an internal compatibility value for existing exam assembly RPCs.

The same migration sets saved versions to `APPROVED` and fills `locked_at`. Thus the lesson QUICK_CHECK consumer's `APPROVED` filter is consistent with the intended technical compatibility state; it is not evidence of human question approval.

The current consumer rules are:
- lesson QUICK_CHECK: APPROVED + exact textbook/unit metadata + teacher ownership/grade;
- teacher classroom RPC: APPROVED + locked + ACTIVE + ownership + Math/grade;
- exam assembly: approved/locked blueprint plus APPROVED + locked + ACTIVE question version and full blueprint alignment.

Blueprint approval and exam approval/publication remain independent. The question save operation should not create a human approval queue.

## 5. Sandbox readiness

The user-created sandbox `dvexohzbrpsxakfcqkkg` previously passed basic connection checks (PostgreSQL 17.12, role postgres), and the read-only preflight found no question-bank tables/columns. This is consistent with an empty new project, but it is not a runnable integration-test database yet.

A full sandbox bootstrap must include, in dependency order:
1. Auth/portal-role prerequisite schema and the `current_user_is_portal_admin()` helper, without copying production identities or secrets.
2. Curriculum and competency catalogs required by question validation.
3. Assessment type/question type/cognitive-level catalogs and profiles.
4. Question items, versions, child tables, constraints, triggers, RLS and grants.
5. Blueprint schema and question slots for slot-based authoring tests.
6. Minimal exam and classroom consumer schema to verify version pinning and eligibility.
7. Disposable Auth users and authenticated JWT claims for teacher/administrator tests. Running only as postgres does not exercise RLS.

The current `.sql.template` remains a non-executable design scaffold. No migration or schema was applied to the sandbox. Billing/quota was not part of this audit.

## 6. Recommended sandbox test matrix

| Test group | Required cases | Acceptance condition |
|---|---|---|
| Identity/RLS | Teacher A, Teacher B, admin, unauthenticated | No cross-owner read/write; anon cannot call protected writers |
| Teacher writer | New question, genuine edit, stale edit | Version 1 then N+1; old version and children unchanged; stale edit rejected |
| AI blueprint writer | Valid slot, wrong owner, wrong slot, mismatched score/type/topic | Only exact owned slot accepted; slot constraints preserved |
| AI content writer | CONTENT_ONLY and CONTENT_ALIGNED; wrong textbook/unit/grade | Scope rules preserved; only aligned content receives valid curriculum links |
| Idempotency | Same key/same hash; same key/different hash; retry after timeout | Same operation returns same version; changed payload conflicts; no duplicate |
| Concurrency | Two edits against same expected current version | Exactly one version advance; other request receives stale conflict |
| Atomicity | Force child-row validation failure | No partial version or pointer update |
| Lesson QUICK_CHECK | Approved compatibility version with matching book/unit; wrong unit; noneligible state | Only exact allowed version appears; prompt is not AI-paraphrased |
| Classroom | Eligible current version; wrong owner/grade/subject; old pinned version | Eligible version accepted; disallowed rejected; session keeps original version |
| Exam | Full blueprint alignment and each mismatch case | Only aligned eligible question version accepted |
| History | Edit after session/exam creation | Existing references remain pinned to old version; new save creates next version |
| Least privilege | SECURITY INVOKER/DEFINER and EXECUTE ACL matrix | No anon access to protected writer; authenticated caller constrained by owner/RLS |

## 7. PHASE 3C.21 findings and remaining gates

### Completed
- Current-main source routes for both AI authoring experiences were traced to the shared editor save RPC.
- No current-main direct callsite was found for the two legacy AI writers.
- Lesson QUICK_CHECK and teacher classroom consumers were identified.
- Lesson classroom tools were identified as an indirect pinned-version consumer.
- General practice/revision integration was not established.
- Sandbox bootstrap and a test matrix were specified.

### Still unresolved
1. Exact Streamlit deployed commit SHA and any external/background callers of the two legacy AI writers.
2. Whether general practice/revision should consume the canonical question bank, and the exact UI/service contract.
3. Durable idempotency operation table and canonical payload-hash specification.
4. Full dependency-ordered sandbox bootstrap, including disposable authenticated RLS test identities.
5. Runtime-safe remediation plan for the live SECURITY DEFINER legacy writer's anon EXECUTE grant.

## 8. Readiness decision

**PHASE 3C.21 audit is complete; the immutable writer migration is still NOT READY for execution.**

No source code, live schema, sandbox schema, ACL, data, deployment, branch merge, or production setting was changed. This report is documentation only and does not authorize implementation or execution.
