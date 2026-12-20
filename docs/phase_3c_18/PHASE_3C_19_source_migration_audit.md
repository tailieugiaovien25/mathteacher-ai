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
