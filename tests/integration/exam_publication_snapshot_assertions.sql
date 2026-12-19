-- End-to-end exam publication and immutable snapshot test.
-- Runs only against the disposable PostgreSQL service created by CI.
begin;
create temporary table test_ids (
  question_id uuid,
  question_version_1 uuid,
  question_version_2 uuid,
  blueprint_id uuid,
  blueprint_version_id uuid,
  blueprint_cell_id uuid,
  exam_id uuid,
  exam_version_id uuid,
  publication_id uuid,
  snapshot_id uuid
);
grant all on test_ids to authenticated;

-- The save RPC requires an active primary learning requirement.
insert into public.assessment_learning_requirements(
 requirement_code,program_code,topic_code,grade_level,requirement_text,status
) values (
 'EXAM-SNAPSHOT-REQ-001','MOET-GDPT2018-MATH-THCS','M6-SH',6,
 'Thực hiện phép cộng số tự nhiên.','ACTIVE'
);

-- Save the first question through the production RPC as its owner.
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
do $question$
declare v uuid; q uuid;
begin
  v := public.save_assessment_question_draft(
    null, null,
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
    ),
    6,'MULTIPLE_CHOICE','KNOW',1,5,'EXAM-SNAPSHOT-IT-001',
    'EXAM-SNAPSHOT-REQ-001',null,'AI','AI_PROPOSED',
    jsonb_build_object('idempotency_key','exam-snapshot-it-question')
  );
  select question_id into q from public.assessment_question_versions where question_version_id=v;
  insert into test_ids(question_id,question_version_1) values(q,v);
end
$question$;
reset role;

-- Seed a one-cell blueprint in the isolated database. APPROVED/locked is
-- compatibility metadata required by the existing exam assembly contract.
insert into public.assessment_profiles(
 profile_code,profile_name,program_code,assessment_type_code,subject_code,
 education_level,grade_min,grade_max,total_score,duration_minutes,version_number,status
) values (
 'EXAM-SNAPSHOT-IT-PROFILE','Isolated exam snapshot profile',
 'MOET-GDPT2018-MATH-THCS','FINAL','MATH','THCS',6,6,1,10,1,'ACTIVE'
);
insert into public.assessment_profile_sections(
 profile_code,section_code,section_name,question_type_code,sequence_number,
 question_count,response_count,section_score,score_per_response,instructions
) values (
 'EXAM-SNAPSHOT-IT-PROFILE','MCQ','Multiple choice','MULTIPLE_CHOICE',
 1,1,1,1,1,'Choose one answer.'
);
insert into public.assessment_blueprints(
 blueprint_code,owner_user_id,subject_code,education_level,grade_level,
 current_version_number,lifecycle_status
) values (
 'EXAM-SNAPSHOT-IT-BP','10000000-0000-4000-8000-000000000001',
 'MATH','THCS',6,1,'ACTIVE'
) returning blueprint_id;
update test_ids set blueprint_id = (
 select blueprint_id from public.assessment_blueprints where blueprint_code='EXAM-SNAPSHOT-IT-BP'
);
insert into public.assessment_blueprint_versions(
 blueprint_id,version_number,profile_code,blueprint_name,total_score,
 duration_minutes,origin_type,review_status,locked_at,created_by
)
select blueprint_id,1,'EXAM-SNAPSHOT-IT-PROFILE','Snapshot integration blueprint',
 1,10,'HUMAN','APPROVED',now(),'10000000-0000-4000-8000-000000000001'
from test_ids returning blueprint_version_id;
update test_ids set blueprint_version_id=(
 select blueprint_version_id from public.assessment_blueprint_versions
 where blueprint_id=(select blueprint_id from test_ids) and version_number=1
);
insert into public.assessment_blueprint_cells(
 blueprint_version_id,profile_code,section_code,topic_code,cognitive_level_code,
 question_type_code,question_count,response_count,target_score,sequence_number
)
select blueprint_version_id,'EXAM-SNAPSHOT-IT-PROFILE','MCQ','M6-SH','KNOW',
 'MULTIPLE_CHOICE',1,1,1,1 from test_ids;
update test_ids set blueprint_cell_id=(
 select blueprint_cell_id from public.assessment_blueprint_cells
 where blueprint_version_id=(select blueprint_version_id from test_ids)
);
insert into public.assessment_blueprint_requirement_links(
 blueprint_version_id,requirement_code,coverage_role,target_question_count,target_score
)
select blueprint_version_id,'EXAM-SNAPSHOT-REQ-001','PRIMARY',1,1 from test_ids;

-- Create exam/version and assemble as the owning teacher.
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
insert into public.assessment_exams(
 exam_code,owner_user_id,subject_code,education_level,grade_level
) values (
 'EXAM-SNAPSHOT-IT-001','10000000-0000-4000-8000-000000000001','MATH','THCS',6
);
update test_ids set exam_id=(
 select exam_id from public.assessment_exams where exam_code='EXAM-SNAPSHOT-IT-001'
);
insert into public.assessment_exam_versions(
 exam_id,version_number,blueprint_version_id,exam_title,total_score,
 duration_minutes,origin_type,assembly_status,created_by
)
select exam_id,1,blueprint_version_id,'Snapshot integration exam',1,10,
 'HUMAN','DRAFT','10000000-0000-4000-8000-000000000001' from test_ids;
