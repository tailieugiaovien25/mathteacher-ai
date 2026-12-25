-- AI Hub Control Plane foundation
-- IMPORTANT: This file is proposed only. It has NOT been applied to Supabase.
-- Credentials are secret-manager references only; never store API keys here.

begin;

create table if not exists public.ai_providers (
    provider_code text primary key,
    display_name text not null,
    adapter_key text not null,
    api_type text not null default 'api',
    base_url text,
    credential_ref text,
    is_registered boolean not null default true,
    is_enabled boolean not null default false,
    availability_status text not null default 'unconfigured'
        check (availability_status in ('unconfigured','unknown','healthy','degraded','unavailable','disabled')),
    capabilities text[] not null default '{}',
    config_json jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint ai_providers_code_check check (provider_code ~ '^[a-z][a-z0-9_]{1,62}$'),
    constraint ai_providers_no_secret_config check (
        not (config_json ?| array['api_key','token','secret','password','authorization','access_token','refresh_token'])
    )
);

create table if not exists public.ai_models (
    model_id uuid primary key default gen_random_uuid(),
    provider_code text not null references public.ai_providers(provider_code) on update cascade on delete restrict,
    model_code text not null,
    display_name text not null,
    model_version text,
    capabilities text[] not null default '{}',
    input_modalities text[] not null default array['text']::text[],
    output_modalities text[] not null default array['text']::text[],
    context_window integer,
    max_output_tokens integer,
    supports_streaming boolean not null default false,
    supports_tool_calling boolean not null default false,
    supports_json_mode boolean not null default false,
    is_registered boolean not null default true,
    is_enabled boolean not null default false,
    availability_status text not null default 'unverified'
        check (availability_status in ('unverified','available','unavailable','deprecated','disabled')),
    availability_checked_at timestamptz,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique(provider_code, model_code),
    constraint ai_models_limits_positive check (
        (context_window is null or context_window > 0) and
        (max_output_tokens is null or max_output_tokens > 0)
    ),
    constraint ai_models_no_secret_metadata check (
        not (metadata ?| array['api_key','token','secret','password','authorization','access_token','refresh_token'])
    )
);

create table if not exists public.ai_feature_routes (
    route_id uuid primary key default gen_random_uuid(),
    feature_code text not null unique,
    display_name text not null,
    description text,
    provider_code text,
    model_id uuid,
    required_capabilities text[] not null default '{}',
    data_classification text not null default 'L1'
        check (data_classification in ('L0','L1','L2','L3')),
    allow_cloud boolean not null default false,
    is_enabled boolean not null default false,
    routing_mode text not null default 'pinned'
        check (routing_mode in ('pinned','capability_match','policy')),
    config_json jsonb not null default '{}'::jsonb,
    updated_by uuid references auth.users(id) on delete set null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    foreign key (provider_code) references public.ai_providers(provider_code) on update cascade on delete restrict,
    foreign key (model_id) references public.ai_models(model_id) on delete restrict,
    constraint ai_feature_route_model_provider_consistent check (model_id is null or provider_code is not null),
    constraint ai_feature_routes_no_secret_config check (
        not (config_json ?| array['api_key','token','secret','password','authorization','access_token','refresh_token'])
    )
);

create table if not exists public.ai_fallback_policies (
    fallback_id uuid primary key default gen_random_uuid(),
    route_id uuid not null references public.ai_feature_routes(route_id) on delete cascade,
    priority integer not null check (priority > 0),
    provider_code text not null references public.ai_providers(provider_code) on update cascade on delete restrict,
    model_id uuid not null references public.ai_models(model_id) on delete restrict,
    required_capabilities text[] not null default '{}',
    max_attempts integer not null default 1 check (max_attempts between 1 and 5),
    enabled boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique(route_id, priority),
    unique(route_id, model_id)
);

create table if not exists public.ai_runtime_configs (
    config_key text primary key,
    config_version bigint not null default 1 check (config_version > 0),
    config_json jsonb not null default '{}'::jsonb,
    is_active boolean not null default true,
    updated_by uuid references auth.users(id) on delete set null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint ai_runtime_configs_no_secret_config check (
        not (config_json ?| array['api_key','token','secret','password','authorization','access_token','refresh_token'])
    )
);

