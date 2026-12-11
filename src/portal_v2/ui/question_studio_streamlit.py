"""Unified teacher question bank and transactional authoring workspace."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Callable
from uuid import uuid4

PAGE_TITLE = "Xưởng câu hỏi"
WORKING_KEY = "qst_r2b_working_draft"
GRADES = (6, 7, 8, 9)
QUESTION_TYPES = (
    "MULTIPLE_CHOICE",
    "TRUE_FALSE",
    "SHORT_RESPONSE",
    "ESSAY",
)
EDITABLE_STATUSES = {"DRAFT", "AI_PROPOSED", "REVISION_REQUIRED"}
_STATUS_LABELS = {
    "DRAFT": "Bản nháp",
    "AI_PROPOSED": "Bản nháp AI",
    "PENDING_REVIEW": "Chờ duyệt",
    "REVISION_REQUIRED": "Cần chỉnh sửa",
    "APPROVED": "Đã duyệt",
    "REJECTED": "Không duyệt",
    "RETIRED": "Ngừng sử dụng",
}
_QUESTION_TYPE_LABELS = {
    "MULTIPLE_CHOICE": "Trắc nghiệm 4 lựa chọn",
    "TRUE_FALSE": "Đúng / Sai",
    "SHORT_RESPONSE": "Trả lời ngắn",
    "ESSAY": "Tự luận",
}
_COGNITIVE_LABELS = {
    "KNOW": "Nhận biết",
    "UNDERSTAND": "Thông hiểu",
    "APPLY": "Vận dụng",
}


def _rows(result: Any) -> list[dict[str, Any]]:
    return [
        dict(row)
        for row in (getattr(result, "data", None) or [])
        if isinstance(row, Mapping)
    ]


def _new_working() -> dict[str, Any]:
    return {
        "question_id": None,
        "source_version_id": None,
        "source_status": "NEW",
        "base_version_number": 0,
        "question_code": "",
        "grade_level": 6,
        "question_type_code": "MULTIPLE_CHOICE",
        "cognitive_level_code": "KNOW",
        "prompt_text": "",
        "stimulus_text": "",
        "instruction_text": "",
        "estimated_minutes": 2.0,
        "default_score": 0.25,
        "origin_type": "HUMAN",
        "primary_requirement_code": "",
        "primary_competency_code": "",
        "options": [
            {"option_code": "A", "option_text": "", "is_correct": True},
            {"option_code": "B", "option_text": "", "is_correct": False},
            {"option_code": "C", "option_text": "", "is_correct": False},
            {"option_code": "D", "option_text": "", "is_correct": False},
        ],
        "statements": [
            {"statement_code": "a", "statement_text": "", "correct_value": True},
            {"statement_code": "b", "statement_text": "", "correct_value": True},
            {"statement_code": "c", "statement_text": "", "correct_value": True},
            {"statement_code": "d", "statement_text": "", "correct_value": True},
        ],
        "answer": {
            "exact_answer_text": "",
            "answer_explanation": "",
        },
        "solution_text": "",
        "scoring_steps": [
            {"step_code": "S1", "step_description": "", "step_score": 0.0},
            {"step_code": "S2", "step_description": "", "step_score": 0.0},
            {"step_code": "S3", "step_description": "", "step_score": 0.0},
            {"step_code": "S4", "step_description": "", "step_score": 0.0},
        ],
        "metadata": {},
        "working_token": str(uuid4()),
    }


def candidate_to_working(
    candidate: dict[str, Any],
    *,
    grade_level: int,
    question_type_code: str,
    cognitive_level_code: str,
    default_score: float,
    question_code: str,
    requirement_code: str = "",
    competency_code: str = "",
    origin_type: str = "AI",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize manual and AI candidates into the same saved editor model."""
    working = _new_working()
    answer_value = candidate.get("answer")
    answer = dict(answer_value) if isinstance(answer_value, Mapping) else {
        "exact_answer_text": str(answer_value or ""),
        "answer_explanation": str(candidate.get("answer_explanation") or ""),
    }
    working.update({
        "grade_level": int(grade_level),
        "question_type_code": str(question_type_code),
        "cognitive_level_code": str(cognitive_level_code),
        "default_score": float(default_score),
        "question_code": str(question_code),
        "prompt_text": str(candidate.get("prompt_text") or ""),
        "stimulus_text": str(candidate.get("stimulus_text") or ""),
        "instruction_text": str(candidate.get("instruction_text") or ""),
        "primary_requirement_code": str(requirement_code or ""),
        "primary_competency_code": str(competency_code or ""),
        "origin_type": "AI" if origin_type == "AI" else "HUMAN",
        "answer": answer,
        "solution_text": str(candidate.get("solution") or candidate.get("solution_text") or ""),
        "metadata": dict(metadata or {}),
    })
    working["options"] = [
        {
            "option_code": chr(ord("A") + index),
            "option_text": str(item.get("option_text") or item.get("text") or ""),
            "is_correct": item.get("is_correct") is True,
        }
        for index, item in enumerate(candidate.get("options") or [])
        if isinstance(item, Mapping)
    ][:4] or working["options"]
    working["statements"] = [
        {
            "statement_code": chr(ord("a") + index),
            "statement_text": str(item.get("statement_text") or item.get("text") or ""),
            "correct_value": item.get("correct_value") is True,
        }
        for index, item in enumerate(candidate.get("statements") or [])
        if isinstance(item, Mapping)
    ][:4] or working["statements"]
    steps = candidate.get("scoring_steps") or []
    if isinstance(steps, list) and steps:
        working["scoring_steps"] = [
            {
                "step_code": f"S{index + 1}",
                "step_description": str(item.get("step_description") or item.get("description") or ""),
                "step_score": float(item.get("step_score", item.get("score", 0)) or 0),
            }
            for index, item in enumerate(steps[:12])
            if isinstance(item, Mapping)
        ]
    return working