update test_ids set exam_version_id=(
 select exam_version_id from public.assessment_exam_versions
 where exam_id=(select exam_id from test_ids) and version_number=1
);
insert into public.assessment_exam_questions(
 exam_version_id,blueprint_cell_id,question_version_id,display_number,assigned_score
)
select exam_version_id,blueprint_cell_id,question_version_1,1,1 from test_ids;
select public.mark_assessment_exam_assembled(exam_version_id) from test_ids;
select public.submit_assessment_exam_for_review(exam_version_id) from test_ids;
reset role;

-- The admin review trigger is exercised using the independent admin identity.
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000002',true);
insert into public.assessment_exam_reviews(exam_version_id,reviewer_user_id,decision,review_note)
select exam_version_id,'10000000-0000-4000-8000-000000000002','APPROVED',
 'Isolated integration test review.' from test_ids;
reset role;

-- Publish through the real owner-facing RPC; the publication trigger creates snapshot.
set local role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-4000-8000-000000000001',true);
do $publish$
declare p uuid; s uuid;
begin
 select public.publish_assessment_exam(exam_version_id,'INTERNAL','snapshot integration test')
 into p from test_ids;
 select snapshot_id into s from public.assessment_exam_snapshots where publication_id=p;
 if s is null then raise exception 'ASSERTION_FAILED: publication did not create snapshot'; end if;
 update test_ids set publication_id=p,snapshot_id=s;
 if not public.assessment_exam_snapshot_hash_matches(s) then
   raise exception 'ASSERTION_FAILED: SHA-256 verification failed immediately after publication';
 end if;
 if not exists (
   select 1 from public.assessment_exam_snapshots snap
   join test_ids ids on ids.snapshot_id=snap.snapshot_id
   where snap.snapshot_document #>> '{questions,0,question_version_id}' = ids.question_version_1::text
     and snap.snapshot_document #>> '{questions,0,prompt_text}' = 'Tính 2 + 3.'
 ) then raise exception 'ASSERTION_FAILED: snapshot does not preserve original question version/content'; end if;
end
$publish$;

-- Appending a new immutable question version must not rewrite the published snapshot.
do $edit$
declare v2 uuid; q uuid; old_snapshot jsonb; old_hash text;
begin
 q := (select question_id from test_ids);
 select snapshot_document,snapshot_hash into old_snapshot,old_hash
 from public.assessment_exam_snapshots where snapshot_id=(select snapshot_id from test_ids);
 v2 := public.save_assessment_question_draft(
   q,(select question_version_1 from test_ids),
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
   ),
   6,'MULTIPLE_CHOICE','KNOW',1,5,'EXAM-SNAPSHOT-IT-001',
   'EXAM-SNAPSHOT-REQ-001',null,'HUMAN','DRAFT','{}'::jsonb
 );
 update test_ids set question_version_2=v2;
 if not exists (
   select 1 from public.assessment_question_versions
   where question_version_id=v2 and version_number=2 and prompt_text='Tính 7 + 8.'
 ) then raise exception 'ASSERTION_FAILED: second immutable question version missing'; end if;
 if not exists (
   select 1 from public.assessment_exam_snapshots snap
   where snap.snapshot_id=(select snapshot_id from test_ids)
     and snap.snapshot_document #>> '{questions,0,question_version_id}' =
         (select question_version_1::text from test_ids)
     and snap.snapshot_document #>> '{questions,0,prompt_text}'='Tính 2 + 3.'
     and snap.snapshot_hash=old_hash
 ) then raise exception 'ASSERTION_FAILED: published snapshot changed after question edit'; end if;
 if not public.assessment_exam_snapshot_hash_matches((select snapshot_id from test_ids)) then
   raise exception 'ASSERTION_FAILED: snapshot hash failed after question edit';
 end if;
end
$edit$;

-- Direct snapshot mutation is blocked (by privilege and immutable trigger).
do $immutable$
declare blocked boolean:=false;
begin
 begin
   update public.assessment_exam_snapshots set snapshot_document='{}'::jsonb
   where snapshot_id=(select snapshot_id from test_ids);
 exception when others then blocked:=true;
 end;
 if not blocked then raise exception 'ASSERTION_FAILED: snapshot UPDATE unexpectedly succeeded'; end if;
 blocked:=false;
 begin
   delete from public.assessment_exam_snapshots
   where snapshot_id=(select snapshot_id from test_ids);
 exception when others then blocked:=true;
 end;
 if not blocked then raise exception 'ASSERTION_FAILED: snapshot DELETE unexpectedly succeeded'; end if;
end
$immutable$;
reset role;
rollback;