create table if not exists public.ai_quota_policies (
    quota_id uuid primary key default gen_random_uuid(),
    scope_type text not null check (scope_type in ('system','provider','model','feature','user')),
    scope_key text not null,
    window_seconds integer not null default 86400 check (window_seconds > 0),
    max_requests bigint,
    max_input_tokens bigint,
    max_output_tokens bigint,
    max_cost numeric(18,6),
    currency_code char(3) not null default 'USD',
    hard_limit boolean not null default true,
    enabled boolean not null default true,
    policy_json jsonb not null default '{}'::jsonb,
    updated_by uuid references auth.users(id) on delete set null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique(scope_type, scope_key),
    constraint ai_quota_nonnegative check (
        (max_requests is null or max_requests >= 0) and
        (max_input_tokens is null or max_input_tokens >= 0) and
        (max_output_tokens is null or max_output_tokens >= 0) and
        (max_cost is null or max_cost >= 0)
    )
);

create table if not exists public.ai_pricing_versions (
    pricing_id uuid primary key default gen_random_uuid(),
    provider_code text not null references public.ai_providers(provider_code) on update cascade on delete restrict,
    model_code text not null,
    currency_code char(3) not null default 'USD',
    input_cost_per_million numeric(20,8),
    output_cost_per_million numeric(20,8),
    cached_input_cost_per_million numeric(20,8),
    effective_from timestamptz not null,
    effective_until timestamptz,
    source_type text not null default 'admin_estimate'
        check (source_type in ('admin_estimate','provider_published','provider_reported')),
    source_reference text,
    created_by uuid references auth.users(id) on delete set null,
    created_at timestamptz not null default now(),
    constraint ai_pricing_nonnegative check (
        (input_cost_per_million is null or input_cost_per_million >= 0) and
        (output_cost_per_million is null or output_cost_per_million >= 0) and
        (cached_input_cost_per_million is null or cached_input_cost_per_million >= 0)
    ),
    constraint ai_pricing_valid_period check (effective_until is null or effective_until > effective_from)
);

create table if not exists public.ai_business_requests (
    request_id uuid primary key default gen_random_uuid(),
    feature_code text not null,
    actor_user_id uuid references auth.users(id) on delete set null,
    request_status text not null default 'created'
        check (request_status in ('created','running','succeeded','failed','cancelled','blocked')),
    data_classification text not null default 'L1'
        check (data_classification in ('L0','L1','L2','L3')),
    request_metadata jsonb not null default '{}'::jsonb,
    idempotency_key text,
    created_at timestamptz not null default now(),
    completed_at timestamptz,
    unique(actor_user_id, idempotency_key)
);

create table if not exists public.ai_execution_attempts (
    attempt_id uuid primary key default gen_random_uuid(),
    request_id uuid not null references public.ai_business_requests(request_id) on delete cascade,
    attempt_number integer not null check (attempt_number > 0),
    provider_code text not null references public.ai_providers(provider_code) on update cascade on delete restrict,
    model_code text not null,
    attempt_status text not null
        check (attempt_status in ('started','succeeded','failed','timed_out','rejected','quota_blocked')),
    input_tokens bigint,
    output_tokens bigint,
    latency_ms bigint,
    error_code text,
    started_at timestamptz not null default now(),
    completed_at timestamptz,
    unique(request_id, attempt_number),
    constraint ai_attempt_metrics_nonnegative check (
        (input_tokens is null or input_tokens >= 0) and
        (output_tokens is null or output_tokens >= 0) and
        (latency_ms is null or latency_ms >= 0)
    )
);

create table if not exists public.ai_cost_records (
    cost_id uuid primary key default gen_random_uuid(),
    request_id uuid not null references public.ai_business_requests(request_id) on delete restrict,
    attempt_id uuid references public.ai_execution_attempts(attempt_id) on delete restrict,
    provider_code text not null references public.ai_providers(provider_code) on update cascade on delete restrict,
    model_code text not null,
    pricing_id uuid references public.ai_pricing_versions(pricing_id) on delete restrict,
    input_tokens bigint,
    output_tokens bigint,
    amount numeric(20,8) not null check (amount >= 0),
    currency_code char(3) not null default 'USD',
    cost_status text not null default 'ESTIMATED'
        check (cost_status in ('ESTIMATED','PROVIDER_REPORTED','RECONCILED','DISPUTED')),
    recorded_at timestamptz not null default now(),
    reconciled_at timestamptz
);

