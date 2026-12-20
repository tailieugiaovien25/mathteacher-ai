# PHASE 3C.18 — Isolated Immutable Save Preparation

Status: PREPARATION ONLY. No SQL has been applied to any Supabase project.

## Target
- Disposable Supabase project ref: `dvexohzbrpsxakfcqkkg`
- Region: `eu-west-2` (West Europe / London)
- Production project explicitly excluded: `untfrsdjedtybhsnsdqc`
- Base source: `main` at `81a93d8173df9e78d8bc9505bf462191902d9140`
- Working branch: `feature/phase-3c-18-immutable-rpc-sandbox-prep`

## Guardrails
1. Do not link this branch to production Streamlit.
2. Do not run migrations against the production project.
3. Do not add database passwords, API keys, JWTs, or service-role keys to Git.
4. Do not import production data into the sandbox.
5. Do not change or delete historical question versions, review rows, exam links, or classroom links.
6. No migration execution is authorized by this preparation commit.
7. Do not merge this branch or push changes to `main`.

## Prepared artifacts
- `drafts/20261220140000_assessment_question_immutable_save.sql.template`: non-executable design template, intentionally outside `supabase/migrations`.
- `tests/phase_3c_18_sandbox_preflight.sql`: read-only catalog and baseline checks. It is not an integration test and does not mutate data.

## Required before executable migration authoring
- Capture a fresh schema-only snapshot from the sandbox (no production data).
- Confirm the exact column definitions, constraints, indexes, triggers, grants, RLS policies, and function signatures for all question and child tables.
- Confirm PostgreSQL/Supabase versions and required extensions.
- Verify the sandbox is empty and has no production secrets.
- Resolve UI RPC return contract from current main source.
- Build the canonical RPC and compatibility wrapper against the verified schema.
- Add transaction, ownership, stale-version, idempotency, concurrency, RLS, rollback, and reference-preservation tests.
- Review the complete diff before any SQL execution.

## Known non-negotiable business rules
- No human approval workflow for question-bank questions.
- Teacher-created and AI-created questions are immediately usable after a successful save.
- New question: version 1. Edit: append version N+1; never mutate an earlier version or its children.
- Existing blueprint/exam review and publication governance remains separate.
- Preserve legacy 23 DRAFT/AI_PROPOSED items and historical review rows; do not bulk-promote.
- Preserve all existing exam/classroom version references; never repoint them during migration.

## Source compatibility warning
The source migration `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql` currently implements edit-in-place behavior despite its workflow changes. It must not be replayed as a shortcut. The deployed/live schema must be independently inspected before compatibility decisions are finalized.

## Audit and design reports
- `PHASE_3C_19_source_migration_audit.md`: source migration, live function definition and ACL reconciliation.
- `PHASE_3C_20_unified_writer_and_consumption_design.md`: canonical immutable writer and consumer design.
- `PHASE_3C_21_runtime_callsite_and_sandbox_test_audit.md`: current-main callsites, lesson/classroom consumer inventory, runtime-log limitations, sandbox bootstrap and test matrix.

Latest status: PHASE 3C.21 audit complete; implementation remains NOT READY. No production or sandbox SQL has been executed.

- `PHASE_3C_22_sandbox_schema_and_test_harness_design.md`: verified empty-sandbox baseline, dependency-ordered bootstrap design, Auth/RLS test identities, idempotency ledger and test-harness layers.

Latest status: PHASE 3C.22 design complete; no schema, extension, Auth identity or migration has been applied.

- `PHASE_3C_23_bootstrap_and_test_harness_draft.md`: source-SHA-pinned question-write bootstrap order, dependency gates and test strategy.
- `tests/phase_3c_23_schema_contract_tests.sql.template`: read-only catalog contract test template; not a migration and not yet executed.

Latest status: PHASE 3C.23 draft preparation partial; executable bootstrap remains NOT READY pending complete dependency closure and consumer fixture audit.

