-- End-to-end exam publication + immutable snapshot test. Disposable PostgreSQL only.
begin;
create temporary table test_ids(key text primary key, value uuid not null) on commit drop;
grant all on test_ids to authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);

-- One grade-6 learning requirement anchors the single blueprint cell.
insert into public.assessment_learning_requirements(
 requirement_code,program_code,topic_code,grade_level,requirement_text,status
) values (
 'IT-REQ-M6-SH-001','MOET-GDPT2018-MATH-THCS','M6-SH',6,
 'Thực hiện phép tính số tự nhiên trong tập hợp số tự nhiên.','ACTIVE'
);

-- A minimal but fully valid assessment profile: one MCQ, one response, one point.
insert into public.assessment_profiles(
 profile_code,profile_name,program_code,assessment_type_code,subject_code,
 education_level,grade_min,grade_max,total_score,duration_minutes,version_number,status
) values (
 'IT-EXAM-SNAPSHOT-PROFILE','Integration test one-question profile',
 'MOET-GDPT2018-MATH-THCS','MIDTERM','MATH','THCS',6,6,1.00,15,1,'ACTIVE'
);
insert into public.assessment_profile_sections(
 profile_code,section_code,section_name,question_type_code,sequence_number,
 question_count,response_count,section_score,score_per_response,instructions
) values (
 'IT-EXAM-SNAPSHOT-PROFILE','MCQ-1','One multiple-choice question',
 'MULTIPLE_CHOICE',1,1,1,1.00,1.00,'Choose one answer.'
);

-- Save the initial question through the same RPC used by the application.
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
insert into test_ids(key,value)
select 'question_version_1', public.save_assessment_question_draft(
 null,null,
 jsonb_build_object(
  'prompt_text','Tính 2 + 3.',
  'solution_text','Ta có 2 + 3 = 5.',
  'answer',jsonb_build_object('exact_answer_text','B'),
  'options',jsonb_build_array(
   jsonb_build_object('option_code','A','option_text','4','is_correct',false),
   jsonb_build_object('option_code','B','option_text','5','is_correct',true),
   jsonb_build_object('option_code','C','option_text','6','is_correct',false),
   jsonb_build_object('option_code','D','option_text','7','is_correct',false)
  )
 ),6,'MULTIPLE_CHOICE','KNOW',1.00,2,'IT-EXAM-SNAPSHOT-Q1',
 'IT-REQ-M6-SH-001',null,'HUMAN','DRAFT',
 jsonb_build_object('idempotency_key','exam-snapshot-it-q1-v1')
);
reset role;

-- Blueprint owner and version. Seed the approved/locked blueprint fixture as
-- an administrator-equivalent database fixture; the exam lifecycle itself is
-- exercised through its real submit/review/publish RPCs below.
insert into public.assessment_blueprints(
 blueprint_code,owner_user_id,subject_code,education_level,grade_level,
 current_version_number,lifecycle_status
) values (
 'IT-EXAM-SNAPSHOT-BP','10000000-0000-4000-8000-000000000001',
 'MATH','THCS',6,1,'ACTIVE'
) returning blueprint_id;
insert into test_ids(key,value)
select 'blueprint_id',blueprint_id from public.assessment_blueprints
where blueprint_code='IT-EXAM-SNAPSHOT-BP';
insert into public.assessment_blueprint_versions(
 blueprint_id,version_number,profile_code,blueprint_name,academic_year,
 semester_number,total_score,duration_minutes,origin_type,review_status,
 locked_at,created_by
) values (
 (select value from test_ids where key='blueprint_id'),1,
 'IT-EXAM-SNAPSHOT-PROFILE','One-question snapshot blueprint','2026-2027',
 1,1.00,15,'HUMAN','APPROVED',now(),
 '10000000-0000-4000-8000-000000000001'
) returning blueprint_version_id;
insert into test_ids(key,value)
select 'blueprint_version_id',blueprint_version_id
from public.assessment_blueprint_versions
where blueprint_id=(select value from test_ids where key='blueprint_id');
insert into public.assessment_blueprint_cells(
 blueprint_version_id,profile_code,section_code,topic_code,
 cognitive_level_code,question_type_code,question_count,response_count,
 target_score,sequence_number
) values (
 (select value from test_ids where key='blueprint_version_id'),
 'IT-EXAM-SNAPSHOT-PROFILE','MCQ-1','M6-SH','KNOW',
 'MULTIPLE_CHOICE',1,1,1.00,1
);
insert into public.assessment_blueprint_requirement_links(
 blueprint_version_id,requirement_code,coverage_role,target_question_count,target_score
) values (
 (select value from test_ids where key='blueprint_version_id'),
 'IT-REQ-M6-SH-001','PRIMARY',1,1.00
);

