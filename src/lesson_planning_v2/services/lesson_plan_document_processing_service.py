from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from dataclasses import replace
from datetime import datetime
from inspect import Parameter, signature
from typing import Any, Callable

from document_intelligence.contracts import (
    DocumentField,
)
from document_intelligence.lesson_plan_modification_plan import (
    LessonPlanModificationPlan,
)
from document_intelligence.lesson_plan_preview import (
    LessonPlanIntelligencePreviewService,
)
import tempfile

from document_standardization import (
    LessonPlanAiRevisionOverlay,
    LessonPlanDocumentPipeline,
    LessonPlanStandardizationOptions,
    LessonPlanWordStandardizer,
)
from lesson_planning_v2.services.scheduled_lesson_context_service import (
    ScheduledLessonContextService,
)

@dataclass(frozen=True)
class LessonPlanDocumentProcessingResult:
    output_name: str
    output_bytes: bytes
    unresolved_fields: tuple[str, ...]
    review_warnings: tuple[str, ...] = ()
    # G1B_A5E_PIPELINE_EVIDENCE_FIELDS
    context_result: object | None = None
    standardization_report: object | None = None
    # V14B6N_R7B2B_DOCUMENT_INTELLIGENCE_SEAM
    document_analysis: object | None = None
    document_ai_used: bool = False
    document_ai_failed: bool = False
    document_intelligence_error: str | None = None


