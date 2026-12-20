# PHASE 3C.27 — Question Bank immutable bootstrap and ACL design

**Status:** source-grounded design + review-only SQL artifacts; no database execution.  
**Target for a future, separately approved test:** `dvexohzbrpsxakfcqkkg`.  
**Excluded:** live project `untfrsdjedtybhsnsdqc`, Blueprint authoring tables, Classroom, Exam, production data, Auth user creation, extension installation, deployment.

## 1. Executive result

PHASE 3C.27 converts the empty-sandbox findings from PHASE 3C.26 into a source-grounded Question Bank bootstrap plan. The design preserves the existing stable question identity and content model while replacing the current in-place edit behavior with append-only version creation.

**Important: this phase does not claim an executable, dependency-closed bootstrap.** The source chain includes foundational authorization, curriculum, profile/catalog, question core, component and solution migrations. The chain was source-pinned and its major foreign-key edges were inspected, but a full clean-room reassembly and executable validation have not been performed. The SQL artifact therefore remains a review template, not a migration.

## 2. Revalidated source contract

The following source files were re-fetched from `main`; their SHA pins match the earlier PHASE 3C.23/3C.24 inventory:

| Source migration | SHA-256-like Git blob SHA | Purpose |
|---|---|---|
| `202608150001_teacher_profiles.sql` | `2157a334cd03b01728dd4a197d04a48eb2d0246e` | Teacher profile FK to Auth |
| `202608150003_portal_roles.sql` | `b2f615892ba65fddce17b05371c1637d4a43e2d6` | Server-governed teacher/admin roles |
| `202608250001_admin_user_account_status.sql` | `c684e4c0a0562536e65b17237bf0dda53080c6ee` | Admin-managed account status |
| `202608250002_assessment_curriculum_foundation.sql` | `e5e25e549b5e6721ed321728ad3f0bfec30bc6e4` | Curriculum, requirements, competencies |
| `202608250003_assessment_profile_foundation.sql` | `a50bb540ebfed17556e812f74eb86de07bd138e7` | Question type and cognitive-level catalogs |
| `202608250004_assessment_question_bank_core.sql` | `6bab2b45affa334490e29039f4169ec2ca267d72` | Stable question identity + version table |
| `202608250005_assessment_question_components.sql` | `6d87dbfc85d628c751e29f9692f6e4b7ae315226` | Options, statements, requirement/competency links |
| `202608250006_assessment_question_solutions.sql` | `cec7e074b67e51eb98da1143af7142e90fe75f4d` | Answers, solutions and scoring steps |
| `202608250007_assessment_question_reviews.sql` | `cf4a9ba5cbe74671847090c4750f27d604af1ccd` | Legacy review workflow objects |
| `20261211105631_assessment_teacher_question_workflows.sql` | `39e2870f4de66b3ed3ecbcb00df1348ebcbda36e` | Unified human/AI authoring functions |
| `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql` | `a04315cd278fd0239c428fc694781d4288715716` | Current immediate-use policy and in-place save RPC |

The GitHub SHA values above are repository blob identifiers, not cryptographic SHA-256 file digests.

### Dependency findings

- Question versions depend on `assessment_question_items`, `assessment_question_types`, and `assessment_cognitive_levels`.
- Component children depend on question versions; requirement links depend on `assessment_learning_requirements`; competency links depend on `assessment_mathematical_competencies`.
- Scoring steps depend on the composite `(solution_id, question_version_id)` key in solutions.
- Curriculum requirements depend on curriculum programs/topics. Profiles depend on programs, assessment types, question types, cognitive levels, and regulatory documents.
- The question core references `auth.users` and `portal_roles` helper authorization. Teacher profiles and portal roles are server-governed; clients cannot self-assign admin.
- The source chain's migration 007 creates review workflow objects. The current migration 20261211140000 disables new question review decisions and retains `APPROVED` as a compatibility value for consumers. It must not be interpreted as a teacher approval workflow.
- A complete Question Bank install cannot simply cherry-pick 004–006: it needs the transitive curriculum/profile/authorization prerequisites above.

## 3. Business rules fixed for the immutable design

