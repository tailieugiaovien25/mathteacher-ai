# PHASE 3C.24 — Dependency closure and bootstrap review

**Status:** source audit complete for the inspected question/blueprint/exam/classroom migration families; executable bootstrap remains NOT READY.  
**Source ref:** `main` (SHA values below).  
**Work branch:** `feature/phase-3c-18-immutable-rpc-sandbox-prep`.  
**Sandbox only for any future execution:** `dvexohzbrpsxakfcqkkg`.  
**Production project excluded:** `untfrsdjedtybhsnsdqc`.

## 1. Safety boundary

This phase only fetched and inspected source migrations and wrote documentation. No SQL was executed, no sandbox objects/users/extensions/data were created or changed, and no production project, application source, main branch, PR, or deployment was modified.

## 2. Question-write core dependency closure

The PHASE 3C.23 question-write candidate sequence is coherent at a high level, with two important caveats:
- the source migrations are a *final-state chain*, not independent scripts; the review/approval retirement migration must follow the original review migration and the current writer migration;
- the sequence is not approved for execution until every function, trigger, type, policy, grant and referenced object has been cross-checked against the full source bodies and the selected source commit.

Pinned sources inspected:

| Migration | Blob SHA | Relevant objects / purpose |
|---|---|---|
| `202608150001_teacher_profiles.sql` | `2157a334cd03b01728dd4a197d04a48eb2d0246e` | `teacher_profiles` prerequisite |
| `202608150003_portal_roles.sql` | `b2f615892ba65fddce17b05371c1637d4a43e2d6` | `portal_roles` |
| `202608250001_admin_user_account_status.sql` | `c684e4c0a0562536e65b17237bf0dda53080c6ee` | active portal-admin helper and policies |
| `202608250002_assessment_curriculum_foundation.sql` | `e5e25e549b5e6721ed321728ad3f0bfec30bc6e4` | curriculum, requirements, competencies, regulatory docs |
| `202608250003_assessment_profile_foundation.sql` | `a50bb540ebfed17556e812f74eb86de07bd138e7` | question-type/answer-mode/cognitive catalogs, assessment profiles |
| `202608250004_assessment_question_bank_core.sql` | `6bab2b45affa334490e29039f4169ec2ca267d72` | question identity/version and owner/editability/visibility helpers |
| `202608250005_assessment_question_components.sql` | `6d87dbfc85d628c751e29f9692f6e4b7ae315226` | options/statements/requirement/competency links and validators |
| `202608250006_assessment_question_solutions.sql` | `cec7e074b67e51eb98da1143af7142e90fe75f4d` | answers/solutions/scoring steps and validators |
| `202608250007_assessment_question_reviews.sql` | `cf4a9ba5cbe74671847090c4750f27d604af1ccd` | legacy question-review structures and readiness logic |
| `20261211105631_assessment_teacher_question_workflows.sql` | `39e2870f4de66b3ed3ecbcb00df1348ebcbda36e` | shared writer RPC contract |
| `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql` | `a04315cd278fd0239c428fc694781d4288715716` | final compatibility state; disables question approval submission |

The base sequence is the best starting point for a **question-only** isolated harness. It does not include blueprint/exam/classroom support.

## 3. Blueprint dependency closure

Inspected source migrations:

