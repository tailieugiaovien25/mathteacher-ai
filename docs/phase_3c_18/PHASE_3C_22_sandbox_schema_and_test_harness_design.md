# PHASE 3C.22 — Sandbox schema and test harness design

**Status:** design/read-only inspection only; no schema execution authorized  
**Branch:** `feature/phase-3c-18-immutable-rpc-sandbox-prep`  
**Sandbox project:** `dvexohzbrpsxakfcqkkg`  
**Sandbox name:** `MathTeacherAI-Immutable-RPC-Sandbox`  
**Region:** `eu-west-2`  
**Database:** PostgreSQL 17.12.0.010  
**Live project excluded:** `untfrsdjedtybhsnsdqc`

## 1. Safety and scope

This phase inspected sandbox project metadata, public/auth table inventory, migration ledger, extension inventory, and the previously audited source contracts.

No SQL was executed. No extension was installed. No auth user was created. No schema, function, policy, data, or ACL was changed. The live project was not queried or modified in this phase.

## 2. Verified sandbox baseline

| Item | Read-only result |
|---|---|
| Project status | ACTIVE_HEALTHY |
| PostgreSQL | 17.12.0.010 |
| Region | eu-west-2 |
| Public tables | 0 |
| Auth users | 0 |
| Supabase migration ledger | 0 rows |
| `pgcrypto` | Installed, schema `extensions`, version 1.3 |
| `pgtap` | Available in extension catalog, not installed |
| `uuid-ossp` | Installed, schema `extensions`, version 1.1 |

The empty public schema and migration ledger are consistent with a new sandbox. The platform-managed Auth schema exists; its `auth.users` table currently has zero rows. Do not create or edit rows directly in platform-managed Auth tables.

## 3. Bootstrap strategy

Use a **source-faithful, dependency-ordered bootstrap**, not an improvised miniature schema that happens to make one RPC compile. The test harness must preserve the constraints, triggers, helper functions, RLS policies and grants on which the application actually relies.

Proposed logical layers:

1. **Platform baseline** — use the Supabase-managed `auth` schema and platform roles as provided. Do not recreate `auth.users`, `authenticated`, `anon`, or `service_role`.
2. **Portal identity and admin authorization** — create the application `portal_roles` structure and the source-equivalent `current_user_is_portal_admin()` helper. No production user IDs or role rows are copied.
3. **Curriculum and competency catalogs** — include programs, topics, learning requirements, competencies and their link tables, with the status and uniqueness rules used by question validation.
4. **Assessment catalogs** — assessment types, question types, cognitive levels, profiles, profile sections/allocations and regulatory links.
5. **Question core** — question items and immutable versions, including ownership, version number, current-version pointer, origin/provenance, lifecycle/compatibility status and metadata.
6. **Question children** — options, statements, requirement links, competency links, answers, solutions and scoring steps; include all FKs, unique/partial indexes, triggers and validation helpers.
7. **Question review compatibility** — retain the schema elements required by historical consumers and audit compatibility, but do not introduce a human question-approval workflow. Do not seed fake historical review rows.
8. **Blueprint and slots** — only the minimum source-faithful blueprint tables/functions needed to test AI slot creation and slot ownership/score partition.
9. **Consumer fixtures** — minimum classroom and exam structures/functions needed to prove eligibility and immutable version pinning. Keep blueprint approval separate from question saving.

Before an executable bootstrap is authored, the exact source migration chain and its transitive prerequisites must be re-read from the selected Git commit and ordered. Do not copy only selected CREATE TABLE statements while omitting their prerequisite enums, helper functions, policies or trigger functions.

## 4. Authenticated test identities

Two acceptable test modes are proposed; prefer real disposable Auth identities for the integration suite.

### A. Real Auth integration (preferred)

- Create disposable teacher A, teacher B and administrator identities through Supabase Auth UI/API, never by inserting into `auth.users` directly.
- Keep credentials outside Git and SQL reports; do not paste passwords or access tokens into chat.
- Use each user's normal authenticated JWT in the client tests.
- Insert only the minimal sandbox `portal_roles` mapping needed for the administrator identity, through a controlled setup step.
- Delete disposable users through the supported Auth interface/API only after the test owner explicitly authorizes cleanup.

### B. SQL RLS harness (supplemental)

A transaction-scoped SQL harness can simulate the claims of a disposable identity using `SET LOCAL ROLE authenticated` and the documented request JWT claim settings, then call `auth.uid()`-dependent functions and query through RLS. Use distinct synthetic UUIDs and reset/rollback the transaction.

This is useful for deterministic policy tests, but it is not a substitute for at least one end-to-end test using a real Supabase Auth-issued JWT. Never test only as `postgres` or `service_role`, because those roles can bypass the RLS boundary being tested.

Admin tests must also exercise the source-equivalent `portal_roles` lookup. A claim such as `role=admin` alone must not confer application admin privileges.

## 5. Idempotency ledger design

A dedicated operation ledger is recommended rather than storing the idempotency key only in question metadata.

Conceptual fields (not executable DDL):

