# PHASE 3C.30 — Question Read/Edit Round-Trip and Consumer Contract Audit

Status: READ-ONLY SOURCE AUDIT COMPLETE (bounded scope). No application code, SQL, database, Auth identity, deployment, PR, or merge changes were made.

## 1. Scope and source pins

Audited current `main` at `81a93d8173df9e78d8bc9505bf462191902d9140`.

| File | Git blob SHA | Purpose |
|---|---|---|
| `src/portal_v2/ui/question_studio_streamlit.py` | `f4326085ab54c6f61cc71abcdf59fd130e50dea2` | Shared editor, version detail loader, reconstruction, primary save RPC |
| `src/portal_v2/ui/assessment_content_question_streamlit.py` | `1548b74f654ed5956f9ddc42d9f85c28365f16a1` | Content-AI library reader, detail display, edit serializer, direct save RPC |
| `src/portal_v2/ui/assessment_ai_question_drafts_streamlit.py` | `6175844044639e935ca46e2049ef31802484f6f9` | Blueprint-slot AI authoring and metadata |
| `src/portal_v2/ui/assessment_question_quality.py` | `88b98aa643fae5983cb354643f2c776844189368` | Candidate validation |
| `src/portal_v2/ui/classroom_question_picker.py` | `2e9e6c264b43f043fb158b3385b64f1ca2692f14` | Classroom question selection UI |
| `src/portal_v2/ui/assessment_exam_generation_streamlit.py` | `ebe89e205ba924a0e549860afa47a14a61c5643e` | Exam generation catalog |
| `src/portal_v2/ui/assessment_exam_library_streamlit.py` | `ab8a229813f5f94b4801115ceab651c3f3222e23` | Exam library |
| `src/portal_v2/ui/admin_assessment_question_review_streamlit.py` | `b85ef3adf03fc662d6ee75eea16a4d46edbe9a8e` | Legacy/admin review reader |

This is a focused audit of the identified paths and selected consumers, not proof that every dynamic caller or every downstream query in the repository has been found. The prior repository-wide code-search limitation remains.

## 2. Shared Question Studio read → working model → save

The shared detail loader reads:
- Options: `option_code`, `option_text`, `is_correct`, `sequence_number`, `feedback_text`.
- Statements: `statement_code`, `statement_text`, `correct_value`, `sequence_number`, `explanation_text`.
- Answers: `answer_mode`, `exact_answer_text`, `accepted_answers`, `numeric_answer`, `tolerance`, `unit_text`, `rounding_rule`, `answer_explanation`.
- Solutions: `solution_id`, `solution_code`, `solution_text`, `sequence_number`, `is_primary`, `alternative_method_note`.
- Scoring steps: `solution_id`, `step_code`, `step_description`, `sequence_number`, `step_score`, `acceptance_note`, `allows_equivalent_method`.
- Requirement and competency links: code, role, sequence, notes.

The reconstruction function does not carry all those fields into the editable model:
- Option `feedback_text` is discarded.
- Statement `explanation_text` is discarded.
- Answer mode, accepted answers, numeric answer, tolerance, unit, and rounding rule are discarded; only exact answer text and answer explanation are retained.
- Alternative solution notes are discarded; only one primary (or fallback first) solution text is retained.
- Scoring acceptance note and equivalent-method flag are discarded. The working model also does not preserve each step's `solution_id` relationship.
- Options, statements and scoring steps are capped at 4, 4 and 12 respectively in the working model. This is a potential truncation path if persisted data exceeds those limits; no evidence was found here that all stored rows are constrained to those limits.

The shared save call passes the reconstructed working object to `save_assessment_question_draft`. Therefore, the fields omitted by reconstruction are not available to the writer from this call's candidate. Whether the database writer has defaults or derives some values is a separate SQL contract; it cannot be assumed to preserve the original values.

## 3. Content-AI edit path is more lossy

The content-AI detail reader selects:
- Options without `feedback_text`.
- Statements without `explanation_text`.
- Answers with only `exact_answer_text` and `answer_explanation`.
- Solutions with `solution_text`, `solution_id`, sequence and primary marker, but not `alternative_method_note`.
- Scoring with only description, score and sequence; it does not select `solution_id`, acceptance note or equivalent-method flag.

Its `_candidate_from_saved_question` then serializes only prompt/stimulus/instruction, a scalar exact answer, one primary solution, options, statements and scoring descriptions/scores. It does not serialize the fields listed above. The direct content edit RPC sends this reduced candidate and the original metadata to the same legacy save RPC. This is a confirmed lossy read/edit serialization contract in source, not merely a UI-hidden field.

The content edit UI also has a checkbox asking the teacher to confirm that the revision and answer were checked. This is a local edit safeguard; it does not establish a general Question Bank approval workflow.

## 4. Field preservation matrix