| Migration | Blob SHA | Result |
|---|---|---|
| `202608250008_assessment_blueprint_foundation.sql` | `70100acc97557262dc1b1850608a341003757dd3` | creates blueprints, versions, cells, requirement links; depends on profile, curriculum, cognitive/question catalogs and question core admin helper |
| `202608250009_assessment_blueprint_reviews.sql` | `a23dd130c9c3914e0e8ee4a45b844f55741a815c` | separate blueprint review table and review functions; this is not question approval |
| `202608270001_blueprint_requirement_scope_guard.sql` | `0f9d97ee2bdb64a232a13b00058b34baea8167fa` | adds requirement-scope enforcement and link replacement; depends on blueprint editability and curriculum |
| `202608270002_assessment_blueprint_draft_authoring.sql` | `9dc6adcd56c95c289bfe1bad8893304615aa0698` | adds profile activation and draft creation; depends on assessment profile sections/allocations/regulatory links |
| `202608270003_assessment_blueprint_cell_authoring.sql` | `6d68d2bd2c79ab3d270864003b69f167f13ea019` | cell replacement and blueprint review; depends on blueprint review table and profile/curriculum catalogs |
| `202609230001_allow_admin_review_any_assessment_blueprint_owner.sql` | `4ab83fb2abe55e41ff533bd555a1f44df9b61f70` | modifies blueprint review authorization |
| `202609230002_assessment_blueprint_question_slots.sql` | `a66a69b438a46a95a60fb5e927f85a7ea314482f` | creates deterministic question slots; depends on blueprint cells/requirement links and visibility helper |

**Blueprint conclusion:** blueprint approval is a separate workflow and must be retained for exam generation. The minimum source-faithful blueprint harness needs the complete ordered set above, not just migration 008 plus a fabricated slot table.

## 4. Exam dependency closure — broader than previously scoped

Inspected source migrations:

| Migration | Blob SHA | Result |
|---|---|---|
| `202608250010_assessment_exam_assembly_foundation.sql` | `cc18c1936a0fdabacd32d06a828e7e2f8ad75782` | exam/version/question tables; alignment triggers depend on blueprint and question versions, cells, requirement links |
| `202608250011_assessment_exam_assembly_validation.sql` | `ceb866583b4c95795ca0e3030cdfa9defbb4a411` | assembly/cell-capacity validation and readiness |
| `202608250012_assessment_exam_review_publication.sql` | `b3ce7563344349087414fe003f8d754a568d7de3` | exam reviews and publication; depends on assembly validation and question readiness |
| `202608250013_assessment_exam_immutable_snapshots.sql` | `28b8bcb1ad1ebc8d7ad27b2e99f8b4f3e0033fb4` | immutable exam snapshots; reads question options/statements/answers/solutions/scoring and publication |
| `202608250014_assessment_exam_variants.sql` | `dd7bc7b79ddc993f787f83370db39d6ea4acf36a` | exam variants; depends on snapshots and exam versions |
| `202608250015_assessment_exam_export_packages.sql` | `b693e81f7dd24d084b3506da91b5e6074bc4f25e` | export packages; depends on variants, snapshots and exam versions |
| `202608250016_assessment_exam_draft_assembly.sql` | `48711986360ab86f8ce347baf171a1be42eb8072` | draft creation and blueprint assembly; depends on validation helpers and question links |
| `202609130001_assessment_exam_canonical_validation_governance.sql` | `31ce08b1310a89e7dbce573a3f30c5fe83d4368a` | adds validation evidence/warning governance and replaces review/publication/snapshot function bodies; references additional validation objects and v2 snapshot builder |
| `202608270004_assessment_exam_settings.sql` | `f0b37fe78da6aa9ab12bffb69958ac858762e4c3` | exam setting tables/functions; references textbook catalog and curriculum |
| `202608270005_assessment_setting_blueprint_exam_bridge.sql` | `59c1f2e428e2928e59d16eca6a82d5801a8d63d0` | binds exam settings to blueprints and captures setting snapshots |
| `202608280005_assessment_exam_settings_rpc_ambiguity_fix.sql` | `ea8da9378a8482aedb6befe8181a2873a12fad1e` | later correction to exam-setting RPC contract |

The exam family is **not** a small three-table fixture. The canonical validation governance migration references `assessment_exam_validation_evidence`, `assessment_exam_warning_confirmations`, `build_assessment_exam_snapshot_document_v2` and other objects that require their own complete provenance and dependency checks. The migration directory's name listing alone does not establish the complete creation order for these objects.

