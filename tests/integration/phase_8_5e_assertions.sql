-- Executes as the authenticated role against a disposable PostgreSQL database.
begin;
set local role authenticated;
select set_config('request.jwt.claim.sub', '10000000-0000-4000-8000-000000000001', true);

do $tests$
declare
    owner_id constant uuid := '10000000-0000-4000-8000-000000000001';
    other_user_id constant uuid := '10000000-0000-4000-8000-000000000002';
    first_version_id uuid;
    second_version_id uuid;
    question_id_value uuid;
    version_count integer;
    option_count integer;
    first_prompt text;
    first_status text;
    first_locked_at timestamptz;
    review_count integer;
    candidate_one jsonb := jsonb_build_object(
        'prompt_text', 'Tính 2 + 3.',
        'solution_text', 'Ta có 2 + 3 = 5.',
        'answer', jsonb_build_object('exact_answer_text', '5'),
        'options', jsonb_build_array(
            jsonb_build_object('option_code','A','option_text','4','is_correct',false),
            jsonb_build_object('option_code','B','option_text','5','is_correct',true),
            jsonb_build_object('option_code','C','option_text','6','is_correct',false),
            jsonb_build_object('option_code','D','option_text','7','is_correct',false)
        )
    );
    candidate_two jsonb := jsonb_build_object(
        'prompt_text', 'Tính 7 + 8.',
        'solution_text', 'Ta có 7 + 8 = 15.',
        'answer', jsonb_build_object('exact_answer_text', '15'),
        'options', jsonb_build_array(
            jsonb_build_object('option_code','A','option_text','14','is_correct',false),
            jsonb_build_object('option_code','B','option_text','15','is_correct',true),
            jsonb_build_object('option_code','C','option_text','16','is_correct',false),
            jsonb_build_object('option_code','D','option_text','17','is_correct',false)
        )
    );
begin
    first_version_id := public.save_assessment_question_draft(
        null, null, candidate_one, 8, 'MULTIPLE_CHOICE', 'REMEMBER',
        1, 5, 'PHASE85E-IT-001', null, null, 'AI', 'AI_PROPOSED', '{}'::jsonb
    );

    select question_id into question_id_value
    from public.assessment_question_versions
    where question_version_id = first_version_id;

    select count(*) into option_count
    from public.assessment_question_options
    where question_version_id = first_version_id;
    if option_count <> 4 then
        raise exception 'INTEGRATION_ASSERTION_FAILED: expected four options, got %', option_count;
    end if;

    select count(*) into version_count
    from public.assessment_question_versions
    where question_id = question_id_value;
    if version_count <> 1 then
        raise exception 'INTEGRATION_ASSERTION_FAILED: first save did not create exactly one version';
    end if;

    select review_status into first_status
    from public.assessment_question_versions
    where question_version_id = first_version_id;
    if first_status <> 'AI_PROPOSED' then
        raise exception 'INTEGRATION_ASSERTION_FAILED: AI version did not remain AI_PROPOSED';
    end if;

    perform public.confirm_assessment_question_version(first_version_id);

    select review_status, locked_at
    into first_status, first_locked_at
    from public.assessment_question_versions
    where question_version_id = first_version_id;
    if first_status <> 'APPROVED' or first_locked_at is null then
        raise exception 'INTEGRATION_ASSERTION_FAILED: teacher confirmation did not approve and lock version';
    end if;

    select count(*) into review_count
    from public.assessment_question_reviews
    where question_version_id = first_version_id
      and reviewer_user_id = owner_id
      and decision = 'APPROVED';
    if review_count <> 1 then
        raise exception 'INTEGRATION_ASSERTION_FAILED: teacher confirmation review record missing';
    end if;

    -- Authenticated clients must not be able to update immutable versions directly.
    begin
        update public.assessment_question_versions
        set prompt_text = 'Unauthorized direct mutation'
        where question_version_id = first_version_id;
        raise exception 'INTEGRATION_ASSERTION_FAILED: direct version update unexpectedly succeeded';
    exception
        when insufficient_privilege then null;
    end;

    -- A new edit after approval must append version 2 and preserve version 1.
    second_version_id := public.save_assessment_question_draft(
        question_id_value, first_version_id, candidate_two, 8, 'MULTIPLE_CHOICE',
        'UNDERSTAND', 1, 5, 'PHASE85E-IT-001', null, null, 'HUMAN', 'DRAFT', '{}'::jsonb
    );

    select prompt_text into first_prompt
    from public.assessment_question_versions
    where question_version_id = first_version_id;
    if first_prompt <> 'Tính 2 + 3.' then
        raise exception 'INTEGRATION_ASSERTION_FAILED: historical version content changed';
    end if;

    select count(*) into version_count
    from public.assessment_question_versions
    where question_id = question_id_value;
    if version_count <> 2 then
        raise exception 'INTEGRATION_ASSERTION_FAILED: edit did not append exactly one version';
    end if;

    if not exists (
        select 1
        from public.assessment_question_versions
        where question_version_id = second_version_id
          and question_id = question_id_value
          and version_number = 2
          and review_status = 'DRAFT'
          and locked_at is null
    ) then
        raise exception 'INTEGRATION_ASSERTION_FAILED: appended version has incorrect identity or state';
    end if;

    if not exists (
        select 1 from public.assessment_question_items
        where question_id = question_id_value
          and current_version_number = 2
    ) then
        raise exception 'INTEGRATION_ASSERTION_FAILED: current version pointer did not advance';
    end if;

    -- A stale source version must be rejected rather than overwriting the current version.
    begin
        perform public.save_assessment_question_draft(
            question_id_value, first_version_id, candidate_two, 8, 'MULTIPLE_CHOICE',
            'UNDERSTAND', 1, 5, 'PHASE85E-IT-001', null, null, 'HUMAN', 'DRAFT', '{}'::jsonb
        );
        raise exception 'INTEGRATION_ASSERTION_FAILED: stale source version unexpectedly accepted';
    exception
        when others then
            if sqlerrm not like '%STALE_QUESTION_VERSION%' then
                raise;
            end if;
    end;

    -- A different authenticated user cannot confirm another teacher's question.
    perform set_config('request.jwt.claim.sub', other_user_id::text, true);
    begin
        perform public.confirm_assessment_question_version(second_version_id);
        raise exception 'INTEGRATION_ASSERTION_FAILED: non-owner unexpectedly confirmed question';
    exception
        when others then
            if sqlerrm not like '%OWNED_QUESTION_REQUIRED%' then
                raise;
            end if;
    end;
end
$tests$;

rollback;