| Persisted semantic field | Shared Question Studio read | Shared working model | Content-AI edit path | Audit conclusion |
|---|---|---|---|---|
| Prompt, stimulus, instruction | Read | Preserved | Read and serialized | Preserved in inspected path |
| Option text/code/correctness/order | Read | Text/code/correctness; order implicit | Read and serialized; order rebuilt | Mostly preserved, but verify stable codes/order contract |
| Option feedback | Read | Dropped | Not selected | Lossy |
| Statement text/code/correctness/order | Read | Text/code/correctness; order implicit | Read and serialized; order rebuilt | Mostly preserved, but verify stable codes/order contract |
| Statement explanation | Read | Dropped | Not selected | Lossy |
| Answer exact text/explanation | Read | Preserved | Read and serialized | Preserved |
| Answer mode / accepted / numeric / tolerance / unit / rounding | Read | Dropped | Not selected | Lossy |
| Multiple solutions / alternative method note | Read | Only one solution retained | Only one primary/fallback solution | Lossy |
| Scoring description and score | Read | Preserved for up to 12 steps | Read and serialized | Partial |
| Scoring solution association / acceptance note / equivalent-method flag | Read | Dropped | Not selected | Lossy |
| Requirement / competency links | Read | Codes merged into metadata; primary selected for scalar args | Content path uses metadata arrays and first code | Partial; role/order/notes and multi-link semantics need explicit contract |
| Metadata JSON | Version row read | Copied as a dict; adds/merges requirement and competency code arrays | Copied from version and sent back | Broad pass-through, not yet a safe allowlist |

## 5. Metadata consumers and canonicalization implications

Observed metadata keys in the audited authoring paths include:
- Content-AI: `authoring_mode`, `textbook_id`, `textbook_title`, `unit_ids`, `content_scope`, `content_excerpt`, `requirement_codes`, `competency_codes`, `question_approach`, and `idempotency_key`.
- Blueprint-slot AI: `blueprint_version_id`, `blueprint_slot_id`, `display_position`, and `topic_code`.

The shared editor copies metadata forward and merges link-derived requirement/competency codes. The content edit path sends the full existing metadata object back. These observations do not prove that every key is consumed elsewhere, nor that every metadata key is semantic. Consequently, a final metadata allowlist must not be guessed from these two authoring paths alone.

Canonical payload hashing should include the effective persisted semantic fields and normalized link semantics, but exclude UI/session-only values (for example `working_token`, `question_id`, and `source_version_id` when those are represented separately in RPC arguments) and the operation key itself. Metadata requires a separately versioned policy: distinguish provenance/context needed for downstream behavior from transient operational metadata. Do not hash arbitrary unfiltered metadata.

## 6. Selected downstream consumer observations

- Classroom picker consumes supplied question-version rows for display/selection and returns exact `question_version_id` values. The picker itself does not rewrite question content.
- Exam-generation catalog inspected here reads blueprint versions rather than question components. It does not establish how the full exam assembly snapshot preserves all question child fields.
- Exam library inspected here lists exam-version metadata; it does not establish full question detail preservation.
- Admin question review query selects question-version summary fields and review status; this is a legacy review surface and must not be mistaken for the teacher-facing save contract.
- Blueprint AI authoring records blueprint/slot metadata and routes candidates through the shared editor. It does not itself add a complete edit serializer.

These selected readers support preserving exact question-version references, but they do not close the complete consumer inventory. Full exam snapshot, classroom session persistence, export/rendering, and any additional direct table/RPC callers still require source-pinned inspection before executable writer design.

## 7. Required design decisions before writer implementation

1. Define a lossless canonical edit DTO covering all answer modes and accepted/numeric/tolerance/unit/rounding fields; option feedback; statement explanations; multiple solutions and alternative-method notes; scoring-step solution association and acceptance/equivalent-method fields; and complete link semantics.
2. Either update every edit serializer to round-trip that DTO or explicitly define immutable fields that cannot be edited through a given UI. Never silently replace omitted stored semantics with defaults.
3. Define deterministic ordering and stable identifiers for options, statements, solutions and scoring steps. Decide whether reorder is a semantic change.
4. Resolve scalar RPC arguments versus duplicate values in candidate JSON: one authoritative source or explicit equality validation; reject contradictions.
5. Define metadata schema/version and allowlist based on all verified readers/writers, not only current authoring screens.
6. Inspect complete exam/classroom/export consumer chains and pinned-version behavior before declaring downstream compatibility.
7. Add round-trip tests: load → serialize → canonicalize → save candidate must preserve every unedited semantic field. Add tests for multiple solutions, multiple answer modes, links, metadata, ordering and rows above UI caps.
8. Only after the above, finalize canonical digest version and immutable writer body.

## 8. Phase outcome and guardrails

- Read/edit source audit: COMPLETE for the files and paths listed above.
- Lossless edit contract: NOT READY.
- Metadata allowlist: NOT READY.
- Full downstream consumer closure: NOT READY.
- Canonical payload schema/hash: NOT READY.
- Executable immutable RPC/bootstrap: NOT READY.
- No SQL executed; no Supabase state changed; no source code changed; no test users created; no PR, merge or deployment.

Next safe phase should be a read-only, source-pinned audit of exam snapshot assembly, classroom session persistence and export/rendering consumers, then a written canonical edit DTO proposal. Production project `untfrsdjedtybhsnsdqc` remains excluded.
