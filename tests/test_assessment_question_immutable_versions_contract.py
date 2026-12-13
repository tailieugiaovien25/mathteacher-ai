from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = (
    ROOT
    / "supabase"
    / "migrations"
    / "20261213090000_assessment_question_immutable_versions.sql"
)
QUESTION_STUDIO = ROOT / "src" / "portal_v2" / "ui" / "question_studio_streamlit.py"
CLASSROOM = ROOT / "src" / "portal_v2" / "ui" / "teacher_classroom_streamlit.py"


def test_question_edits_create_a_new_immutable_version():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "version_number_value := source_version.version_number + 1;" in sql
    assert "version_status_value := target_initial_status;" in sql
    assert "delete from public.assessment_question_options" not in sql
    assert "delete from public.assessment_question_statements" not in sql
    assert "set question_type_code = target_question_type_code" not in sql
    assert "idempotent_status" not in sql
    assert sql.count("$phase85e$") == 10

    # The current pointer must move once, after all question components and links.
    assert sql.count("current_version_number = version_number_value") == 1
    pointer = sql.index("current_version_number = version_number_value")
    last_child_insert = sql.rindex(
        "insert into public.assessment_question_competency_links"
    )
    assert pointer > last_child_insert


def test_ai_questions_remain_proposed_until_explicit_teacher_confirmation():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "target_origin_type = 'AI' and target_initial_status <> 'AI_PROPOSED'" in sql
    assert "when target_origin_type = 'AI' then 'AI_PROPOSED'" in sql
    assert "confirm_assessment_question_version" in sql
    assert "review_status = 'APPROVED'" in sql
    assert "insert into public.assessment_question_reviews" in sql
    assert "reviewer_user_id, decision" in sql
    assert "select auth.uid()" in sql
    assert "item.owner_user_id = current_user_id" in sql


def test_existing_teacher_approval_records_are_preserved():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "and not exists (" in sql
    assert "review.decision = 'APPROVED'" in sql
    assert "review.reviewer_user_id is not null" in sql
    assert "and version.review_status = 'APPROVED'" in sql


def test_question_versions_and_components_are_not_mutable_by_clients():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "ASSESSMENT_QUESTION_VERSION_IMMUTABLE" in sql
    assert "ASSESSMENT_QUESTION_COMPONENTS_IMMUTABLE" in sql
    assert "revoke insert, update, delete on table public.assessment_question_versions from authenticated" in sql
    assert "revoke insert, update, delete on table" in sql


def test_unconfirmed_questions_are_not_available_in_classroom():
    source = CLASSROOM.read_text(encoding="utf-8")
    assert "version.get(\"review_status\") == \"APPROVED\"" in source
    assert "review_status" in source


def test_question_studio_exposes_teacher_confirmation_action():
    source = QUESTION_STUDIO.read_text(encoding="utf-8")
    assert "confirm_assessment_question_version" in source
    assert "Giáo viên xác nhận câu AI" in source
    assert "status_label in {\"AI_PROPOSED\", \"DRAFT\"}" in source
