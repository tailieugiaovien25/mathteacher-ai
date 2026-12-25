# AI Hub Control Plane — implementation contract

## Scope of this change

This branch introduces the proposed shared database foundation for the ADMIN AI Provider/Model Registry and per-feature routing. The migration is **not applied** to any Supabase project. It is not a production release and does not, by itself, complete the ADMIN UI or central Gateway integration.

## Provider and model catalog

The initial provider registry entries are:
- `ollama`: local and Ollama Cloud deployments through the Ollama adapter.
- `google_gemini`: Google Gemini API.
- `openai`: OpenAI API.

The registry is intentionally extensible. Additional approved providers can be registered without adding provider-specific columns. Provider credentials are represented only by a secret-manager reference (`credential_ref`); raw keys/tokens must never be stored in these tables, runtime JSON, logs, or audit payloads.

The migration does **not** seed a hard-coded list of model IDs. Model catalogs change frequently and availability is account/region/credential dependent. A model must be discovered or explicitly registered, checked against the configured provider, and marked available before it is selectable. A registered provider is not automatically enabled; the initial provider records are disabled and unconfigured.

Each model record carries capabilities, input/output modalities, context/output limits, streaming/tool-call/JSON support, and an availability state. The UI must filter options by provider status, model status, feature requirements, data classification, credential readiness, and health. Never display an unverified model as available.

## Per-feature ADMIN routing

The route registry contains initial feature slots for:
- Lesson planning
- Mathematical reasoning
- Question bank
- Exam generation
- Teaching assistant
- Document intelligence
- Chief Engineer Agent

ADMIN can configure a provider/model and capability requirements per feature. Fallback candidates are ordered. Every fallback attempt must independently pass capability, data classification, provider health, credential, and quota checks. Fallback must never bypass quota or data policy.

The exam-generation feature is only the AI content-generation lane. Deterministic exam assembly, immutable snapshots, publication workflow, and existing Assessment governance remain separate and must not be replaced by model routing.

## Data protection and governance

- Data classes are L0 public, L1 internal, L2 teacher/student personal or sensitive educational data, and L3 secrets/specially sensitive data.
- Unknown classification must default to local execution or block cloud execution.
- Cloud execution is opt-in per route; L2/L3 must not be sent to cloud unless an explicitly approved policy permits it. L3 secrets are never model input.
- API keys and tokens must live in an approved secret manager. Store references only.
- ADMIN policies use the existing `public.portal_roles` authorization table. Clients can manage control-plane rows only when their own portal role is `admin`.
- Request/attempt/cost/health/audit telemetry is written by trusted backend services, not by ordinary authenticated clients. ADMIN has read access to telemetry. Audit history is append-only from the client perspective.
- Prompt bodies and raw sensitive payloads are intentionally absent from the proposed request ledger.

## Tables

| Table | Purpose |
|---|---|
| `ai_providers` | Provider adapter registry and readiness |
| `ai_models` | Extensible verified model catalog |
| `ai_feature_routes` | Per-feature provider/model routing |
| `ai_fallback_policies` | Ordered fallback candidates |
| `ai_runtime_configs` | Versioned shared runtime settings |
| `ai_quota_policies` | System/provider/model/feature/user limits |
| `ai_pricing_versions` | Versioned pricing |
| `ai_business_requests` | Minimal business request ledger |
| `ai_execution_attempts` | Provider/model attempt telemetry |
| `ai_cost_records` | Estimated/provider-reported/reconciled/disputed costs |
| `ai_audit_events` | Append-only governance audit |
| `ai_provider_health` | Provider/model health observations |
| `ai_alert_events` | Operational alerts |

## Required implementation work after schema review

1. Build the provider adapter contract and adapters for Ollama, Gemini API, and OpenAI API.
2. Make the Central AI Gateway the only execution/routing entry point; integrate the existing AI Kernel rather than duplicating routing logic.
3. Replace the local JSON file as the shared source of truth with versioned shared configuration, retaining only a safe local cache/compatibility layer.
4. Build ADMIN UI for provider registration, model discovery/verification, per-feature routes, fallback, health, quota, pricing, and audit.
5. Add concurrency-safe quota enforcement and request idempotency.
6. Add tests for provider availability, capability filtering, data-classification gates, secret redaction, fallback, quota, audit, and Assessment isolation.
7. Review migration against the live schema and role conventions before any application.

## Deployment boundary

This migration is a GitHub proposal only. It must not be applied to the unified live Supabase project until the user gives a separate, explicit approval after review and test evidence. Do not merge to `main`, deploy, or publish real-user functionality as part of this change.
