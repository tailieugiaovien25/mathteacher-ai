# PHASE 3C.25 — Question Bank + Blueprint dependency closure and immutable-save draft

**Status:** design and source-closure review complete; executable migration is **NOT READY**.  
**Source inspected:** `main`; source blob SHAs are pinned below.  
**Working branch:** `feature/phase-3c-18-immutable-rpc-sandbox-prep`.  
**Sandbox permitted for a future, separately approved test:** `dvexohzbrpsxakfcqkkg`.  
**Production project excluded:** `untfrsdjedtybhsnsdqc`.

## 1. Safety and scope

This phase fetched source files and prepared documentation/template artifacts only. No SQL was executed. No database, Auth user, extension, policy, application source, deployment, or production data was changed. The SQL artifact is deliberately under `docs/phase_3c_18/drafts/`, has a `.sql.template` suffix, and contains a fail-closed guard plus unresolved implementation gates. It is not a migration.

In scope: Question Bank and Blueprint only. Classroom and Exam remain later, separate layers. The existing blueprint review/approval workflow remains intact. There is no human question approval step: a successful teacher/AI save makes the question immediately usable.

## 2. Question Bank source dependency closure

The inspected source chain is:

| Order | Source migration | Blob SHA | Objects / dependency role |
|---:|---|---|---|
| 1 | `202608150001_teacher_profiles.sql` | `2157a334cd03b01728dd4a197d04a48eb2d0246e` | `teacher_profiles` |
| 2 | `202608150003_portal_roles.sql` | `b2f615892ba65fddce17b05371c1637d4a43e2d6` | `portal_roles` |
| 3 | `202608180003_admin_portal_roles_read.sql` | `985f3d5309946d76368a710de7d8006e8e4fe9a7` | portal-admin read/helper layer |
| 4 | `202608250001_admin_user_account_status.sql` | `c684e4c0a0562536e65b17237bf0dda53080c6ee` | active admin helper / access predicates |
| 5 | `202608250002_assessment_curriculum_foundation.sql` | `e5e25e549b5e6721ed321728ad3f0bfec30bc6e4` | curriculum programs/topics, learning requirements, mathematical competencies, regulatory documents |
| 6 | `202608250003_assessment_profile_foundation.sql` | `a50bb540ebfed17556e812f74eb86de07bd138e7` | assessment/question type and cognitive catalogs; profiles, sections, allocations, regulatory links |
| 7 | `202608250004_assessment_question_bank_core.sql` | `6bab2b45affa334490e29039f4169ec2ca267d72` | question identity/version tables, ownership, visibility/editability helpers, RLS |
| 8 | `202608250005_assessment_question_components.sql` | `6d87dbfc85d628c751e29f9692f6e4b7ae315226` | options, statements, requirement/competency links, component validation |
| 9 | `202608250006_assessment_question_solutions.sql` | `cec7e074b67e51eb98da1143af7142e90fe75f4d` | answers, solutions, scoring steps and validators |
| 10 | `202608250007_assessment_question_reviews.sql` | `cf4a9ba5cbe74671847090c4750f27d604af1ccd` | legacy question review structures and readiness functions |
| 11 | `20261211105631_assessment_teacher_question_workflows.sql` | `39e2870f4de66b3ed3ecbcb00df1348ebcbda36e` | current shared save RPC signature/behavior |
| 12 | `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql` | `a04315cd278fd0239c428fc694781d4288715716` | current compatibility state; disables new question review submissions |

**Important source finding:** the final current writer still updates the current `assessment_question_versions` row and deletes/recreates child rows for an edit. It is not immutable. It must be replaced, not copied as the immutable implementation. The source also uses internal technical status `APPROVED` and `locked_at` to satisfy consumers. This is not a human approval workflow. Preserve that compatibility contract unless consumer audit proves a safe replacement.

The first two historical migration names above are confirmed by the repository directory; the exact 12-source chain is a candidate ordered chain, not an authorization to replay it. Before any bootstrap, verify the exact complete source bodies, all nested helper references, migration ordering and current sandbox catalog. The existing preflight found an empty sandbox at the time of the earlier check; obtain a fresh preflight before future execution.

## 3. Blueprint source dependency closure