| Field | Purpose |
|---|---|
| `operation_id` | Stable primary key |
| `actor_user_id` | Authenticated actor; part of uniqueness scope |
| `operation_key` | Client-supplied stable retry key |
| `payload_hash` | Hash of canonical normalized request |
| `question_id` | Target question item, nullable for create until allocated |
| `source_version_id` | Expected source version for an edit |
| `result_version_id` | Version created or returned by the operation |
| `operation_status` | Internal processing/result state |
| `created_at`, `completed_at` | Audit and operational timing |

Required uniqueness: `(actor_user_id, operation_key)`.

Required behavior:
1. Same actor + same key + same canonical payload hash returns the original result version.
2. Same actor + same key + different hash returns a deterministic idempotency conflict; it must not silently reuse the earlier result.
3. A different key with the same expected current version is a new edit attempt; after another transaction advances the pointer, it must fail with `STALE_QUESTION_VERSION`.
4. The operation reservation, new version, child rows, pointer advance and completed result must commit atomically.
5. A failed transaction must not leave a permanently completed operation or a partially advanced current-version pointer.
6. Concurrent retries with the same key must converge to one result. Concurrent edits with different keys against one source version must produce at most one successful advance.

Canonical payload hashing must include every semantically relevant normalized field: prompt/body, answer, solutions, scoring, options/statements, grade/subject, type/cognitive level, score/time, requirement/competency links, content scope, origin/provenance and blueprint slot context. Define normalization and stable JSON key ordering before selecting a hash algorithm. The sandbox has `pgcrypto` installed in schema `extensions`; using its digest function is an option, but the final migration must schema-qualify extension calls and verify function privileges/search_path. No new extension installation is required for this option.

## 6. Test harness layers

1. **Catalog/schema preflight** — assert all expected tables, columns, enums, FKs, indexes, triggers, functions, RLS flags, policies and ACLs exist; fail closed if any prerequisite is missing.
2. **Function contract tests** — exact function identity arguments, return type, SECURITY INVOKER/DEFINER, fixed search_path and execute grants.
3. **RLS ownership tests** — teacher A cannot read/write teacher B's question or children; unauthenticated caller is denied; admin authority comes from active portal role, not arbitrary JWT metadata.
4. **Immutable write tests** — create v1, edit to v2, compare all v1 parent/child data byte-for-byte or via canonical row snapshots, and verify the current pointer alone advances.
5. **Idempotency/concurrency tests** — same key/same hash, same key/different hash, timeout retry, two simultaneous edits against one source version, lock ordering and stale conflicts.
6. **Atomicity tests** — inject invalid child rows and force validation failure; verify no partial version, child rows, operation completion or pointer movement.
7. **Compatibility tests** — exact legacy wrapper signature/return contract; lesson QUICK_CHECK, classroom session and exam assembly continue to accept only their documented eligible versions.
8. **Pinned-reference tests** — create classroom/exam references to v1, then create v2; prove existing consumer rows remain pinned to v1 and new selection can use v2.
9. **Least-privilege tests** — anon cannot execute protected writers; authenticated owner is constrained by RLS; SECURITY DEFINER helpers have fixed search_path, minimal grants and safe owner checks.
10. **Rollback/repeatability tests** — run in disposable transactions or resettable sandbox fixtures; prove test reruns do not rely on leftover state.

Use native SQL assertions for the initial harness. `pgtap` is available in the extension catalog but not installed; installing it would itself change sandbox schema and requires a separate explicit approval. It is optional, not a prerequisite.

## 7. Proposed test fixture matrix

| Identity | Role | Fixture ownership / purpose |
|---|---|---|
| Teacher A | authenticated teacher | Owns the source question and performs create/edit |
| Teacher B | authenticated teacher | Attempts cross-owner read/edit; must be denied |
| Admin | authenticated + active portal admin row | Exercises admin-only catalog/review compatibility checks |
| Anonymous | anon / no user claim | Must not execute protected save functions |
| Service role | server-only test setup where necessary | Fixture setup only; never counts as an RLS pass |

Do not seed real production identities, question text, review history, exam data, classroom data, secrets or keys into the sandbox.

## 8. Exit criteria before migration authoring

- Re-read and pin exact source migration files/SHAs from the chosen Git ref.
- Produce a dependency graph down to all enums, helpers, triggers and catalogs.
- Verify all required platform roles and Auth behavior without direct writes to managed schemas.
- Approve whether pgtap will be installed or native SQL assertions retained.
- Finalize idempotency key contract, canonicalization and payload hash.
- Define the exact disposable Auth user lifecycle and credential handling.
- Produce a complete bootstrap/test SQL draft and review it as non-executable text.
- Keep the live project `untfrsdjedtybhsnsdqc` excluded from all bootstrap and test targets.

## 9. Readiness decision

**PHASE 3C.22 design is complete; executable bootstrap and immutable writer migration remain NOT READY.**

No schema, extension, migration, auth identity, policy, function, data, source application code, deployment, branch merge or production setting was changed.
