"""Read-only library of a teacher's saved assessment exam versions."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Any, Mapping
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile

from assessment_generation_v2.services.assessment_draft_document_export import (
    export_draft_documents,
)


_STATUS_LABELS = {
    "DRAFT": "Bản nháp",
    "AI_PROPOSED": "AI đề xuất",
    "ASSEMBLED": "Đã ráp đề · bản nháp",
    "PENDING_REVIEW": "Chờ duyệt",
    "REVISION_REQUIRED": "Cần chỉnh sửa",
    "APPROVED": "Đã duyệt",
    "REJECTED": "Bị từ chối",
    "PUBLISHED": "Đã phát hành",
    "RETIRED": "Đã ngừng sử dụng",
}
_DRAFT_EXPORTABLE = frozenset({"ASSEMBLED", "PENDING_REVIEW"})


class AssessmentExamLibraryError(RuntimeError):
    """Raised when saved exam rows do not match the library contract."""


@dataclass(frozen=True, slots=True)
class AssessmentExamLibraryEntry:
    exam_version_id: str
    exam_id: str
    exam_code: str
    title: str
    subject_code: str
    grade_level: int
    version_number: int
    academic_year: str
    semester_number: int | None
    scheduled_date: str
    assembly_status: str
    created_at: str

    @property
    def label(self) -> str:
        year = f" · {self.academic_year}" if self.academic_year else ""
        return (
            f"Lớp {self.grade_level} · {self.title} · "
            f"v{self.version_number} · {_STATUS_LABELS[self.assembly_status]}{year}"
        )


def _data(response: object) -> object:
    if isinstance(response, Mapping):
        return response.get("data")
    return getattr(response, "data", None)


def _text(value: object) -> str:
    return value.strip() if isinstance(value, str) else ""


def _relation(value: object) -> dict[str, Any]:
    if isinstance(value, list):
        if len(value) != 1:
            raise AssessmentExamLibraryError(
                "Quan hệ đề kiểm tra trả về dữ liệu không hợp lệ."
            )
        value = value[0]
    if not isinstance(value, Mapping):
        raise AssessmentExamLibraryError(
            "Không đọc được thông tin đề kiểm tra."
        )
    return dict(value)


class SupabaseAssessmentExamLibrary:
    """Load only exam versions owned by the currently signed-in teacher."""

    def __init__(self, *, client: Any, user_id: str) -> None:
        if client is None:
            raise ValueError("client must not be None")
        try:
            self._user_id = str(UUID(user_id))
        except (TypeError, ValueError, AttributeError) as error:
            raise ValueError("Tài khoản giáo viên không hợp lệ.") from error
        self._client = client

    def list_entries(self) -> tuple[AssessmentExamLibraryEntry, ...]:
        response = (
            self._client.table("assessment_exam_versions")
            .select(
                "exam_version_id,exam_id,version_number,exam_title,"
                "academic_year,semester_number,scheduled_date,assembly_status,"
                "created_at,assessment_exams!inner(exam_code,subject_code,"
                "grade_level,owner_user_id)"
            )
            .eq("assessment_exams.owner_user_id", self._user_id)
            .order("created_at", desc=True)
            .execute()
        )
        rows = _data(response)
        if rows is None:
            return ()
        if isinstance(rows, Mapping):
            rows = [rows]
        if not isinstance(rows, list) or any(
            not isinstance(row, Mapping) for row in rows
        ):
            raise AssessmentExamLibraryError(
                "Danh sách đề kiểm tra trả về dữ liệu không hợp lệ."
            )

        entries: list[AssessmentExamLibraryEntry] = []
        for raw in rows:
            row = dict(raw)
            exam = _relation(row.get("assessment_exams"))
            if str(exam.get("owner_user_id", "")) != self._user_id:
                raise PermissionError(
                    "Danh sách có đề không thuộc tài khoản hiện tại."
                )
            status = _text(row.get("assembly_status")).upper()
            if status not in _STATUS_LABELS:
                raise AssessmentExamLibraryError(
                    "Đề có trạng thái chưa được hỗ trợ trong thư viện."
                )
            try:
                grade = int(exam.get("grade_level"))
                version_number = int(row.get("version_number"))
                exam_id = str(UUID(_text(row.get("exam_id"))))
                version_id = str(UUID(_text(row.get("exam_version_id"))))
            except (TypeError, ValueError, AttributeError) as error:
                raise AssessmentExamLibraryError(
                    "Đề có mã định danh hoặc khối lớp không hợp lệ."
                ) from error
            if not 1 <= grade <= 12 or version_number < 1:
                raise AssessmentExamLibraryError(
                    "Đề có khối lớp hoặc phiên bản không hợp lệ."
                )
            entries.append(
                AssessmentExamLibraryEntry(
                    exam_version_id=version_id,
                    exam_id=exam_id,
                    exam_code=_text(exam.get("exam_code")),
                    title=_text(row.get("exam_title")) or "Đề chưa đặt tên",
                    subject_code=_text(exam.get("subject_code")),
                    grade_level=grade,
                    version_number=version_number,
                    academic_year=_text(row.get("academic_year")),
                    semester_number=(
                        int(row["semester_number"])
                        if row.get("semester_number") is not None
                        else None
                    ),
                    scheduled_date=_text(row.get("scheduled_date")),
                    assembly_status=status,
                    created_at=_text(row.get("created_at")),
                )
            )
        return tuple(entries)


def _render_entry_table(st: Any, entries: tuple[AssessmentExamLibraryEntry, ...]) -> None:
    rows = [
        {
            "Mã đề": item.exam_code,
            "Tên đề": item.title,
            "Môn": item.subject_code,
            "Lớp": item.grade_level,
            "Phiên bản": item.version_number,
            "Năm học": item.academic_year or "—",
            "Học kỳ": item.semester_number or "—",
            "Ngày kiểm tra": item.scheduled_date or "—",
            "Trạng thái": _STATUS_LABELS[item.assembly_status],
        }
        for item in entries
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)


def render_assessment_exam_library_page(
    *, st: Any, client: Any, user_id: str,
    catalog: Any | None = None,
    navigate=None,
) -> None:
    """Render a teacher-owned exam library with safe draft downloads."""

    if navigate is not None:
        from portal_v2.ui.assessment_workflow_ui import render_assessment_workflow_header

        render_assessment_workflow_header(
            st,
            current_step="library",
            title="Thư viện đề kiểm tra",
            description=(
                "Tìm lại các phiên bản đề, theo dõi trạng thái và chuẩn bị "
                "tệp Word phù hợp với quyền hiện tại."
            ),
            navigate=navigate,
        )
    else:
        st.title("Thư viện đề kiểm tra")
        st.caption(
            "Tra cứu các phiên bản đề bạn đã tạo. Thư viện chỉ hiển thị dữ liệu "
            "thuộc tài khoản đang đăng nhập; tải bản nháp không làm thay đổi trạng thái duyệt."
        )
    if navigate is not None and st.button(
        "Xuất bộ tài liệu từ đề đã phát hành",
        key="exam_library_open_published_export",
    ):
        navigate("Xuất đề kiểm tra")
        st.rerun()
    try:
        source = catalog or SupabaseAssessmentExamLibrary(
            client=client, user_id=user_id
        )
        entries = tuple(source.list_entries())
    except Exception as error:
        st.error(f"Không thể tải thư viện đề kiểm tra: {error}")
        return

    if not entries:
        st.info("Bạn chưa có đề kiểm tra nào được lưu.")
        st.caption("Bắt đầu từ bước Thiết đặt và Ma trận, sau đó tạo đề để lưu phiên bản đầu tiên.")
        return

    status_counts: dict[str, int] = {}
    for entry in entries:
        status_counts[entry.assembly_status] = status_counts.get(entry.assembly_status, 0) + 1
    metrics = st.columns(4)
    metrics[0].metric("Tổng phiên bản", len(entries))
    metrics[1].metric(
        "Bản nháp",
        status_counts.get("DRAFT", 0) + status_counts.get("ASSEMBLED", 0),
    )
    metrics[2].metric("Chờ duyệt", status_counts.get("PENDING_REVIEW", 0))
    metrics[3].metric(
        "Đã duyệt / phát hành",
        status_counts.get("APPROVED", 0) + status_counts.get("PUBLISHED", 0),
    )

    grades = sorted({entry.grade_level for entry in entries})
    years = sorted({entry.academic_year for entry in entries if entry.academic_year}, reverse=True)
    semesters = sorted({entry.semester_number for entry in entries if entry.semester_number is not None})
    statuses = sorted({entry.assembly_status for entry in entries})
    filter_columns = st.columns(4)
    with filter_columns[0]:
        selected_grade = st.selectbox(
            "Khối lớp", ("Tất cả", *grades), key="exam_library_grade"
        )
    with filter_columns[1]:
        selected_year = st.selectbox(
            "Năm học", ("Tất cả", *years), key="exam_library_year"
        )
    with filter_columns[2]:
        semester_labels = {"Tất cả": None}
        semester_labels.update({f"Học kỳ {value}": value for value in semesters})
        selected_semester_label = st.selectbox(
            "Học kỳ", tuple(semester_labels), key="exam_library_semester"
        )
    with filter_columns[3]:
        selected_status = st.selectbox(
            "Trạng thái",
            ("Tất cả", *(_STATUS_LABELS[value] for value in statuses)),
            key="exam_library_status",
        )
    search_columns = st.columns((2, 1))
    with search_columns[0]:
        query = st.text_input(
            "Tìm theo tên, mã đề hoặc ngày kiểm tra", key="exam_library_search"
        ).strip().casefold()
    with search_columns[1]:
        sort_by = st.selectbox(
            "Sắp xếp", ("Mới nhất", "Cũ nhất"), key="exam_library_sort"
        )

    label_to_status = {
        _STATUS_LABELS[status]: status for status in statuses
    }
    filtered = tuple(
        entry for entry in entries
        if (selected_grade == "Tất cả" or entry.grade_level == selected_grade)
        and (selected_year == "Tất cả" or entry.academic_year == selected_year)
        and (
            selected_semester_label == "Tất cả"
            or entry.semester_number == semester_labels[selected_semester_label]
        )
        and (
            selected_status == "Tất cả"
            or entry.assembly_status == label_to_status.get(selected_status)
        )
        and (
            not query
            or query in entry.title.casefold()
            or query in entry.exam_code.casefold()
            or query in entry.scheduled_date.casefold()
        )
    )
    if sort_by == "Cũ nhất":
        filtered = tuple(sorted(filtered, key=lambda entry: entry.created_at))
    else:
        filtered = tuple(sorted(filtered, key=lambda entry: entry.created_at, reverse=True))
    st.caption(f"Hiển thị {len(filtered)} / {len(entries)} phiên bản đề.")
    if not filtered:
        st.info("Không có đề phù hợp với bộ lọc hiện tại.")
        return

    _render_entry_table(st, filtered)
    selected = st.selectbox(
        "Chọn phiên bản đề để xem chi tiết",
        filtered,
        format_func=lambda entry: entry.label,
        key="exam_library_export_version",
    )
    with st.container(border=True):
        st.markdown("#### " + selected.title)
        details = st.columns(4)
        details[0].caption(f"Mã đề · {selected.exam_code or 'Chưa đặt'}")
        details[1].caption(f"Khối · {selected.grade_level}")
        details[2].caption(f"Phiên bản · v{selected.version_number}")
        details[3].caption(_STATUS_LABELS[selected.assembly_status])
        st.caption(
            " · ".join(
                value for value in (
                    selected.academic_year,
                    f"Học kỳ {selected.semester_number}" if selected.semester_number else "",
                    selected.scheduled_date,
                    selected.subject_code,
                ) if value
            ) or "Chưa có thông tin lịch kiểm tra."
        )
    if selected.assembly_status not in _DRAFT_EXPORTABLE:
        st.info(
            "Có thể xem đề ở thư viện. Tải bộ Word bản nháp chỉ khả dụng "
            "với đề đã ráp hoặc đang chờ duyệt."
        )
        return
    if st.button(
        "Chuẩn bị bộ Word bản nháp",
        type="primary",
        key="exam_library_prepare_export",
    ):
        try:
            files = export_draft_documents(
                client=client,
                user_id=user_id,
                exam_version_id=selected.exam_version_id,
            )
            archive = BytesIO()
            with ZipFile(archive, "w", compression=ZIP_DEFLATED) as bundle:
                for filename, content in files.items():
                    bundle.writestr(filename, content)
            key = f"assessment_exam_library_export_{user_id}_{selected.exam_version_id}"
            st.session_state[key] = archive.getvalue()
            st.success("Đã chuẩn bị bộ Word bản nháp.")
        except Exception as error:
            st.error(f"Không thể tạo bộ Word bản nháp: {error}")

    key = f"assessment_exam_library_export_{user_id}_{selected.exam_version_id}"
    archive_data = st.session_state.get(key)
    if archive_data:
        st.download_button(
            "Tải bộ Word bản nháp (ZIP)",
            data=archive_data,
            file_name=f"{selected.exam_code or 'de-kiem-tra'}-ban-nhap.zip",
            mime="application/zip",
            key="exam_library_download_export",
            use_container_width=True,
        )
