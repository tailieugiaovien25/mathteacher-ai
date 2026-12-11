"""Teacher entry point for assessment question and exam workflows."""

from __future__ import annotations

from portal_v2.ui.assessment_workflow_ui import render_assessment_workflow_header


ASSESSMENT_PRIMARY_DESTINATIONS = (
    ("Ngân hàng câu hỏi", "AI xây dựng ngân hàng câu hỏi", "Tra cứu, lọc trạng thái và quản lý câu hỏi đã lưu."),
    ("Giáo viên tạo câu hỏi", "AI xây dựng ngân hàng câu hỏi", "Soạn câu thủ công hoặc bắt đầu từ AI, rồi lưu và gửi duyệt trong cùng ngân hàng."),
    ("Phạm vi & thiết đặt", "Thiết đặt đề kiểm tra", "Chọn lớp, SGK, PPCT, YCCĐ và cấu trúc bài kiểm tra."),
    ("Ma trận & bản đặc tả", "Ma trận & bản đặc tả", "Xem và hoàn thiện cấu trúc đề trước khi ráp câu."),
    ("Tạo đề theo ma trận", "Tạo đề kiểm tra", "Ráp bản nháp từ ma trận đã duyệt và câu hỏi phù hợp."),
    ("Thư viện đề kiểm tra", "Thư viện đề kiểm tra", "Tra cứu các phiên bản đề của bạn và tải bộ Word bản nháp khi đủ điều kiện."),
    ("Xuất đề", "Xuất đề kiểm tra", "Xem trước và xuất đề theo trạng thái, chính sách hiện hành."),
)

ASSESSMENT_EXPERIMENTAL_DESTINATIONS = (
    ("Xưởng câu hỏi", "Xưởng câu hỏi", "Ngân hàng dùng chung để tạo, chỉnh sửa và gửi câu hỏi đi duyệt."),
    ("Lớp học ôn tập", "Lớp học ôn tập", "Dùng câu hỏi đã duyệt để chuẩn bị buổi ôn tập và trình chiếu trên lớp."),
    ("Xem trước cấu hình 6–9", "Tạo đề kiểm tra Toán 6–9", "Thử nghiệm: đọc dữ liệu và xem trước, chưa lưu CSDL."),
    ("Demo Toán 6", "Tạo đề kiểm tra Toán 6", "Demo: không dùng để phát hành đề chính thức."),
)

ASSESSMENT_LEGACY_DESTINATIONS = frozenset(
    target for _, target, _ in (*ASSESSMENT_PRIMARY_DESTINATIONS,
                                *ASSESSMENT_EXPERIMENTAL_DESTINATIONS)
)


def open_assessment_destination(st, *, label: str, target: str, navigate) -> None:
    """Open the unified bank in the requested mode before switching pages."""
    if target == "AI xây dựng ngân hàng câu hỏi":
        st.session_state["content_ai_workspace_view"] = (
            "Soạn câu hỏi mới" if label == "Giáo viên tạo câu hỏi" else "Xem ngân hàng"
        )
        st.session_state["qst_requested_mode"] = (
            "Soạn & chỉnh sửa" if label == "Giáo viên tạo câu hỏi" else "Ngân hàng"
        )
        st.session_state.pop("qst_open_ai_content", None)
    navigate(target)
    st.rerun()


def render_assessment_workspace_hub(st, *, navigate) -> None:
    """Render one entry point while preserving the existing page dispatcher."""
    render_assessment_workflow_header(
        st,
        current_step="home",
        title="Không gian đề kiểm tra",
        description=(
            "Quản lý câu hỏi, chuẩn bị ma trận, tạo đề và tìm lại các phiên bản "
            "trong cùng một quy trình."
        ),
        navigate=navigate,
    )

    sections = (
        ("1 · Câu hỏi", ASSESSMENT_PRIMARY_DESTINATIONS[:2]),
        ("2 · Thiết lập và ma trận", ASSESSMENT_PRIMARY_DESTINATIONS[2:4]),
        ("3 · Tạo, lưu và xuất đề", ASSESSMENT_PRIMARY_DESTINATIONS[4:]),
    )
    for heading, destinations in sections:
        st.subheader(heading)
        columns = st.columns(len(destinations))
        for column, (label, target, description) in zip(columns, destinations):
            with column:
                with st.container(border=True):
                    st.markdown("#### " + label)
                    st.caption(description)
                    if st.button("Mở " + label, key="assessment_hub_" + label,
                                 use_container_width=True):
                        open_assessment_destination(st, label=label, target=target,
                                                    navigate=navigate)

    st.subheader("Sử dụng câu hỏi đã duyệt")
    with st.container(border=True):
        st.markdown("#### Lớp học ôn tập")
        st.caption("Chọn câu hỏi đã duyệt trong ngân hàng để chuẩn bị buổi ôn tập và trình chiếu trên lớp.")
        if st.button("Chuẩn bị buổi ôn tập", key="assessment_hub_classroom", use_container_width=True):
            navigate("Lớp học ôn tập")
            st.rerun()

    with st.expander("Công cụ thử nghiệm", expanded=False):
        for label, target, description in ASSESSMENT_EXPERIMENTAL_DESTINATIONS:
            if target in {"Xưởng câu hỏi", "Lớp học ôn tập"}:
                continue  # Both workflows already have a single primary entry.
            st.caption(label + " · " + description)
            if st.button("Mở " + label, key="assessment_hub_experimental_" + target):
                navigate(target)
                st.rerun()