- `PHASE_3C_24_dependency_closure_and_bootstrap_review.md`: source-family dependency review for question core, blueprint, classroom and exam consumers. Exam dependency closure remains NOT READY; no SQL was executed.

- `PHASE_3C_25_question_bank_blueprint_dependency_and_immutable_writer_design.md`: pinned Question Bank + Blueprint dependency map, canonical immutable save contract, operation-ledger design, static-review findings, blockers and required tests.
- `drafts/20261220180000_question_bank_blueprint_immutable_bootstrap.sql.template`: fail-closed, review-only SQL template. It deliberately raises an exception if run and is not an executable migration.

Latest status: PHASE 3C.25 design package committed to the working branch. Question Bank + Blueprint source families are mapped; a fresh schema/ACL snapshot is still required before an executable migration can be authored. No SQL was executed and no database state changed.

- `PHASE_3C_26_sandbox_schema_acl_snapshot.md`: read-only live sandbox catalog/ACL snapshot. Confirms PostgreSQL 17.12, empty public schema, zero application migrations, zero Auth users, pgcrypto installed, and broad default ACLs that must be explicitly neutralized in future bootstrap design.

Latest status: PHASE 3C.26 read-only inspection complete. Sandbox remains unchanged. Executable migration and Auth/RLS behavioral tests are NOT READY.

- `PHASE_3C_27_question_bank_immutable_bootstrap_acl_design.md`: source-pinned Question Bank immutable-save and least-privilege design. Confirms the current writer edits versions in place; defines N+1, operation-key ledger, no-approval semantics, ACL/RLS posture and explicit execution blockers.
- `drafts/20261220200000_question_bank_immutable_acl_ledger_design.sql.template`: review-only SQL contract for the operation ledger, append-only guards, immutable RPC algorithm and ACL/RLS requirements. Not executable and not a complete migration.

Latest status: PHASE 3C.27 design/static source review complete. No database objects or data changed. Executable bootstrap remains NOT READY; next phase must complete the exact writer body and deterministic payload canonicalizer before any execution discussion.

- `PHASE_3C_28_immutable_writer_and_canonical_payload_audit.md`: re-fetched and inspected the current writer plus question component/solution DDL. Confirms the mutable edit path and identifies unresolved candidate-field, canonicalization, authorization and RPC compatibility contracts. The complete immutable writer and digest implementation are intentionally blocked rather than guessed.

Latest status: PHASE 3C.28 source/contract audit complete; complete writer body and canonicalizer remain NOT READY pending a read-only inventory of all UI/AI candidate payload builders and consumer contracts. No database or application changes were made.

- `PHASE_3C_29_question_save_callsite_payload_inventory.md`: inspected the shared Question Studio RPC path, blueprint-slot AI authoring, content-AI normalization and the direct content-question edit RPC. Records normalized candidate fields, metadata, call arguments and lossy edit-roundtrip gaps. The inspected authoring paths are inventoried; repository-wide dynamic caller completeness is not yet proven.

Latest status: PHASE 3C.29 authoring-path payload inventory complete. Lossless edit round-trip, semantic metadata allowlist and complete caller/deployed-revision inventory remain open. No source code or database changes were made.


- `PHASE_3C_30_question_read_edit_roundtrip_consumer_audit.md`: source-pinned read/edit round-trip audit of the shared Question Studio, Content-AI editor, selected classroom/exam/admin readers, and authoring metadata. Confirms that multiple semantic fields are dropped by current reconstruction/serialization paths (answer modes and numeric/tolerance fields, option feedback, statement explanations, alternative solutions, and scoring-step association/acceptance flags). Metadata allowlist and full downstream consumer closure remain unresolved.

Latest status: PHASE 3C.30 read-only audit complete for the inspected paths. Lossless edit DTO, metadata policy, full exam/classroom/export consumer closure, canonical hash and executable immutable writer remain NOT READY. No source code or database changes were made.