-- Create exam version and its one aligned question.
insert into public.assessment_exams(
 exam_code,owner_user_id,subject_code,education_level,grade_level
) values (
 'IT-EXAM-SNAPSHOT-001','10000000-0000-4000-8000-000000000001',
 'MATH','THCS',6
) returning exam_id;
insert into test_ids(key,value)
select 'exam_id',exam_id from public.assessment_exams
where exam_code='IT-EXAM-SNAPSHOT-001';
insert into public.assessment_exam_versions(
 exam_id,version_number,blueprint_version_id,exam_title,exam_code_label,
 academic_year,semester_number,total_score,duration_minutes,origin_type,created_by
) values (
 (select value from test_ids where key='exam_id'),1,
 (select value from test_ids where key='blueprint_version_id'),
 'Integration test immutable snapshot','IT-EXAM-SNAPSHOT-001',
 '2026-2027',1,1.00,15,'HUMAN',
 '10000000-0000-4000-8000-000000000001'
) returning exam_version_id;
insert into test_ids(key,value)
select 'exam_version_id',exam_version_id from public.assessment_exam_versions
where exam_id=(select value from test_ids where key='exam_id');
insert into public.assessment_exam_questions(
 exam_version_id,blueprint_cell_id,question_version_id,display_number,assigned_score
) values (
 (select value from test_ids where key='exam_version_id'),
 (select blueprint_cell_id from public.assessment_blueprint_cells
  where blueprint_version_id=(select value from test_ids where key='blueprint_version_id')),
 (select value from test_ids where key='question_version_1'),1,1.00
);

-- Use the real exam assembly, submission, admin review and publication functions.
select public.mark_assessment_exam_assembled((select value from test_ids where key='exam_version_id'));
select public.submit_assessment_exam_for_review((select value from test_ids where key='exam_version_id'));
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000002',true);
insert into public.assessment_exam_reviews(
 exam_version_id,reviewer_user_id,decision,review_note
) values (
 (select value from test_ids where key='exam_version_id'),
 '10000000-0000-4000-8000-000000000002','APPROVED',
 'Automated isolated integration fixture.'
);
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
insert into test_ids(key,value)
select 'publication_id',public.publish_assessment_exam(
 (select value from test_ids where key='exam_version_id'),'INTERNAL',
 'Automated immutable snapshot integration test.'
);

-- Publication trigger must have captured a complete snapshot and a valid SHA-256.
insert into test_ids(key,value)
select 'snapshot_id',snapshot_id from public.assessment_exam_snapshots
where publication_id=(select value from test_ids where key='publication_id');
do $assert_snapshot$
declare
 snap public.assessment_exam_snapshots%rowtype;
 qv uuid := (select value from test_ids where key='question_version_1');
 sid uuid := (select value from test_ids where key='snapshot_id');
 blocked boolean := false;