The exam settings family references `textbook_catalog`, `textbook_units`, `assessment_learning_requirements` and `assessment_curriculum_programs`. The textbook catalog migration itself depends on educational-program, grade, scope, source and subject catalogs. Do not pull this entire textbook subsystem into the first question-bank bootstrap by accident.

**Exam conclusion:** do not claim exam compatibility tests are ready until the entire exam validation/publication/snapshot dependency closure is pinned and a minimal source-faithful fixture is specified. The question-bank immutable writer can be tested independently first; exam consumer tests should be a later, isolated layer.

## 5. Classroom dependency closure

Inspected source migration:

- `20261211110815_assessment_teacher_classroom_sessions.sql` — SHA `2a9dabdbadd796246050ece936a9bb8bfef28079`.
- Creates `teacher_classroom_sessions` and `teacher_classroom_questions`; depends on `class_catalogs`, question items and versions.
- Session and append RPCs require authenticated ownership and validate the selected question version as current, active, Math, grade-aligned, technically approved and locked.
- `class_catalogs` was originally created by `202608190004_class_catalogs.sql` (SHA `184a88addbbd8a8a81e4dbfe467aa01e90f27147`) and later restored idempotently by `202611040001_restore_class_catalogs.sql` (SHA `e068bb5715438a38ee9a7e265275055a246dfe24b`). The restore migration depends on `current_user_is_portal_admin()`.
- Classroom tests must preserve the distinction between the UI picker and database RPC validation. A picker display is not proof that the RPC accepts the question.

**Classroom conclusion:** a narrow classroom compatibility layer can be built on the question-write core plus class catalog and the classroom migration. It still requires real Auth/JWT tests, not postgres-only assertions.

## 6. Recommended layered test strategy

Do not force all subsystems into one enormous bootstrap.

### Layer A — Question-write core
- Portal roles/admin helper and teacher profile prerequisites.
- Curriculum/profile catalogs.
- Question core, components, solutions.
- Final question-review compatibility state.
- Test immutable writer, idempotency, stale conflicts, concurrency, RLS and rollback.

### Layer B — Blueprint authoring and slots
- Complete blueprint foundation, review, requirement scope, authoring, cell authoring, admin-review correction and slot materializer.
- Test slot materialization idempotency and blueprint approval separately from question saves.

### Layer C — Classroom consumer
- Class catalog and classroom session migration.
- Test owner/grade/subject/current-version rules and exact version pinning.

### Layer D — Exam consumer
- Only after a separate full audit of assembly, canonical validation governance, settings, publication, snapshots, variants and export dependencies.
- Test question-version alignment and historical pinning; do not substitute fabricated empty tables for missing source dependencies.

## 7. Exit gates before SQL assembly/execution

1. Retrieve and pin exact source blobs for all transitive migration prerequisites, not only top-level migrations.
2. Enumerate every table/type/function/trigger referenced by the selected chain and map its creator migration.
3. Resolve all migration-order corrections and replacement/redefinition relationships.
4. Decide the minimum supported consumer scope for the first sandbox test: question-only, blueprint, classroom, or exam.
5. Prepare disposable Auth-issued identities and JWT workflow only after separate execution approval.
6. Complete the canonical immutable writer and operation-ledger draft separately from the current edit-in-place compatibility writer.
7. Assemble the exact bootstrap as a review-only artifact, run static SQL parse/lint in a disposable local harness if available, and present the complete diff for approval.
8. Do not execute on sandbox without a separate explicit go-ahead after review. Live project remains excluded.

## 8. Final readiness

**PHASE 3C.24 source-family review: COMPLETE.**  
**Question-only bootstrap: candidate sequence identified, not execution-ready.**  
**Blueprint layer: dependency family identified, further transitive validation required before execution.**  
**Classroom layer: narrow dependency family identified, Auth/RLS tests still pending.**  
**Exam layer: NOT READY; broad validation/settings/publication/snapshot dependency closure remains to be pinned.**

No SQL was run and no database state changed in this phase.
