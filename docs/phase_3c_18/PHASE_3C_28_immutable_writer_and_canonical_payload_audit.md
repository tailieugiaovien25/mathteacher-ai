# PHASE 3C.28 — Immutable writer body and canonical payload audit

**Status:** BLOCKED FOR COMPLETE SQL AUTHORING; source audit and contract gap analysis complete.  
**Scope:** review-only. No SQL execution, no database changes, no application changes, no Auth users, no PR/merge/deployment.  
**Target sandbox (future only, separately approved):** `dvexohzbrpsxakfcqkkg`.  
**Production/live project excluded:** `untfrsdjedtybhsnsdqc`.

## 1. Executive decision

The exact current writer and the Question Bank child-table DDL were re-fetched from the working branch and inspected. The current RPC can be used as a validation and payload-shape reference, but it cannot safely be promoted into a complete immutable writer by a mechanical rewrite.

**A complete, executable-quality writer body and canonicalizer are not produced in this phase.** Doing so would require inventing or silently dropping parts of the candidate contract, and would risk changing question semantics. The safe result is to record the exact source behavior, identify unresolved payload and authorization contracts, and keep the SQL in review-only form.

This is not a failed database operation: no database operation was attempted.

## 2. Re-fetched source pins

| Source | Git blob SHA |
|---|---|
| `202608250004_assessment_question_bank_core.sql` | `6bab2b45affa334490e29039f4169ec2ca267d72` |
| `202608250005_assessment_question_components.sql` | `6d87dbfc85d628c751e29f9692f6e4b7ae315226` |
| `202608250006_assessment_question_solutions.sql` | `cec7e074b67e51eb98da1143af7142e90fe75f4d` |
| `20261211140000_remove_assessment_question_approval_and_edit_in_place.sql` | `a04315cd278fd0239c428fc694781d4288715716` |

These are Git blob identifiers, not SHA-256 file digests.

## 3. Exact source writer behavior confirmed

The current `public.save_assessment_question_draft` has 14 arguments and returns a single UUID (the question-version ID). It:

- requires `auth.uid()`, an object candidate, question code, prompt and solution;
- restricts grade to 6–9, question types to MULTIPLE_CHOICE / TRUE_FALSE / SHORT_RESPONSE / ESSAY, origin to HUMAN / AI / IMPORTED;
- requires initial status DRAFT or AI_PROPOSED and specifically requires AI_PROPOSED for AI origin;
- derives answer mode from question type;
- requires exactly four options and exactly one correct option for MULTIPLE_CHOICE;
- requires exactly four statements for TRUE_FALSE;
- requires an exact answer for SHORT_RESPONSE;
- requires 1–12 positive scoring steps for ESSAY and a step total matching target score;
- validates primary and secondary requirement/competency codes against active catalog rows;
- creates an item and version 1 for new questions;
- locks an existing item and checks the selected source version is current;
- updates the selected version row and deletes/recreates its child rows on the edit path;
- writes options, statements, one answer, one MAIN solution, essay scoring steps and requirement/competency links;
- returns only the version UUID.

The edit path is conclusively mutable: it issues UPDATE against `assessment_question_versions` and DELETE against existing child rows. This is incompatible with immutable history.

## 4. Child schema contract observed

The pinned DDL defines these persisted fields beyond the foreign keys and generated timestamps:

- **Options:** `option_code`, `option_text`, `sequence_number`, `is_correct`, `feedback_text`.
- **Statements:** `statement_code`, `statement_text`, `sequence_number`, `correct_value`, `explanation_text`.
- **Answers:** `answer_mode`, `exact_answer_text`, `accepted_answers`, `numeric_answer`, `tolerance`, `unit_text`, `rounding_rule`, `answer_explanation`, `metadata`.
- **Solutions:** `solution_code`, `solution_text`, `sequence_number`, `is_primary`, `alternative_method_note`, `metadata`.
- **Scoring steps:** `step_code`, `step_description`, `sequence_number`, `step_score`, `acceptance_note`, `allows_equivalent_method`, `metadata`.
- **Requirement / competency links:** code, `link_role`, `sequence_number`, `notes`.

The current writer does not persist every field in these tables. For example, it inserts only a subset of answer fields, omits option feedback and statement explanations, and writes only one MAIN solution with default values for alternative-solution fields. This may be intentional for the current UI contract, but the database DDL alone does not establish whether omitted fields are unavailable, defaulted, or expected from other callers.

## 5. Canonical payload hash — unresolved contract

A deterministic digest cannot be safely finalized until the accepted candidate schema is fixed. At minimum, the contract must answer:

1. Are `accepted_answers`, `numeric_answer`, `tolerance`, `unit_text`, and `rounding_rule` accepted from the UI/AI candidate, and what are their exact JSON types?
2. Can a candidate contain multiple/alternative solutions? If so, define their stable ordering and all scoring-step fields.
3. Are `feedback_text`, `explanation_text`, `alternative_method_note`, `acceptance_note`, and `allows_equivalent_method` supported candidate fields?
4. Which `target_metadata` keys are semantic and which are operational/transient? In particular, the source uses metadata keys such as `blueprint_slot_id`, `idempotency_key`, `requirement_codes`, and `competency_codes`; the operation ledger must not hash unstable retry/UI fields as content.
5. Are secondary link arrays order-sensitive? If yes, preserve array order; if no, define canonical sorting and duplicate handling.
6. Are numeric values normalized as JSON numbers, decimal strings, or PostgreSQL numeric text? The rule must avoid equivalent values hashing differently without accidentally changing precision.

