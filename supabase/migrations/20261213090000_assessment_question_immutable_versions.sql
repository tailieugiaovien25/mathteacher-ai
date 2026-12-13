begin;

-- Existing AI-authored current versions remain proposed until teacher confirmation.
update public.assessment_question_versions version
set review_status = 'AI_PROPOSED',
    locked_at = null,
    updated_at = now()
from public.assessment_question_items item
where item.question_id = version.question_id
  and version.version_number = item.current_version_number
  and item.lifecycle_status = 'ACTIVE'
  and version.origin_type = 'AI'
  and not exists (
      select 1
      from public.assessment_question_reviews review
      where review.question_version_id = version.question_version_id
        and review.decision = 'APPROVED'
        and review.reviewer_user_id is not null
  );

-- Save edits into the selected current version with strict ownership and
-- validation checks retained from the existing authoring RPC.
create or replace function public.save_assessment_question_draft(
    target_question_id uuid,
    target_source_version_id uuid,
    target_candidate jsonb,
    target_grade_level integer,
    target_question_type_code text,
    target_cognitive_level_code text,
    target_score numeric,
    target_estimated_minutes numeric,
    target_question_code text,
    target_primary_requirement_code text,
    target_primary_competency_code text,
    target_origin_type text,
    target_initial_status text,
    target_metadata jsonb default '{}'::jsonb
)
returns uuid
language plpgsql
security definer
set search_path = ''
as $phase85e$
declare
    current_user_id uuid := (select auth.uid());
    question_item public.assessment_question_items%rowtype;
    source_version public.assessment_question_versions%rowtype;
    question_version_id_value uuid;
    question_id_value uuid;
    version_number_value integer;
    version_status_value text;
    answer_mode_value text;
    answer_json jsonb;
    entry jsonb;
    option_code_value text;
    answer_text_value text;
    correct_count integer := 0;
    total_score numeric := 0;
    idx integer;
    solution_id_value uuid;
    idempotent_status text;
    link_code text;
