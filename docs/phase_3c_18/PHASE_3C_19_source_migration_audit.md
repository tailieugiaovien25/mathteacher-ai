# PHASE 3C.19 — Source migration audit for immutable question-bank sandbox

**Scope:** read-only inspection of `main` migrations and preparation planning only.  
**Target sandbox:** `dvexohzbrpsxakfcqkkg` (`MathTeacherAI-Immutable-RPC-Sandbox`, eu-west-2).  
**Explicitly excluded:** live/shared project `untfrsdjedtybhsnsdqc`.  
**No SQL was applied. No production data or secrets were copied.**

## 1. Evidence and source revision

The GitHub recursive tree was read at `main` commit:

`81a93d8173df9e78d8bc9505bf462191902d9140`

The tree response was not truncated. It contained 36 assessment/question/exam/classroom-related migrations. The source files below were fetched from that exact branch.

Core migration set inspected:

- `202608250002_assessment_curriculum_foundation.sql`
- `202608250003_assessment_profile_foundation.sql`
- `202608250004_assessment_question_bank_core.sql`
- `202608250005_assessment_question_components.sql`
- `202608250006_assessment_question_solutions.sql`
- `202608250007_assessment_question_reviews.sql`
- `202608250008_assessment_blueprint_foundation.sql`
- `202608250010_assessment_exam_assembly_foundation.sql`
- `202609280001_edit_owned_assessment_question_draft.sql`
- `20261211105631_assessment_teacher_question_workflows.sql`
- `20261211110815_assessment_teacher_classroom_sessions.sql`
- `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql`

## 2. Dependency map established from source DDL

### Canonical curriculum and competency prerequisites

Migration `202608250002` creates:

- `assessment_curriculum_programs`
- `assessment_curriculum_topics`
- `assessment_learning_requirements`
- `assessment_mathematical_competencies`
- `assessment_requirement_competency_links`
- `assessment_regulatory_documents`

It also creates indexes, RLS policies, admin mutation policies, an updated-at trigger function/trigger, and inserts canonical curriculum/competency/regulatory reference rows. These seed rows are source-defined curriculum metadata, not production question content.

### Assessment vocabulary/profile prerequisites

Migration `202608250003` creates:

- `assessment_types`
- `assessment_question_types`
- `assessment_cognitive_levels`
- `assessment_profiles`
- `assessment_profile_sections`
- `assessment_profile_level_allocations`
- `assessment_profile_regulatory_links`

The question-version table has foreign keys to the question-type and cognitive-level catalogs. Blueprint/exam structures additionally depend on assessment profiles and profile sections.

### Question-bank core and child tables

The question-bank migration set establishes these 10 question-specific tables:

1. `assessment_question_items`
2. `assessment_question_versions`
3. `assessment_question_options`
4. `assessment_question_statements`
5. `assessment_question_requirement_links`
6. `assessment_question_competency_links`
7. `assessment_question_answers`
8. `assessment_question_solutions`
9. `assessment_question_scoring_steps`
10. `assessment_question_reviews`

Important FK dependencies include:

- `assessment_question_items.owner_user_id` → `auth.users(id)`
- `assessment_question_versions.question_id` → `assessment_question_items(question_id)`
- version question type/cognitive level → the catalogs from migration `202608250003`
- options/statements/answers/solutions and competency/requirement links → question version
- requirement links → `assessment_learning_requirements`
- competency links → `assessment_mathematical_competencies`
- scoring steps → solutions and question versions
- reviews → question versions and reviewer `auth.users`

The base migrations also create indexes, RLS enablement, grants, policies, validation/consistency functions and triggers. A bootstrap that copies only the 10 tables but omits their supporting catalogs, functions, policies, or triggers is incomplete.

## 3. Additional dependent workflows

