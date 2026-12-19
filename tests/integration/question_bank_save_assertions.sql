-- Integration test against disposable PostgreSQL only. No production connection is used.
begin;
set local role authenticated;
select set_config('request.jwt.claim.sub', '10000000-0000-4000-8000-000000000001', true);

do $tests$
declare
    owner_id constant uuid := '10000000-0000-4000-8000-000000000001';
    other_user_id constant uuid := '10000000-0000-4000-8000-000000000002';
    first_version_id uuid;
    retry_version_id uuid;
    second_version_id uuid;
    question_id_value uuid;
    version_count integer;
    option_count integer;
    first_prompt text;
    first_status text;
    review_count integer;
    blocked boolean;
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
    -- AI-generated questions are saved directly as usable bank questions.
    first_version_id := public.save_assessment_question_draft(
        null, null, candidate_one, 8, 'MULTIPLE_CHOICE', 'REMEMBER',
        1, 5, 'FREE-IT-001', null, null, 'AI', 'AI_PROPOSED',
        jsonb_build_object('idempotency_key', 'free-it-ai-001')
    );

    select question_id into question_id_value
    from public.assessment_question_versions
    where question_version_id = first_version_id;

    if not exists (
        select 1
        from public.assessment_question_versions
        where question_version_id = first_version_id
          and review_status = 'APPROVED'
          and locked_at is not null
    ) then
        raise exception 'ASSERTION_FAILED: AI question is not immediately usable';
    end if;

    if not exists (
        select 1 from public.assessment_question_items
        where question_id = question_id_value
          and lifecycle_status = 'ACTIVE'
          and current_version_number = 1
    ) then
        raise exception 'ASSERTION_FAILED: new question is not ACTIVE/current version 1';
    end if;

    select count(*) into option_count
    from public.assessment_question_options
    where question_version_id = first_version_id;
    if option_count <> 4 then
        raise exception 'ASSERTION_FAILED: expected four options, got %', option_count;
    end if;

    select count(*) into review_count
    from public.assessment_question_reviews
    where question_version_id = first_version_id;
    if review_count <> 0 then
        raise exception 'ASSERTION_FAILED: save unexpectedly created a teacher approval record';
    end if;

    -- Repeated AI request with the same idempotency key must not duplicate the question.
    retry_version_id := public.save_assessment_question_draft(
        null, null, candidate_two, 8, 'MULTIPLE_CHOICE', 'UNDERSTAND',
        1, 5, 'FREE-IT-001', null, null, 'AI', 'AI_PROPOSED',
        jsonb_build_object('idempotency_key', 'free-it-ai-001')
    );
    if retry_version_id <> first_version_id then
        raise exception 'ASSERTION_FAILED: idempotent retry created another version';
    end if;

    -- Item identity, lifecycle and current-version pointer can only be written by the save RPC.
    if has_table_privilege('authenticated', 'public.assessment_question_items', 'INSERT')
       or has_table_privilege('authenticated', 'public.assessment_question_items', 'UPDATE')
       or has_table_privilege('authenticated', 'public.assessment_question_items', 'DELETE') then
        raise exception 'ASSERTION_FAILED: authenticated direct item write privilege remains';
    end if;

    blocked := false;
    begin
        insert into public.assessment_question_items (
            question_code, owner_user_id, subject_code, education_level,
            grade_level, current_version_number, lifecycle_status, metadata
        ) values (
            'UNAUTH-ITEM-INSERT', owner_id, 'MATH', 'THCS', 8, 0, 'ACTIVE', '{}'::jsonb
        );
    exception when others then
        blocked := true;
    end;
    if not blocked then
        raise exception 'ASSERTION_FAILED: direct item INSERT unexpectedly succeeded';
    end if;

    blocked := false;
    begin
        update public.assessment_question_items
        set current_version_number = 999, lifecycle_status = 'RETIRED'
        where question_id = question_id_value;
    exception when others then
        blocked := true;
    end;
    if not blocked then
        raise exception 'ASSERTION_FAILED: direct item mutation unexpectedly succeeded';
    end if;

    -- Authenticated clients cannot mutate historical version rows directly.
    blocked := false;
    begin
        update public.assessment_question_versions
        set prompt_text = 'Unauthorized direct mutation'
        where question_version_id = first_version_id;
    exception when others then
        blocked := true;
    end;
    if not blocked then
        raise exception 'ASSERTION_FAILED: direct version update unexpectedly succeeded';
    end if;

    -- Keep durable references to the original version, as exam/classroom
    -- records do. Appending a new version must not invalidate these references.
    -- Temporary reference ledgers model exam/classroom pointers. PostgreSQL
    -- does not allow a temporary table FK to target a permanent table, so the
    -- assertions below explicitly verify both the stored pointer and its target.
    create temporary table test_exam_question_refs (
        question_version_id uuid not null
    ) on commit drop;
    create temporary table test_classroom_question_refs (
        question_version_id uuid not null
    ) on commit drop;
    insert into test_exam_question_refs values (first_version_id);
    insert into test_classroom_question_refs values (first_version_id);

    -- Editing content must preserve an existing non-ACTIVE lifecycle state.
    perform public.test_set_question_lifecycle(question_id_value, 'DRAFT');

    -- Editing creates version 2; version 1 and its child rows remain unchanged.
    second_version_id := public.save_assessment_question_draft(
        question_id_value, first_version_id, candidate_two, 8, 'MULTIPLE_CHOICE',
        'UNDERSTAND', 1, 5, 'FREE-IT-001', null, null, 'HUMAN', 'DRAFT', '{}'::jsonb
    );

    select prompt_text into first_prompt
    from public.assessment_question_versions
    where question_version_id = first_version_id;
    if first_prompt <> 'Tính 2 + 3.' then
        raise exception 'ASSERTION_FAILED: historical version content changed';
    end if;

    select count(*) into version_count
    from public.assessment_question_versions
    where question_id = question_id_value;
    if version_count <> 2 then
        raise exception 'ASSERTION_FAILED: edit did not append exactly one version';
    end if;

    if not exists (
        select 1 from public.assessment_question_versions
        where question_version_id = second_version_id
          and question_id = question_id_value
          and version_number = 2
          and review_status = 'APPROVED'
          and locked_at is not null
    ) then
        raise exception 'ASSERTION_FAILED: edited version is not immediately usable version 2';
    end if;

    if not exists (
        select 1 from public.assessment_question_items
        where question_id = question_id_value
          and current_version_number = 2
          and lifecycle_status = 'DRAFT'
    ) then
        raise exception 'ASSERTION_FAILED: editing unexpectedly changed lifecycle status';
    end if;

    if (select count(*) from test_exam_question_refs where question_version_id = first_version_id) <> 1
       or (select count(*) from test_classroom_question_refs where question_version_id = first_version_id) <> 1
       or not exists (
           select 1 from public.assessment_question_versions
           where question_version_id = first_version_id
             and prompt_text = 'Tính 2 + 3.'
       ) then
        raise exception 'ASSERTION_FAILED: historical exam/classroom version reference was not preserved';
    end if;

    select count(*) into option_count
    from public.assessment_question_options
    where question_version_id = first_version_id;
    if option_count <> 4 then
        raise exception 'ASSERTION_FAILED: old version child rows were deleted';
    end if;

    select count(*) into review_count
    from public.assessment_question_reviews
    where question_version_id in (first_version_id, second_version_id);
    if review_count <> 0 then
        raise exception 'ASSERTION_FAILED: edit created teacher approval records';
    end if;

    -- Authenticated users cannot call the legacy in-place editor RPC.
    if has_function_privilege(
        'authenticated',
        'public.edit_owned_assessment_question_draft(uuid,jsonb)',
        'EXECUTE'
    ) then
        raise exception 'ASSERTION_FAILED: legacy in-place editor RPC is still executable';
    end if;

    -- Child components are append-only too; direct update/delete is blocked.
    blocked := false;
    begin
        update public.assessment_question_options
        set option_text = 'Unauthorized child mutation'
        where question_version_id = first_version_id and option_code = 'A';
    exception when others then
        blocked := true;
    end;
    if not blocked then
        raise exception 'ASSERTION_FAILED: direct child update unexpectedly succeeded';
    end if;

    -- Direct deletion is also forbidden.
    blocked := false;
    begin
        delete from public.assessment_question_versions
        where question_version_id = first_version_id;
    exception when others then
        blocked := true;
    end;
    if not blocked then
        raise exception 'ASSERTION_FAILED: direct version deletion unexpectedly succeeded';
    end if;

    -- A caller-controlled transaction GUC must not grant direct write access.
    -- The save RPC sets this GUC internally, but authenticated table privileges
    -- must still prevent a client from inserting versions or child rows directly.
    perform set_config('app.assessment_question_version_write', 'on', true);

    if has_table_privilege(
        'authenticated', 'public.assessment_question_versions', 'INSERT'
    ) or has_table_privilege(
        'authenticated', 'public.assessment_question_options', 'INSERT'
    ) then
        raise exception 'ASSERTION_FAILED: authenticated direct INSERT privilege remains';
    end if;

    blocked := false;
    begin
        insert into public.assessment_question_versions (
            question_id, version_number, question_type_code,
            cognitive_level_code, prompt_text, default_score,
            origin_type, review_status, locked_at, created_by
        ) values (
            question_id_value, 99, 'MULTIPLE_CHOICE', 'REMEMBER',
            'Unauthorized direct version insert', 1,
            'HUMAN', 'APPROVED', now(), owner_id
        );
    exception when others then
        blocked := true;
    end;
    if not blocked then
        raise exception 'ASSERTION_FAILED: caller-set GUC bypassed version INSERT protection';
    end if;

    blocked := false;
    begin
        insert into public.assessment_question_options (
            question_version_id, option_code, option_text,
            sequence_number, is_correct
        ) values (
            first_version_id, 'Z', 'Unauthorized direct child insert', 5, false
        );
    exception when others then
        blocked := true;
    end;
    if not blocked then
        raise exception 'ASSERTION_FAILED: caller-set GUC bypassed child INSERT protection';
    end if;

    -- Stale source versions must be rejected.
    blocked := false;
    begin
        perform public.save_assessment_question_draft(
            question_id_value, first_version_id, candidate_two, 8, 'MULTIPLE_CHOICE',
            'UNDERSTAND', 1, 5, 'FREE-IT-001', null, null, 'HUMAN', 'DRAFT', '{}'::jsonb
        );
    exception when others then
        if sqlerrm like '%STALE_QUESTION_VERSION%' then
            blocked := true;
        else
            raise;
        end if;
    end;
    if not blocked then
        raise exception 'ASSERTION_FAILED: stale source version was accepted';
    end if;

    -- A different teacher cannot edit another owner's question.
    perform set_config('request.jwt.claim.sub', other_user_id::text, true);
    -- RLS must hide another teacher's version and answer/child content.
    select count(*) into version_count
    from public.assessment_question_versions
    where question_version_id = first_version_id;
    if version_count <> 0 then
        raise exception 'ASSERTION_FAILED: non-owner can read another teacher version';
    end if;

    select count(*) into option_count
    from public.assessment_question_options
    where question_version_id = first_version_id;
    if option_count <> 0 then
        raise exception 'ASSERTION_FAILED: non-owner can read another teacher options';
    end if;

    select count(*) into review_count
    from public.assessment_question_answers
    where question_version_id = first_version_id;
    if review_count <> 0 then
        raise exception 'ASSERTION_FAILED: non-owner can read another teacher answer';
    end if;

    blocked := false;
    begin
        perform public.save_assessment_question_draft(
            question_id_value, second_version_id, candidate_two, 8, 'MULTIPLE_CHOICE',
            'UNDERSTAND', 1, 5, 'FREE-IT-001', null, null, 'HUMAN', 'DRAFT', '{}'::jsonb
        );
    exception when others then
        if sqlerrm like '%OWNED_QUESTION_REQUIRED%' then
            blocked := true;
        else
            raise;
        end if;
    end;
    if not blocked then
        raise exception 'ASSERTION_FAILED: non-owner edited another teacher question';
    end if;
end
$tests$;

rollback;