| Order | Source migration | Blob SHA | Purpose / direct prerequisites |
|---:|---|---|---|
| 13 | `202608250008_assessment_blueprint_foundation.sql` | `70100acc97557262dc1b1850608a341003757dd3` | blueprint/version/cell/requirement-link tables; profile, curriculum, cognitive/question catalogs and admin helper |
| 14 | `202608250009_assessment_blueprint_reviews.sql` | `a23dd130c9c3914e0e8ee4a45b844f55741a815c` | blueprint review table and review RPCs |
| 15 | `202608270001_blueprint_requirement_scope_guard.sql` | `0f9d97ee2bdb64a232a13b00058b34baea8167fa` | requirement scope trigger and link replacement |
| 16 | `202608270002_assessment_blueprint_draft_authoring.sql` | `9dc6adcd56c95c289bfe1bad8893304615aa0698` | profile activation and blueprint draft creation; profile sections/allocations/regulatory links |
| 17 | `202608270003_assessment_blueprint_cell_authoring.sql` | `6d68d2bd2c79ab3d270864003b69f167f13ea019` | cell replacement and review; requires blueprint review and catalog layer |
| 18 | `202609230001_allow_admin_review_any_assessment_blueprint_owner.sql` | `4ab83fb2abe55e41ff533bd555a1f44df9b61f70` | replaces admin review authorization |
| 19 | `202609230002_assessment_blueprint_question_slots.sql` | `a66a69b438a46a95a60fb5e927f85a7ea314482f` | question-slot table/materializer; requires blueprint cells, requirement links and visibility helper |

**Blueprint conclusion:** the blueprint layer can be added after the question core only when the entire sequence above is present in the same source snapshot. Blueprint review is a distinct governance process and must not be removed or conflated with question saving. The draft does not authorize creating fabricated catalog rows or bypassing profile/curriculum constraints.

## 4. Canonical immutable save contract

A single canonical writer should own the complete save transaction. A compatibility wrapper may preserve the current public `save_assessment_question_draft(...)` argument contract, but it must delegate to the canonical writer and must not retain the old in-place mutation behavior.

### Input contract

- Actor identity is derived from `auth.uid()`; never accept an actor ID as authority from client JSON.
- A create request has no question ID/current-version expectation and creates version 1.
- An edit request supplies `question_id` and `expected_current_version_id` (or a rigorously equivalent expected version number plus ID).
- Require a caller-generated operation UUID/idempotency key scoped to actor and operation.
- Normalize the complete candidate payload server-side before hashing.
- Validate subject, grade, type, cognitive classification, prompt, answer, solution, scoring, options/statements, duration/score, requirement/competency links and provenance before writing.
- Validate every referenced catalog row is active and in the permitted grade/scope.
- AI and teacher saves are immediately usable after success; technical consumer-compatible state may be `APPROVED` + locked, without any teacher approval action.

### Transaction sequence

1. Authenticate; derive actor; validate operation key and payload shape.
2. Normalize candidate JSON deterministically and calculate a canonical SHA-256 payload hash.
3. Claim or lock the idempotency ledger row for `(actor_id, operation_key)`.
4. If an existing key has the same hash and completed result, return the original question/version IDs. If the hash differs, raise `IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_PAYLOAD`.
5. For edit, lock the parent question item `FOR UPDATE`; verify ownership and compare its current pointer to the expected source version. If not equal, raise `STALE_QUESTION_VERSION` without changing any row.
6. Insert a new immutable version row (version 1 on create; N+1 on edit). Never UPDATE an existing version row.
7. Insert all child rows for the new version: options/statements, answers, solutions, scoring steps, requirement links, competency links.
8. Validate inserted child completeness and all aggregate constraints before advancing the parent pointer.
9. Advance only the parent item's `current_version_number` (or preferred version-ID pointer if schema migration is separately designed) after all child inserts pass.
10. Store the exact result in the idempotency ledger and commit.
11. Any exception rolls back parent, version, children and ledger completion together. No partial success.

### Concurrency guarantees

- Same actor + same operation key + same normalized hash: one logical result; concurrent retries converge on the same result.
- Same key + different hash: deterministic conflict; never overwrite the first operation.
- Different keys editing the same source version: serialize on parent row; one writer wins; the later writer receives `STALE_QUESTION_VERSION`.
- A new retry key against an already advanced source version is stale, not a second append.
- Do not rely only on advisory locks or a client-side disabled button. Database uniqueness and row locking must enforce the contract.

## 5. Operation ledger design

Proposed table `assessment_question_save_operations`:

| Column | Proposed type / rule |
|---|---|
| `operation_id` | UUID primary key |
| `actor_id` | UUID not null, FK to `auth.users(id)`, restrict delete |
| `operation_key` | UUID not null |
| `payload_hash` | 32-byte SHA-256 value (bytea) not null |
| `question_id` | UUID nullable until result is established |
| `question_version_id` | UUID nullable until result is established |
| `result_version_number` | integer nullable until result is established |
| `operation_status` | constrained state; only committed result may be replayed |
| `created_at`, `completed_at` | timestamptz |
| unique | `(actor_id, operation_key)` |

The actual FK targets and delete semantics must be matched to the verified source schema. The ledger must not contain raw prompts, answer text, secrets, provider credentials, or unnecessary personal data. The payload hash must cover all semantic fields (including child arrays and links), not just prompt text. Define canonical JSON ordering and Unicode/whitespace normalization before hashing. Avoid a state that can remain permanently “in progress” after rollback; use one transaction and a uniqueness conflict/row lock so incomplete claims roll back with the operation.