begin
 select * into snap from public.assessment_exam_snapshots where snapshot_id=sid;
 if snap.snapshot_id is null then raise exception 'ASSERTION_FAILED: publication did not capture snapshot'; end if;
 if snap.snapshot_hash !~ '^[0-9a-f]{64}$' then raise exception 'ASSERTION_FAILED: malformed SHA-256'; end if;
 if not public.assessment_exam_snapshot_hash_matches(sid) then
  raise exception 'ASSERTION_FAILED: stored snapshot hash does not match document';
 end if;
 if snap.snapshot_document #>> '{questions,0,question_version_id}' <> qv::text then
  raise exception 'ASSERTION_FAILED: snapshot does not contain original question version';
 end if;
 if snap.snapshot_document #>> '{questions,0,prompt_text}' <> 'Tính 2 + 3.' then
  raise exception 'ASSERTION_FAILED: snapshot question content mismatch';
 end if;
 begin
  update public.assessment_exam_snapshots set snapshot_document='{}'::jsonb where snapshot_id=sid;
 exception when others then blocked := true;
 end;
 if not blocked then raise exception 'ASSERTION_FAILED: snapshot UPDATE was allowed'; end if;
 blocked := false;
 begin
  delete from public.assessment_exam_snapshots where snapshot_id=sid;
 exception when others then blocked := true;
 end;
 if not blocked then raise exception 'ASSERTION_FAILED: snapshot DELETE was allowed'; end if;
end
$assert_snapshot$;

-- Save a new immutable question version after publication. The snapshot must
-- retain version 1 and its original prompt, while the bank advances to version 2.
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
insert into test_ids(key,value)
select 'question_version_2',public.save_assessment_question_draft(
 (select question_id from public.assessment_question_versions
  where question_version_id=(select value from test_ids where key='question_version_1')),
 (select value from test_ids where key='question_version_1'),
 jsonb_build_object(
  'prompt_text','Tính 7 + 8.',
  'solution_text','Ta có 7 + 8 = 15.',
  'answer',jsonb_build_object('exact_answer_text','B'),
  'options',jsonb_build_array(
   jsonb_build_object('option_code','A','option_text','14','is_correct',false),
   jsonb_build_object('option_code','B','option_text','15','is_correct',true),
   jsonb_build_object('option_code','C','option_text','16','is_correct',false),
   jsonb_build_object('option_code','D','option_text','17','is_correct',false)
  )
 ),6,'MULTIPLE_CHOICE','KNOW',1.00,2,'IT-EXAM-SNAPSHOT-Q1',
 'IT-REQ-M6-SH-001',null,'HUMAN','DRAFT','{}'::jsonb
);
reset role;
do $assert_version_retention$
declare
 qid uuid := (select value from test_ids where key='question_version_1');
 qv2 uuid := (select value from test_ids where key='question_version_2');
 sid uuid := (select value from test_ids where key='snapshot_id');
 doc jsonb;
 current_no integer;
begin
 select snapshot_document into doc from public.assessment_exam_snapshots where snapshot_id=sid;
 select current_version_number into current_no
 from public.assessment_question_items
 where question_id=(select question_id from public.assessment_question_versions where question_version_id=qid);
 if current_no <> 2 then raise exception 'ASSERTION_FAILED: question bank did not advance to version 2'; end if;
 if not exists(select 1 from public.assessment_question_versions where question_version_id=qid and version_number=1 and prompt_text='Tính 2 + 3.') then
  raise exception 'ASSERTION_FAILED: original version 1 changed or disappeared';
 end if;
 if not exists(select 1 from public.assessment_question_versions where question_version_id=qv2 and version_number=2 and prompt_text='Tính 7 + 8.') then
  raise exception 'ASSERTION_FAILED: version 2 was not appended';
 end if;
 if doc #>> '{questions,0,question_version_id}' <> qid::text
    or doc #>> '{questions,0,prompt_text}' <> 'Tính 2 + 3.' then
  raise exception 'ASSERTION_FAILED: published snapshot changed after question edit';
 end if;
 if not public.assessment_exam_snapshot_hash_matches(sid) then
  raise exception 'ASSERTION_FAILED: snapshot hash changed after question edit';
 end if;
end
$assert_version_retention$;
rollback;
