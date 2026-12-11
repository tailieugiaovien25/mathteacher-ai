"""Teacher workspace for canonical assessment blueprint authoring."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence
from uuid import UUID

from assessment_generation_v2.adapters import (
    SupabaseAssessmentCurriculumCatalog,
    SupabaseBlueprintRequirementLinkGateway,
)
from assessment_generation_v2.services.assessment_curriculum_query_service import (
    AssessmentCurriculumQueryService,
)
from assessment_generation_v2.services.blueprint_requirement_link_service import (
    BlueprintRequirementAssignment,
    BlueprintRequirementLinkService,
)
from assessment_generation_v2.services.canonical_assessment_selection_service import (
    CanonicalAssessmentSelectionService,
)
from assessment_generation_v2.services.assessment_matrix_cell_authoring import (
    AssessmentMatrixAuthoringError,
    AssessmentMatrixCell,
    AssessmentProfileSectionOption,
    CognitiveLevelOption,
    ProfileLevelAllocation,
    build_default_matrix_cell_rows,
    matrix_cell_rows_payload,
)
from assessment_generation_v2.services.assessment_blueprint_auto_specification import (
    AutoSpecificationError,
    propose_specification,
)


class AssessmentBlueprintAuthoringError(RuntimeError):
    """Raised when the authoring catalog violates its UI contract."""


@dataclass(frozen=True, slots=True)
class AssessmentProfileOption:
    profile_code: str
    profile_name: str
    program_code: str
    subject_code: str
    education_level: str
    grade_min: int
    grade_max: int
    total_score: Decimal
    duration_minutes: int

    @property
    def label(self) -> str:
        return (
            f"{self.profile_name} · {self.subject_code} · "
            f"Lớp {self.grade_min}–{self.grade_max}"
        )


@dataclass(frozen=True, slots=True)
class EditableBlueprintOption:
    blueprint_version_id: str
    blueprint_code: str
    blueprint_name: str
    profile_code: str
    subject_code: str
    grade_level: int
    review_status: str
    version_number: int
    total_score: Decimal
    setting_version_id: str | None
    academic_year: str
    semester_number: int | None
    duration_minutes: int

    @property
    def label(self) -> str:
        return (
            f"{self.blueprint_code} — {self.blueprint_name} "
            f"(Lớp {self.grade_level}, v{self.version_number})"
        )


@dataclass(frozen=True, slots=True)
class ApprovedExamSettingOption:
    setting_version_id: str
    setting_code: str
    setting_name: str
    profile_code: str
    subject_code: str
    grade_level: int
    academic_year: str
    semester_number: int | None
    duration_minutes: int
    total_score: Decimal

    @property
    def label(self) -> str:
        return (
            f"{self.setting_code} — {self.setting_name} "
            f"(Lớp {self.grade_level}, {self.academic_year})"
        )


def _data(response: object) -> object:
    if isinstance(response, Mapping):
        return response.get("data")
    return getattr(response, "data", None)


def _rows(response: object) -> list[dict[str, Any]]:
    data = _data(response)
    if data is None:
        return []
    if isinstance(data, Mapping):
        return [dict(data)]
    if not isinstance(data, list):
        raise AssessmentBlueprintAuthoringError(
            "Supabase không trả về danh sách hợp lệ."
        )
    if any(not isinstance(row, Mapping) for row in data):
        raise AssessmentBlueprintAuthoringError(
            "Danh sách chứa bản ghi không hợp lệ."
        )
    return [dict(row) for row in data]


def _text(value: object, field_name: str) -> str:
    normalized = str(value or "").strip()
    if not normalized:
        raise AssessmentBlueprintAuthoringError(
            f"Thiếu trường {field_name}."
        )
    return normalized


def _relation(value: object, field_name: str) -> dict[str, Any]:
    if isinstance(value, list):
        if len(value) != 1:
            raise AssessmentBlueprintAuthoringError(
                f"Quan hệ {field_name} phải có đúng một bản ghi."
            )
        value = value[0]
    if not isinstance(value, Mapping):
        raise AssessmentBlueprintAuthoringError(
            f"Quan hệ {field_name} không hợp lệ."
        )
    return dict(value)


class SupabaseAssessmentBlueprintAuthoringCatalog:
    """Read teacher drafts and create drafts only through governed RPCs."""

    CREATE_DRAFT_RPC = "create_assessment_blueprint_draft"
    REPLACE_CELLS_RPC = "replace_assessment_blueprint_cells"
    READY_RPC = "assessment_blueprint_ready_for_review"
    SUBMIT_RPC = "submit_assessment_blueprint_for_review"
    BIND_SETTING_RPC = "bind_assessment_setting_to_blueprint"

    def __init__(self, *, client: Any, user_id: str) -> None:
        self._client = client
        try:
            self._user_id = str(UUID(str(user_id).strip()))
        except ValueError as error:
            raise AssessmentBlueprintAuthoringError(
                "Tài khoản giáo viên không hợp lệ."
            ) from error

    def list_active_profiles(self) -> tuple[AssessmentProfileOption, ...]:
        response = (
            self._client.table("assessment_profiles")
            .select(
                "profile_code,profile_name,program_code,subject_code,"
                "education_level,grade_min,grade_max,total_score,"
                "duration_minutes,status"
            )
            .eq("status", "ACTIVE")
            .order("subject_code")
            .order("profile_code")
            .execute()
        )
        return tuple(
            AssessmentProfileOption(
                profile_code=_text(row.get("profile_code"), "profile_code"),
                profile_name=_text(row.get("profile_name"), "profile_name"),
                program_code=_text(row.get("program_code"), "program_code"),
                subject_code=_text(row.get("subject_code"), "subject_code"),
                education_level=_text(
                    row.get("education_level"),
                    "education_level",
                ),
                grade_min=int(row.get("grade_min", 0)),
                grade_max=int(row.get("grade_max", 0)),
                total_score=Decimal(str(row.get("total_score", 0))),
                duration_minutes=int(row.get("duration_minutes", 0)),
            )
            for row in _rows(response)
        )

    def list_editable_blueprints(
        self,
    ) -> tuple[EditableBlueprintOption, ...]:
        response = (
            self._client.table("assessment_blueprint_versions")
            .select(
                "blueprint_version_id,version_number,profile_code,"
                "blueprint_name,total_score,duration_minutes,academic_year,"
                "semester_number,review_status,locked_at,"
                "setting_version_id,"
                "assessment_blueprints!inner(blueprint_code,subject_code,"
                "grade_level,owner_user_id,lifecycle_status)"
            )
            .eq("assessment_blueprints.owner_user_id", self._user_id)
            .in_(
                "review_status",
                ("DRAFT", "AI_PROPOSED", "REVISION_REQUIRED"),
            )
            .is_("locked_at", "null")
            .order("created_at", desc=True)
            .execute()
        )
        result: list[EditableBlueprintOption] = []
        for row in _rows(response):
            blueprint = _relation(
                row.get("assessment_blueprints"),
                "assessment_blueprints",
            )
            if _text(blueprint.get("owner_user_id"), "owner_user_id") != (
                self._user_id
            ):
                raise PermissionError(
                    "Danh mục trả về ma trận của tài khoản khác."
                )
            result.append(
                EditableBlueprintOption(
                    blueprint_version_id=_text(
                        row.get("blueprint_version_id"),
                        "blueprint_version_id",
                    ),
                    blueprint_code=_text(
                        blueprint.get("blueprint_code"),
                        "blueprint_code",
                    ),
                    blueprint_name=_text(
                        row.get("blueprint_name"),
                        "blueprint_name",
                    ),
                    profile_code=_text(
                        row.get("profile_code"),
                        "profile_code",
                    ),
                    subject_code=_text(
                        blueprint.get("subject_code"),
                        "subject_code",
                    ),
                    grade_level=int(blueprint.get("grade_level", 0)),
                    review_status=_text(
                        row.get("review_status"),
                        "review_status",
                    ),
                    version_number=int(row.get("version_number", 0)),
                    total_score=Decimal(str(row.get("total_score", 0))),
                    setting_version_id=(
                        str(row.get("setting_version_id")).strip()
                        if row.get("setting_version_id")
                        else None
                    ),
                    academic_year=_text(
                        row.get("academic_year"), "academic_year"
                    ),
                    semester_number=(
                        int(row["semester_number"])
                        if row.get("semester_number") is not None
                        else None
                    ),
                    duration_minutes=int(row.get("duration_minutes", 0)),
                )
            )
        return tuple(result)

    def list_approved_settings(
        self,
    ) -> tuple[ApprovedExamSettingOption, ...]:
        response = (
            self._client.table("assessment_exam_setting_versions")
            .select(
                "setting_version_id,profile_code,subject_code,grade_level,"
                "academic_year,semester_number,duration_minutes,total_score,"
                "review_status,locked_at,assessment_exam_setting_sets!inner("
                "setting_code,setting_name,owner_user_id,visibility,"
                "lifecycle_status)"
            )
            .eq("review_status", "APPROVED")
            .not_.is_("locked_at", "null")
            .eq(
                "assessment_exam_setting_sets.lifecycle_status",
                "ACTIVE",
            )
            .order("created_at", desc=True)
            .execute()
        )
        options: list[ApprovedExamSettingOption] = []
        for row in _rows(response):
            setting_set = _relation(
                row.get("assessment_exam_setting_sets"),
                "assessment_exam_setting_sets",
            )
            owner_id = _text(setting_set.get("owner_user_id"), "owner_user_id")
            visibility = _text(setting_set.get("visibility"), "visibility")
            if owner_id != self._user_id and visibility != "SHARED":
                continue
            options.append(
                ApprovedExamSettingOption(
                    setting_version_id=_text(
                        row.get("setting_version_id"), "setting_version_id"
                    ),
                    setting_code=_text(
                        setting_set.get("setting_code"), "setting_code"
                    ),
                    setting_name=_text(
                        setting_set.get("setting_name"), "setting_name"
                    ),
                    profile_code=_text(row.get("profile_code"), "profile_code"),
                    subject_code=_text(row.get("subject_code"), "subject_code"),
                    grade_level=int(row.get("grade_level", 0)),
                    academic_year=_text(
                        row.get("academic_year"), "academic_year"
                    ),
                    semester_number=(
                        int(row["semester_number"])
                        if row.get("semester_number") is not None
                        else None
                    ),
                    duration_minutes=int(row.get("duration_minutes", 0)),
                    total_score=Decimal(str(row.get("total_score", 0))),
                )
            )
        return tuple(options)

    def bind_setting(
        self,
        *,
        blueprint_version_id: str,
        setting_version_id: str,
    ) -> None:
        self._client.rpc(
            self.BIND_SETTING_RPC,
            {
                "target_blueprint_version_id": blueprint_version_id,
                "target_setting_version_id": setting_version_id,
            },
        ).execute()

    def create_draft(
        self,
        *,
        profile: AssessmentProfileOption,
        grade_level: int,
        blueprint_code: str,
        blueprint_name: str,
        academic_year: str,
        semester_number: int | None,
    ) -> str:
        response = self._client.rpc(
            self.CREATE_DRAFT_RPC,
            {
                "target_profile_code": profile.profile_code,
                "target_grade_level": int(grade_level),
                "target_blueprint_code": blueprint_code,
                "target_blueprint_name": blueprint_name,
                "target_academic_year": academic_year,
                "target_semester_number": semester_number,
            },
        ).execute()
        rows = _rows(response)
        if len(rows) != 1:
            raise AssessmentBlueprintAuthoringError(
                "RPC tạo ma trận phải trả về đúng một phiên bản."
            )
        return _text(
            rows[0].get("blueprint_version_id"),
            "blueprint_version_id",
        )

    def list_requirement_links(
        self,
        *,
        blueprint_version_id: str,
    ) -> tuple[dict[str, Any], ...]:
        response = (
            self._client.table("assessment_blueprint_requirement_links")
            .select(
                "requirement_code,coverage_role,target_question_count,"
                "target_score,sequence_number,specification_note"
            )
            .eq("blueprint_version_id", blueprint_version_id)
            .order("sequence_number")
            .order("requirement_code")
            .execute()
        )
        return tuple(_rows(response))

    def approved_setting_requirement_codes(
        self, *, setting_version_id: str
    ) -> tuple[str, ...]:
        response = (
            self._client.table("assessment_exam_setting_versions")
            .select("requirement_codes,review_status,locked_at")
            .eq("setting_version_id", setting_version_id)
            .limit(1)
            .execute()
        )
        rows = _rows(response)
        if len(rows) != 1 or rows[0].get("review_status") != "APPROVED" or not rows[0].get("locked_at"):
            raise AssessmentBlueprintAuthoringError(
                "Không tìm thấy phiên bản thiết đặt đã duyệt và khóa."
            )
        codes = rows[0].get("requirement_codes")
        if not isinstance(codes, list) or not codes or any(not isinstance(code, str) for code in codes):
            raise AssessmentBlueprintAuthoringError(
                "Thiết đặt đã duyệt không có danh sách YCCĐ hợp lệ."
            )
        return tuple(dict.fromkeys(codes))

    def list_profile_sections(
        self,
        *,
        profile_code: str,
    ) -> tuple[AssessmentProfileSectionOption, ...]:
        response = (
            self._client.table("assessment_profile_sections")
            .select(
                "section_code,section_name,question_type_code,"
                "sequence_number,question_count,response_count,"
                "section_score"
            )
            .eq("profile_code", profile_code)
            .order("sequence_number")
            .execute()
        )
        return tuple(
            AssessmentProfileSectionOption(
                section_code=_text(
                    row.get("section_code"), "section_code"
                ),
                section_name=_text(
                    row.get("section_name"), "section_name"
                ),
                question_type_code=_text(
                    row.get("question_type_code"),
                    "question_type_code",
                ),
                sequence_number=int(row.get("sequence_number", 0)),
                question_count=int(row.get("question_count", 0)),
                response_count=int(row.get("response_count", 0)),
                section_score=Decimal(
                    str(row.get("section_score", 0))
                ),
            )
            for row in _rows(response)
        )

    def list_cognitive_levels(
        self,
    ) -> tuple[CognitiveLevelOption, ...]:
        response = (
            self._client.table("assessment_cognitive_levels")
            .select(
                "cognitive_level_code,cognitive_level_name,"
                "sequence_number"
            )
            .eq("status", "ACTIVE")
            .order("sequence_number")
            .execute()
        )
        return tuple(
            CognitiveLevelOption(
                cognitive_level_code=_text(
                    row.get("cognitive_level_code"),
                    "cognitive_level_code",
                ),
                cognitive_level_name=_text(
                    row.get("cognitive_level_name"),
                    "cognitive_level_name",
                ),
                sequence_number=int(row.get("sequence_number", 0)),
            )
            for row in _rows(response)
        )

    def list_profile_level_allocations(
        self,
        *,
        profile_code: str,
    ) -> tuple[ProfileLevelAllocation, ...]:
        response = (
            self._client.table("assessment_profile_level_allocations")
            .select(
                "cognitive_level_code,target_score,target_percentage"
            )
            .eq("profile_code", profile_code)
            .order("cognitive_level_code")
            .execute()
        )
        return tuple(
            ProfileLevelAllocation(
                cognitive_level_code=_text(
                    row.get("cognitive_level_code"),
                    "cognitive_level_code",
                ),
                target_score=Decimal(str(row.get("target_score", 0))),
                target_percentage=Decimal(
                    str(row.get("target_percentage", 0))
                ),
            )
            for row in _rows(response)
        )

    def list_cells(
        self,
        *,
        blueprint_version_id: str,
    ) -> tuple[dict[str, Any], ...]:
        response = (
            self._client.table("assessment_blueprint_cells")
            .select(
                "section_code,topic_code,cognitive_level_code,"
                "question_type_code,question_count,response_count,"
                "target_score,sequence_number,specification_note"
            )
            .eq("blueprint_version_id", blueprint_version_id)
            .order("sequence_number")
            .execute()
        )
        return tuple(_rows(response))

    def replace_cells(
        self,
        *,
        blueprint_version_id: str,
        cells: Sequence[Mapping[str, object]],
    ) -> tuple[dict[str, Any], ...]:
        response = self._client.rpc(
            self.REPLACE_CELLS_RPC,
            {
                "target_blueprint_version_id": blueprint_version_id,
                "target_cells": [dict(cell) for cell in cells],
            },
        ).execute()
        return tuple(_rows(response))

    def ready_for_review(
        self,
        *,
        blueprint_version_id: str,
    ) -> bool:
        response = self._client.rpc(
            self.READY_RPC,
            {
                "target_blueprint_version_id": blueprint_version_id,
            },
        ).execute()
        data = _data(response)
        if isinstance(data, list):
            if len(data) != 1:
                return False
            data = data[0]
        if isinstance(data, Mapping):
            data = next(iter(data.values()), False)
        return bool(data)

    def submit_for_review(
        self,
        *,
        blueprint_version_id: str,
    ) -> None:
        self._client.rpc(
            self.SUBMIT_RPC,
            {
                "target_blueprint_version_id": blueprint_version_id,
            },
        ).execute()


def _assignment_rows(
    *,
    requirement_codes: Sequence[str],
    existing_links: Sequence[Mapping[str, object]],
) -> list[dict[str, object]]:
    existing = {
        str(row.get("requirement_code", "")): row
        for row in existing_links
    }
    result = []
    for index, code in enumerate(requirement_codes, start=1):
        row = existing.get(code, {})
        result.append(
            {
                "requirement_code": code,
                "coverage_role": row.get("coverage_role", "PRIMARY"),
                "target_question_count": int(
                    row.get("target_question_count", 1) or 1
                ),
                "target_score": row.get("target_score"),
                "sequence_number": int(
                    row.get("sequence_number", index * 10) or index * 10
                ),
                "specification_note": str(
                    row.get("specification_note") or ""
                ),
            }
        )
    return result


def _fit_requirements_to_cells(
    *,
    codes: Sequence[str],
    requirement_topics: Mapping[str, str],
    cells: Sequence[object],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Offer at most one primary requirement per question, by approved order."""
    capacity: dict[str, int] = {}
    score_types: dict[str, set[Decimal]] = {}
    for cell in cells:
        topic = str(cell.topic_code)
        capacity[topic] = capacity.get(topic, 0) + int(cell.question_count)
        score_types.setdefault(topic, set()).add(
            cell.target_score / cell.question_count
        )
    chosen: list[str] = []
    omitted: list[str] = []
    counts: dict[str, int] = {}
    for code in codes:
        topic = requirement_topics[code]
        if counts.get(topic, 0) < capacity.get(topic, 0):
            chosen.append(code)
            counts[topic] = counts.get(topic, 0) + 1
        else:
            omitted.append(code)
    for topic, slots in capacity.items():
        if slots and counts.get(topic, 0) < len(score_types[topic]):
            raise AutoSpecificationError(
                f"Chủ đề {topic} thiếu YCCĐ để phân bổ các mức điểm/câu."
            )
    return tuple(chosen), tuple(omitted)


