# PHASE 3C.26 — Read-only sandbox schema and ACL snapshot

**Status:** read-only inspection completed.  
**Target verified:** `MathTeacherAI-Immutable-RPC-Sandbox` / `dvexohzbrpsxakfcqkkg`.  
**Region:** `eu-west-2` (London).  
**Database:** PostgreSQL 17.12.  
**Production project excluded:** `untfrsdjedtybhsnsdqc`.  
**Working branch:** `feature/phase-3c-18-immutable-rpc-sandbox-prep`.

## 1. Safety boundary and method

This phase used project metadata, Supabase metadata/catalog listing, and SELECT-only catalog queries against the sandbox. No DDL, DML, Auth creation, extension installation, migration application, branch reset/rebase/merge, or deployment was performed. One initial read-only catalog query referenced a nonexistent `public.portal_roles` relation and failed; it made no changes. The corrected query then completed.

## 2. Project health and migration baseline

| Check | Observed result |
|---|---|
| Project name/ref | MathTeacherAI-Immutable-RPC-Sandbox / `dvexohzbrpsxakfcqkkg` |
| Region | `eu-west-2` |
| Status | `ACTIVE_HEALTHY` |
| PostgreSQL | `17.12.0.010` / major 17 |
| Current SQL role | `postgres` |
| Search path | `public, extensions` |
| Supabase migration ledger | 0 rows |
| Public relations | 0 |
| Public functions | 0 |
| Public custom types | 0 |
| Public policies/triggers/constraints | 0 |
| Auth users | 0 |
| `public.portal_roles` exists | No |
| `public.teacher_profiles` exists | No |

The public schema is empty. This confirms the sandbox has not received the MathTeacher AI Question Bank or Blueprint schema at the time of this snapshot. The absence of migration ledger entries means there is no tracked migration history in this sandbox to reconcile yet.

Auth's internal schema is provisioned by Supabase and is not empty. The reported `auth.users` count is zero. No user was created.

## 3. Extensions

Installed extensions observed:

| Extension | Version | Schema |
|---|---:|---|
| `pgcrypto` | 1.3 | `extensions` |
| `uuid-ossp` | 1.1 | `extensions` |
| `pg_stat_statements` | 1.11 | `extensions` |
| `supabase_vault` | 0.3.2 | `vault` |
| `plpgsql` | 1.0 | `pg_catalog` |

`pgcrypto` is already installed, so SHA-256 digest support is available without an extension change. `pgtap` is available in the extension catalog but is **not installed**. Do not install it without a separate explicit approval. Extension inventory includes many available-but-not-installed extensions; availability must not be mistaken for installation.

## 4. Roles, schema access and default privileges

Roles observed:

| Role | Login | Bypass RLS |
|---|---:|---:|
| `anon` | No | No |
| `authenticated` | No | No |
| `authenticator` | Yes | No |
| `postgres` | Yes | Yes |
| `service_role` | No | Yes |
| `supabase_admin` | Yes | Yes (superuser) |

The inspected schema privileges show `anon`, `authenticated`, and `service_role` have USAGE on `public`, `auth`, and `extensions`; only `service_role` has USAGE on `vault` among those three.

### Critical default-ACL finding

The sandbox has non-empty default ACL entries for objects created in `public`. In particular, default ACLs associated with owner `supabase_admin` grant broad table privileges to `anon`, `authenticated`, and `service_role`; they also grant function EXECUTE to those roles. This is materially important.

Consequences for the future bootstrap:
1. Do not assume new tables/functions will receive restrictive privileges automatically.
2. Do not rely on RLS alone to compensate for broad table grants.
3. Explicitly revoke privileges from `PUBLIC`, `anon`, and `authenticated` where direct access is not intended, then grant the narrow intended surface.
4. For RPC-only writes, deny direct client mutation of base tables and ledger; grant only the approved RPC entry point.
5. Explicitly set function owner/security mode, safe pinned `search_path`, and EXECUTE ACL. Review every SECURITY DEFINER routine as a privileged API endpoint.
6. Re-query effective ACLs after any future migration. Do not infer effective rights from a source migration's GRANT statements alone.

The current connection is `postgres` and has bypass-RLS capability. Catalog visibility from this connection is not proof of what `anon` or `authenticated` can do. No role-switch/JWT/RLS behavioral tests were run.