begin
    if current_user_id is null then
        raise exception 'AUTHENTICATION_REQUIRED';
    end if;
    perform set_config('app.assessment_question_version_write', 'on', true);
    if jsonb_typeof(target_candidate) is distinct from 'object' then
        raise exception 'QUESTION_CANDIDATE_REQUIRED';
    end if;
    if nullif(trim(target_question_code), '') is null
       or nullif(trim(target_candidate->>'prompt_text'), '') is null
       or nullif(trim(coalesce(target_candidate->>'solution_text', target_candidate->>'solution')), '') is null then
        raise exception 'QUESTION_PROMPT_CODE_AND_SOLUTION_REQUIRED';
    end if;
    if target_grade_level not between 6 and 9
       or target_score <= 0
       or target_question_type_code not in ('MULTIPLE_CHOICE','TRUE_FALSE','SHORT_RESPONSE','ESSAY')
       or target_origin_type not in ('HUMAN','AI','IMPORTED')
       or target_initial_status not in ('DRAFT','AI_PROPOSED') then
        raise exception 'INVALID_QUESTION_CLASSIFICATION';
    end if;
    if target_origin_type = 'AI' and target_initial_status <> 'AI_PROPOSED' then
        raise exception 'AI_QUESTIONS_MUST_START_AS_PROPOSED';
    end if;
    if target_origin_type <> 'AI' and target_initial_status <> 'DRAFT' then
        raise exception 'NON_AI_QUESTIONS_MUST_START_AS_DRAFT';
    end if;

    answer_json := case
        when jsonb_typeof(target_candidate->'answer') = 'object' then target_candidate->'answer'
        when jsonb_typeof(target_candidate->'answer') = 'string' then
            jsonb_build_object('exact_answer_text', target_candidate->>'answer')
        else '{}'::jsonb
    end;
    answer_mode_value := case target_question_type_code
        when 'MULTIPLE_CHOICE' then 'SINGLE_CHOICE'
        when 'TRUE_FALSE' then 'TRUE_FALSE_STATEMENTS'
        when 'SHORT_RESPONSE' then 'SHORT_RESPONSE'
        else 'CONSTRUCTED_RESPONSE'
    end;

    if target_question_type_code = 'MULTIPLE_CHOICE' then
        if jsonb_typeof(target_candidate->'options') is distinct from 'array'
           or jsonb_array_length(target_candidate->'options') <> 4 then
            raise exception 'MULTIPLE_CHOICE_REQUIRES_FOUR_OPTIONS';
        end if;
        for idx in 0..3 loop
            entry := target_candidate->'options'->idx;
            if nullif(trim(coalesce(entry->>'option_text', entry->>'text')), '') is null
               or jsonb_typeof(entry->'is_correct') is distinct from 'boolean' then
                raise exception 'MULTIPLE_CHOICE_OPTION_TEXT_AND_CORRECTNESS_REQUIRED';
            end if;
            if (entry->>'is_correct')::boolean then
                correct_count := correct_count + 1;
                option_code_value := coalesce(entry->>'option_code', substr('ABCD', idx + 1, 1));
            end if;
        end loop;
        if correct_count <> 1 then
            raise exception 'MULTIPLE_CHOICE_REQUIRES_ONE_CORRECT_OPTION';
        end if;
        answer_text_value := option_code_value;
    elsif target_question_type_code = 'TRUE_FALSE' then
        if jsonb_typeof(target_candidate->'statements') is distinct from 'array'
           or jsonb_array_length(target_candidate->'statements') <> 4 then
            raise exception 'TRUE_FALSE_REQUIRES_FOUR_STATEMENTS';
        end if;
        for idx in 0..3 loop
            entry := target_candidate->'statements'->idx;
            if nullif(trim(coalesce(entry->>'statement_text', entry->>'text')), '') is null
               or jsonb_typeof(entry->'correct_value') is distinct from 'boolean' then
                raise exception 'TRUE_FALSE_STATEMENT_TEXT_AND_VALUE_REQUIRED';
            end if;
        end loop;
        answer_text_value := coalesce(nullif(answer_json->>'exact_answer_text', ''), 'Đáp án xem theo từng nhận định');
    elsif target_question_type_code = 'SHORT_RESPONSE' then
        answer_text_value := nullif(trim(answer_json->>'exact_answer_text'), '');
        if answer_text_value is null then
            raise exception 'SHORT_RESPONSE_ANSWER_REQUIRED';
        end if;
    else
        answer_text_value := nullif(trim(answer_json->>'exact_answer_text'), '');
        if jsonb_typeof(target_candidate->'scoring_steps') is distinct from 'array'
           or jsonb_array_length(target_candidate->'scoring_steps') < 1
           or jsonb_array_length(target_candidate->'scoring_steps') > 12 then
            raise exception 'ESSAY_SCORING_STEPS_REQUIRED';
        end if;
        for entry in select value from jsonb_array_elements(target_candidate->'scoring_steps') loop
            if nullif(trim(coalesce(entry->>'step_description', entry->>'description')), '') is null
               or coalesce(entry->>'step_score', entry->>'score', '') !~ '^\d+(\.\d+)?$'
               or (coalesce(entry->>'step_score', entry->>'score'))::numeric <= 0 then
                raise exception 'ESSAY_SCORING_STEP_INVALID';
            end if;
            total_score := total_score + (coalesce(entry->>'step_score', entry->>'score'))::numeric;
        end loop;
        if abs(total_score - target_score) > 0.0001 then
            raise exception 'ESSAY_SCORING_TOTAL_MUST_MATCH_QUESTION_SCORE';
        end if;
    end if;

    if target_primary_requirement_code is not null and not exists (
        select 1 from public.assessment_learning_requirements requirement
        where requirement.requirement_code = target_primary_requirement_code
          and requirement.grade_level = target_grade_level
          and requirement.status = 'ACTIVE'
    ) then
        raise exception 'ACTIVE_GRADE_REQUIREMENT_REQUIRED';
    end if;
    if target_primary_competency_code is not null and not exists (
        select 1 from public.assessment_mathematical_competencies competency
        where competency.competency_code = target_primary_competency_code
          and competency.status = 'ACTIVE'
    ) then
        raise exception 'ACTIVE_COMPETENCY_REQUIRED';
    end if;

    if target_question_id is null and target_origin_type = 'AI' then
        if nullif(target_metadata->>'blueprint_slot_id', '') is not null then
            perform pg_advisory_xact_lock(hashtextextended(
                current_user_id::text || ':slot:' || (target_metadata->>'blueprint_slot_id'), 0
            ));
            select item.question_id, version.question_version_id, version.review_status
            into question_id_value, question_version_id_value, idempotent_status
            from public.assessment_question_items item
            join public.assessment_question_versions version
              on version.question_id = item.question_id
            where item.owner_user_id = current_user_id
              and version.metadata->>'blueprint_slot_id' = target_metadata->>'blueprint_slot_id'
            order by version.created_at desc
            limit 1;
            if question_version_id_value is not null then
                return question_version_id_value;
            end if;
        elsif nullif(target_metadata->>'idempotency_key', '') is not null then
            perform pg_advisory_xact_lock(hashtextextended(
                current_user_id::text || ':content:' || (target_metadata->>'idempotency_key'), 0
            ));
            select item.question_id, version.question_version_id, version.review_status
            into question_id_value, question_version_id_value, idempotent_status
            from public.assessment_question_items item
            join public.assessment_question_versions version
              on version.question_id = item.question_id
            where item.owner_user_id = current_user_id
              and version.metadata->>'idempotency_key' = target_metadata->>'idempotency_key'
            order by version.created_at desc
            limit 1;
            if question_version_id_value is not null then
                return question_version_id_value;
            end if;
        end if;
    end if;

    if target_question_id is null then
        insert into public.assessment_question_items (
            question_code, owner_user_id, subject_code, education_level,
            grade_level, current_version_number, lifecycle_status, metadata
        ) values (
            trim(target_question_code), current_user_id, 'MATH', 'THCS',
            target_grade_level, 0, 'ACTIVE', '{}'::jsonb
        ) returning * into question_item;
        question_id_value := question_item.question_id;
        version_number_value := 1;
        version_status_value := 'APPROVED';
    else
        select * into question_item
        from public.assessment_question_items item
        where item.question_id = target_question_id
          and item.owner_user_id = current_user_id
        for update;
        if not found then
            raise exception 'OWNED_QUESTION_REQUIRED';
        end if;
        question_id_value := question_item.question_id;

        if target_source_version_id is null then
            select * into source_version
            from public.assessment_question_versions version
            where version.question_id = question_id_value
              and version.version_number = question_item.current_version_number
            for update;
            if not found then
                raise exception 'CURRENT_QUESTION_VERSION_REQUIRED';
            end if;
        else
            select * into source_version
            from public.assessment_question_versions version
            where version.question_version_id = target_source_version_id
              and version.question_id = question_id_value
            for update;
            if not found then
                raise exception 'SOURCE_QUESTION_VERSION_NOT_FOUND';
            end if;
        end if;

        if source_version.version_number <> question_item.current_version_number then
            raise exception 'STALE_QUESTION_VERSION';
        end if;
        question_version_id_value := null;
        version_number_value := source_version.version_number + 1;
        version_status_value := case
            when target_origin_type = 'AI' then 'AI_PROPOSED'
            else 'DRAFT'
        end;
    end if;

    if question_version_id_value is null then
        insert into public.assessment_question_versions (
            question_id, version_number, question_type_code, cognitive_level_code,
            prompt_text, stimulus_text, instruction_text, estimated_minutes,
            default_score, origin_type, review_status, locked_at, metadata, created_by
        ) values (
            question_id_value, version_number_value, target_question_type_code,
            target_cognitive_level_code, trim(target_candidate->>'prompt_text'),
            coalesce(target_candidate->>'stimulus_text',''),
            coalesce(target_candidate->>'instruction_text',''),
            target_estimated_minutes, target_score, target_origin_type,
            version_status_value, null, coalesce(target_metadata,'{}'::jsonb), current_user_id
        ) returning question_version_id into question_version_id_value;
        update public.assessment_question_items item
        set current_version_number = version_number_value
        where item.question_id = question_id_value;
    end if;

    if target_question_type_code = 'MULTIPLE_CHOICE' then
        for idx in 0..3 loop
            entry := target_candidate->'options'->idx;
            insert into public.assessment_question_options (
                question_version_id, option_code, option_text, sequence_number, is_correct
            ) values (
                question_version_id_value,
                coalesce(entry->>'option_code', substr('ABCD', idx + 1, 1)),
                trim(coalesce(entry->>'option_text', entry->>'text')), idx + 1,
                (entry->>'is_correct')::boolean
            );
        end loop;
    elsif target_question_type_code = 'TRUE_FALSE' then
        for idx in 0..3 loop
            entry := target_candidate->'statements'->idx;
            insert into public.assessment_question_statements (
                question_version_id, statement_code, statement_text, sequence_number,
                correct_value, explanation_text
            ) values (
                question_version_id_value, coalesce(entry->>'statement_code', substr('abcd', idx + 1, 1)),
                trim(coalesce(entry->>'statement_text', entry->>'text')), idx + 1,
                (entry->>'correct_value')::boolean, coalesce(entry->>'explanation_text','')
            );
        end loop;
    end if;

    insert into public.assessment_question_answers (
        question_version_id, answer_mode, exact_answer_text, answer_explanation
    ) values (
        question_version_id_value, answer_mode_value, answer_text_value,
        coalesce(answer_json->>'answer_explanation','')
    );

    insert into public.assessment_question_solutions (
        question_version_id, solution_code, solution_text, sequence_number, is_primary
    ) values (
        question_version_id_value, 'MAIN',
        trim(coalesce(target_candidate->>'solution_text', target_candidate->>'solution')),
        1, true
    ) returning solution_id into solution_id_value;

    if target_question_type_code = 'ESSAY' then
        for idx in 0..jsonb_array_length(target_candidate->'scoring_steps') - 1 loop
            entry := target_candidate->'scoring_steps'->idx;
            insert into public.assessment_question_scoring_steps (
                solution_id, question_version_id, step_code, step_description,
                sequence_number, step_score
            ) values (
                solution_id_value, question_version_id_value,
                coalesce(entry->>'step_code', 'S' || (idx + 1)::text),
                trim(coalesce(entry->>'step_description', entry->>'description')),
                idx + 1, (coalesce(entry->>'step_score', entry->>'score'))::numeric
            );
        end loop;
    end if;

    if target_primary_requirement_code is not null then
        insert into public.assessment_question_requirement_links (
            question_version_id, requirement_code, link_role, sequence_number
        ) values (question_version_id_value, target_primary_requirement_code, 'PRIMARY', 0);
    end if;
    if jsonb_typeof(target_metadata->'requirement_codes') = 'array'
       and jsonb_array_length(target_metadata->'requirement_codes') > 0 then
        for idx in 0..jsonb_array_length(target_metadata->'requirement_codes') - 1 loop
            link_code := trim(target_metadata->'requirement_codes'->>idx);
            if link_code <> coalesce(target_primary_requirement_code, '') then
                if not exists (
                    select 1 from public.assessment_learning_requirements requirement
                    where requirement.requirement_code = link_code
                      and requirement.grade_level = target_grade_level
                      and requirement.status = 'ACTIVE'
                ) then raise exception 'ACTIVE_GRADE_REQUIREMENT_REQUIRED'; end if;
                insert into public.assessment_question_requirement_links (
                    question_version_id, requirement_code, link_role, sequence_number
                ) values (question_version_id_value, link_code, 'SECONDARY', idx)
                on conflict (question_version_id, requirement_code) do nothing;
            end if;
        end loop;
    end if;
    if target_primary_competency_code is not null then
        insert into public.assessment_question_competency_links (
            question_version_id, competency_code, link_role, sequence_number
        ) values (question_version_id_value, target_primary_competency_code, 'PRIMARY', 0);
    end if;
    if jsonb_typeof(target_metadata->'competency_codes') = 'array'
       and jsonb_array_length(target_metadata->'competency_codes') > 0 then
        for idx in 0..jsonb_array_length(target_metadata->'competency_codes') - 1 loop
            link_code := trim(target_metadata->'competency_codes'->>idx);
            if link_code <> coalesce(target_primary_competency_code, '') then
                if not exists (
                    select 1 from public.assessment_mathematical_competencies competency
                    where competency.competency_code = link_code
                      and competency.status = 'ACTIVE'
                ) then raise exception 'ACTIVE_COMPETENCY_REQUIRED'; end if;
                insert into public.assessment_question_competency_links (
                    question_version_id, competency_code, link_role, sequence_number
                ) values (question_version_id_value, link_code, 'SECONDARY', idx)
                on conflict (question_version_id, competency_code) do nothing;
            end if;
        end loop;
    end if;

    update public.assessment_question_items item
    set question_code = trim(target_question_code),
        grade_level = target_grade_level,
        education_level = 'THCS',
        lifecycle_status = 'ACTIVE',
        current_version_number = version_number_value
    where item.question_id = question_id_value;

    return question_version_id_value;
