# PHASE 3C.29 — Question save callsite and candidate payload inventory

**Status:** read-only source inventory complete for identified authoring paths; complete repository-wide caller proof remains pending.  
**Base inspected:** `main` at `81a93d8173df9e78d8bc9505bf462191902d9140`.  
**Scope:** source inspection and documentation only. No application changes, SQL execution, database writes, Auth users, PR, merge or deployment.

## 1. Executive result

The main Question Bank save contract is reached through a shared editor in `src/portal_v2/ui/question_studio_streamlit.py`. Two important authoring flows feed that editor:

1. Teacher/manual Question Studio.
2. AI blueprint-slot authoring via `assessment_ai_question_drafts_streamlit.py`.
3. AI content-only/content-aligned authoring via `assessment_content_question_streamlit.py`.

A separate direct save call exists in the content-question edit path in `assessment_content_question_streamlit.py`. This path also calls the old RPC directly.

The candidate model is not one uniform raw AI JSON object. It is normalized into a working editor dictionary, then passed as `target_candidate`. The RPC call also carries important semantic values outside that JSON object (grade, type, cognitive level, score, duration, question code, primary links, origin and metadata). A correct canonicalizer must hash the normalized effective save command, not only `target_candidate`.

## 2. Source files and pinned Git blob SHAs

| File | Git blob SHA | Role |
|---|---|---|
| `src/portal_v2/ui/question_studio_streamlit.py` | `f4326085ab54c6f61cc71abcdf59fd130e50dea2` | Shared editor, normalization and primary RPC call |
| `src/portal_v2/ui/assessment_content_question_streamlit.py` | `1548b74f654ed5956f9ddc42d9f85c28365f16a1` | Content AI generation, edit reconstruction and direct RPC call |
| `src/portal_v2/ui/assessment_ai_question_drafts_streamlit.py` | `6175844044639e935ca46e2049ef31802484f6f9` | Blueprint-slot AI candidate builder and shared-editor caller |
| `src/portal_v2/ui/assessment_question_quality.py` | `88b98aa643fae5983cb354643f2c776844189368` | Candidate validation helper |

These are Git blob SHAs, not SHA-256 file digests.

## 3. Callsite inventory

### A. Shared Question Studio save

Location: `question_studio_streamlit.py`, around the `client.rpc("save_assessment_question_draft", ...)` call (source lines around 929–949).

The RPC argument map is:

- `target_question_id`: existing stable item ID or null for new item.
- `target_source_version_id`: source version token for edit or null.
- `target_candidate`: complete normalized editor state (`updated`).
- `target_grade_level`, `target_question_type_code`, `target_cognitive_level_code`.
- `target_score`, `target_estimated_minutes`, `target_question_code`.
- `target_primary_requirement_code`, `target_primary_competency_code`.
- `target_origin_type`.
- `target_initial_status`: currently DRAFT for HUMAN and AI_PROPOSED for AI.
- `target_metadata`.

This is the primary shared save path for manual Question Studio and AI authoring flows that call `render_question_editor`.

### B. Blueprint-slot AI authoring

Location: `assessment_ai_question_drafts_streamlit.py`.

The AI draft is passed through `candidate_to_working` with:
- grade, question type, cognitive level, target score;
- question code derived from slot ID;
- primary requirement and competency;
- origin AI;
- metadata: `blueprint_version_id`, `blueprint_slot_id`, `display_position`, `topic_code`.

It then invokes the shared `render_question_editor`. This means the blueprint-slot flow uses the shared save RPC, not a separate SQL writer at this UI layer.

### C. Content AI authoring

Location: `assessment_content_question_streamlit.py`.

The model prompt asks for:
- all types: `prompt_text`, `solution`, `answer`;
- MULTIPLE_CHOICE: four `options` with `text` and `is_correct`;
- TRUE_FALSE: four `statements` with `text` and `correct_value`;
- ESSAY: `scoring_steps` with `description` and `score`.

The candidate is normalized by `candidate_to_working`, then the shared editor saves it. Metadata supplied to the working model includes:
- `authoring_mode`;
- `textbook_id`, `textbook_title`, `textbook_unit_ids`;
- `content_scope`, `content_excerpt`;
- `requirement_codes`, `competency_codes`;
- `question_approach`;
- `idempotency_key`.

The current `idempotency_key` is generated once per content-AI generation attempt and stored in session state. However, the shared RPC does not pass a dedicated operation-key argument; it only passes metadata. This is not a reliable general operation-ledger contract and should not be treated as sufficient idempotency for all save paths.

### D. Direct content-question edit save

Location: `assessment_content_question_streamlit.py`, `_render_edit_content_question`.

This direct RPC path passes:
- question ID and source version ID;
- revised candidate;
- grade/type/cognitive level/score/duration/question code;
- primary requirement and competency recovered from metadata arrays;
- origin and initial status;
- full metadata.

It currently reconstructs a reduced candidate from saved data:
- prompt/stimulus/instruction;
- answer from `exact_answer_text`;
- primary solution text;
- options and statements ordered by sequence;
- scoring steps ordered by sequence.

The reconstruction omits fields that exist in the database schema, including accepted answers, numeric answer/tolerance/unit/rounding, answer explanation metadata, option feedback, statement explanations, alternative solutions and some scoring-step fields. The edit UI also has a teacher checkbox before saving. That checkbox is a user confirmation in this particular edit interface; it must not be reinterpreted as a global Question Bank approval workflow.