A safe future contract should build a versioned JSON object from typed, validated semantic fields; normalize defaults and ordering explicitly; include the canonicalizer version in the ledger; and hash the canonical UTF-8 bytes with `extensions.digest(..., 'sha256')` or a schema-qualified pgcrypto function after confirming its actual installation/schema. Do not hash raw `jsonb::text` as an unversioned contract.

## 6. Operation ledger and concurrency gaps

The prior ledger design is directionally sound but not yet a compiled contract. The final implementation must specify:

- one client-generated UUID per logical save attempt, reused on network retries;
- unique `(actor_id, operation_key)`;
- a canonical payload hash and canonicalizer version;
- same key + same hash returns the original IDs;
- same key + different hash raises `IDEMPOTENCY_KEY_PAYLOAD_MISMATCH`;
- different keys racing against the same source version serialize on the stable item and only one may advance the pointer;
- new-item creation must also be serialized/idempotent without relying on a payload hash as the operation key;
- ledger claim, item creation/update, version insert, all children and pointer update occur in one transaction;
- no client-visible ledger table access and no independently callable internal mutation helpers.

A unique constraint plus transaction-scoped locking must be tested for the precise insert-conflict path. A committed IN_PROGRESS state should not be left by a normal successful function call.

## 7. Additional correctness issues to resolve before authoring

1. **Status semantics:** the existing schema allows AI versions in AI_PROPOSED, PENDING_REVIEW, REVISION_REQUIRED, APPROVED, REJECTED or RETIRED, while the current writer enforces AI_PROPOSED on input. The user's business rule requires immediate usability without a human approval click. The replacement must deliberately choose a consumer-compatible technical status and preserve `origin_type='AI'`; it must not preserve the old approval gate.
2. **Catalog validation:** the writer validates active requirements and competencies but does not visibly validate the cognitive-level code against the grade/type combination. The complete validation contract must be recovered from the full workflow and catalog source.
3. **Question identity updates:** the current writer changes question_code, grade_level and education_level on an existing stable item. The established rule says a grade change is a new question identity. The immutable writer must reject grade changes on an existing item and must define whether question_code changes are permitted.
4. **Answer completeness:** TRUE_FALSE currently stores an answer text fallback while the per-statement correct values are stored separately. The consumer contract should be checked before deciding which fields are canonical.
5. **Solution/scoring validation:** the source validates ESSAY scoring totals before insertion, but a final writer should also invoke or reproduce the persisted scoring-total contract after children are inserted, with failure rolling back the entire operation.
6. **Authorization:** exact portal-admin and account-status helper implementations, ownership policies, function owner, effective ACLs and dependency closure remain outside this focused writer-body audit. Do not infer authorization correctness from a SECURITY DEFINER declaration alone.
7. **RPC return compatibility:** current callers expect a UUID. The proposed structured return requires a separately approved callsite migration and exact deployed caller inventory. It must not be silently substituted.

## 8. Static review checklist

| Check | Result |
|---|---|
| Current writer signature and edit-in-place defect inspected | PASS |
| Core question, component and solution table fields inspected | PASS |
| Existing question-type validation rules captured | PASS |
| Append-only N+1 transaction algorithm specified in prior phase | DESIGN ONLY |
| Complete semantic candidate schema recovered | BLOCKED |
| Canonicalizer with complete field coverage specified | BLOCKED |
| Full immutable writer body compiled against dependency-closed schema | NOT DONE |
| Exact authorization helpers and effective function ACLs closed | NOT DONE |
| UI callsites and deployed return contract verified | NOT DONE |
| Authenticated JWT / ownership / race / rollback tests | NOT DONE |
| Executable migration readiness | **NOT READY** |

## 9. Required next safe work

Before a complete writer is authored, perform a read-only candidate-contract inventory across every current callsite and the upstream AI/teacher payload builders. Record the exact JSON keys, types, defaults, optionality and semantic meaning. Then reconcile that inventory with the full table schema and consumer reads. Separately pin the exact authorization helper and catalog validation definitions.

Only after those contracts are complete should the canonicalizer and immutable RPC body be written as a review-only `.sql.template`. A later, separately approved phase may compile and test it in the isolated sandbox. No SQL should be run as part of this report.

## 10. Exit decision

**PHASE 3C.28 source and contract audit: COMPLETE.**  
**Complete immutable writer body: BLOCKED by unresolved candidate/callsite contract.**  
**Deterministic canonical payload hash implementation: BLOCKED by unresolved semantic field contract.**  
**Database changes: NONE.**  
**Application changes: NONE.**  
**Executable bootstrap: NOT READY.**