end;
$;

revoke all on function public.save_assessment_question_draft(
    uuid,uuid,jsonb,integer,text,text,numeric,numeric,text,text,text,text,text,jsonb
) from public;
grant execute on function public.save_assessment_question_draft(
    uuid,uuid,jsonb,integer,text,text,numeric,numeric,text,text,text,text,text,jsonb
) to authenticated;

-- Keep historical review records readable, but disable new question decisions.
drop trigger if exists assessment_question_reviews_apply_decision
on public.assessment_question_reviews;
revoke all on function public.submit_assessment_question_for_review(uuid)
from public, anon, authenticated;
revoke insert on table public.assessment_question_reviews from authenticated;
drop policy if exists assessment_question_reviews_insert_admin
on public.assessment_question_reviews;


create or replace function public.guard_assessment_question_version_immutability()
returns trigger language plpgsql set search_path = ''
as $phase85e$
begin
    if tg_op = 'DELETE' then raise exception 'ASSESSMENT_QUESTION_VERSION_IMMUTABLE'; end if;
    if tg_op = 'INSERT' then
        if current_setting('app.assessment_question_version_write', true) is distinct from 'on' then
            raise exception 'ASSESSMENT_QUESTION_VERSION_INSERT_REQUIRES_SAVE_RPC';
        end if;
        return new;
    end if;
    if (to_jsonb(new) - array['review_status','locked_at','updated_at'])
       is distinct from (to_jsonb(old) - array['review_status','locked_at','updated_at']) then
        raise exception 'ASSESSMENT_QUESTION_VERSION_IMMUTABLE';
    end if;
    if new.review_status is distinct from old.review_status or new.locked_at is distinct from old.locked_at then
        if current_setting('app.assessment_question_confirm', true) is distinct from 'on'
           or old.review_status not in ('AI_PROPOSED','DRAFT')
           or new.review_status <> 'APPROVED'
           or old.locked_at is not null or new.locked_at is null then
            raise exception 'QUESTION_REVIEW_TRANSITION_REQUIRES_TEACHER_CONFIRMATION';
        end if;
    end if;
    return new;
