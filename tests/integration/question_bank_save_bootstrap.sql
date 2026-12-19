-- Isolated PostgreSQL fixture for Phase 8.5E integration tests.
-- This file creates only disposable test prerequisites; it is never run on production.

do $roles$
begin
    if not exists (select 1 from pg_roles where rolname = 'anon') then
        create role anon nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'authenticated') then
        create role authenticated nologin;
    end if;
end
$roles$;

create schema if not exists auth;
create table if not exists auth.users (
    id uuid primary key
);

create or replace function auth.uid()
returns uuid
language sql
stable
as $function$
    select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid;
$function$;

grant usage on schema auth to anon, authenticated;
grant execute on function auth.uid() to anon, authenticated;

create table if not exists public.assessment_question_types (
    question_type_code text primary key,
    answer_mode text not null,
    requires_solution boolean not null default true
);

create table if not exists public.assessment_cognitive_levels (
    cognitive_level_code text primary key
);

create table if not exists public.assessment_learning_requirements (
    requirement_code text primary key,
    grade_level integer not null,
    status text not null default 'ACTIVE'
);

create table if not exists public.assessment_mathematical_competencies (
    competency_code text primary key,
    status text not null default 'ACTIVE'
);

create or replace function public.current_user_is_portal_admin()
returns boolean
language sql
stable
as $function$
    select false;
$function$;

insert into public.assessment_question_types
    (question_type_code, answer_mode, requires_solution)
values
    ('MULTIPLE_CHOICE', 'SINGLE_CHOICE', true),
    ('TRUE_FALSE', 'TRUE_FALSE_STATEMENTS', true),
    ('SHORT_RESPONSE', 'SHORT_RESPONSE', true),
    ('ESSAY', 'CONSTRUCTED_RESPONSE', true)
on conflict (question_type_code) do nothing;

insert into public.assessment_cognitive_levels (cognitive_level_code)
values ('REMEMBER'), ('UNDERSTAND'), ('APPLY'), ('ANALYZE')
on conflict (cognitive_level_code) do nothing;

insert into auth.users (id)
values
    ('10000000-0000-4000-8000-000000000001'),
    ('10000000-0000-4000-8000-000000000002')
on conflict (id) do nothing;


-- Test-only helper: emulate an existing DRAFT/archived lifecycle state without
-- granting direct item UPDATE to the authenticated test role.
create or replace function public.test_set_question_lifecycle(
    target_question_id uuid,
    target_lifecycle_status text
)
returns void
language plpgsql
security definer
set search_path = ''
as $test$
begin
    update public.assessment_question_items
    set lifecycle_status = target_lifecycle_status
    where question_id = target_question_id;
end;
$test$;
grant execute on function public.test_set_question_lifecycle(uuid,text) to authenticated;