1. No question approval click or review queue is required for saving a bank question.
2. Both teacher-authored and AI-authored new questions become immediately available after successful save.
3. An edit creates a new immutable version (N+1); it never updates or deletes version (N) or its children.
4. The stable question item remains the owner-scoped identity and its `current_version_number` advances only after the full new version and child payload has been written successfully.
5. Existing exam/classroom consumers remain pinned to their stored `question_version_id`; no consumer is silently moved to a later version.
6. `APPROVED` plus `locked_at` may remain a technical compatibility state required by current consumers. It is not a human approval action.
7. AI provenance remains `origin_type='AI'`; do not impose `AI_PROPOSED` as a human review gate. New saved AI versions must be immediately usable under the same post-save consumer contract as teacher versions.
8. Changing grade is a new question identity, not a version edit.
9. CONTENT_ONLY items may omit requirement links, but must not be matched to blueprint requirements when the required links are absent.

## 4. Existing writer defect and required replacement semantics

The current `public.save_assessment_question_draft(...)` signature accepts 14 arguments and returns a `uuid`. The current source function locks the question item and checks the selected source version, but its edit path updates the existing `assessment_question_versions` row and deletes/reinserts its child rows. That is edit-in-place, not immutable versioning.

Required replacement for an existing question:
- Lock the stable item row `FOR UPDATE`.
- Confirm `owner_user_id = auth.uid()`.
- Confirm the supplied expected source version ID belongs to that question and is exactly the current version; otherwise raise `STALE_QUESTION_VERSION`.
- Compute the next version number as current + 1 under that lock.
- Insert a fresh version row; never issue UPDATE/DELETE against historical version content.
- Insert all child rows under the new version ID.
- Validate the entire payload and scoring/link consistency before pointer advancement.
- Advance `current_version_number` as the final write in the transaction.
- Any error rolls back item metadata, version, children, and operation-ledger completion together.

For a new question, create the stable item with pointer 0, insert version 1 and children, then advance pointer to 1 as the final write.

## 5. Idempotency / operation ledger contract

A new explicit operation key is required. The old 14-argument RPC has no caller-supplied idempotency key and cannot, by itself, guarantee retry convergence for an uncertain network outcome.

Proposed ledger key:
- `actor_id`
- `operation_key` (UUID generated once by the client and reused for all retries)

Stored fields:
- target question identity (nullable before creation)
- canonical payload digest
- source version ID / expected version number
- result question ID and result version ID
- operation state (`IN_PROGRESS`, `COMPLETED`)
- creation/completion timestamps

Rules:
- Same actor + same operation key + same canonical payload hash + completed result: return the same result IDs.
- Same actor + same key but different payload hash: raise `IDEMPOTENCY_KEY_PAYLOAD_MISMATCH`.
- Same actor + same key while the first transaction is in progress: serialize via a unique constraint/row lock; retries must converge to the committed result, not create a second version.
- New key with an old expected source version: raise `STALE_QUESTION_VERSION`.
- Different keys racing from the same expected version: one succeeds; the other sees stale version after acquiring the item lock.
- Ledger and question writes are one transaction. No committed `IN_PROGRESS` rows should be left by the normal function path.

Canonical hashing must use a normalized, versioned serialization contract, not raw JSON text ordering. Include every field that changes question semantics: question code, grade/subject/education scope, type, cognitive level, prompt/stimulus/instructions, score/time, answer, options/statements, solution/scoring steps, requirement/competency links, origin/provenance and relevant metadata. Exclude transient UI fields. Version the canonicalization algorithm so future normalization changes cannot silently reuse old keys.

The source currently uses `pgcrypto`; PHASE 3C.26 confirmed it is already installed in the sandbox. No extension installation is required for digest support.

## 6. ACL and RLS design

PHASE 3C.26 observed broad default ACLs associated with objects created by `supabase_admin`. The bootstrap must not inherit them blindly.

