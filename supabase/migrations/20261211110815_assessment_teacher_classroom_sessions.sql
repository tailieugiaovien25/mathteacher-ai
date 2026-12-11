begin;

-- Teacher owned review sessions and ordered question queues.
create table if not exists public.teacher_classroom_sessions (
    session_id uuid primary key default gen_random_uuid(),
    teacher_user_id uuid not null references auth.users(id) on delete cascade,
    class_id text not null references public.class_catalogs(class_id) on delete restrict,
    title text not null check (char_length(trim(title)) between 1 and 200),
    status text not null default 'PREPARING'
        check (status in ('PREPARING','LIVE','FINISHED')),
    current_position integer not null default 1 check (current_position >= 1),
    show_answer boolean not null default false,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.teacher_classroom_questions (
    session_id uuid not null references public.teacher_classroom_sessions(session_id) on delete cascade,
    position integer not null check (position >= 1),
    question_version_id uuid not null references public.assessment_question_versions(question_version_id) on delete restrict,
    created_at timestamptz not null default now(),
    primary key (session_id, position),
    unique (session_id, question_version_id)
);

create index if not exists teacher_classroom_sessions_owner_idx
    on public.teacher_classroom_sessions (teacher_user_id, created_at desc);
create index if not exists teacher_classroom_questions_version_idx
    on public.teacher_classroom_questions (question_version_id);

alter table public.teacher_classroom_sessions enable row level security;
alter table public.teacher_classroom_questions enable row level security;
revoke all on table public.teacher_classroom_sessions, public.teacher_classroom_questions from anon;
grant select, insert, update on table public.teacher_classroom_sessions to authenticated;
grant select, insert on table public.teacher_classroom_questions to authenticated;

drop policy if exists teacher_classroom_sessions_select_own on public.teacher_classroom_sessions;
create policy teacher_classroom_sessions_select_own
on public.teacher_classroom_sessions for select to authenticated
using (teacher_user_id = (select auth.uid()));

drop policy if exists teacher_classroom_sessions_insert_own on public.teacher_classroom_sessions;
create policy teacher_classroom_sessions_insert_own
on public.teacher_classroom_sessions for insert to authenticated
with check (teacher_user_id = (select auth.uid()));

drop policy if exists teacher_classroom_sessions_update_own on public.teacher_classroom_sessions;
create policy teacher_classroom_sessions_update_own
on public.teacher_classroom_sessions for update to authenticated
using (teacher_user_id = (select auth.uid()))
with check (teacher_user_id = (select auth.uid()));

drop policy if exists teacher_classroom_questions_select_own on public.teacher_classroom_questions;
create policy teacher_classroom_questions_select_own
on public.teacher_classroom_questions for select to authenticated
using (exists (
    select 1 from public.teacher_classroom_sessions session
    where session.session_id = teacher_classroom_questions.session_id
      and session.teacher_user_id = (select auth.uid())
));

drop policy if exists teacher_classroom_questions_insert_preparing_own on public.teacher_classroom_questions;
create policy teacher_classroom_questions_insert_preparing_own
on public.teacher_classroom_questions for insert to authenticated
with check (exists (
    select 1 from public.teacher_classroom_sessions session
    join public.class_catalogs class on class.class_id = session.class_id
    where session.session_id = teacher_classroom_questions.session_id
      and session.teacher_user_id = (select auth.uid())
      and session.status = 'PREPARING'
      and exists (
          select 1
          from public.assessment_question_versions version
          join public.assessment_question_items item on item.question_id = version.question_id
          where version.question_version_id = teacher_classroom_questions.question_version_id
            and version.review_status = 'APPROVED'
            and version.locked_at is not null
            and item.owner_user_id = (select auth.uid())
            and item.subject_code = 'MATH'
            and item.lifecycle_status = 'ACTIVE'
            and item.current_version_number = version.version_number
            and item.grade_level = nullif(regexp_replace(class.grade_level, '[^0-9]', '', 'g'), '')::integer
      )
));

create or replace function public.create_teacher_classroom_session(
    target_class_id text,
    target_title text,
    selected_versions uuid[]
)
returns uuid
language plpgsql
security invoker
set search_path = ''
as $$
declare
    current_user_id uuid := (select auth.uid());
    target_grade integer;
    new_session_id uuid;
    requested_count integer;
    valid_count integer;
begin
    if current_user_id is null then raise exception 'AUTHENTICATION_REQUIRED'; end if;
    if nullif(trim(target_title), '') is null then raise exception 'SESSION_TITLE_REQUIRED'; end if;
    if selected_versions is null or cardinality(selected_versions) < 1
       or cardinality(selected_versions) > 30 then
        raise exception 'SELECT_BETWEEN_1_AND_30_QUESTIONS';
    end if;
    if cardinality(selected_versions) <> (select count(distinct question_version_id) from unnest(selected_versions) as selected_values(question_version_id)) then
        raise exception 'DUPLICATE_QUESTION_VERSION_SELECTED';
    end if;

    select nullif(regexp_replace(class.grade_level, '[^0-9]', '', 'g'), '')::integer
    into target_grade
    from public.class_catalogs class
    where class.class_id = target_class_id and class.status = 'ACTIVE';
    if target_grade is null or target_grade not between 6 and 9 then
        raise exception 'ACTIVE_CLASS_FOR_GRADES_6_TO_9_REQUIRED';
    end if;

    requested_count := cardinality(selected_versions);
    select count(*) into valid_count
    from unnest(selected_versions) selected(question_version_id)
    join public.assessment_question_versions version
      on version.question_version_id = selected.question_version_id
     and version.review_status = 'APPROVED'
     and version.locked_at is not null
    join public.assessment_question_items item
      on item.question_id = version.question_id
     and item.owner_user_id = current_user_id
     and item.subject_code = 'MATH'
     and item.grade_level = target_grade
     and item.lifecycle_status = 'ACTIVE'
     and item.current_version_number = version.version_number;
    if valid_count <> requested_count then
        raise exception 'ALL_QUESTIONS_MUST_BE_OWNED_APPROVED_CURRENT_MATH_FOR_CLASS_GRADE';
    end if;

    insert into public.teacher_classroom_sessions (
        teacher_user_id, class_id, title, status, current_position, show_answer
    ) values (
        current_user_id, target_class_id, trim(target_title), 'PREPARING', 1, false
    ) returning session_id into new_session_id;

    insert into public.teacher_classroom_questions (session_id, position, question_version_id)
    select new_session_id, selected.ordinality::integer, selected.question_version_id
    from unnest(selected_versions) with ordinality selected(question_version_id, ordinality);

    return new_session_id;
end;
$$;

revoke all on function public.create_teacher_classroom_session(text,text,uuid[]) from public;
grant execute on function public.create_teacher_classroom_session(text,text,uuid[]) to authenticated;

create or replace function public.append_teacher_classroom_questions(
    target_session_id uuid,
    selected_versions uuid[]
)
returns integer
language plpgsql
security invoker
set search_path = ''
as $$
declare
    current_user_id uuid := (select auth.uid());
    session_row public.teacher_classroom_sessions%rowtype;
    target_grade integer;
    requested_count integer;
    valid_count integer;
    existing_count integer;
    inserted_count integer;
begin
    if current_user_id is null then raise exception 'AUTHENTICATION_REQUIRED'; end if;
    if selected_versions is null or cardinality(selected_versions) < 1
       or cardinality(selected_versions) > 30 then
        raise exception 'SELECT_BETWEEN_1_AND_30_QUESTIONS';
    end if;
    if cardinality(selected_versions) <> (select count(distinct question_version_id) from unnest(selected_versions) as selected_values(question_version_id)) then
        raise exception 'DUPLICATE_QUESTION_VERSION_SELECTED';
    end if;

    select * into session_row
    from public.teacher_classroom_sessions session
    where session.session_id = target_session_id
      and session.teacher_user_id = current_user_id
      and session.status = 'PREPARING'
    for update;
    if not found then raise exception 'OWNED_PREPARING_SESSION_REQUIRED'; end if;

    select nullif(regexp_replace(class.grade_level, '[^0-9]', '', 'g'), '')::integer
    into target_grade
    from public.class_catalogs class
    where class.class_id = session_row.class_id and class.status = 'ACTIVE';
    if target_grade is null or target_grade not between 6 and 9 then
        raise exception 'ACTIVE_CLASS_FOR_GRADES_6_TO_9_REQUIRED';
    end if;

    requested_count := cardinality(selected_versions);
    select count(*) into valid_count
    from unnest(selected_versions) selected(question_version_id)
    join public.assessment_question_versions version
      on version.question_version_id = selected.question_version_id
     and version.review_status = 'APPROVED'
     and version.locked_at is not null
    join public.assessment_question_items item
      on item.question_id = version.question_id
     and item.owner_user_id = current_user_id
     and item.subject_code = 'MATH'
     and item.grade_level = target_grade
     and item.lifecycle_status = 'ACTIVE'
     and item.current_version_number = version.version_number;
    if valid_count <> requested_count then
        raise exception 'ALL_QUESTIONS_MUST_BE_OWNED_APPROVED_CURRENT_MATH_FOR_CLASS_GRADE';
    end if;

    select count(*) into existing_count
    from public.teacher_classroom_questions question
    where question.session_id = target_session_id;
    if existing_count + requested_count > 100 then
        raise exception 'CLASSROOM_SESSION_MAX_100_QUESTIONS';
    end if;

    insert into public.teacher_classroom_questions (session_id, position, question_version_id)
    select target_session_id,
           existing_count + selected.ordinality::integer,
           selected.question_version_id
    from unnest(selected_versions) with ordinality selected(question_version_id, ordinality)
    on conflict (session_id, question_version_id) do nothing;
    get diagnostics inserted_count = row_count;
    return inserted_count;
end;
$$;

revoke all on function public.append_teacher_classroom_questions(uuid,uuid[]) from public;
grant execute on function public.append_teacher_classroom_questions(uuid,uuid[]) to authenticated;

commit;