- `202608250008_assessment_blueprint_foundation.sql` creates blueprint, blueprint-version, blueprint-cell and blueprint-requirement-link structures. It references profiles, profile sections, curriculum topics, cognitive-level and question-type catalogs, and learning requirements.
- `202608250010_assessment_exam_assembly_foundation.sql` creates exams, exam versions and `assessment_exam_questions`. Exam-question rows reference exam versions, blueprint cells and question versions.
- `20261211110815_assessment_teacher_classroom_sessions.sql` creates `teacher_classroom_sessions` and `teacher_classroom_questions`; the latter retains a question-version reference. It adds owner RLS policies and session/append RPCs.
- These structures matter to a complete integration test because the existing application has classroom and exam consumers of immutable question-version IDs. They should be represented in a later compatibility test fixture, even if the first isolated RPC test starts with the narrower question-write dependency set.

## 4. Critical finding: current main writer is not immutable

The source of `20261211105631_assessment_teacher_question_workflows.sql` defines `save_assessment_question_draft(...)`. The fetched implementation:

- locks the question item and selected source version;
- checks that the source version number matches the item's current version and raises `STALE_QUESTION_VERSION` otherwise;
- creates a new item/version for a new question;
- **when editing an existing question, updates the existing `assessment_question_versions` row in place, then deletes and reinserts its child rows.**

The later migration `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql` retains that edit-in-place write path while changing question review behavior. The earlier `202609280001_edit_owned_assessment_question_draft.sql` is also explicitly an in-place draft editor that updates the version and replaces child rows.

Therefore, these migrations are useful as schema/validation/call-contract evidence, but they are **not** a valid immutable-version implementation to replay unchanged as the final writer. Do not apply either edit-in-place function as the immutable RPC solution.

## 5. Sandbox preflight reconciliation

The user-run read-only SQL preflight in the sandbox returned:

- PostgreSQL 17.12; connected role `postgres`.
- No matching question-bank tables/columns, constraints, indexes, related functions, or triggers in `public`.

This is consistent with a fresh database. The result does not prove that every schema in the database is empty; it establishes only the queried assessment-question scope.

## 6. Recommended bootstrap design — still a proposal, not executable SQL

Prepare a versioned, disposable sandbox bootstrap from the source migration chain rather than creating guessed tables by hand.

**Layer A — prerequisites:** apply/derive the curriculum foundation (`202608250002`) and profile/catalog foundation (`202608250003`) with the exact supporting auth/admin helper prerequisites they require.

**Layer B — question schema:** reproduce the question core, components, solutions and review structures from `202608250004` through `202608250007`, preserving original constraints, indexes, grants, RLS policies and triggers. Inspect all transitive helper-function dependencies before packaging.

**Layer C — writer under test:** do not install the edit-in-place save RPC as the final writer. Implement the canonical immutable writer only after its exact contract, table shape, ownership checks, stale-version handling, idempotency semantics, child-row replacement-by-new-version behavior, and pointer update ordering have been reconciled against the UI call sites.

**Layer D — compatibility consumers:** add blueprint/exam/classroom dependencies only to the extent needed for integration tests. Preserve the invariant that exam and classroom references target explicit `question_version_id` values; tests must prove old references remain unchanged after a new version is created.

**Layer E — verification:** run schema compilation and tests in the isolated sandbox only. Test create version 1, edit to version N+1, stale source rejection, concurrent saves, idempotent retries, child-row completeness, ownership/RLS, unauthorized roles, and unchanged historical exam/classroom references.

## 7. Open items before producing an executable bootstrap

1. Inspect full bodies and prerequisite dependencies of helper functions referenced by migrations `202608250002`–`202608250007` (especially admin checks, ownership/visibility helpers and trigger functions).
2. Inspect the exact schema and function contracts used by the application call sites in `question_studio_streamlit.py`, `assessment_content_question_streamlit.py`, AI draft routes, classroom append and exam assembly.
3. Determine whether the sandbox needs a minimal auth fixture and how authenticated test identities will be provisioned safely; do not copy production users.
4. Decide the minimum blueprint/exam/classroom subset for integration tests, keeping it distinct from the core RPC unit test.
5. Build the bootstrap as a **sandbox-only** artifact and inspect it before any user-run SQL execution. The current authorization covers preparation on this branch, not applying SQL or changing any database.