end;
$phase85e$;

drop trigger if exists assessment_question_versions_immutable_guard on public.assessment_question_versions;
create trigger assessment_question_versions_immutable_guard
before insert or update or delete on public.assessment_question_versions
for each row execute function public.guard_assessment_question_version_immutability();

create or replace function public.guard_assessment_question_child_immutability()
returns trigger language plpgsql set search_path = ''
as $phase85e$
begin
    if tg_op = 'INSERT' and current_setting('app.assessment_question_version_write', true) = 'on' then
        return new;
    end if;
    raise exception 'ASSESSMENT_QUESTION_COMPONENTS_IMMUTABLE';
end;
$phase85e$;

do $phase85e$
declare table_name text;
begin
    foreach table_name in array array[
        'assessment_question_options','assessment_question_statements',
        'assessment_question_answers','assessment_question_solutions',
        'assessment_question_scoring_steps','assessment_question_requirement_links',
        'assessment_question_competency_links'
    ]
    loop
        execute format('drop trigger if exists %I on public.%I', table_name || '_immutable_guard', table_name);
        execute format(
            'create trigger %I before insert or update or delete on public.%I
             for each row execute function public.guard_assessment_question_child_immutability()',
            table_name || '_immutable_guard', table_name);
    end loop;
end;
$phase85e$;