Required ACL posture:
- Neutralize broad default privileges for future public tables/functions where applicable; additionally apply explicit per-object REVOKE/GRANT because default ACLs are owner-specific.
- Revoke direct client INSERT/UPDATE/DELETE on stable item, version, child, and ledger tables. Direct SELECT may be granted only where the app's read path needs it.
- Keep ledger inaccessible to `anon` and `authenticated` table operations.
- Grant authenticated EXECUTE only on the intended save RPC and explicitly approved read helpers.
- Revoke EXECUTE from `PUBLIC` and `anon` on every privileged function.
- RLS remains enabled on every exposed public table. Policies enforce owner/admin read scope; RLS is not a substitute for SQL privileges.
- Sequence privileges are not assumed; explicitly review any identity/sequence objects in the source chain.
- The role `postgres` bypasses RLS. SQL tests executed as postgres do not prove authenticated RLS behavior.

### SECURITY DEFINER constraints

Use SECURITY INVOKER where feasible. If SECURITY DEFINER is required for a single RPC entry point:
- fixed, empty `search_path`;
- schema-qualify every application, Auth and extension object;
- explicit `auth.uid()` authentication and ownership checks inside the function;
- do not trust user-editable `user_metadata` for authorization;
- revoke function EXECUTE from PUBLIC and anon;
- grant only to authenticated;
- keep the ledger and mutation helpers inaccessible as independent client endpoints;
- test as real authenticated JWTs in a later separately approved test phase.

## 7. RPC contract and compatibility decision

Do not replace the old RPC with a same-signature wrapper that invents an idempotency key from a payload hash. That would incorrectly conflate two intentional identical saves and would not represent one client operation across network retries.

Proposed public RPC contract:
- preserve the existing 14 business arguments;
- add a required `target_operation_key uuid`;
- retain `target_source_version_id uuid` as the expected-current-version token;
- return a structured result containing `question_id`, `question_version_id`, `version_number`, and whether the result was replayed.

Compatibility:
- update the two known UI call sites in a separately scoped source-code phase to generate and reuse one operation key per save attempt;
- do not leave the old RPC as an alternate mutable write path;
- revoke old direct write function EXECUTE once all callsites/deployed version have been verified;
- do not drop legacy review tables or functions until source and deployed caller inventory is complete.

This phase does not change application code or deployment.

## 8. Static review results

| Check | Result |
|---|---|
| Source chain SHA pins match earlier audit | Pass |
| FK dependency families identified | Pass at major-object level |
| Existing writer in-place update confirmed | Pass |
| User's no-approval business rule reflected | Pass |
| Stable question identity + immutable N+1 semantics specified | Pass |
| Operation key required for retry idempotency | Pass |
| Direct client mutation blocked by intended ACL design | Design specified |
| SECURITY DEFINER hardening requirements specified | Design specified |
| Full source chain replayed in a clean database | Not performed |
| Full table/trigger/function DDL reconstructed | Not performed |
| Exact policy predicates and effective ACLs behavior-tested | Not performed |
| Function body compiled against full dependency closure | Not performed |
| Authenticated owner/non-owner JWT tests | Not performed |
| Concurrent retry/race tests | Not performed |
| Executable migration readiness | **Not ready** |

## 9. Explicit blockers before execution readiness

1. The complete source chain must be assembled in dependency order and checked for all referenced helper functions, enum/check values, triggers and policies.
2. The exact `current_user_is_portal_admin()` implementation and account-status checks must be included and audited; do not substitute a client-editable role claim.
3. The canonical JSON payload contract and digest algorithm need a deterministic, versioned implementation.
4. The complete writer body must be ported from the current 14-argument function, changing every write path to target the new version and preserving all answer/option/statement/solution/scoring/link validation.
5. The two UI callsites must be updated in a separate approved code phase to pass/reuse operation keys.
6. SQL compile and rollback tests, pgtap (if separately approved), RLS/JWT isolation tests and concurrent idempotency tests remain outstanding.
7. Blueprint dependency closure and approval flow remain a separate next layer. Classroom and Exam are excluded.

## 10. Exit decision

**PHASE 3C.27 design and static source review: COMPLETE.**  
**Review-only SQL template: created.**  
**Database changes: none.**  
**Executable bootstrap: NOT READY.**  
**Next safe phase:** PHASE 3C.28 — complete the exact immutable writer SQL body and deterministic payload-hash contract as a review-only artifact, then static-validate the entire function against source columns and child payload shapes. Do not run it in the sandbox until the full dependency chain and separate execution approval are satisfied.