## 8. Safety statement

This audit is documentation only. No migration was applied to either Supabase project. No live schema, data, secrets, GitHub main branch, Streamlit deployment, or production configuration was changed.


## 9. PHASE 3C.19 follow-up — helper functions and UI callsites

Additional source inspection was completed on the same `main` commit.

### Authorization helper prerequisite

The helper `public.current_user_is_portal_admin()` is defined in migration `202608250001_admin_user_account_status.sql`, not in `202608150003_portal_roles.sql`.

Its logic requires a matching `portal_roles` row for `auth.uid()` with `role = 'admin'` and `is_active = true`. It is SECURITY DEFINER with an empty search_path; PUBLIC execute is revoked and authenticated execute is granted.

Therefore the sandbox bootstrap must include, or provide a narrowly scoped equivalent of, the role table and active-admin helper before applying curriculum/profile policies that call it. The role table migration `202608150003_portal_roles.sql` alone only creates the table/policy/grants; it does not define this helper. Do not seed a real admin account from production.

### Question ownership and visibility helper dependencies

The question core migration `202608250004_assessment_question_bank_core.sql` defines:

- `current_user_owns_assessment_question(uuid)` — SECURITY DEFINER, checks ownership against `auth.uid()`.
- `assessment_question_version_is_editable(uuid)` — SECURITY DEFINER, checks ownership, unlocked state, and editable statuses.
- It also references `current_user_is_portal_admin()` in question-item/version RLS policies.

The component and solution migrations depend on `assessment_question_version_is_visible(uuid)`, `assessment_question_version_is_editable(uuid)`, and `set_assessment_question_updated_at()`; they add type-consistency and answer-mode validation triggers, plus scoring-total validation. Those helper bodies and their execution grants must be preserved/reconciled rather than replaced with permissive sandbox-only policies.

### Concrete application write callsites

The source tree shows two direct UI callers of the same RPC:

1. `src/portal_v2/ui/question_studio_streamlit.py`, around line 929: calls `client.rpc("save_assessment_question_draft", ...)` with question ID, source version ID, candidate JSON, grade, question type, cognitive level, score, estimated minutes, question code, primary requirement/competency, origin, initial status and metadata. It expects a returned version identifier.
2. `src/portal_v2/ui/assessment_content_question_streamlit.py`, around line 585: calls the same RPC for editing an existing current question, with the same core argument contract, and shows a success message/reruns after execution.

This gives the compatibility target for a replacement RPC or wrapper. The application currently expects the RPC name and named arguments above. A safe migration should either retain that signature as a compatibility wrapper over the canonical immutable writer, or coordinate a separately reviewed application change; do not silently rename the RPC.

### AI draft route and retired review UI

- `src/portal_v2/ui/assessment_ai_question_drafts_streamlit.py` uses the shared question editor for saving generated questions; it also reads current question versions and requirement links to decide whether blueprint slots are filled. The save path therefore converges through the shared editor rather than a separate direct writer in the inspected file.
- `src/portal_v2/ui/admin_assessment_question_review_streamlit.py` still contains an admin review screen that inserts rows into `assessment_question_reviews`. The latest migration disables the review trigger/submit RPC and revokes authenticated insert access, but the UI file remains in the source tree. This is a UI/schema compatibility issue to isolate and resolve deliberately; it must not reintroduce a human approval gate for ordinary question saving.
- The user-confirmed business rule remains: new teacher/AI questions are saved directly and are usable without human question approval. Historical review rows can be retained as audit history. Blueprint approval remains a separate governance concept.

### Auth fixture and test boundary

