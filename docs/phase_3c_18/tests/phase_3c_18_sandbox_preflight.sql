/*
PHASE 3C.18 — READ-ONLY SANDBOX PREFLIGHT
Before running, verify in the Supabase Dashboard that the SQL editor belongs
to project dvexohzbrpsxakfcqkkg. Database SQL alone is not treated as proof
of project identity.

This script performs catalog SELECTs only. It does not create schema,
insert/update/delete rows, or apply migrations.
*/

-- 1) PostgreSQL version and connection metadata.
select
  current_database() as database_name,
  current_user as connected_role,
  current_setting('server_version') as postgres_version,
  current_setting('search_path') as search_path;

-- 2) Question-bank table presence. A new empty sandbox may return zero rows.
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

-- 3) Exact columns for question tables that exist.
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

-- 4) Constraints and indexes.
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

-- 5) RLS flags and policies.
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

-- 6) Triggers and routines touching question bank.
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

-- 7) Manual gate:
-- Confirm the project ref in the Supabase Dashboard before using any output.
-- If expected tables are absent, do not run count queries or migrations.
-- Record all results and obtain a schema-only snapshot before authoring DDL.