create table if not exists public.ai_audit_events (
    audit_id uuid primary key default gen_random_uuid(),
    actor_user_id uuid references auth.users(id) on delete set null,
    actor_type text not null default 'user'
        check (actor_type in ('user','service','system')),
    action_code text not null,
    target_type text not null,
    target_id text,
    outcome text not null default 'success',
    correlation_id uuid,
    change_summary jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create table if not exists public.ai_provider_health (
    health_id uuid primary key default gen_random_uuid(),
    provider_code text not null references public.ai_providers(provider_code) on update cascade on delete cascade,
    model_code text,
    status text not null check (status in ('healthy','degraded','unavailable','unknown')),
    latency_ms bigint,
    checked_at timestamptz not null default now(),
    details jsonb not null default '{}'::jsonb,
    constraint ai_provider_health_latency_nonnegative check (latency_ms is null or latency_ms >= 0)
);

create table if not exists public.ai_alert_events (
    alert_id uuid primary key default gen_random_uuid(),
    alert_code text not null,
    severity text not null check (severity in ('info','warning','critical')),
    status text not null default 'open' check (status in ('open','acknowledged','resolved')),
    provider_code text references public.ai_providers(provider_code) on update cascade on delete set null,
    feature_code text,
    message text not null,
    details jsonb not null default '{}'::jsonb,
    acknowledged_by uuid references auth.users(id) on delete set null,
    acknowledged_at timestamptz,
    created_at timestamptz not null default now(),
    resolved_at timestamptz
);

create index if not exists ai_models_provider_enabled_idx on public.ai_models(provider_code, is_enabled);
create index if not exists ai_feature_routes_enabled_idx on public.ai_feature_routes(is_enabled);
create index if not exists ai_fallback_route_priority_idx on public.ai_fallback_policies(route_id, priority) where enabled;
create index if not exists ai_business_requests_created_idx on public.ai_business_requests(created_at desc);
create index if not exists ai_execution_attempts_request_idx on public.ai_execution_attempts(request_id, attempt_number);
create index if not exists ai_cost_records_recorded_idx on public.ai_cost_records(recorded_at desc);
create index if not exists ai_audit_events_created_idx on public.ai_audit_events(created_at desc);
create index if not exists ai_provider_health_checked_idx on public.ai_provider_health(provider_code, checked_at desc);
create index if not exists ai_alert_events_status_idx on public.ai_alert_events(status, created_at desc);

-- Provider adapters are registered, not automatically enabled. Model catalog entries
-- must be discovered/verified against each configured provider before they become selectable.
insert into public.ai_providers
    (provider_code, display_name, adapter_key, api_type, is_registered, is_enabled, availability_status, capabilities)
values
    ('ollama', 'Ollama (Local / Cloud)', 'ollama', 'ollama', true, false, 'unconfigured',
        array['text','reasoning','vision','embeddings','tool_calling','streaming']),
    ('google_gemini', 'Google Gemini API', 'google_gemini', 'api', true, false, 'unconfigured',
        array['text','reasoning','vision','document','tool_calling','streaming','json_mode']),
    ('openai', 'OpenAI API', 'openai', 'api', true, false, 'unconfigured',
        array['text','reasoning','vision','document','tool_calling','streaming','json_mode'])
on conflict (provider_code) do nothing;

-- Seed feature slots only. No default model is selected until a real provider/model
-- is configured and verified by ADMIN.
insert into public.ai_feature_routes (feature_code, display_name, description, data_classification, allow_cloud)
values
    ('lesson_planning', 'Soạn giáo án', 'Lesson planning and authoring', 'L1', false),
    ('math_reasoning', 'Tư duy Toán học', 'Mathematical reasoning and solution validation', 'L1', false),
    ('question_bank', 'Ngân hàng câu hỏi', 'Question drafting and refinement', 'L1', false),
    ('exam_generation', 'Tạo đề kiểm tra', 'Exam content generation; deterministic assembly remains separate', 'L1', false),
    ('teaching_assistant', 'AI Trợ giảng', 'Teacher and learner assistance', 'L2', false),
    ('document_intelligence', 'Đọc và phân tích tài liệu', 'Document extraction and understanding', 'L2', false),
    ('chief_engineer', 'Chief Engineer Agent', 'Engineering analysis and code assistance', 'L1', false)
on conflict (feature_code) do nothing;

-- Shared ADMIN authorization follows the existing server-governed portal_roles table.
-- Service role is used by trusted backend workers for runtime telemetry and execution records.
do $$
declare
    t text;
begin
    foreach t in array array[
        'ai_providers','ai_models','ai_feature_routes','ai_fallback_policies',
        'ai_runtime_configs','ai_quota_policies','ai_pricing_versions',
        'ai_business_requests','ai_execution_attempts','ai_cost_records',
        'ai_audit_events','ai_provider_health','ai_alert_events'
    ] loop
        execute format('alter table public.%I enable row level security', t);
        execute format('revoke all on public.%I from anon', t);
        execute format('grant select, insert, update, delete on public.%I to authenticated', t);
        execute format('grant all on public.%I to service_role', t);
    end loop;
end $$;

-- ADMIN can manage control-plane configuration. Runtime/business telemetry is read-only
-- to ADMIN from the client; trusted backend services write it using service_role.
do $$
declare
    t text;
begin
    foreach t in array array[
        'ai_providers','ai_models','ai_feature_routes','ai_fallback_policies',
        'ai_runtime_configs','ai_quota_policies','ai_pricing_versions'
    ] loop
        execute format('drop policy if exists %I on public.%I', t || '_admin_all', t);
        execute format(
            'create policy %I on public.%I for all to authenticated using (exists (select 1 from public.portal_roles pr where pr.user_id = (select auth.uid()) and pr.role = ''admin'')) with check (exists (select 1 from public.portal_roles pr where pr.user_id = (select auth.uid()) and pr.role = ''admin''))',
            t || '_admin_all', t
        );
    end loop;

    foreach t in array array[
        'ai_business_requests','ai_execution_attempts','ai_cost_records',
        'ai_audit_events','ai_provider_health','ai_alert_events'
    ] loop
        execute format('drop policy if exists %I on public.%I', t || '_admin_select', t);
        execute format(
            'create policy %I on public.%I for select to authenticated using (exists (select 1 from public.portal_roles pr where pr.user_id = (select auth.uid()) and pr.role = ''admin''))',
            t || '_admin_select', t
        );
    end loop;
end $$;

-- Prevent client-side mutation of append-only audit history.
revoke insert, update, delete on public.ai_audit_events from authenticated;
revoke update, delete on public.ai_cost_records from authenticated;
revoke insert, update, delete on public.ai_business_requests from authenticated;
revoke insert, update, delete on public.ai_execution_attempts from authenticated;
revoke insert, update, delete on public.ai_provider_health from authenticated;

comment on table public.ai_providers is 'Provider registry. Credentials are referenced by credential_ref only; secret values must live in a secret manager.';
comment on table public.ai_models is 'Verified model catalog; do not mark a model available until provider discovery/health checks confirm it.';
comment on table public.ai_feature_routes is 'ADMIN-owned per-feature model routing policy. Execution must go through the central AI Gateway.';
comment on table public.ai_fallback_policies is 'Ordered per-feature fallback candidates; each candidate must pass capability, data-policy and quota checks.';
comment on table public.ai_runtime_configs is 'Versioned shared runtime configuration; no secrets or raw credentials.';
comment on table public.ai_quota_policies is 'Central quotas across system, provider, model, feature and user scopes.';
comment on table public.ai_pricing_versions is 'Versioned model pricing used to distinguish estimated and reconciled cost.';
comment on table public.ai_business_requests is 'Minimal request ledger; prompts and sensitive payloads are intentionally not stored here.';
comment on table public.ai_execution_attempts is 'Per-provider/model execution attempts for routing and fallback observability.';
comment on table public.ai_cost_records is 'Cost ledger with ESTIMATED, PROVIDER_REPORTED, RECONCILED and DISPUTED states.';
comment on table public.ai_audit_events is 'Append-only AI Hub administrative and governance audit events.';
comment on table public.ai_provider_health is 'Provider/model health observations produced by trusted backend health checks.';
comment on table public.ai_alert_events is 'Operational alerts for provider health, quota, routing and cost conditions.';

commit;