## 5. Schema and ACL closure status for Question Bank + Blueprint

Because the sandbox public schema is empty, there are no live Question Bank or Blueprint columns, constraints, indexes, triggers, policies, or RPC definitions to compare with the source chain. The previous source SHA pins remain the design baseline, but the actual schema contract is not yet verified in a database.

| Area | Snapshot result | Readiness |
|---|---|---|
| Question Bank tables/columns | Not present | Not ready |
| Question child tables | Not present | Not ready |
| Blueprint tables/columns | Not present | Not ready |
| Constraints/indexes/triggers | No public application objects | Not ready |
| RLS policies | No public policies | Not ready |
| Current save RPC/signature | No public functions | Not ready |
| Idempotency ledger | Not present | Must be designed/created later |
| SHA-256 extension | `pgcrypto` installed | Available |
| Auth identities | 0 users | Requires separately approved test setup |
| pgtap | Available, not installed | Separate approval required |

This is not a failed comparison: the result is that the empty sandbox is a clean target, not a pre-existing deployed schema. It also means there is no live schema from which to certify column types, foreign-key delete behavior, overload signatures, trigger order, RLS expressions, or function ACLs.

## 6. Impact on immutable RPC / ledger design

The PHASE 3C.25 design remains directionally valid, with these refinements:

- Use `pgcrypto` already installed for a server-side digest, but first freeze a deterministic canonical serialization contract.
- Choose the migration execution owner intentionally. Default ACLs differ by owner; do not let implicit defaults determine client access.
- Add explicit grants/revokes for every new table, sequence, and function.
- Keep the operation ledger inaccessible to direct client table operations.
- Make the canonical writer's privilege model explicit. Prefer SECURITY INVOKER where practical. If SECURITY DEFINER is genuinely required, ensure the owner, `auth.uid()` check, empty/pinned search_path, schema-qualified object references, and exact EXECUTE grants are reviewed.
- Do not create test users by inserting into `auth.users`; use the Auth service to issue disposable identities only after separate authorization.
- A zero-user sandbox cannot yet prove authenticated ownership policies or cross-user isolation.
- Do not execute a writer test as `postgres` and call it an RLS test: `postgres` bypasses RLS.

## 7. Security and issue checks

The Supabase security issue check returned `status=complete` and no listed issues. This is a project-level platform check, not proof of application RLS safety: there are currently no application tables or policies in `public` to assess.

Supabase documentation consulted for the RLS/privilege review:
- [Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security)
- [Column Level Security](https://supabase.com/docs/guides/database/postgres/column-level-security)
- [Views and security_invoker](https://supabase.com/docs/guides/database/views)

The RLS guidance confirms that exposed-schema tables need RLS and appropriate grants; policies are row filters, not a replacement for table privileges. Security-definer functions and views require separate review of their execution/ownership context.

## 8. Exit decision

**PHASE 3C.26 read-only snapshot: COMPLETE.**

**Sandbox health:** ACTIVE_HEALTHY.  
**Sandbox baseline:** clean/empty public schema; no application migrations; zero Auth users.  
**Required extensions:** `pgcrypto` already installed.  
**Critical ACL issue to account for:** broad default ACLs associated with `supabase_admin` for public tables/functions.  
**Schema signature comparison:** cannot yet be completed because no application schema exists in the sandbox.  
**Immutable RPC executable migration:** NOT READY.  
**RLS behavior tests:** NOT RUN; no Auth users/JWTs and no application tables.

## 9. Recommended next step — PHASE 3C.27

Prepare a source-faithful, explicitly permissioned bootstrap candidate for the Question Bank core, incorporating:
- explicit object owner strategy;
- explicit default-ACL neutralization / per-object REVOKE and GRANT;
- RLS policies and least-privilege direct table access;
- immutable version + operation-ledger RPC design;
- static checks for every function's SECURITY INVOKER/DEFINER, search_path and EXECUTE ACL.

Then present the complete SQL diff for review. Do not execute it in this next phase unless a separate explicit execution approval is given. Blueprint should be layered on only after Question Bank core schema and RPC contract are independently reviewed. Classroom and Exam remain out of scope.