def _load_versions(client: Any, user_id: str) -> list[dict[str, Any]]:
    items = _rows(
        client.table("assessment_question_items")
        .select(
            "question_id,question_code,grade_level,subject_code,education_level,"
            "current_version_number,lifecycle_status,created_at,updated_at"
        )
        .eq("owner_user_id", user_id)
        .eq("subject_code", "MATH")
        .in_("grade_level", list(GRADES))
        .order("updated_at", desc=True)
        .limit(1000)
        .execute()
    )
    if not items:
        return []

    by_id = {str(row["question_id"]): row for row in items}
    versions: list[dict[str, Any]] = []
    ids = list(by_id)
    for start in range(0, len(ids), 100):
        versions.extend(
            _rows(
                client.table("assessment_question_versions")
                .select(
                    "question_version_id,question_id,version_number,"
                    "question_type_code,cognitive_level_code,prompt_text,"
                    "stimulus_text,instruction_text,estimated_minutes,"
                    "default_score,origin_type,review_status,locked_at,metadata,"
                    "created_at,updated_at"
                )
                .in_("question_id", ids[start : start + 100])
                .order("updated_at", desc=True)
                .execute()
            )
        )
    combined = [
        {**version, "item": by_id[str(version["question_id"])]}
        for version in versions
        if str(version.get("question_id")) in by_id
    ]
    combined.sort(
        key=lambda row: (
            str(row.get("updated_at") or ""),
            int(row.get("version_number") or 0),
        ),
        reverse=True,
    )
    return combined


def _load_detail(client: Any, version_id: str) -> dict[str, list[dict[str, Any]]]:
    specs = (
        (
            "options",
            "assessment_question_options",
            "option_code,option_text,is_correct,sequence_number,feedback_text",
            "sequence_number",
        ),
        (
            "statements",
            "assessment_question_statements",
            "statement_code,statement_text,correct_value,sequence_number,explanation_text",
            "sequence_number",
        ),
        (
            "answers",
            "assessment_question_answers",
            "answer_mode,exact_answer_text,accepted_answers,numeric_answer,tolerance,"
            "unit_text,rounding_rule,answer_explanation",
            None,
        ),
        (
            "solutions",
            "assessment_question_solutions",
            "solution_id,solution_code,solution_text,sequence_number,is_primary,"
            "alternative_method_note",
            "sequence_number",
        ),
        (
            "scoring_steps",
            "assessment_question_scoring_steps",
            "solution_id,step_code,step_description,sequence_number,step_score,"
            "acceptance_note,allows_equivalent_method",
            "sequence_number",
        ),
        (
            "requirements",
            "assessment_question_requirement_links",
            "requirement_code,link_role,sequence_number,notes",
            "sequence_number",
        ),
        (
            "competencies",
            "assessment_question_competency_links",
            "competency_code,link_role,sequence_number,notes",
            "sequence_number",
        ),
    )
    detail: dict[str, list[dict[str, Any]]] = {}
    for key, table, fields, order_field in specs:
        query = client.table(table).select(fields).eq(
            "question_version_id", version_id
        )
        if order_field:
            query = query.order(order_field)
        detail[key] = _rows(query.execute())
    return detail


