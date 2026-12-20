# PHASE 3C.23 — Bootstrap and test-harness draft

**Status:** non-executable preparation and source verification; no SQL run  
**Source ref:** `main` (migration blobs pinned below)  
**Work branch:** `feature/phase-3c-18-immutable-rpc-sandbox-prep`  
**Sandbox target reserved for later approval:** `dvexohzbrpsxakfcqkkg`  
**Production project excluded:** `untfrsdjedtybhsnsdqc`

## 1. Safety boundary

This phase created documentation and SQL test templates only in the GitHub preparation branch. It did not create or modify database objects, install extensions, create Auth users, insert fixtures, change ACLs, run migrations, merge branches, or deploy the application.

The SQL test file is intentionally named `.sql.template`. It is not a migration and must not be moved into `supabase/migrations`.

## 2. Source files reopened and SHA-pinned

The following files were fetched from `main` and inspected for dependency order:

| Order | Source migration | Blob SHA | Role |
|---:|---|---|---|
| 1 | `202608150001_teacher_profiles.sql` | `2157a334cd03b01728dd4a197d04a48eb2d0246e` | Teacher profile table required by admin helper migration |
| 2 | `202608150003_portal_roles.sql` | `b2f615892ba65fddce17b05371c1637d4a43e2d6` | Server-governed portal roles |
| 3 | `202608250001_admin_user_account_status.sql` | `c684e4c0a0562536e65b17237bf0dda53080c6ee` | Active admin helper and admin policies |
| 4 | `202608250002_assessment_curriculum_foundation.sql` | `e5e25e549b5e6721ed321728ad3f0bfec30bc6e4` | Curriculum, requirements, competencies and regulatory data |
| 5 | `202608250003_assessment_profile_foundation.sql` | `a50bb540ebfed17556e812f74eb86de07bd138e7` | Question types, answer modes, cognitive levels and profile catalogs |
| 6 | `202608250004_assessment_question_bank_core.sql` | `6bab2b45affa334490e29039f4169ec2ca267d72` | Question identity, versions, owner/editability helpers and core RLS |
| 7 | `202608250005_assessment_question_components.sql` | `6d87dbfc85d628c751e29f9692f6e4b7ae315226` | Options, statements, requirement/competency links and component validation |
| 8 | `202608250006_assessment_question_solutions.sql` | `cec7e074b67e51eb98da1143af7142e90fe75f4d` | Answers, solutions, scoring steps and answer/scoring validation |
| 9 | `202608250007_assessment_question_reviews.sql` | `cf4a9ba5cbe74671847090c4750f27d604af1ccd` | Readiness predicate and historical review structures |
| 10 | `20261211105631_assessment_teacher_question_workflows.sql` | `39e2870f4de66b3ed3ecbcb00df1348ebcbda36e` | Current shared question-save RPC contract |
| 11 | `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql` | `a04315cd278fd0239c428fc694781d4288715716` | Current compatibility behavior and question-review retirement |

The above list is a **question-write core candidate**, not yet an approved all-purpose sandbox bootstrap. The source files must be checked out at the pinned commit before any local assembly; never silently substitute a newer main revision.

## 3. Dependency and safety findings

### 3.1 Auth and portal roles

- The application schema references platform-managed `auth.users`.
- `portal_roles` is server-governed; authenticated clients cannot self-assign roles.
- `current_user_is_portal_admin()` checks an active `portal_roles` row for the authenticated UID. A JWT metadata claim alone is not sufficient.
- The admin account migration also alters `teacher_profiles`; therefore the profile and portal-role prerequisites must precede it.
- Do not insert directly into platform-managed `auth.users` or create application test identities by fabricating Auth internals.

### 3.2 Question core and compatibility