## 4. Normalized working candidate shape

The shared editor initializes these fields:

- classification/context: `grade_level`, `question_type_code`, `cognitive_level_code`, `default_score`, `question_code`, `estimated_minutes`, `origin_type`;
- text: `prompt_text`, `stimulus_text`, `instruction_text`, `solution_text`;
- primary links: `primary_requirement_code`, `primary_competency_code`;
- answer object: `answer.exact_answer_text`, `answer.answer_explanation`;
- options: `option_code`, `option_text`, `is_correct`;
- statements: `statement_code`, `statement_text`, `correct_value`;
- scoring steps: `step_code`, `step_description`, `step_score`;
- `metadata`.

The working object also contains UI/session fields such as `working_token`, `question_id`, `source_version_id`, and potentially presentation state. These must not automatically be hashed as semantic content.

The AI normalizer currently:
- accepts answer as object or scalar and converts scalar to `exact_answer_text`;
- maps option text aliases `option_text` / `text`, then assigns A–D codes;
- maps statement aliases `statement_text` / `text`, then assigns a–d codes;
- maps scoring aliases `step_description` / `description` and `step_score` / `score`, then assigns S1…Sn codes;
- truncates options/statements to four and scoring steps to twelve in the normalization path.

These transformations are semantically relevant to the persisted payload and must be reflected by canonicalization after normalization, not by hashing raw model output.

## 5. Canonical hash contract implications

A future canonical payload should include all effective persisted semantics from both the JSON candidate and scalar RPC arguments:

1. Stable save target: question ID (or explicit new-item marker) and expected source version ID.
2. Item scope: subject, education level, grade, question code.
3. Version classification: question type, cognitive level, score, estimated minutes, origin.
4. Version text: prompt, stimulus, instruction.
5. Answer: answer mode (derived), exact answer, explanation, and any supported accepted/numeric/tolerance/unit/rounding fields.
6. Options/statements including normalized codes, order, text, correctness and any supported feedback/explanation fields.
7. All solution and scoring-step content, stable order and scoring metadata.
8. Primary and secondary requirement/competency links, including explicit ordering semantics.
9. Semantic metadata only, from a documented allowlist.

Exclude UI-only state, session tokens, render flags, transient validation messages and retry-only operation identifiers. The dedicated operation key must be stored separately from the content hash and must not itself alter semantic content identity.

## 6. Key gaps and cautions

- The shared editor currently passes the full `updated` working dictionary as `target_candidate`, mixing semantic fields with UI/session fields. A new writer should define a typed semantic projection rather than hash the entire dictionary.
- The scalar RPC arguments duplicate values present in the candidate. The future function must define precedence and reject contradictory duplicates rather than hash one value while persisting another.
- The content editor's reconstruction is lossy for database fields not currently exposed by the UI. Before changing its save path, decide whether unsupported fields must be preserved when editing or whether the UI intentionally resets them. Silent data loss is not acceptable.
- The blueprint-slot and content-AI metadata contain contextual fields. A semantic metadata allowlist is required; blindly hashing all metadata may cause harmless context changes to produce a new content digest, while excluding all metadata may lose provenance or link information.
- The content-AI metadata `idempotency_key` is currently stored inside metadata. It should be migrated to a dedicated operation-key argument in a separately approved source change.
- The current UI callsites pass DRAFT / AI_PROPOSED. This is the old RPC's status contract and conflicts with the user's no-human-approval business rule. The new writer should decide the compatibility status internally and keep `origin_type='AI'` as provenance.
- The direct content edit checkbox is an interface-level check by the teacher, not an approval queue. Preserve only if product UX requires it; do not turn it into a database approval gate.
- The repository search endpoint did not return code-search hits. The inspected callsites above are confirmed, but this report does not claim a mathematically complete inventory of every possible dynamic RPC caller in the entire repository.

## 7. Static review checklist

| Check | Result |
|---|---|
| Shared save RPC argument map inspected | PASS |
| Blueprint-slot AI path to shared editor inspected | PASS |
| Content-AI payload prompt and normalizer inspected | PASS |
| Direct content edit RPC inspected | PASS |
| Normalized candidate keys and aliases captured | PASS |
| DB-schema fields omitted by current edit reconstruction identified | PASS |
| Dedicated operation-key argument absent from current RPC calls | PASS |
| Every possible dynamic caller across repository proven absent | NOT PROVEN |
| Full semantic metadata allowlist finalized | BLOCKED |
| Lossless edit round-trip contract finalized | BLOCKED |
| Immutable writer/canonicalizer implementation ready | NOT READY |

## 8. Required next safe work

1. Audit all read/edit serializers and consumer queries for the omitted answer/solution/scoring fields.
2. Decide whether the content edit UI must round-trip all persisted fields; if so, expand its candidate model in a separately approved application phase.
3. Define and document the semantic metadata allowlist and duplicate scalar-vs-JSON precedence.
4. Verify all RPC callsites, including dynamically constructed names and any external/deployed callers; reconcile deployed app revision.
5. Only then author the immutable writer/canonicalizer review template and separately plan application callsite changes.

## 9. Exit decision

**PHASE 3C.29 identified callsite/payload inventory: COMPLETE for the inspected authoring paths.**  
**Repository-wide caller completeness: NOT PROVEN.**  
**Lossless payload and canonical hash contract: NOT READY.**  
**Application changes: NONE. Database changes: NONE.**