class LessonPlanDocumentProcessingService:
    """
    Application boundary between weekly-schedule UI
    and lesson-plan document processing.

    The renderer supplies schedule metadata and DOCX
    bytes. Physical workspace handling and document
    pipeline execution belong here.
    """

    def __init__(
        self,
        *,
        profile_path: Path,
        profile: dict[str, object] | None = None,
        document_analyzer=None,
    ) -> None:
        self._profile_path = Path(
            profile_path
        )
        self._profile = (
            dict(profile)
            if isinstance(profile, dict)
            else None
        )
        self._document_analyzer = document_analyzer
    @staticmethod
    def apply_modification_plan(
        *,
        context,
        modification_plan,
    ):
        from lesson_planning_v2.contexts import (
            ScheduledLessonContext,
        )

        if not isinstance(
            context,
            ScheduledLessonContext,
        ):
            raise TypeError(
                "context must be ScheduledLessonContext"
            )

        if not isinstance(
            modification_plan,
            LessonPlanModificationPlan,
        ):
            raise TypeError(
                "modification_plan must be "
                "LessonPlanModificationPlan"
            )

        if modification_plan.is_empty:
            return context

        changes = {}

        class_name = modification_plan.value_for(
            DocumentField.CLASS_NAME
        )
        if class_name is not None:
            changes["class_id"] = class_name

        curriculum_period = (
            modification_plan.value_for(
                DocumentField.CURRICULUM_PERIOD
            )
        )
        if curriculum_period is not None:
            try:
                parsed_period = int(
                    curriculum_period
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    "curriculum_period must be "
                    "a positive integer"
                ) from error

            if parsed_period <= 0:
                raise ValueError(
                    "curriculum_period must be "
                    "a positive integer"
                )

            changes[
                "curriculum_period"
            ] = parsed_period

        lesson_title = modification_plan.value_for(
            DocumentField.LESSON_TITLE
        )
        if lesson_title is not None:
            changes["lesson_title"] = lesson_title

        drafting_date = modification_plan.value_for(
            DocumentField.DRAFTING_DATE
        )
        if drafting_date is not None:
            changes["drafting_date"] = (
                LessonPlanDocumentProcessingService
                ._parse_review_date(
                    drafting_date
                )
            )

        teaching_date = modification_plan.value_for(
            DocumentField.TEACHING_DATE
        )
        if teaching_date is not None:
            changes["teaching_date"] = (
                LessonPlanDocumentProcessingService
                ._parse_review_date(
                    teaching_date
                )
            )

        return replace(
            context,
            **changes,
        )

    @staticmethod
    def _parse_review_date(value):
        try:
            return datetime.strptime(
                value,
                "%d/%m/%Y",
            ).date()
        except (TypeError, ValueError) as error:
            raise ValueError(
                "date must use DD/MM/YYYY format"
            ) from error

    def process(
        self,
        *,
        row,
        drafting_date: date | None,
        content: bytes,
        original_name: str,
        modification_plan: LessonPlanModificationPlan | None = None,
        options: LessonPlanStandardizationOptions | None = None,
        original_content: bytes | None = None,
        ai_revised_text: str = "",
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> LessonPlanDocumentProcessingResult:
        safe_name = Path(
            original_name
        ).name

        if not safe_name.lower().endswith(
            ".docx"
        ):
            raise ValueError(
                "Only .docx lesson-plan files "
                "are accepted."
            )

        if not content:
            raise ValueError(
                "Lesson-plan file must not be empty."
            )

        context = (
            ScheduledLessonContextService()
            .build_from_weekly_schedule_row(
                row,
                drafting_date=drafting_date,
            )
        )
        # G1B_13H1R4B5M_PROCESSING_CONTEXT_TRACE
        stashed_context_type = type(context)

        if modification_plan is not None:
            context = self.apply_modification_plan(
                context=context,
                modification_plan=modification_plan,
            )

        output_name = (
            f"{Path(safe_name).stem}"
            ".lbg-standardized.docx"
        )

        resolved_options = (
            options
            or LessonPlanStandardizationOptions()
        )

        if not resolved_options.has_selected_operation:
            raise ValueError(
                "At least one standardization operation must be selected."
            )

        with tempfile.TemporaryDirectory(
            prefix="lbg-lesson-plan-"
        ) as workspace_name:
            workspace = Path(
                workspace_name
            )

            working_source = workspace / safe_name
            source = working_source
            output = workspace / output_name

            report_path = (
                workspace
                / (
                    f"{Path(safe_name).stem}"
                    ".lbg-standardization-report.json"
                )
            )

            working_source.write_bytes(
                content
            )

            # V14B6N_R7B2B_DOCUMENT_INTELLIGENCE_READ_ONLY
            document_analysis = None
            document_ai_used = False
            document_ai_failed = False
            document_intelligence_error = None

            if self._document_analyzer is not None:
                try:
                    intelligence_preview = (
                        LessonPlanIntelligencePreviewService(
                            analyzer=self._document_analyzer
                        )
                        .preview(source=working_source)
                    )
                    document_analysis = intelligence_preview.analysis
                    document_ai_used = bool(
                        intelligence_preview.ai_used
                    )
                    document_ai_failed = bool(
                        intelligence_preview.ai_failed
                    )
                except Exception as error:
                    # Intelligence is advisory only. Standardization
                    # must continue on the deterministic canonical path.
                    document_ai_failed = True
                    document_intelligence_error = type(error).__name__

            review_warnings: tuple[str, ...] = ()
            if (
                resolved_options.preserve_original_maximum
                or str(ai_revised_text or "").strip()
            ):
                if original_content:
                    original_source = workspace / (
                        "original-" + safe_name
                    )
                    original_source.write_bytes(
                        bytes(original_content)
                    )
                    source = workspace / (
                        "preservation-overlay-" + safe_name
                    )
                    try:
                        overlay_result = (
                            LessonPlanAiRevisionOverlay().apply(
                                source=original_source,
                                output=source,
                                revised_text=ai_revised_text,
                            )
                        )
                        review_warnings = overlay_result.warnings
                    except Exception as error:
                        from shutil import copyfile

                        copyfile(original_source, source)
                        review_warnings = (
                            "Không thể ánh xạ an toàn thay đổi AI; "
                            "hệ thống đã dùng nguyên bản Word gốc: "
                            + str(error),
                        )
                else:
                    review_warnings = (
                        "Không có Word gốc trong phiên; chế độ giữ nguyên "
                        "tối đa được áp dụng trên bản làm việc hiện có.",
                    )

            standardizer = (
                LessonPlanWordStandardizer(
                    self._profile
                )
                if self._profile is not None
                else LessonPlanWordStandardizer.from_json(
                    self._profile_path
                )
            )

            pipeline = (
                LessonPlanDocumentPipeline(
                    standardizer=standardizer
                )
            )

            pipeline_arguments = {
                "source": source,
                "output": output,
                "report_path": report_path,
                "context": context,
            }
            # Preserve compatibility with injected/legacy pipelines that do
            # not yet expose the optional monitoring callback.
            process_parameters = signature(pipeline.process).parameters
            accepts_extra_keywords = any(
                item.kind is Parameter.VAR_KEYWORD
                for item in process_parameters.values()
            )
            if "progress_callback" in process_parameters or accepts_extra_keywords:
                pipeline_arguments["progress_callback"] = progress_callback
            if options is not None:
                pipeline_arguments["options"] = resolved_options

            result = pipeline.process(**pipeline_arguments)

            output_bytes = (
                output.read_bytes()
            )

        return (
            LessonPlanDocumentProcessingResult(
                output_name=output_name,
                output_bytes=output_bytes,
                unresolved_fields=(
                    result
                    .context_result
                    .unresolved_fields
                ),
                review_warnings=review_warnings,
                # G1B_A5E_PIPELINE_EVIDENCE_RETURN
                context_result=result.context_result,
                standardization_report=getattr(result, "standardization_report", None),
                document_analysis=document_analysis,
                document_ai_used=document_ai_used,
                document_ai_failed=document_ai_failed,
                document_intelligence_error=document_intelligence_error,
            )
        )


def get_lesson_plan_document_processing_service(
    *,
    profile_path: Path,
) -> LessonPlanDocumentProcessingService:
    return LessonPlanDocumentProcessingService(
        profile_path=profile_path
    )