- Question version rows depend on `assessment_question_types` and `assessment_cognitive_levels` from the profile foundation.
- Component and answer/solution migrations depend on core owner/editable/visible helpers and the shared updated-at trigger function.
- The original review migration defines a review workflow. The later 20261211140000 migration retires question-review submission and insert permission while retaining compatibility fields/rows. The sandbox must reproduce the final ordered source state, not stop at the original review migration.
- The current shared writer maps new saves to technical `APPROVED` plus `locked_at` for consumer compatibility. This is not a human approval action. Teacher edits must create a new immutable version in the target design; the current source writer edits a version in place and is only a compatibility baseline, not the desired immutable implementation.
- The source writer includes blueprint-slot and content idempotency branches but does not implement the proposed canonical operation ledger with payload-hash conflict semantics.

### 3.3 Consumer test boundary

Blueprint, exam, classroom and lesson-consumer migrations have additional prerequisites. They are deliberately not folded into the first question-write bootstrap bundle until their complete dependency closure and minimum consumer schema are pinned. The first test pass should establish the question-write core; a second isolated layer should add the minimum blueprint/classroom/exam fixtures and prove version pinning.

## 4. Bootstrap assembly plan (not executable yet)

Assemble a local review bundle in this order, preserving the source bodies exactly:

1. `202608150001_teacher_profiles.sql`
2. `202608150003_portal_roles.sql`
3. `202608250001_admin_user_account_status.sql`
4. `202608250002_assessment_curriculum_foundation.sql`
5. `202608250003_assessment_profile_foundation.sql`
6. `202608250004_assessment_question_bank_core.sql`
7. `202608250005_assessment_question_components.sql`
8. `202608250006_assessment_question_solutions.sql`
9. `202608250007_assessment_question_reviews.sql`
10. `20261211105631_assessment_teacher_question_workflows.sql`
11. `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql`

Do not use SQL Editor meta-commands such as `\\ir` as if they were PostgreSQL SQL. A local psql/Supabase CLI runner would be required for file includes; otherwise the exact source bodies must be assembled into a review artifact. The current workstation previously lacked Supabase CLI and Docker, so local execution is not assumed.

Before treating this sequence as executable, perform a full dependency scan for every referenced relation, type, function, trigger, extension and grant. In particular, inspect all 765 lines of the profile foundation and the full final writer migration for any dependency outside the listed sequence. This report does not claim that dependency closure has already passed.

## 5. Test harness draft

A separate `phase_3c_23_schema_contract_tests.sql.template` was added. It contains read-only catalog assertions for the question-write core, function identity and RLS enablement. It deliberately does not insert data or alter schema.

Behavioral tests requiring Auth identities must be run separately using disposable Auth-issued JWTs:
- teacher A owns question A;
- teacher B must not see or mutate question A;
- anon cannot execute protected writer RPCs;
- admin status comes from an active portal role;
- invalid child data rolls back the whole save;
- a successful immutable writer creates v1 then v2 without changing v1 or its children;
- same idempotency key/same hash returns the same result;
- same key/different hash conflicts;
- concurrent edits against the same expected source version yield one winner and one stale conflict;
- existing exam/classroom references remain pinned to the selected old version.

The template's catalog assertions are not proof of RLS behavior. Never count a postgres/service_role test as an RLS pass.

## 6. Open gates

1. Complete full dependency closure for the 11-file question-write sequence.
2. Inspect all source lines of the final writer migration and reconcile any prerequisites not included above.
3. Decide whether the bootstrap should retain source seed rows (curriculum and catalogs) or use minimal synthetic catalog fixtures. Never seed production question/user data.
4. Finish the canonical immutable writer draft and operation-ledger DDL; do not execute the current edit-in-place writer as the desired implementation.
5. Pin blueprint/classroom/exam dependency closure for consumer compatibility tests.
6. Prepare Auth-issued disposable teacher/admin accounts only after separate sandbox-execution approval.
7. Review the complete assembled bootstrap and tests as text before any sandbox SQL execution.

## 7. Readiness decision

**PHASE 3C.23 draft preparation is partial; executable bootstrap is NOT READY.** The source-backed core sequence and catalog test template are prepared, but full dependency closure and consumer fixtures remain open.

No SQL was run. No sandbox object or identity was created. No production project, application source, main branch, or deployment was changed.
