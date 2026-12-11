"""Shared navigation and visual treatment for assessment workflows."""

from __future__ import annotations

from typing import Any, Callable


_WORKFLOW_STEPS = (
    ("home", "⌂ Tổng quan", "Đề kiểm tra"),
    ("questions", "📚 Ngân hàng", "AI xây dựng ngân hàng câu hỏi"),
    ("settings", "⚙️ Thiết đặt", "Thiết đặt đề kiểm tra"),
    ("blueprint", "▦ Ma trận", "Ma trận & bản đặc tả"),
    ("generate", "✨ Tạo đề", "Tạo đề kiểm tra"),
    ("library", "▣ Thư viện", "Thư viện đề kiểm tra"),
)


_ASSESSMENT_CSS = r"""
<style>
[data-testid="stAppViewContainer"] h1,
[data-testid="stAppViewContainer"] h2,
[data-testid="stAppViewContainer"] h3,
[data-testid="stAppViewContainer"] p,
[data-testid="stAppViewContainer"] label,
[data-testid="stAppViewContainer"] input,
[data-testid="stAppViewContainer"] textarea,
[data-testid="stAppViewContainer"] button,
[data-testid="stAppViewContainer"] [data-baseweb="select"] {
    font-family: Inter, "Segoe UI", Arial, sans-serif;
}
[data-testid="stAppViewContainer"] h1 {
    color: #132a43;
    font-size: clamp(1.75rem, 2.5vw, 2.2rem);
    font-weight: 760;
    letter-spacing: -0.035em;
    line-height: 1.18;
    margin: 0.2rem 0 0.4rem;
}
[data-testid="stAppViewContainer"] [data-testid="stCaptionContainer"] {
    color: #5c6f82;
    line-height: 1.55;
}
[data-testid="stAppViewContainer"] .stButton > button,
[data-testid="stAppViewContainer"] .stDownloadButton > button {
    border-radius: 0.8rem;
    font-weight: 650;
    min-height: 2.65rem;
    transition: border-color 120ms ease, box-shadow 120ms ease, transform 120ms ease;
}
[data-testid="stAppViewContainer"] .stButton > button:hover,
[data-testid="stAppViewContainer"] .stDownloadButton > button:hover {
    border-color: #4b82ba;
    box-shadow: 0 5px 14px rgba(20, 66, 107, 0.11);
    transform: translateY(-1px);
}
[data-testid="stAppViewContainer"] div[data-testid="stVerticalBlockBorderWrapper"] {
    border-color: #e1e9f1;
    border-radius: 1rem;
    box-shadow: 0 5px 20px rgba(22, 45, 70, 0.045);
}
[data-testid="stAppViewContainer"] div[data-testid="stMetric"] {
    background: linear-gradient(145deg, #ffffff, #f7faff);
    border: 1px solid #e1e9f1;
    border-radius: 0.9rem;
    padding: 0.8rem 0.95rem;
}
[data-testid="stAppViewContainer"] div[data-testid="stAlert"] {
    border-radius: 0.9rem;
}
.assessment-workflow-kicker {
    color: #52718d;
    font: 750 0.73rem/1.2 Inter, "Segoe UI", Arial, sans-serif;
    letter-spacing: 0.11em;
    margin: 0.15rem 0 0.5rem;
    text-transform: uppercase;
}
@media (prefers-reduced-motion: reduce) {
    [data-testid="stAppViewContainer"] .stButton > button,
    [data-testid="stAppViewContainer"] .stDownloadButton > button {
        transition: none;
    }
}
</style>
"""


def _go_to_step(st: Any, *, step: str, target: str, navigate: Callable[[str], None]) -> None:
    if step == "questions":
        st.session_state.pop("qst_open_ai_content", None)
        st.session_state["qst_requested_mode"] = "Ngân hàng"
    navigate(target)
    st.rerun()


def render_assessment_workflow_header(
    st: Any,
    *,
    current_step: str,
    title: str,
    description: str,
    navigate: Callable[[str], None] | None,
) -> None:
    """Render one consistent page heading and cross-workflow navigation."""
    st.markdown(_ASSESSMENT_CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="assessment-workflow-kicker">MathTeacher-AI · Đề kiểm tra</div>',
        unsafe_allow_html=True,
    )
    st.title(title)
    st.caption(description)

    render_assessment_workflow_navigation(
        st,
        current_step=current_step,
        navigate=navigate,
        include_divider=False,
        inject_styles=False,
    )
    st.divider()


def render_assessment_workflow_navigation(
    st: Any,
    *,
    current_step: str,
    navigate: Callable[[str], None] | None,
    include_divider: bool = True,
    inject_styles: bool = True,
) -> None:
    """Render the shared route controls without adding another page title."""
    if inject_styles:
        st.markdown(_ASSESSMENT_CSS, unsafe_allow_html=True)
    if navigate is not None:
        visible_step = "library" if current_step == "export" else current_step
        columns = st.columns(len(_WORKFLOW_STEPS))
        for column, (step, label, target) in zip(columns, _WORKFLOW_STEPS):
            with column:
                if st.button(
                    label,
                    key=f"assessment_workflow_{current_step}_{step}",
                    type="primary" if visible_step == step else "secondary",
                    use_container_width=True,
                ) and current_step != step:
                    _go_to_step(st, step=step, target=target, navigate=navigate)
    if include_divider:
        st.divider()
