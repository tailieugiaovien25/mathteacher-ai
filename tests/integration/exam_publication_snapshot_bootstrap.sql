-- Disposable PostgreSQL prerequisites for exam publication/snapshot integration.
do $roles$
begin
  if not exists (select 1 from pg_roles where rolname='anon') then create role anon nologin; end if;
  if not exists (select 1 from pg_roles where rolname='authenticated') then create role authenticated nologin; end if;
end
$roles$;
create schema if not exists auth;
create schema if not exists extensions;
create extension if not exists pgcrypto with schema extensions;
create table if not exists auth.users(id uuid primary key);
insert into auth.users(id) values
 ('10000000-0000-4000-8000-000000000001'),
 ('10000000-0000-4000-8000-000000000002')
on conflict do nothing;
create or replace function auth.uid() returns uuid
language sql stable
as $$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
create or replace function public.current_user_is_portal_admin() returns boolean
language sql stable
as $$ select coalesce(nullif(current_setting('request.jwt.claim.sub',true),'')::uuid =
 '10000000-0000-4000-8000-000000000002'::uuid,false) $$;
grant usage on schema auth, extensions to anon, authenticated;
grant execute on function auth.uid() to anon, authenticated;
grant execute on function public.current_user_is_portal_admin() to anon, authenticated;