def _build_assignments(
    rows: Sequence[Mapping[str, object]],
) -> tuple[BlueprintRequirementAssignment, ...]:
    assignments = []
    for row in rows:
        raw_score = row.get("target_score")
        try:
            score = (
                None
                if raw_score is None or str(raw_score).strip() == ""
                else Decimal(str(raw_score))
            )
        except InvalidOperation as error:
            raise AssessmentBlueprintAuthoringError(
                "Điểm mục tiêu phải là một số hợp lệ."
            ) from error
        assignments.append(
            BlueprintRequirementAssignment(
                requirement_code=str(row.get("requirement_code", "")),
                coverage_role=str(row.get("coverage_role", "")),
                target_question_count=int(
                    row.get("target_question_count", 0)
                ),
                target_score=score,
                sequence_number=int(row.get("sequence_number", -1)),
                specification_note=str(
                    row.get("specification_note") or ""
                ),
            )
        )
    return tuple(assignments)


def _default_cell_rows(
    *,
    sections: Sequence[AssessmentProfileSectionOption],
    topic_codes: Sequence[str],
    cognitive_levels: Sequence[CognitiveLevelOption],
    level_allocations: Sequence[ProfileLevelAllocation],
    existing_cells: Sequence[Mapping[str, object]],
) -> list[dict[str, object]]:
    return build_default_matrix_cell_rows(
        sections=sections,
        topic_codes=topic_codes,
        cognitive_levels=cognitive_levels,
        level_allocations=level_allocations,
        existing_cells=existing_cells,
    )


