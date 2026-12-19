from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MIGRATION = (
    ROOT
    / "supabase"
    / "migrations"
    / "20261219090000_assessment_question_immutable_save_no_approval.sql"
)
QUESTION_STUDIO = ROOT / "src" / "portal_v2" / "ui" / "question_studio_streamlit.py"
CONTENT_EDITOR = ROOT / "src" / "portal_v2" / "ui" / "assessment_content_question_streamlit.py"
AI_DRAFTS = ROOT / "src" / "portal_v2" / "ui" / "assessment_ai_question_drafts_streamlit.py"


def test_save_rpc_appends_versions_and_never_edits_old_version_rows():
    sql = MIGRATION.read_text(encoding="utf-8")
    rpc = sql.split("create or replace function public.save_assessment_question_draft(", 1)[1].split("$$;", 1)[0]
    assert "source_version.version_number + 1" in rpc
    assert "question_version_id_value := null" in rpc
    assert "update public.assessment_question_versions" not in rpc
    assert "delete from public.assessment_question_" not in rpc
    assert "current_version_number = version_number_value" in rpc


def test_ai_and_teacher_questions_are_immediately_usable_without_approval():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "version_status_value := 'APPROVED';" in sql
    assert "review_status = 'APPROVED'" in sql
    assert "confirm_assessment_question_version" not in sql
    assert "submit_assessment_question_for_review" in sql
    assert "edit_owned_assessment_question_draft(uuid,jsonb)" in sql


def test_question_versions_and_children_are_append_only():
    sql = MIGRATION.read_text(encoding="utf-8")
    assert "ASSESSMENT_QUESTION_VERSION_IMMUTABLE" in sql
    assert "ASSESSMENT_QUESTION_COMPONENTS_IMMUTABLE" in sql
    assert "revoke insert, update, delete on table public.assessment_question_versions" in sql
    assert "assessment_question_competency_links" in sql


def test_all_question_authoring_surfaces_use_the_save_rpc():
    for path in (QUESTION_STUDIO, CONTENT_EDITOR):
        source = path.read_text(encoding="utf-8")
        assert 'rpc("save_assessment_question_draft"' in source
    ai_source = AI_DRAFTS.read_text(encoding="utf-8")
    assert "render_question_editor(" in ai_source


def test_question_studio_explains_version_history_not_in_place_overwrite():
    source = QUESTION_STUDIO.read_text(encoding="utf-8")
    assert "tạo phiên bản mới" in source
    assert "ghi đè câu hiện tại" not in source



def test_versioned_edit_preserves_question_lifecycle_and_history_references():
    migration = MIGRATION.read_text(encoding="utf-8")
    assertions = (ROOT / "tests/integration/question_bank_save_assertions.sql").read_text(
        encoding="utf-8"
    )
    update_block = migration.split(
        "-- Publish the new current pointer only after every component and link exists.",
        1,
    )[1].split("return question_version_id_value;", 1)[0]

    assert "lifecycle_status = 'ACTIVE'" not in update_block
    assert "current_version_number = version_number_value" in update_block
    assert "test_set_question_lifecycle(question_id_value, 'DRAFT')" in assertions
    assert "lifecycle_status = 'DRAFT'" in assertions
    assert "test_exam_question_refs" in assertions
    assert "test_classroom_question_refs" in assertions
    assert "historical exam/classroom version reference was not preserved" in assertions
