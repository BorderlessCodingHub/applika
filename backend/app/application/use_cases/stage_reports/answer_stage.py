"""Answer a stage: write the event's own report, or its skip (ADR-0029).

The managed lists are read once per write (:class:`ReportCatalog`); the
answer is checked first (:meth:`StageAnswerer.check`) and written later
(:meth:`StageAnswerer.write`, a flush in the caller's transaction), so a
write that carries several answers refuses before it stores anything.

* One row per event, owned by the event's user; replacing it keeps its
  ``public_id``.
* A report (not a skip) says the stage happened: an event logged as not
  happened, or never asked, is set ``occurred = true``.
* The stage a report names is a copy: remapping the interview type later
  never changes it (R-012).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from app.application.dto.stage_report import OwnReportDTO, ReportInputDTO
from app.application.use_cases.stage_reports.report_state import (
    TypedStageEvent,
)
from app.application.use_cases.stage_reports.validate_report import (
    CatalogStage,
    CatalogTopic,
    validate_report,
)
from app.core.enums import (
    SYSTEM_REPORT_STAGE_TYPE,
    EventType,
    InterviewType,
    ReportKind,
)
from app.domain.models import (
    InterviewTypeModel,
    ReportStageTypeModel,
    StageReportModel,
    TimelineEventModel,
)
from app.domain.repositories.stage_report_repository import (
    ReportContent,
    StageReportRepository,
)


@dataclass(frozen=True)
class ReportCatalog:
    """The managed lists a report is checked against."""

    # Every stage type by key, archived ones too, ``other`` last.
    stages: Mapping[str, CatalogStage] = field(default_factory=dict)
    active: frozenset[str] = frozenset()
    # Interview type key -> the stage type key it pre-fills.
    prefill: Mapping[str, str] = field(default_factory=dict)
    # Interview type key -> its English name (the refusal names the stage).
    names: Mapping[str, str] = field(default_factory=dict)

    @classmethod
    def from_rows(
        cls,
        stages: Sequence[ReportStageTypeModel],
        types: Sequence[InterviewTypeModel],
    ) -> 'ReportCatalog':
        return cls(
            stages={
                row.key: CatalogStage(
                    id=row.id,
                    key=row.key,
                    topics=tuple(
                        CatalogTopic(
                            id=topic.id,
                            label_en=topic.label_en,
                            label_pt_br=topic.label_pt_br,
                        )
                        for topic in row.topics
                    ),
                )
                for row in stages
            },
            active=frozenset(
                row.key for row in stages if row.archived_at is None
            ),
            prefill={row.key: row.report_stage_type.key for row in types},
            names={row.key: row.name_en for row in types},
        )

    def allowed(self, current: str | None) -> dict[str, CatalogStage]:
        """The stages a report may name: the active ones, plus the one a
        replaced report already holds."""
        return {
            key: stage
            for key, stage in self.stages.items()
            if key in self.active or key == current
        }

    def default_stage(self, interview_type: str | None) -> str:
        return self.prefill.get(
            interview_type or InterviewType.UNKNOWN.value,
            SYSTEM_REPORT_STAGE_TYPE,
        )

    def stage_label(self, event: TypedStageEvent) -> str:
        """The stage as the refusal names it: "Technical interview",
        "Offer", "Denied"."""
        if event.event_type is EventType.INTERVIEW:
            key = event.interview_type or InterviewType.UNKNOWN.value
            return f'{self.names.get(key, key)} interview'
        return event.event_type.value.capitalize()


async def load_catalog(report_repo: StageReportRepository) -> ReportCatalog:
    return ReportCatalog.from_rows(*await report_repo.load_catalog())


def report_kind(event_type: EventType) -> ReportKind:
    return ReportKind(event_type.value)


class StageAnswerer:
    def __init__(
        self, report_repo: StageReportRepository, catalog: ReportCatalog
    ) -> None:
        self.report_repo = report_repo
        self.catalog = catalog

    def check(
        self,
        event_type: EventType,
        interview_type: str | None,
        data: ReportInputDTO,
        existing: StageReportModel | None = None,
    ) -> ReportContent:
        current = (
            existing.report_stage_type.key
            if existing is not None and existing.report_stage_type is not None
            else None
        )
        return validate_report(
            report_kind(event_type),
            data,
            self.catalog.allowed(current),
            self.catalog.default_stage(interview_type),
        )

    async def write(
        self,
        event: TimelineEventModel,
        content: ReportContent,
        existing: StageReportModel | None = None,
    ) -> StageReportModel:
        if not content.skipped and event.occurred is not True:
            event.occurred = True
        return await self.report_repo.save(
            event.id, event.user_id, content, existing
        )


def own_report(report: StageReportModel | None) -> OwnReportDTO | None:
    """The author's own view of ``report`` (topics and stage loaded)."""
    if report is None:
        return None
    return OwnReportDTO(
        public_id=report.public_id,
        kind=ReportKind(report.kind),
        skipped=report.skipped,
        stage_type=(
            report.report_stage_type.key
            if report.report_stage_type is not None
            else None
        ),
        stage_name=report.stage_name,
        topics=[topic.label for topic in report.topics],
        difficulty=report.difficulty,
        notes=report.notes,
        how=report.how,
        feedback=report.feedback,
        negotiation=report.negotiation,
    )