def _first(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return rows[0] if rows else {}


def _working_from_version(
    row: dict[str, Any],
    detail: dict[str, list[dict[str, Any]]],
    *,
    as_revision: bool,
) -> dict[str, Any]:
    working = _new_working()
    item = dict(row.get("item") or {})
    metadata = dict(row.get("metadata") or {})
    for metadata_key, detail_key, code_field in (
        ("requirement_codes", "requirements", "requirement_code"),
        ("competency_codes", "competencies", "competency_code"),
    ):
        existing_codes = metadata.get(metadata_key) or []
        if not isinstance(existing_codes, list):
            existing_codes = []
        linked_codes = [
            str(link.get(code_field) or "") for link in (detail.get(detail_key) or [])
        ]
        metadata[metadata_key] = list(dict.fromkeys(
            str(code) for code in [*existing_codes, *linked_codes] if str(code).strip()
        ))

    working.update(
        {
            "question_id": row.get("question_id"),
            "source_version_id": row.get("question_version_id"),
            "reactivates_archived_item": bool(
                item.get("lifecycle_status")
                and str(item.get("lifecycle_status")) != "ACTIVE"
            ),
            "source_status": (
                "REJECTED_SOURCE" if as_revision and row.get("review_status") == "REJECTED"
                else "APPROVED_SOURCE" if as_revision
                else str(row.get("review_status") or "")
            ),
            "base_version_number": int(row.get("version_number") or 0),
            "question_code": str(item.get("question_code") or ""),
            "grade_level": int(item.get("grade_level") or 6),
            "question_type_code": str(
                row.get("question_type_code") or "MULTIPLE_CHOICE"
            ),
            "cognitive_level_code": str(
                row.get("cognitive_level_code") or "KNOW"
            ),
            "prompt_text": str(row.get("prompt_text") or ""),
            "stimulus_text": str(row.get("stimulus_text") or ""),
            "instruction_text": str(row.get("instruction_text") or ""),
            "estimated_minutes": float(row.get("estimated_minutes") or 2.0),
            "default_score": float(row.get("default_score") or 0.25),
            "origin_type": str(row.get("origin_type") or "HUMAN"),
            "metadata": metadata,
            "working_token": str(uuid4()),
        }
    )

    options = detail.get("options") or []
    if options:
        working["options"] = [
            {
                "option_code": str(x.get("option_code") or ""),
                "option_text": str(x.get("option_text") or ""),
                "is_correct": bool(x.get("is_correct")),
            }
            for x in options[:4]
        ]

    statements = detail.get("statements") or []
    if statements:
        working["statements"] = [
            {
                "statement_code": str(x.get("statement_code") or ""),
                "statement_text": str(x.get("statement_text") or ""),
                "correct_value": bool(x.get("correct_value")),
            }
            for x in statements[:4]
        ]

    answer = _first(detail.get("answers") or [])
    if answer:
        working["answer"] = {
            "exact_answer_text": str(answer.get("exact_answer_text") or ""),
            "answer_explanation": str(answer.get("answer_explanation") or ""),
        }

    solutions = detail.get("solutions") or []
    primary = next(
        (x for x in solutions if bool(x.get("is_primary"))),
        solutions[0] if solutions else {},
    )
    working["solution_text"] = str(primary.get("solution_text") or "")

    steps = detail.get("scoring_steps") or []
    if steps:
        working["scoring_steps"] = [
            {
                "step_code": str(x.get("step_code") or f"S{i}"),
                "step_description": str(x.get("step_description") or ""),
                "step_score": float(x.get("step_score") or 0.0),
            }
            for i, x in enumerate(steps[:12], 1)
        ]

    requirements = detail.get("requirements") or []
    primary_requirement = next(
        (x for x in requirements if str(x.get("link_role")) == "PRIMARY"),
        requirements[0] if requirements else {},
    )
    working["primary_requirement_code"] = str(
        primary_requirement.get("requirement_code") or ""
    )

    competencies = detail.get("competencies") or []
    primary_competency = next(
        (x for x in competencies if str(x.get("link_role")) == "PRIMARY"),
        competencies[0] if competencies else {},
    )
    working["primary_competency_code"] = str(
        primary_competency.get("competency_code") or ""
    )
    return working


def _cognitive_choices(client: Any, versions: list[dict[str, Any]]) -> list[str]:
    values = {
        str(row.get("cognitive_level_code") or "").strip()
        for row in versions
        if str(row.get("cognitive_level_code") or "").strip()
    }
    try:
        rows = _rows(
            client.table("assessment_cognitive_levels")
            .select("cognitive_level_code")
            .eq("status", "ACTIVE")
            .limit(100)
            .execute()
        )
        values.update(
            str(row.get("cognitive_level_code") or "").strip()
            for row in rows
            if str(row.get("cognitive_level_code") or "").strip()
        )
    except Exception:
        pass
    values.update({"KNOW", "UNDERSTAND", "APPLY"})
    return sorted(values)


def _render_preview(st: Any, working: dict[str, Any]) -> None:
    st.markdown(
        """
<style>
.qst-r2b-preview {
    font-family: "Times New Roman", serif;
    font-size: 24px;
    line-height: 1.5;
}
</style>
""",
        unsafe_allow_html=True,
    )
    st.markdown("### Xem trước như học sinh")
    st.caption(
        f"Lớp {working.get('grade_level')} · "
        f"{working.get('question_type_code')} · "
        f"{working.get('cognitive_level_code')} · "
        f"{working.get('default_score')} điểm"
    )
    stimulus = str(working.get("stimulus_text") or "").strip()
    if stimulus:
        st.markdown(stimulus)
    prompt = str(working.get("prompt_text") or "").strip()
    if prompt:
        st.markdown(
            f'<div class="qst-r2b-preview"><b>Câu hỏi.</b> {prompt}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.warning("Bản nháp chưa có nội dung câu hỏi.")

    kind = str(working.get("question_type_code") or "")
    if kind == "MULTIPLE_CHOICE":
        for option in working.get("options") or []:
            st.markdown(
                f"**{option.get('option_code')}.** "
                f"{option.get('option_text') or '…'}"
            )
    elif kind == "TRUE_FALSE":
        for i, statement in enumerate(working.get("statements") or [], 1):
            st.markdown(
                f"**{i}.** {statement.get('statement_text') or '…'}"
            )
    elif kind == "SHORT_RESPONSE":
        st.text_input(
            "Câu trả lời của học sinh",
            value="",
            disabled=True,
            key="qst_r2b_preview_short",
        )
    elif kind == "ESSAY":
        st.text_area(
            "Bài làm của học sinh",
            value="",
            disabled=True,
            height=140,
            key="qst_r2b_preview_essay",
        )

    with st.expander("Đáp án / lời giải dành cho giáo viên", expanded=False):
        if kind == "MULTIPLE_CHOICE":
            correct = [
                str(x.get("option_code"))
                for x in working.get("options") or []
                if bool(x.get("is_correct"))
            ]
            st.write("Đáp án:", ", ".join(correct) or "Chưa chọn")
        elif kind == "TRUE_FALSE":
            st.write(
                "; ".join(
                    f"{i}. {'Đúng' if x.get('correct_value') else 'Sai'}"
                    for i, x in enumerate(working.get("statements") or [], 1)
                )
            )
        elif kind == "SHORT_RESPONSE":
            st.write(
                "Đáp án:",
                str(
                    (working.get("answer") or {}).get("exact_answer_text")
                    or "Chưa nhập"
                ),
            )

        solution = str(working.get("solution_text") or "").strip()
        if solution:
            st.markdown("**Lời giải**")
            st.markdown(solution)

        if kind == "ESSAY":
            steps = [
                x
                for x in (working.get("scoring_steps") or [])
                if str(x.get("step_description") or "").strip()
            ]
            if steps:
                st.dataframe(
                    [
                        {
                            "Bước": x.get("step_code"),
                            "Mô tả": x.get("step_description"),
                            "Điểm": x.get("step_score"),
                        }
                        for x in steps
                    ],
                    hide_index=True,
                    use_container_width=True,
                )


def _render_editor(
    st: Any,
    *,
    client: Any,
    versions: list[dict[str, Any]],
    state_key: str = WORKING_KEY,
    save_guard: bool = True,
    additional_validator: Callable[[dict[str, Any]], list[str]] | None = None,
) -> bool:
    working = dict(st.session_state.get(state_key) or _new_working())
    token = str(working.get("working_token") or uuid4())
    key = f"qst_editor_{token}"
    status = str(working.get("source_status") or "NEW")

    if status in {"APPROVED_SOURCE", "REJECTED_SOURCE"}:
        st.info(
            "Bạn đang tạo phiên bản mới từ câu đã khóa. Phiên bản trước được giữ nguyên."
        )
    elif status in EDITABLE_STATUSES:
        st.info(f"Đang chỉnh sửa { _STATUS_LABELS.get(status, status) }. Lưu sẽ ghi vào phiên bản nháp hiện tại.")
        if working.get("reactivates_archived_item"):
            st.warning(
                "Câu này đang lưu trữ. Khi lưu thay đổi, câu sẽ được kích hoạt lại trong ngân hàng."
            )
    else:
        st.caption("Câu mới · lưu sẽ tạo bản nháp trong ngân hàng.")

    left, right = st.columns([1, 2])

    current_grade = int(working.get("grade_level") or 6)
    if current_grade not in GRADES:
        current_grade = 6
    grade = left.selectbox(
        "Lớp",
        GRADES,
        index=GRADES.index(current_grade),
        key=f"{key}_grade",
    )

    current_kind = str(
        working.get("question_type_code") or "MULTIPLE_CHOICE"
    )
    if current_kind not in QUESTION_TYPES:
        current_kind = "MULTIPLE_CHOICE"
    kind = left.selectbox(
        "Dạng câu hỏi",
        QUESTION_TYPES,
        index=QUESTION_TYPES.index(current_kind),
        format_func=lambda value: _QUESTION_TYPE_LABELS.get(value, value),
        key=f"{key}_kind",
    )

    cognitive_choices = _cognitive_choices(client, versions)
    current_level = str(working.get("cognitive_level_code") or "KNOW")
    if current_level not in cognitive_choices:
        cognitive_choices.append(current_level)
        cognitive_choices.sort()
    cognitive = left.selectbox(
        "Mức độ nhận thức",
        cognitive_choices,
        index=cognitive_choices.index(current_level),
        format_func=lambda value: f"{_COGNITIVE_LABELS.get(value, value)} · {value}",
        key=f"{key}_cognitive",
    )

    default_score = left.number_input(
        "Điểm",
        min_value=0.01,
        max_value=10.0,
        value=float(working.get("default_score") or 0.25),
        step=0.25,
        key=f"{key}_score",
    )
    estimated_minutes = left.number_input(
        "Thời gian dự kiến (phút)",
        min_value=0.1,
        max_value=120.0,
        value=float(working.get("estimated_minutes") or 2.0),
        step=0.5,
        key=f"{key}_minutes",
    )
    question_code = left.text_input(
        "Mã câu hỏi",
        value=str(working.get("question_code") or ""),
        help="Mã câu phải duy nhất trong ngân hàng của bạn.",
        key=f"{key}_code",
    )

    prompt = right.text_area(
        "Nội dung câu hỏi",
        value=str(working.get("prompt_text") or ""),
        height=170,
        key=f"{key}_prompt",
    )
    stimulus = right.text_area(
        "Ngữ liệu / dữ kiện (nếu có)",
        value=str(working.get("stimulus_text") or ""),
        height=90,
        key=f"{key}_stimulus",
    )
    instruction = right.text_input(
        "Hướng dẫn làm câu",
        value=str(working.get("instruction_text") or ""),
        key=f"{key}_instruction",
    )

    st.markdown("#### Liên kết chuẩn")
    c1, c2 = st.columns(2)
    try:
        requirement_rows = _rows(
            client.table("assessment_learning_requirements")
            .select("requirement_code,requirement_text")
            .eq("grade_level", grade).eq("status", "ACTIVE")
            .order("requirement_code").limit(500).execute()
        )
        competency_rows = _rows(
            client.table("assessment_mathematical_competencies")
            .select("competency_code,competency_name")
            .eq("status", "ACTIVE").order("sequence_number").limit(100).execute()
        )
    except Exception as exc:
        st.warning(f"Chưa tải được danh mục YCCĐ và năng lực: {exc}")
        requirement_rows, competency_rows = [], []
    requirement_labels = {
        str(row["requirement_code"]): f"{row['requirement_code']} · {row['requirement_text']}"
        for row in requirement_rows
    }
    competency_labels = {
        str(row["competency_code"]): f"{row['competency_code']} · {row['competency_name']}"
        for row in competency_rows
    }
    current_requirement = str(working.get("primary_requirement_code") or "")
    current_competency = str(working.get("primary_competency_code") or "")
    requirement_codes = [""] + list(requirement_labels)
    competency_codes = [""] + list(competency_labels)
    if current_requirement and current_requirement not in requirement_codes:
        requirement_codes.append(current_requirement)
        requirement_labels[current_requirement] = current_requirement
    if current_competency and current_competency not in competency_codes:
        competency_codes.append(current_competency)
        competency_labels[current_competency] = current_competency
    requirement = c1.selectbox(
        "YCCĐ chính",
        requirement_codes,
        index=requirement_codes.index(current_requirement),
        format_func=lambda code: requirement_labels.get(code, "Chưa gắn YCCĐ"),
        key=f"{key}_requirement",
    )
    competency = c2.selectbox(
        "Năng lực chính",
        competency_codes,
        index=competency_codes.index(current_competency),
        format_func=lambda code: competency_labels.get(code, "Chưa gắn năng lực"),
        key=f"{key}_competency",
    )
    if not requirement or not competency:
        st.caption("Có thể lưu nháp trước; cần gắn cả YCCĐ và năng lực để gửi câu đi duyệt.")

    options = [dict(x) for x in (working.get("options") or [])]
    while len(options) < 4:
        i = len(options)
        options.append(
            {
                "option_code": chr(ord("A") + i),
                "option_text": "",
                "is_correct": i == 0,
            }
        )

    statements = [dict(x) for x in (working.get("statements") or [])]
    while len(statements) < 4:
        i = len(statements)
        statements.append(
            {
                "statement_code": chr(ord("a") + i),
                "statement_text": "",
                "correct_value": True,
            }
        )

    answer = dict(working.get("answer") or {})
    scoring_steps = [dict(x) for x in (working.get("scoring_steps") or [])]
    scoring_steps = scoring_steps[:12]
    while len(scoring_steps) < 4:
        i = len(scoring_steps) + 1
        scoring_steps.append(
            {
                "step_code": f"S{i}",
                "step_description": "",
                "step_score": 0.0,
            }
        )

    if kind == "MULTIPLE_CHOICE":
        st.markdown("#### Bốn phương án trả lời")
        correct_default = next(
            (
                str(x.get("option_code"))
                for x in options
                if bool(x.get("is_correct"))
            ),
            "A",
        )
        if correct_default not in {"A", "B", "C", "D"}:
            correct_default = "A"
        correct = st.radio(
            "Phương án đúng",
            ("A", "B", "C", "D"),
            index=("A", "B", "C", "D").index(correct_default),
            horizontal=True,
            key=f"{key}_correct_option",
        )
        options = [
            {
                "option_code": code,
                "option_text": st.text_area(
                    f"Phương án {code}",
                    value=str(options[i].get("option_text") or ""),
                    height=75,
                    key=f"{key}_option_{code}",
                ),
                "is_correct": code == correct,
            }
            for i, code in enumerate(("A", "B", "C", "D"))
        ]

    elif kind == "TRUE_FALSE":
        st.markdown("#### Bốn ý Đúng / Sai")
        updated_statements = []
        for i, code in enumerate(("a", "b", "c", "d")):
            cols = st.columns([4, 1])
            updated_statements.append(
                {
                    "statement_code": code,
                    "statement_text": cols[0].text_area(
                        f"Ý {code}",
                        value=str(statements[i].get("statement_text") or ""),
                        height=75,
                        key=f"{key}_statement_{code}",
                    ),
                    "correct_value": cols[1].checkbox(
                        "Đúng",
                        value=bool(statements[i].get("correct_value")),
                        key=f"{key}_statement_correct_{code}",
                    ),
                }
            )
        statements = updated_statements

    elif kind == "SHORT_RESPONSE":
        st.markdown("#### Đáp án ngắn")
        answer["exact_answer_text"] = st.text_input(
            "Đáp án chính xác",
            value=str(answer.get("exact_answer_text") or ""),
            key=f"{key}_exact_answer",
        )
        answer["answer_explanation"] = st.text_area(
            "Giải thích đáp án",
            value=str(answer.get("answer_explanation") or ""),
            height=100,
            key=f"{key}_answer_explanation",
        )

    st.markdown("#### Lời giải")
    solution_text = st.text_area(
        "Lời giải chính",
        value=str(working.get("solution_text") or ""),
        height=180,
        key=f"{key}_solution",
    )

    add_scoring_step = False
    if kind == "ESSAY":
        st.markdown("#### Thang điểm")
        updated_steps = []
        for i in range(len(scoring_steps)):
            cols = st.columns([1, 5, 1.4])
            updated_steps.append(
                {
                    "step_code": cols[0].text_input(
                        "Bước",
                        value=str(
                            scoring_steps[i].get("step_code") or f"S{i + 1}"
                        ),
                        key=f"{key}_step_code_{i}",
                    ),
                    "step_description": cols[1].text_input(
                        "Nội dung chấm",
                        value=str(
                            scoring_steps[i].get("step_description") or ""
                        ),
                        key=f"{key}_step_description_{i}",
                    ),
                    "step_score": cols[2].number_input(
                        "Điểm",
                        min_value=0.0,
                        max_value=10.0,
                        value=float(scoring_steps[i].get("step_score") or 0.0),
                        step=0.25,
                        key=f"{key}_step_score_{i}",
                    ),
                }
            )
        scoring_steps = updated_steps
        if len(scoring_steps) < 12:
            add_scoring_step = st.button("＋ Thêm bước chấm", key=f"{key}_add_scoring_step")

    updated = {
        **working,
        "working_token": token,
        "grade_level": grade,
        "question_type_code": kind,
        "cognitive_level_code": cognitive,
        "default_score": default_score,
        "estimated_minutes": estimated_minutes,
        "question_code": question_code.strip(),
        "prompt_text": prompt.strip(),
        "stimulus_text": stimulus.strip(),
        "instruction_text": instruction.strip(),
        "primary_requirement_code": requirement.strip(),
        "primary_competency_code": competency.strip(),
        "options": options,
        "statements": statements,
        "answer": answer,
        "solution_text": solution_text.strip(),
        "scoring_steps": scoring_steps,
    }
    if add_scoring_step:
        updated["scoring_steps"].append({
            "step_code": f"S{len(updated['scoring_steps']) + 1}",
            "step_description": "",
            "step_score": 0.0,
        })
    if kind == "MULTIPLE_CHOICE":
        updated["answer"] = {**answer, "exact_answer_text": correct}
    elif kind == "TRUE_FALSE":
        updated["answer"] = {
            **answer,
            "exact_answer_text": "; ".join(
                f"{item['statement_code']}) {'Đúng' if item['correct_value'] else 'Sai'}"
                for item in statements
            ),
        }
    st.session_state[state_key] = updated

    issues = _working_issues(updated, versions)
    if additional_validator is not None:
        issues.extend(additional_validator(updated))
    for issue in issues:
        st.warning(issue)
    source_status = str(updated.get("source_status") or "NEW")
    if source_status in EDITABLE_STATUSES:
        if updated.get("reactivates_archived_item"):
            save_label = "Lưu thay đổi và kích hoạt lại"
            success_message = "Đã cập nhật và kích hoạt lại câu hỏi trong ngân hàng."
        else:
            save_label = "Lưu thay đổi"
            success_message = "Đã cập nhật bản nháp trong ngân hàng câu hỏi."
    elif source_status in {"APPROVED_SOURCE", "REJECTED_SOURCE"}:
        save_label = "Tạo phiên bản sửa"
        success_message = "Đã tạo phiên bản sửa mới; bản trước được giữ nguyên."
    elif updated.get("origin_type") == "AI":
        save_label = "Lưu câu AI vào ngân hàng"
        success_message = "Đã lưu câu hỏi AI vào ngân hàng."
    else:
        save_label = "Lưu bản nháp vào ngân hàng"
        success_message = "Đã lưu bản nháp vào ngân hàng câu hỏi."

    if st.button(
        save_label,
        type="primary",
        use_container_width=True,
        disabled=bool(issues) or not save_guard,
        key=f"{key}_save_to_bank",
    ):
        try:
            response = client.rpc("save_assessment_question_draft", {
                "target_question_id": updated.get("question_id"),
                "target_source_version_id": updated.get("source_version_id"),
                "target_candidate": updated,
                "target_grade_level": updated["grade_level"],
                "target_question_type_code": updated["question_type_code"],
                "target_cognitive_level_code": updated["cognitive_level_code"],
                "target_score": updated["default_score"],
                "target_estimated_minutes": updated["estimated_minutes"],
                "target_question_code": updated["question_code"],
                "target_primary_requirement_code": updated["primary_requirement_code"] or None,
                "target_primary_competency_code": updated["primary_competency_code"] or None,
                "target_origin_type": updated.get("origin_type") or "HUMAN",
                "target_initial_status": "AI_PROPOSED" if updated.get("origin_type") == "AI" else "DRAFT",
                "target_metadata": updated.get("metadata") or {},
            }).execute()
            if not getattr(response, "data", None):
                raise ValueError("CSDL không trả về mã phiên bản câu hỏi vừa lưu.")
            st.success(success_message)
            return True
        except Exception as exc:
            st.error(f"Không lưu được câu hỏi: {exc}")

    st.divider()
    _render_preview(st, updated)
    return False


def _working_issues(working: dict[str, Any], versions: list[dict[str, Any]]) -> list[str]:
    issues: list[str] = []
    if not str(working.get("question_code") or "").strip():
        issues.append("Nhập mã câu hỏi.")
    if not str(working.get("prompt_text") or "").strip():
        issues.append("Nhập nội dung câu hỏi.")
    if not str(working.get("solution_text") or "").strip():
        issues.append("Nhập lời giải.")
    if float(working.get("default_score") or 0) <= 0:
        issues.append("Điểm của câu phải lớn hơn 0.")
    code = str(working.get("question_code") or "").strip().casefold()
    question_id = str(working.get("question_id") or "")
    if any(
        str((row.get("item") or {}).get("question_code") or "").casefold() == code
        and str(row.get("question_id") or "") != question_id
        for row in versions
    ):
        issues.append("Mã câu hỏi này đã được dùng trong ngân hàng của bạn.")
    kind = str(working.get("question_type_code") or "")
    if kind == "MULTIPLE_CHOICE":
        options = working.get("options") or []
        if len(options) != 4 or any(not str(row.get("option_text") or "").strip() for row in options):
            issues.append("Trắc nghiệm cần đủ bốn phương án có nội dung.")
        elif sum(bool(row.get("is_correct")) for row in options) != 1:
            issues.append("Chọn đúng một phương án đúng.")
    elif kind == "TRUE_FALSE":
        statements = working.get("statements") or []
        if len(statements) != 4 or any(not str(row.get("statement_text") or "").strip() for row in statements):
            issues.append("Dạng đúng/sai cần đủ bốn nhận định có nội dung.")
    elif kind == "SHORT_RESPONSE":
        answer = working.get("answer") or {}
        if not str(answer.get("exact_answer_text") or "").strip():
            issues.append("Nhập đáp án ngắn.")
    elif kind == "ESSAY":
        steps = [
            row for row in (working.get("scoring_steps") or [])
            if str(row.get("step_description") or "").strip() and float(row.get("step_score") or 0) > 0
        ]
        if not steps:
            issues.append("Tự luận cần ít nhất một bước chấm có điểm.")
        elif abs(sum(float(row["step_score"]) for row in steps) - float(working["default_score"])) > 0.0001:
            issues.append("Tổng điểm các bước chấm phải bằng điểm câu hỏi.")
    return issues


def render_question_editor(
    *, st: Any, client: Any, versions: list[dict[str, Any]], state_key: str = WORKING_KEY,
    save_guard: bool = True,
    additional_validator: Callable[[dict[str, Any]], list[str]] | None = None,
) -> bool:
    """Shared manual/AI editor that saves one validated question transactionally."""
    return _render_editor(st, client=client, versions=versions, state_key=state_key,
                          save_guard=save_guard, additional_validator=additional_validator)


def render_question_studio(*, st: Any, client: Any, user_id: str, navigate=None) -> None:
    """Render the bank, reusable editor and review entry point."""
    if navigate is not None:
        from portal_v2.ui.assessment_workflow_ui import render_assessment_workflow_header

        render_assessment_workflow_header(
            st,
            current_step="questions",
            title="Ngân hàng câu hỏi",
            description=(
                "Tạo câu thủ công hoặc bằng AI, chỉnh sửa bản nháp, gửi duyệt "
                "và theo dõi trạng thái tại một nơi."
            ),
            navigate=navigate,
        )
    else:
        st.title("📚 Ngân hàng câu hỏi")
        st.caption("Tạo câu thủ công hoặc bằng AI, chỉnh sửa bản nháp, gửi duyệt và theo dõi trạng thái tại một nơi.")
    st.info("Câu đã duyệt luôn được giữ nguyên. Khi sửa câu đã duyệt, hệ thống tạo phiên bản mới để gửi duyệt lại.")
    if navigate is not None and st.button("✨ Tạo câu theo nội dung SGK bằng AI", key="qst_open_content_ai"):
        st.session_state["qst_open_ai_content"] = True
        st.session_state["content_ai_workspace_view"] = "Soạn câu hỏi mới"
        navigate("AI xây dựng ngân hàng câu hỏi")
        st.rerun()

    if client is None:
        st.error("Chưa có kết nối Supabase.")
        return

    try:
        versions = _load_versions(client, user_id)
    except Exception as exc:
        st.error(f"Không tải được Ngân hàng câu hỏi: {exc}")
        return

    requested_mode = st.session_state.pop("qst_requested_mode", "")
    if requested_mode == "Soạn & chỉnh sửa" and WORKING_KEY not in st.session_state:
        st.session_state[WORKING_KEY] = _new_working()

    current_versions = [row for row in versions if int(row.get("version_number") or 0) ==
                        int((row.get("item") or {}).get("current_version_number") or 0)]
    counts: dict[str, int] = {}
    for row in current_versions:
        status = str(row.get("review_status") or "UNKNOWN")
        counts[status] = counts.get(status, 0) + 1

    metrics = st.columns(4)
    metrics[0].metric("Câu hiện tại", len(current_versions))
    metrics[1].metric("Bản nháp", counts.get("DRAFT", 0) + counts.get("AI_PROPOSED", 0))
    metrics[2].metric("Chờ duyệt", counts.get("PENDING_REVIEW", 0))
    metrics[3].metric("Đã duyệt", counts.get("APPROVED", 0))

    editor_open = bool(st.session_state.get("qst_editor_open"))
    if requested_mode == "Soạn & chỉnh sửa":
        editor_open = True
        st.session_state["qst_editor_open"] = True

    if editor_open:
        editor_tab, bank_tab, preview_tab = st.tabs(
            ["✍️ Soạn & chỉnh sửa", "📖 Ngân hàng", "👁️ Xem trước"]
        )
        st.info("Bắt đầu nhập câu mới hoặc mở câu nháp để chỉnh sửa ngay tại đây.")
    else:
        bank_tab, editor_tab, preview_tab = st.tabs(
            ["📖 Ngân hàng", "✍️ Soạn & chỉnh sửa", "👁️ Xem trước"]
        )

    with bank_tab:
        include_history = st.toggle("Hiện lịch sử phiên bản", value=False, key="qst_include_history")
        bank_rows = versions if include_history else current_versions
        if not bank_rows:
            st.info(
                "Tài khoản chưa có câu hỏi Toán 6–9. "
                "Bạn có thể tạo bản nháp làm việc mới."
            )
        else:
            f1, f2, f3, f4 = st.columns(4)
            grade_filter = f1.selectbox(
                "Lọc lớp",
                ("Tất cả", 6, 7, 8, 9),
                key="qst_r2b_filter_grade",
            )
            statuses = sorted(
                {
                    str(row.get("review_status") or "")
                    for row in bank_rows
                    if str(row.get("review_status") or "")
                }
            )
            status_filter = f2.selectbox(
                "Lọc trạng thái",
                ["Tất cả", *statuses],
                format_func=lambda value: "Tất cả" if value == "Tất cả" else _STATUS_LABELS.get(value, value),
                key="qst_r2b_filter_status",
            )
            types = sorted(
                {
                    str(row.get("question_type_code") or "")
                    for row in bank_rows
                    if str(row.get("question_type_code") or "")
                }
            )
            type_filter = f3.selectbox(
                "Lọc dạng",
                ["Tất cả", *types],
                format_func=lambda value: "Tất cả" if value == "Tất cả" else _QUESTION_TYPE_LABELS.get(value, value),
                key="qst_r2b_filter_type",
            )
            cognitive_levels = sorted(
                {
                    str(row.get("cognitive_level_code") or "")
                    for row in bank_rows
                    if str(row.get("cognitive_level_code") or "")
                }
            )
            cognitive_filter = f4.selectbox(
                "Lọc mức độ",
                ["Tất cả", *cognitive_levels],
                format_func=lambda value: (
                    "Tất cả" if value == "Tất cả"
                    else _COGNITIVE_LABELS.get(value, value)
                ),
                key="qst_r2b_filter_cognitive",
            )

            filtered = []
            search_col, sort_col = st.columns((2, 1))
            search = search_col.text_input(
                "Tìm theo mã hoặc nội dung", key="qst_search_bank"
            ).strip().casefold()
            sort_by = sort_col.selectbox(
                "Sắp xếp",
                ("Mới cập nhật", "Mã câu A–Z", "Khối lớp"),
                key="qst_sort_bank",
            )
            for row in bank_rows:
                item = dict(row.get("item") or {})
                if (
                    grade_filter != "Tất cả"
                    and int(item.get("grade_level") or 0) != int(grade_filter)
                ):
                    continue
                if (
                    status_filter != "Tất cả"
                    and str(row.get("review_status")) != status_filter
                ):
                    continue
                if (
                    type_filter != "Tất cả"
                    and str(row.get("question_type_code")) != type_filter
                ):
                    continue
                if (
                    cognitive_filter != "Tất cả"
                    and str(row.get("cognitive_level_code")) != cognitive_filter
                ):
                    continue
                if search and search not in str((row.get("item") or {}).get("question_code", "")).casefold() and search not in str(row.get("prompt_text") or "").casefold():
                    continue
                filtered.append(row)

            if sort_by == "Mã câu A–Z":
                filtered.sort(
                    key=lambda row: str(
                        (row.get("item") or {}).get("question_code") or ""
                    ).casefold()
                )
            elif sort_by == "Khối lớp":
                filtered.sort(
                    key=lambda row: (
                        int((row.get("item") or {}).get("grade_level") or 0),
                        str((row.get("item") or {}).get("question_code") or "").casefold(),
                    )
                )

            st.caption(f"Đang hiển thị {len(filtered)} / {len(bank_rows)} câu hỏi.")

            table_rows = [
                {
                    "Mã câu": (row.get("item") or {}).get("question_code"),
                    "Lớp": (row.get("item") or {}).get("grade_level"),
                    "Phiên bản": row.get("version_number"),
                    "Trạng thái": _STATUS_LABELS.get(
                        str(row.get("review_status") or ""), row.get("review_status")
                    ),
                    "Vòng đời": (
                        "Đang sử dụng"
                        if str((row.get("item") or {}).get("lifecycle_status") or "") == "ACTIVE"
                        else "Đã lưu trữ"
                    ),
                    "Dạng": _QUESTION_TYPE_LABELS.get(
                        str(row.get("question_type_code") or ""),
                        row.get("question_type_code"),
                    ),
                    "Mức độ": _COGNITIVE_LABELS.get(
                        str(row.get("cognitive_level_code") or ""),
                        row.get("cognitive_level_code"),
                    ),
                    "Điểm": row.get("default_score"),
                    "Câu hỏi": row.get("prompt_text"),
                }
                for row in filtered
            ]
            if table_rows:
                st.dataframe(table_rows, hide_index=True, use_container_width=True)
            else:
                st.info("Không có câu hỏi phù hợp với bộ lọc hiện tại.")

            if filtered:
                lookup = {
                    str(row["question_version_id"]): row for row in filtered
                }
                selected = st.selectbox(
                    "Chọn câu hỏi",
                    list(lookup),
                    format_func=lambda version_id: (
                        f"{(lookup[version_id].get('item') or {}).get('question_code', '')}"
                        f" · v{lookup[version_id].get('version_number')}"
                        f" · {_STATUS_LABELS.get(str(lookup[version_id].get('review_status') or ''), lookup[version_id].get('review_status'))}"
                        f" · {'Đang sử dụng' if str((lookup[version_id].get('item') or {}).get('lifecycle_status') or '') == 'ACTIVE' else 'Đã lưu trữ'}"
                        f" · {str(lookup[version_id].get('prompt_text') or '')[:85]}"
                    ),
                    key="qst_r2b_selected_version",
                )
                row = lookup[selected]
                try:
                    detail = _load_detail(client, selected)
                except Exception as exc:
                    st.error(f"Không tải đủ chi tiết câu hỏi: {exc}")
                    detail = {}

                st.markdown("#### Nội dung")
                st.markdown(str(row.get("prompt_text") or ""))
                status = str(row.get("review_status") or "")
                lifecycle_label = (
                    "Đang sử dụng" if str((row.get("item") or {}).get("lifecycle_status") or "") == "ACTIVE"
                    else "Đã lưu trữ"
                )
                st.caption(f"{_STATUS_LABELS.get(status, status)} · Lớp {(row.get('item') or {}).get('grade_level')} · v{row.get('version_number')} · {lifecycle_label}")
                action = st.columns(3)[0]
                is_current_version = int(row.get("version_number") or 0) == int(
                    (row.get("item") or {}).get("current_version_number") or 0
                )
                item_is_active = str((row.get("item") or {}).get("lifecycle_status") or "") == "ACTIVE"

                if status in EDITABLE_STATUSES and is_current_version:
                    if action.button(
                        "✏️ Chỉnh sửa câu hỏi" if item_is_active else "♻️ Khôi phục và chỉnh sửa",
                        use_container_width=True,
                        key=f"qst_r2b_edit_{selected}",
                    ):
                        st.session_state[WORKING_KEY] = _working_from_version(
                            row, detail, as_revision=False
                        )
                        st.session_state["qst_editor_open"] = True
                        st.session_state["qst_requested_mode"] = "Soạn & chỉnh sửa"
                        st.rerun()
                elif status in {"APPROVED", "REJECTED"} and is_current_version and item_is_active:
                    if action.button(
                        "♻️ Tạo phiên bản sửa từ câu này",
                        use_container_width=True,
                        key=f"qst_r2b_revision_{selected}",
                    ):
                        st.session_state[WORKING_KEY] = _working_from_version(
                            row, detail, as_revision=True
                        )
                        st.session_state["qst_editor_open"] = True
                        st.session_state["qst_requested_mode"] = "Soạn & chỉnh sửa"
                        st.rerun()
                else:
                    action.button(
                        "🔒 Câu đã lưu trữ" if not item_is_active else
                        "🔒 Chỉ xem bản lịch sử" if not is_current_version or status in {"APPROVED", "REJECTED"} else "🔒 Chỉ xem",
                        disabled=True,
                        use_container_width=True,
                        key=f"qst_r2b_readonly_{selected}",
                    )

                if status in EDITABLE_STATUSES and is_current_version and item_is_active:
                    review_col = st.columns(3)[1]
                    if review_col.button("Gửi duyệt", key=f"qst_submit_{selected}", use_container_width=True):
                        try:
                            client.rpc("submit_assessment_question_for_review", {
                                "target_question_version_id": selected,
                            }).execute()
                            st.success("Đã gửi câu hỏi đi duyệt.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"Chưa thể gửi duyệt: {exc}. Kiểm tra đáp án, lời giải, YCCĐ và năng lực chính.")

                with st.expander(
                    "Chi tiết đáp án / lời giải / liên kết",
                    expanded=False,
                ):
                    for title, key in (
                        ("Phương án", "options"),
                        ("Mệnh đề", "statements"),
                        ("Đáp án", "answers"),
                        ("Lời giải", "solutions"),
                        ("Thang điểm", "scoring_steps"),
                        ("YCCĐ", "requirements"),
                        ("Năng lực", "competencies"),
                    ):
                        rows = detail.get(key) or []
                        if rows:
                            st.markdown(f"**{title}**")
                            st.dataframe(
                                rows,
                                hide_index=True,
                                use_container_width=True,
                            )

        if st.button(
            "➕ Tạo câu hỏi mới",
            type="primary",
            key="qst_r2b_new_question",
        ):
            st.session_state[WORKING_KEY] = _new_working()
            st.session_state["qst_editor_open"] = True
            st.session_state["qst_requested_mode"] = "Soạn & chỉnh sửa"
            st.rerun()

    with editor_tab:
        if st.session_state.get("qst_editor_open"):
            if st.button("← Quay lại ngân hàng", key="qst_return_to_bank"):
                st.session_state["qst_editor_open"] = False
                st.rerun()
        if _render_editor(st, client=client, versions=versions):
            st.session_state[WORKING_KEY] = _new_working()
            st.session_state["qst_editor_open"] = False
            st.rerun()

    with preview_tab:
        _render_preview(
            st,
            dict(st.session_state.get(WORKING_KEY) or _new_working()),
        )

