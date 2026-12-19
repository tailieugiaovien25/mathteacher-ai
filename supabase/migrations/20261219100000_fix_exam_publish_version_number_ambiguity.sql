-- Fix ambiguous PL/pgSQL variable/column reference in exam publication.
-- The original publication RPC used current_version_number for both a local
-- variable and assessment_exams.current_version_number, which fails at runtime.
begin;
create or replace function public.publish_assessment_exam(
 target_exam_version_id uuid,
 target_publication_channel text default 'INTERNAL',
 target_publication_note text default ''
)
returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
 current_exam_id uuid;
 approved_exam_version_number integer;
 current_owner_user_id uuid;
 current_status text;
 new_publication_id uuid;
begin
 select exam_version.exam_id, exam_version.version_number,
        exam.owner_user_id, exam_version.assembly_status
 into current_exam_id, approved_exam_version_number,
      current_owner_user_id, current_status
 from public.assessment_exam_versions exam_version
 join public.assessment_exams exam on exam.exam_id = exam_version.exam_id
 where exam_version.exam_version_id = target_exam_version_id
 for update of exam_version, exam;

 if current_exam_id is null then
  raise exception 'Assessment exam version does not exist.';
 end if;
 if current_owner_user_id is distinct from (select auth.uid()) then
  raise exception 'Only the exam owner may publish it.';
 end if;
 if current_status is distinct from 'APPROVED' then
  raise exception 'Only an approved exam may be published.';
 end if;
 if not exists (
  select 1 from public.assessment_exams exam
  where exam.exam_id = current_exam_id
    and exam.current_version_number = approved_exam_version_number
 ) then
  raise exception 'Only the current approved exam version may be published.';
 end if;
 if target_publication_channel not in ('INTERNAL','PRINT','DIGITAL','EXPORT') then
  raise exception 'Unsupported assessment publication channel.';
 end if;
 if not public.assessment_exam_content_is_publishable(target_exam_version_id) then
  raise exception 'Assessment exam content is no longer publishable.';
 end if;

 insert into public.assessment_exam_publications(
  exam_version_id,published_by,publication_channel,publication_note
 ) values (
  target_exam_version_id,(select auth.uid()),target_publication_channel,
  coalesce(target_publication_note,'')
 ) returning publication_id into new_publication_id;

 update public.assessment_exam_versions
 set assembly_status='PUBLISHED',locked_at=coalesce(locked_at,now()),updated_at=now()
 where exam_version_id=target_exam_version_id;

 return new_publication_id;
end;
$$;
revoke all on function public.publish_assessment_exam(uuid,text,text) from public;
grant execute on function public.publish_assessment_exam(uuid,text,text) to authenticated;
commit;