The sandbox is fresh and its SQL Editor connection was observed as role `postgres`; this is not an authenticated application identity. RPC tests must create disposable auth users through supported Supabase Auth mechanisms or use a controlled local test harness with JWT claims. Do not simulate teacher ownership by running all tests as `postgres`, because that bypasses the RLS boundary being tested. No production user IDs, passwords, JWTs or secrets should be copied.

Recommended test layers:

- **RPC unit layer:** core question schema, catalogs, auth/RLS helpers, canonical immutable writer and version-specific children.
- **Consumer integration layer:** minimal blueprint slot, exam-question and classroom-question structures needed to assert that version references remain pinned to their original `question_version_id` after an edit creates a later version.

## 10. Updated readiness assessment

The exact direct UI compatibility signature is now known, and the principal admin/ownership helper dependencies are identified. Remaining work before writing an executable bootstrap is to inspect the full bodies and grants for all component/solution helper functions and triggers, verify the complete auth/JWT test approach, and trace any additional writer functions outside the shared editor (including blueprint-slot and content-question creation RPCs). No database writes or SQL execution were performed in this follow-up.


## 11. PHASE 3C.19 follow-up — component/solution helper ACLs and writer semantics

The component and solution migrations were re-read in full, including policy loops and trigger definitions.

### Component migration `202608250005_assessment_question_components.sql`

- `assessment_question_version_is_visible(uuid)` is SQL/STABLE/SECURITY DEFINER with `search_path = ''`. It permits visibility to the owner or an active portal admin through `current_user_is_portal_admin()`. PUBLIC execute is revoked; `authenticated` execute is granted.
- `validate_assessment_question_component_type()` is a SECURITY DEFINER trigger function with an empty search_path. It rejects options unless the parent version is `MULTIPLE_CHOICE`, and statements unless it is `TRUE_FALSE`. It is attached BEFORE INSERT OR UPDATE to options and statements.
- Component/link tables have RLS enabled; anon table privileges are revoked; authenticated receives SELECT/INSERT/UPDATE/DELETE. Policies authorize SELECT through the visibility helper and mutations through `assessment_question_version_is_editable(uuid)`.
- The migration creates one-correct-option (partial unique), one-primary-requirement (partial unique), and one-primary-competency (partial unique) indexes, plus ordering and lookup indexes.
- Four child tables receive updated-at triggers using `set_assessment_question_updated_at()`.
- The policies permit child UPDATE and DELETE on editable versions. This is compatible with the legacy mutable-draft model, but it is not itself an immutable-version enforcement layer. The canonical writer must create a fresh version and its children rather than rely on these policies to prevent mutation.

### Solution migration `202608250006_assessment_question_solutions.sql`

- `validate_assessment_question_answer_mode()` is a SECURITY DEFINER trigger function with an empty search_path. It compares the answer row's `answer_mode` against the answer mode from the question-type catalog and is attached BEFORE INSERT OR UPDATE to answers.
- `assessment_question_scoring_total_matches(uuid)` is SQL/STABLE/SECURITY DEFINER with an empty search_path. PUBLIC execute is revoked and authenticated execute is granted. It checks each solution's scoring-step sum against the question's default score.
- Answers, solutions and scoring-step tables have RLS enabled; anon table privileges are revoked; authenticated receives SELECT/INSERT/UPDATE/DELETE. SELECT uses the visibility helper; mutations use the editable-version helper.
- The migration enforces one primary solution through a partial unique index, uniqueness of solution codes/sequences and scoring-step codes/sequences, and a composite FK tying each scoring step to the same solution/version pair.
- These constraints and triggers are part of the canonical question data contract and must be included in sandbox schema tests. The scoring-total helper returns true when no mismatching grouped scoring total exists; the separate readiness function determines whether scoring steps are required for a question type.

### Trigger function ACL interpretation