RLS: deny direct client INSERT/UPDATE/DELETE; expose only the narrowly scoped RPC. If the RPC is SECURITY DEFINER, pin a safe `search_path`, schema-qualify all objects, revoke PUBLIC/anon execution, grant only the intended authenticated role, and derive actor from `auth.uid()`. A dedicated internal role or security-definer owner must be selected only after the sandbox role/grant audit.

## 6. Static review findings and blockers

| Area | Finding | Gate |
|---|---|---|
| Immutable versions | Current source writer edits in place and deletes children | Replace writer; add tests proving no UPDATE/DELETE of historical versions/children |
| Stale writes | Source checks current version, but current edit still mutates that row | Compare expected exact current version under parent lock before append |
| Idempotency | Existing metadata-based checks are not a durable operation ledger | Unique actor/key ledger plus canonical payload hash and concurrency tests |
| RLS | Existing policies permit some direct authenticated writes/updates | Re-audit and restrict direct mutation; RPC only |
| RPC compatibility | Current function has 14 parameters and UI call sites use it | Fetch current call sites and confirm exact return type/argument names before wrapper |
| Catalog dependencies | Question + blueprint reference curriculum/profile/admin objects | Verify every transitive FK/function/trigger/policy in sandbox schema |
| Auth tests | No disposable Auth-issued users/JWTs exist in empty sandbox baseline | Create only after separate explicit authorization; never insert directly into auth.users |
| Extension | `pgcrypto` was previously observed installed, but state can change | Freshly verify; do not install without approval |
| Blueprint review | Separate review workflow must remain | Regression tests for owner and admin review paths |
| Consumer refs | Exam/classroom consumers pin exact version IDs | Not in scope for this phase; do not repoint references |

### Specific technical review cautions

- A plain `INSERT ... ON CONFLICT DO NOTHING` ledger claim is insufficient unless the winner's hash/result is then locked and checked.
- The operation key should be globally unique per actor across create and edit operations; do not let the client choose a namespace that collides across RPC versions.
- Hashing must use a stable canonical serialization. PostgreSQL `jsonb::text` is not a substitute for a documented cross-client canonicalization contract unless all writers normalize identically.
- A transaction that writes a ledger row and then raises an exception rolls the ledger row back; design retries around this atomicity rather than persisting a misleading “processing” state.
- The parent pointer should be updated conditionally with the expected old value and the affected-row count checked, even when the parent row is locked.
- Prevent any alternate legacy RPC from continuing to mutate the current version. Keep compatibility wrapper signatures but route all writes through one canonical implementation.
- Blueprint question-slot materialization is not question saving. It must not silently create or approve question records.
- Do not bulk-convert existing 23 DRAFT/AI_PROPOSED rows, rewrite historical versions, or alter old review records as part of bootstrap.

## 7. Required test matrix before execution

| Test | Expected result |
|---|---|
| Teacher creates valid question | version 1; immediately usable; all children attached |
| AI creates valid question | version 1; immediately usable; no human approval state/action |
| Teacher edits current question | append N+1; old version and children unchanged |
| Same operation key + same payload | return same IDs; no extra version |
| Same operation key + different payload | deterministic idempotency conflict |
| Two different keys edit same source version concurrently | one append succeeds; other receives stale conflict |
| Retry with old source version | `STALE_QUESTION_VERSION`; no writes |
| Invalid option/statement/answer/scoring | full transaction rollback |
| Invalid/inactive requirement or competency | full transaction rollback |
| Non-owner edit | denied; no data leakage |
| Anonymous call | denied |
| Direct authenticated table mutation | denied where RPC-only write is intended |
| Blueprint author creates draft/cells | allowed only within ownership/profile/curriculum constraints |
| Blueprint review by authorized admin | works independently of question save |
| Blueprint question-slot materialization retry | deterministic and idempotent |
| Historical question version | immutable; no child mutation |
| Existing consumer references | unchanged; exact version IDs preserved |

## 8. Readiness decision

- **Question Bank dependency map:** source family identified and pinned; complete transitive schema/ACL closure still requires a fresh sandbox schema comparison.
- **Blueprint dependency map:** direct family pinned; profile/curriculum/admin helper transitive checks and full catalog fixture requirements remain to be verified.
- **Immutable writer design:** contract and concurrency behavior specified; executable PL/pgSQL body not yet certified against actual schema/signatures.
- **Operation ledger:** logical schema and access rules specified; exact FK/index/ACL implementation remains gated on schema snapshot.
- **Bootstrap SQL:** review-only template prepared; deliberately non-executable.
- **Execution readiness:** **NO**. No SQL, Auth identities, extensions or schema changes authorized/performed.

Next safe phase, if approved: PHASE 3C.26 — obtain a fresh read-only sandbox schema/ACL snapshot and map every source object to the actual sandbox catalog, then close the remaining signature/constraint gaps before producing an executable migration candidate. No execution should occur in that phase.