revoke insert, update, delete on table public.assessment_question_versions from authenticated;
revoke insert, update, delete on table
    public.assessment_question_options, public.assessment_question_statements,
    public.assessment_question_answers, public.assessment_question_solutions,
    public.assessment_question_scoring_steps, public.assessment_question_requirement_links,
    public.assessment_question_competency_links
from authenticated;
grant select on table
    public.assessment_question_versions, public.assessment_question_options,
    public.assessment_question_statements, public.assessment_question_answers,
    public.assessment_question_solutions, public.assessment_question_scoring_steps,
    public.assessment_question_requirement_links, public.assessment_question_competency_links
to authenticated;

create or replace function public.confirm_assessment_question_version(target_question_version_id uuid)
returns uuid language plpgsql security definer set search_path = ''
as $phase85e$
declare
    current_user_id uuid := (select auth.uid());
    question_item public.assessment_question_items%rowtype;
    question_version public.assessment_question_versions%rowtype;
begin
    if current_user_id is null then raise exception 'AUTHENTICATION_REQUIRED'; end if;
    select item.* into question_item
    from public.assessment_question_items item
    join public.assessment_question_versions version on version.question_id = item.question_id
    where version.question_version_id = target_question_version_id
      and item.owner_user_id = current_user_id
    for update of item;
    if not found then raise exception 'OWNED_QUESTION_REQUIRED'; end if;

    select version.* into question_version
    from public.assessment_question_versions version
    where version.question_version_id = target_question_version_id
      and version.question_id = question_item.question_id
      and version.version_number = question_item.current_version_number
    for update;
    if not found then raise exception 'CURRENT_QUESTION_VERSION_REQUIRED'; end if;
    if question_version.review_status not in ('AI_PROPOSED','DRAFT')
       or question_version.locked_at is not null then
        raise exception 'QUESTION_NOT_AWAITING_TEACHER_CONFIRMATION';
    end if;

    perform set_config('app.assessment_question_confirm', 'on', true);
    update public.assessment_question_versions
    set review_status = 'APPROVED', locked_at = now(), updated_at = now()
    where question_version_id = target_question_version_id;

    insert into public.assessment_question_reviews (
        question_version_id, reviewer_user_id, decision,
        review_note, checklist, reviewed_at
    ) values (
        target_question_version_id, current_user_id, 'APPROVED',
        'Teacher confirmation recorded from the question bank.',
        '{}'::jsonb, now()
    );

    return target_question_version_id;
end;
$phase85e$;

revoke all on function public.confirm_assessment_question_version(uuid) from public, anon;
grant execute on function public.confirm_assessment_question_version(uuid) to authenticated;
revoke all on function public.save_assessment_question_draft(
    uuid,uuid,jsonb,integer,text,text,numeric,numeric,text,text,text,text,text,jsonb
) from public, anon;
grant execute on function public.save_assessment_question_draft(
    uuid,uuid,jsonb,integer,text,text,numeric,numeric,text,text,text,text,text,jsonb
) to authenticated;


commit;
