"""Teacher entry point for assessment question and exam workflows."""

from __future__ import annotations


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
    st.title("Đề kiểm tra")
    st.caption("Từ câu hỏi đến đề kiểm tra: chọn công việc bạn muốn thực hiện.")

    sections = (
        ("1 · Câu hỏi", ASSESSMENT_PRIMARY_DESTINATIONS[:2]),
        ("2 · Thiết kế đề", ASSESSMENT_PRIMARY_DESTINATIONS[2:4]),
        ("3 · Tạo, lưu và xuất đề", ASSESSMENT_PRIMARY_DESTINATIONS[4:]),
    )
    for heading, destinations in sections:
        st.subheader(heading)
        columns = st.columns(len(destinations))
        for column, (label, target, description) in zip(columns, destinations):
            with column:
                with st.container(border=True):
                    st.markdown("**" + label + "**")
                    st.caption(description)
                    if st.button("Mở " + label, key="assessment_hub_" + label,
                                 use_container_width=True):
                        open_assessment_destination(st, label=label, target=target,
                                                    navigate=navigate)

    with st.expander("Công cụ bổ sung và demo", expanded=False):
        for label, target, description in ASSESSMENT_EXPERIMENTAL_DESTINATIONS:
            st.caption(label + " · " + description)
            if st.button("Mở " + label, key="assessment_hub_experimental_" + target):
                navigate(target)
                st.rerun()