The two validation functions above are trigger-only functions in the inspected source; the migrations do not add explicit PUBLIC revokes for them. Their direct EXECUTE ACL should be checked in the sandbox catalog, but they must not be called as ordinary RPC endpoints. The business operation is performed by table triggers during insert/update. Any later hardening of their ACLs must be tested against trigger invocation and must not weaken validation.

### Exact behavior of `save_assessment_question_draft(...)` in `20261211105631`

The complete body confirms these points:

- It is SECURITY INVOKER with an empty search_path, requires `auth.uid()`, validates candidate JSON, grade range 6–9, question type, origin and initial status, and checks active curriculum/competency references when supplied.
- AI-origin records must start with `AI_PROPOSED`; the function explicitly rejects another initial status for AI questions.
- It supports idempotency lookup for AI content using either `blueprint_slot_id` or `idempotency_key`, protected by a transaction-scoped advisory lock. A matching current record in APPROVED/PENDING_REVIEW/RETIRED is returned as-is; otherwise the matched editable record becomes the target for the subsequent save path.
- It locks the owned question item and source version, verifies that the source version is current, and raises `STALE_QUESTION_VERSION` for an old version.
- For an editable DRAFT/AI_PROPOSED/REVISION_REQUIRED version, it reuses the same version ID and updates that version row; it then deletes and reinserts all child data. For a locked APPROVED/REJECTED source, it inserts a later version number.
- New question items are created with lifecycle ACTIVE and current version initially 0, then the version is inserted and the pointer is advanced.
- It writes answer, primary solution, optional scoring steps, requirement links and competency links in the same function transaction.
- The function revokes PUBLIC execute and grants execute to authenticated, while SECURITY INVOKER means table RLS remains part of the security boundary.

**Important consequence:** the stale-version check and advisory-lock idempotency behavior are useful requirements to preserve, but do not make this function immutable. In particular, an AI retry can resolve to an existing editable version and mutate it in place. The replacement must preserve retry safety while creating a new immutable version only when the requested operation represents a new edit, and must define how exact retries return the original result without a second version.

### Classroom consumer constraints confirmed from source

Migration `20261211110815_assessment_teacher_classroom_sessions.sql` confirms that classroom question insertion is not a general question writer:

- `teacher_classroom_questions.question_version_id` is a non-null FK with ON DELETE RESTRICT.
- Session creation and append RPCs are SECURITY INVOKER and require an authenticated owner.
- Both validate selected versions as owned, current, ACTIVE, MATH, grade-matched, APPROVED and locked.
- Append locks an owned PREPARING session, enforces a 100-question cap, and inserts explicit version IDs.
- The classroom workflow therefore currently depends on approved/locked questions. This is a consumer eligibility rule, separate from whether teacher/AI saving requires human question approval. It must be surfaced as a compatibility decision before tests assert that newly saved unapproved questions can enter classroom sessions.

### Remaining source-trace gap

The inspected teacher workflow migration contains the shared save RPC and the classroom migration contains consumer RPCs. The separate AI-content and blueprint-slot creation functions identified in the earlier live-database audit still need exact source migration/path and body reconciliation. Do not assume that the live function definitions are identical to source migrations, or that every writer already routes through the shared save RPC.

## 12. Updated readiness and next gate

The component/solution helper bodies, policy dependencies, trigger semantics, writer idempotency behavior and classroom eligibility checks are now documented. The audit is **not yet ready for an executable bootstrap**.

Before preparing executable SQL, finish:
1. Locate and inspect source definitions for every independent AI-content and blueprint-slot question writer, including grants and security mode.
2. Reconcile classroom and exam eligibility rules with the confirmed no-human-question-approval business rule. Do not silently remove existing eligibility checks; propose a separate compatibility change for review.
3. Define a repeat-safe idempotency contract that distinguishes a retry of the same save request from a genuine new edit/version.
4. Finalize authenticated teacher/admin test fixtures and RLS tests without copying production identities or secrets.
5. Only then prepare a sandbox-only bootstrap and immutable writer draft for review. No SQL execution is authorized by this audit step.