def _cell_payload(
    rows: Sequence[Mapping[str, object]],
) -> tuple[dict[str, object], ...]:
    try:
        return matrix_cell_rows_payload(rows)
    except AssessmentMatrixAuthoringError as error:
        raise AssessmentBlueprintAuthoringError(
            str(error)
        ) from error


def render_assessment_blueprint_authoring_page(
    *,
    st: Any,
    client: Any,
    user_id: str,
    navigate=None,
) -> None:
    if navigate is not None:
        from portal_v2.ui.assessment_workflow_ui import render_assessment_workflow_header

        render_assessment_workflow_header(
            st,
            current_step="blueprint",
            title="Ma trận và bản đặc tả",
            description=(
                "Chọn phạm vi và phân bổ câu hỏi theo yêu cầu cần đạt trước "
                "khi tạo đề."
            ),
            navigate=navigate,
        )
    else:
        st.title("Ma trận và bản đặc tả")
    from portal_v2.ui.admin_assessment_blueprint_preview_streamlit import (
        render_blueprint_documents_preview,
    )
    render_blueprint_documents_preview(st, client=client, owner_user_id=user_id)
    st.caption(
        "Chọn chủ đề và yêu cầu cần đạt từ cơ sở dữ liệu giáo dục "
        "chuẩn; không nhập lại nội dung chương trình bằng tay."
    )
    st.info(
        "Mỗi lần lưu sẽ thay thế nguyên tử toàn bộ phạm vi YCCĐ của "
        "phiên bản ma trận đang chỉnh sửa."
    )

    try:
        catalog = SupabaseAssessmentBlueprintAuthoringCatalog(
            client=client,
            user_id=user_id,
        )
        profiles = catalog.list_active_profiles()
    except Exception as error:
        st.error(f"Không thể tải hồ sơ đánh giá: {error}")
        return

    if not profiles:
        st.warning(
            "Chưa có hồ sơ đánh giá ACTIVE. Quản trị viên cần phê "
            "duyệt và kích hoạt hồ sơ trước khi giáo viên tạo ma trận."
        )
        return

    st.subheader("1. Tạo hoặc chọn bản nháp ma trận")
    profile_by_label = {profile.label: profile for profile in profiles}
    selected_profile_label = st.selectbox(
        "Hồ sơ đánh giá",
        tuple(profile_by_label),
        key="assessment_blueprint_profile",
    )
    profile = profile_by_label[selected_profile_label]
    grade_level = st.selectbox(
        "Khối lớp",
        tuple(range(profile.grade_min, profile.grade_max + 1)),
        key="assessment_blueprint_grade",
    )
    draft_columns = st.columns(2)
    with draft_columns[0]:
        blueprint_code = st.text_input(
            "Mã ma trận",
            placeholder="Ví dụ: TOAN6_GHK1_2026",
            max_chars=140,
        )
        academic_year = st.text_input(
            "Năm học",
            placeholder="2026-2027",
            max_chars=20,
        )
    with draft_columns[1]:
        blueprint_name = st.text_input(
            "Tên ma trận",
            placeholder="Kiểm tra giữa học kỳ I môn Toán 6",
            max_chars=300,
        )
        semester_choice = st.selectbox(
            "Học kỳ",
            ("Không xác định", "Học kỳ I", "Học kỳ II", "Cả năm"),
        )
    semester_number = {
        "Không xác định": None,
        "Học kỳ I": 1,
        "Học kỳ II": 2,
        "Cả năm": 3,
    }[semester_choice]

    if st.button(
        "Tạo/mở bản nháp ma trận",
        type="primary",
        use_container_width=True,
    ):
        try:
            version_id = catalog.create_draft(
                profile=profile,
                grade_level=int(grade_level),
                blueprint_code=blueprint_code,
                blueprint_name=blueprint_name,
                academic_year=academic_year,
                semester_number=semester_number,
            )
        except Exception as error:
            st.error(f"Không thể tạo bản nháp ma trận: {error}")
        else:
            st.session_state[
                "assessment_blueprint_version_id"
            ] = version_id
            st.success("Đã tạo hoặc mở bản nháp ma trận.")
            st.rerun()

    try:
        drafts = catalog.list_editable_blueprints()
    except Exception as error:
        st.error(f"Không thể tải bản nháp ma trận: {error}")
        return
    if not drafts:
        st.info("Chưa có bản nháp ma trận để nhập YCCĐ.")
        return

    draft_by_label = {draft.label: draft for draft in drafts}
    default_version_id = st.session_state.get(
        "assessment_blueprint_version_id"
    )
    labels = tuple(draft_by_label)
    default_index = next(
        (
            index
            for index, label in enumerate(labels)
            if draft_by_label[label].blueprint_version_id
            == default_version_id
        ),
        0,
    )
    draft_label = st.selectbox(
        "Bản nháp đang chỉnh sửa",
        labels,
        index=default_index,
        key="assessment_blueprint_draft",
    )
    draft = draft_by_label[draft_label]
    st.session_state[
        "assessment_blueprint_version_id"
    ] = draft.blueprint_version_id

    st.subheader("2. Liên kết thiết đặt đề kiểm tra đã duyệt")
    try:
        approved_settings = catalog.list_approved_settings()
    except Exception as error:
        st.error(f"Không thể tải thiết đặt đã duyệt: {error}")
        return
    compatible_settings = tuple(
        setting
        for setting in approved_settings
        if setting.profile_code == draft.profile_code
        and setting.subject_code == draft.subject_code
        and setting.grade_level == draft.grade_level
        and setting.academic_year == draft.academic_year
        and setting.semester_number == draft.semester_number
        and setting.duration_minutes == draft.duration_minutes
        and setting.total_score == draft.total_score
    )
    if not compatible_settings:
        st.warning(
            "Chưa có thiết đặt ACTIVE, APPROVED và đã khóa khớp hoàn "
            "toàn bộ hồ sơ, môn, lớp, năm học, học kỳ, thời lượng và điểm."
        )
        return
    setting_by_label = {
        setting.label: setting for setting in compatible_settings
    }
    setting_labels = tuple(setting_by_label)
    setting_index = next(
        (
            index
            for index, label in enumerate(setting_labels)
            if setting_by_label[label].setting_version_id
            == draft.setting_version_id
        ),
        0,
    )
    selected_setting_label = st.selectbox(
        "Thiết đặt đề kiểm tra đã duyệt",
        setting_labels,
        index=setting_index,
        key="assessment_blueprint_governed_setting",
    )
    selected_setting = setting_by_label[selected_setting_label]
    if draft.setting_version_id == selected_setting.setting_version_id:
        st.success("Ma trận đang dùng đúng phiên bản thiết đặt này.")
    elif st.button(
        "Gắn thiết đặt vào ma trận",
        use_container_width=True,
    ):
        try:
            catalog.bind_setting(
                blueprint_version_id=draft.blueprint_version_id,
                setting_version_id=selected_setting.setting_version_id,
            )
        except Exception as error:
            st.error(f"Không thể gắn thiết đặt vào ma trận: {error}")
        else:
            st.success("Đã gắn phiên bản thiết đặt vào ma trận.")
            st.rerun()

    curriculum_reader = AssessmentCurriculumQueryService(
        catalog=SupabaseAssessmentCurriculumCatalog(client=client)
    )
    selection_service = CanonicalAssessmentSelectionService(
        curriculum_reader=curriculum_reader
    )
    try:
        curriculum = curriculum_reader.load_grade_curriculum(
            subject_code=draft.subject_code,
            grade_level=draft.grade_level,
        )
    except Exception as error:
        st.error(f"Không thể tải dữ liệu chương trình chuẩn: {error}")
        return

    try:
        existing_links = catalog.list_requirement_links(
            blueprint_version_id=draft.blueprint_version_id
        )
    except Exception as error:
        st.error(f"Không thể tải liên kết YCCĐ hiện có: {error}")
        return

    existing_requirement_codes = {
        str(link.get("requirement_code", ""))
        for link in existing_links
    }
    existing_topic_codes = {
        requirement.topic_code
        for requirement in curriculum.requirements
        if requirement.requirement_code in existing_requirement_codes
    }

    if not existing_links and draft.setting_version_id == selected_setting.setting_version_id:
        if st.button(
            "Lấy YCCĐ từ thiết đặt đã duyệt",
            use_container_width=True,
            key="assessment_blueprint_restore_setting_scope_" + draft.blueprint_version_id,
        ):
            try:
                setting_codes = catalog.approved_setting_requirement_codes(
                    setting_version_id=draft.setting_version_id
                )
                curriculum_by_code = {
                    requirement.requirement_code: requirement
                    for requirement in curriculum.requirements
                }
                missing = sorted(set(setting_codes) - set(curriculum_by_code))
                if missing:
                    raise AssessmentBlueprintAuthoringError(
                        "YCCĐ của thiết đặt chưa có trong chương trình lớp này: "
                        + ", ".join(missing)
                    )
                selected_codes = set(setting_codes)
                selected_topics = {
                    curriculum_by_code[code].topic_code for code in setting_codes
                }
                st.session_state["assessment_blueprint_topics"] = [
                    f"{topic.topic_name} [{topic.topic_code}]"
                    for topic in curriculum.topics
                    if topic.topic_code in selected_topics
                ]
                st.session_state["assessment_blueprint_requirements"] = [
                    f"{requirement.requirement_text} [{requirement.requirement_code}]"
                    for requirement in curriculum.requirements
                    if requirement.requirement_code in selected_codes
                ]
                st.session_state["assessment_blueprint_scope_restored"] = draft.blueprint_version_id
            except Exception as error:
                st.error(f"Không thể lấy phạm vi YCCĐ: {error}")
            else:
                st.rerun()

        if st.button(
            "Đề xuất YCCĐ vừa cấu trúc đề",
            use_container_width=True,
            key="assessment_blueprint_fit_setting_scope_" + draft.blueprint_version_id,
        ):
            try:
                if catalog.list_cells(blueprint_version_id=draft.blueprint_version_id):
                    raise AutoSpecificationError(
                        "Bản nháp đã có ô ma trận; cần giữ phân bổ hiện tại."
                    )
                setting_codes = catalog.approved_setting_requirement_codes(
                    setting_version_id=draft.setting_version_id
                )
                curriculum_by_code = {
                    requirement.requirement_code: requirement
                    for requirement in curriculum.requirements
                }
                missing = sorted(set(setting_codes) - set(curriculum_by_code))
                if missing:
                    raise AutoSpecificationError(
                        "YCCĐ chưa có trong chương trình: " + ", ".join(missing)
                    )
                topic_codes = tuple(dict.fromkeys(
                    curriculum_by_code[code].topic_code for code in setting_codes
                ))
                sections_for_fit = catalog.list_profile_sections(
                    profile_code=draft.profile_code
                )
                levels_for_fit = catalog.list_cognitive_levels()
                allocations_for_fit = catalog.list_profile_level_allocations(
                    profile_code=draft.profile_code
                )
                from assessment_generation_v2.services.assessment_matrix_cell_authoring import (
                    build_default_matrix_cells,
                )
                cells_for_fit = build_default_matrix_cells(
                    sections=sections_for_fit,
                    topic_codes=topic_codes,
                    cognitive_levels=levels_for_fit,
                    level_allocations=allocations_for_fit,
                )
                topics_by_code = {
                    code: curriculum_by_code[code].topic_code
                    for code in setting_codes
                }
                chosen, omitted = _fit_requirements_to_cells(
                    codes=setting_codes,
                    requirement_topics=topics_by_code,
                    cells=cells_for_fit,
                )
                suggested = propose_specification(
                    sections=sections_for_fit,
                    cognitive_levels=levels_for_fit,
                    level_allocations=allocations_for_fit,
                    topic_codes=topic_codes,
                    requirement_topics={code: topics_by_code[code] for code in chosen},
                    existing_cells=cells_for_fit,
                )
                st.session_state["assessment_blueprint_topics"] = [
                    f"{topic.topic_name} [{topic.topic_code}]"
                    for topic in curriculum.topics if topic.topic_code in topic_codes
                ]
                st.session_state["assessment_blueprint_requirements"] = [
                    f"{requirement.requirement_text} [{requirement.requirement_code}]"
                    for requirement in curriculum.requirements
                    if requirement.requirement_code in chosen
                ]
                st.session_state["assessment_blueprint_scope_restored"] = draft.blueprint_version_id
                st.session_state["assessment_auto_specification_" + draft.blueprint_version_id] = {
                    "requirements": tuple(
                        requirement.requirement_code
                        for requirement in curriculum.requirements
                        if requirement.requirement_code in chosen
                    ),
                    "assignments": [row.as_rpc_record() for row in suggested.assignments],
                    "cells": [row.as_payload_record() for row in suggested.cells],
                    "omitted": omitted,
                }
            except Exception as error:
                st.error(f"Không thể đề xuất YCCĐ vừa cấu trúc đề: {error}")
            else:
                st.rerun()

    if st.session_state.get("assessment_blueprint_scope_restored") == draft.blueprint_version_id:
        st.info("Đã điền YCCĐ từ thiết đặt đã duyệt. Kiểm tra phạm vi và bấm 'Lưu YCCĐ vào ma trận'.")

    st.subheader("3. Chọn chủ đề và yêu cầu cần đạt")
    topic_by_label = {
        f"{topic.topic_name} [{topic.topic_code}]": topic
        for topic in curriculum.topics
    }
    default_topic_labels = tuple(
        label
        for label, topic in topic_by_label.items()
        if topic.topic_code in existing_topic_codes
    )
    selected_topic_labels = st.multiselect(
        "Chủ đề/nội dung đánh giá",
        tuple(topic_by_label),
        default=default_topic_labels,
        key="assessment_blueprint_topics",
    )
    requested_topic_codes = tuple(
        topic_by_label[label].topic_code
        for label in selected_topic_labels
    )
    include_descendants = st.checkbox(
        "Bao gồm toàn bộ chủ đề con",
        value=True,
        help="Việc mở rộng được thực hiện tường minh và có thể kiểm tra.",
    )
    try:
        selected_topic_codes = (
            selection_service.expand_topic_descendants_explicitly(
                subject_code=draft.subject_code,
                grade_level=draft.grade_level,
                topic_codes=requested_topic_codes,
            )
            if include_descendants
            else requested_topic_codes
        )
    except Exception as error:
        st.error(f"Không thể mở rộng cây chủ đề: {error}")
        return

    selected_topic_set = set(selected_topic_codes)
    available_requirements = tuple(
        requirement
        for requirement in curriculum.requirements
        if requirement.topic_code in selected_topic_set
    )
    requirement_by_label = {
        f"{requirement.requirement_text} [{requirement.requirement_code}]": (
            requirement
        )
        for requirement in available_requirements
    }
    default_requirement_labels = tuple(
        label
        for label, requirement in requirement_by_label.items()
        if requirement.requirement_code in existing_requirement_codes
    )
    selected_requirement_labels = st.multiselect(
        "Yêu cầu cần đạt được đánh giá",
        tuple(requirement_by_label),
        default=default_requirement_labels,
        key="assessment_blueprint_requirements",
    )
    selected_requirement_codes = tuple(
        requirement_by_label[label].requirement_code
        for label in selected_requirement_labels
    )

    st.subheader("4. Phân bổ YCCĐ trong bản đặc tả")
    editor_rows = _assignment_rows(
        requirement_codes=selected_requirement_codes,
        existing_links=existing_links,
    )
    proposal_key = "assessment_auto_specification_" + draft.blueprint_version_id
    proposal = st.session_state.get(proposal_key)
    if proposal and proposal["requirements"] == selected_requirement_codes:
        editor_rows = proposal["assignments"]
        if proposal.get("omitted"):
            st.info(
                "Đề xuất theo thứ tự YCCĐ trong thiết đặt và sức chứa từng chủ đề; "
                "chưa đưa vào ma trận: " + ", ".join(proposal["omitted"])
                + ". Giáo viên cần kiểm tra mức độ ưu tiên trước khi lưu."
            )
    edited_rows = st.data_editor(
        editor_rows,
        use_container_width=True,
        hide_index=True,
        disabled=("requirement_code",),
        key=(
            "assessment_blueprint_assignment_editor_"
            + draft.blueprint_version_id
            + ("_setting_scope" if st.session_state.get("assessment_blueprint_scope_restored") == draft.blueprint_version_id else "")
            + ("_proposed" if proposal and proposal["requirements"] == selected_requirement_codes else "")
        ),
    )

    if existing_links:
        with st.expander("Liên kết YCCĐ đã lưu", expanded=False):
            st.dataframe(
                list(existing_links),
                use_container_width=True,
                hide_index=True,
            )

    if st.button(
        "Lưu YCCĐ vào ma trận",
        type="primary",
        use_container_width=True,
        disabled=not selected_requirement_codes,
    ):
        try:
            section_capacity = sum(
                section.question_count
                for section in catalog.list_profile_sections(profile_code=draft.profile_code)
            )
            if len(selected_requirement_codes) > section_capacity:
                raise AssessmentBlueprintAuthoringError(
                    f"Đang chọn {len(selected_requirement_codes)} YCCĐ PRIMARY "
                    f"cho {section_capacity} câu. Hãy dùng 'Đề xuất YCCĐ vừa cấu trúc đề' "
                    "và xem lại các YCCĐ được chọn."
                )
            editing_selection = selection_service.build_editing_selection(
                subject_code=draft.subject_code,
                grade_level=draft.grade_level,
                program_code=curriculum.program.program_code,
                selected_topic_codes=selected_topic_codes,
                selected_requirement_codes=selected_requirement_codes,
            )
            finalized_selection = selection_service.finalize_selection(
                editing_selection
            )
            assignments = _build_assignments(edited_rows)
            saved = BlueprintRequirementLinkService(
                gateway=SupabaseBlueprintRequirementLinkGateway(
                    client=client
                )
            ).replace_from_selection(
                blueprint_version_id=draft.blueprint_version_id,
                selection=finalized_selection,
                assignments=assignments,
            )
        except Exception as error:
            st.error(f"Không thể lưu phạm vi YCCĐ: {error}")
        else:
            st.success(
                f"Đã lưu nguyên tử {len(saved)} YCCĐ vào ma trận."
            )
            st.session_state[
                "assessment_blueprint_last_saved_count"
            ] = len(saved)

    st.subheader("5. Phân bổ ô ma trận")
    st.caption(
        "Có thể thêm nhiều dòng cho cùng một phần đề để chia theo "
        "chủ đề và mức độ. Tổng số câu, số ý và điểm của từng phần "
        "phải khớp hồ sơ đánh giá."
    )
    try:
        sections = catalog.list_profile_sections(
            profile_code=draft.profile_code
        )
        cognitive_levels = catalog.list_cognitive_levels()
        level_allocations = catalog.list_profile_level_allocations(
            profile_code=draft.profile_code
        )
        existing_cells = catalog.list_cells(
            blueprint_version_id=draft.blueprint_version_id
        )
    except Exception as error:
        st.error(f"Không thể tải cấu trúc ô ma trận: {error}")
        return

    if not sections or not cognitive_levels:
        st.warning(
            "Hồ sơ chưa có phần đề hoặc mức độ nhận thức hoạt động."
        )
        return

    section_reference = [
        {
            "section_code": section.section_code,
            "section_name": section.section_name,
            "question_type_code": section.question_type_code,
            "question_count": section.question_count,
            "response_count": section.response_count,
            "section_score": float(section.section_score),
        }
        for section in sections
    ]
    with st.expander("Cấu hình phần đề cần đáp ứng", expanded=True):
        st.dataframe(
            section_reference,
            use_container_width=True,
            hide_index=True,
        )
        st.caption(
            "Mức độ hợp lệ: "
            + ", ".join(
                level.cognitive_level_code
                for level in cognitive_levels
            )
        )
        if level_allocations:
            st.caption(
                "Phân bổ điểm theo mức độ: "
                + ", ".join(
                    f"{item.cognitive_level_code} "
                    f"{item.target_score:g} điểm"
                    for item in level_allocations
                )
            )

    cell_rows = _default_cell_rows(
        sections=sections,
        topic_codes=selected_topic_codes,
        cognitive_levels=cognitive_levels,
        level_allocations=level_allocations,
        existing_cells=existing_cells,
    )
    if st.button(
        "Tự đề xuất bản đặc tả từ YCCĐ và hồ sơ",
        disabled=not selected_requirement_codes or bool(existing_links or existing_cells),
        use_container_width=True,
    ):
        try:
            suggested = propose_specification(
                sections=sections,
                cognitive_levels=cognitive_levels,
                level_allocations=level_allocations,
                topic_codes=selected_topic_codes,
                requirement_topics={
                    requirement.requirement_code: requirement.topic_code
                    for requirement in available_requirements
                    if requirement.requirement_code in selected_requirement_codes
                },
            )
        except (AutoSpecificationError, AssessmentMatrixAuthoringError) as error:
            st.error(f"Không thể đề xuất bản đặc tả: {error}")
        else:
            st.session_state[proposal_key] = {
                "requirements": selected_requirement_codes,
                "assignments": [row.as_rpc_record() for row in suggested.assignments],
                "cells": [row.as_payload_record() for row in suggested.cells],
            }
            st.rerun()
    if proposal and proposal["requirements"] == selected_requirement_codes and not existing_cells:
        cell_rows = proposal["cells"]
        st.info("Đã tạo gợi ý. Kiểm tra rồi bấm từng nút Lưu YCCĐ và Lưu các ô ma trận.")
    edited_cells = st.data_editor(
        cell_rows,
        use_container_width=True,
        hide_index=True,
        num_rows="dynamic",
        key=(
            "assessment_blueprint_cell_editor_"
            + draft.blueprint_version_id
            + ("_proposed" if proposal and proposal["requirements"] == selected_requirement_codes else "")
        ),
    )
    if st.button(
        "Lưu các ô ma trận",
        type="primary",
        use_container_width=True,
        disabled=not selected_topic_codes,
    ):
        try:
            saved_cells = catalog.replace_cells(
                blueprint_version_id=draft.blueprint_version_id,
                cells=_cell_payload(edited_cells),
            )
        except Exception as error:
            st.error(f"Không thể lưu các ô ma trận: {error}")
        else:
            st.success(
                f"Đã lưu nguyên tử {len(saved_cells)} ô ma trận."
            )
            st.rerun()

    st.subheader("6. Gửi ma trận để duyệt")
    try:
        ready_for_review = catalog.ready_for_review(
            blueprint_version_id=draft.blueprint_version_id
        )
    except Exception as error:
        st.error(f"Không thể kiểm tra điều kiện gửi duyệt: {error}")
        return

    if ready_for_review:
        st.success(
            "Ma trận đã đủ YCCĐ chính và phân bổ điểm; có thể gửi duyệt."
        )
    else:
        st.warning(
            "Ma trận chưa đủ điều kiện: cần ít nhất một YCCĐ PRIMARY, "
            "các ô ma trận hợp lệ và tổng điểm khớp hồ sơ."
        )
    if not st.button(
        "Gửi ma trận để duyệt",
        type="primary",
        use_container_width=True,
        disabled=not ready_for_review,
    ):
        return
    try:
        catalog.submit_for_review(
            blueprint_version_id=draft.blueprint_version_id
        )
    except Exception as error:
        st.error(f"Không thể gửi ma trận để duyệt: {error}")
        return
    st.session_state.pop("assessment_blueprint_version_id", None)
    st.success("Đã gửi ma trận cho quản trị viên duyệt.")
    st.rerun()
