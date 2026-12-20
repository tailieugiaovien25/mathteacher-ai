/*
PHASE 3C.18 — READ-ONLY SANDBOX PREFLIGHT
Run only after manually verifying the SQL editor is connected to project
dvexohzbrpsxakfcqkkg. This script performs SELECTs only.

It does NOT create schema, insert/update/delete rows, or apply migrations.
*/

-- 1) PostgreSQL version and database identity metadata.
select
  current_database() as database_name,
  current_user as connected_role,
  current_setting('server_version') as postgres_version,
  current_setting('search_path') as search_path;

-- 2) Supabase project identity marker, when available in this environment.
select
  coalesce(
    (select value from vault.decrypted_secrets where name = 'project_ref' limit 1),
    'NOT_EXPOSED_BY_THIS_DATABASE'
  ) as optional_project_ref_marker;

-- 3) Question-bank table presence.
select
  table_schema,
  table_name
from information_schema.tables
where table_schema = 'public'
  and table_name in (
    'assessment_question_items',
    'assessment_question_versions',
    'assessment_question_options',
    'assessment_question_statements',
    'assessment_question_answers',
    'assessment_question_solutions',
    'assessment_question_scoring_steps',
    'assessment_question_requirement_links',
    'assessment_question_competency_links',
    'assessment_question_reviews',
    'assessment_exam_questions',
    'teacher_classroom_questions'
  )
order by table_name;

-- 4) Exact columns for the relevant tables.
select
  table_name,
  ordinal_position,
  column_name,
  data_type,
  is_nullable,
  column_default
from information_schema.columns
where table_schema = 'public'
  and table_name like 'assessment_question_%'
order by table_name, ordinal_position;

-- 5) Constraints and indexes.
select
  tc.table_name,
  tc.constraint_name,
  tc.constraint_type
from information_schema.table_constraints tc
where tc.constraint_schema = 'public'
  and tc.table_name like 'assessment_question_%'
order by tc.table_name, tc.constraint_type, tc.constraint_name;

select
  schemaname,
  tablename,
  indexname,
  indexdef
from pg_indexes
where schemaname = 'public'
  and tablename like 'assessment_question_%'
order by tablename, indexname;

-- 6) RLS flags and policies.
select
  c.relname as table_name,
  c.relrowsecurity as rls_enabled,
  c.relforcerowsecurity as force_rls
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public'
  and c.relkind = 'r'
  and c.relname like 'assessment_question_%'
order by c.relname;

select
  schemaname,
  tablename,
  policyname,
  permissive,
  roles,
  cmd,
  qual,
  with_check
from pg_policies
where schemaname = 'public'
  and tablename like 'assessment_question_%'
order by tablename, policyname;

-- 7) Triggers and routines touching question bank.
select
  event_object_table as table_name,
  trigger_name,
  action_timing,
  event_manipulation,
  action_statement
from information_schema.triggers
where event_object_schema = 'public'
  and event_object_table like 'assessment_question_%'
order by event_object_table, trigger_name;

select
  n.nspname as routine_schema,
  p.proname as routine_name,
  pg_get_function_identity_arguments(p.oid) as identity_arguments,
  p.prosecdef as security_definer,
  p.proconfig as routine_settings
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname in ('public', 'private')
  and (
    p.proname like '%assessment_question%'
    or p.proname like '%question%save%'
    or p.proname like '%question%review%'
  )
order by n.nspname, p.proname;

-- 8) Baseline counts. Empty sandbox is expected before schema/data fixture setup.
select 'assessment_question_items' as table_name, count(*) as row_count
from public.assessment_question_items
union all
select 'assessment_question_versions', count(*)
from public.assessment_question_versions
union all
select 'assessment_question_reviews', count(*)
from public.assessment_question_reviews
union all
select 'assessment_exam_questions', count(*)
from public.assessment_exam_questions
union all
select 'teacher_classroom_questions', count(*)
from public.teacher_classroom_questions;

-- NOTE: An error for a missing table or Vault schema is a useful indication
-- that this sandbox is not initialized or Vault metadata is unavailable.
-- Do not create objects merely to make this preflight pass. Record the output
-- and revise the test fixture based on the observed schema.
