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

    def label(self, event_type: EventType, interview_type: str | None) -> str:
        """A stage as the refusal and the reminders name it: "Technical
        interview" (an archived type by its name too), "Offer", "Denied"."""
        if event_type is EventType.INTERVIEW:
            key = interview_type or InterviewType.UNKNOWN.value
            return f'{self.names.get(key, key)} interview'
        return event_type.value.capitalize()

    def stage_label(self, event: TypedStageEvent) -> str:
        return self.label(event.event_type, event.interview_type)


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
        """``data`` checked for an event of ``event_type``. A report that
        replaces one of the same kind keeps the stage it holds (archived
        or not, and Other with its name) unless ``data`` names another:
        remapping the interview type never moves it (R-012)."""
        kind = report_kind(event_type)
        held = (
            existing.report_stage_type
            if existing is not None and existing.kind == kind.value
            else None
        )
        current = held.key if held is not None else None
        if (
            existing is not None
            and current == SYSTEM_REPORT_STAGE_TYPE
            and data.stage_type is None
            and data.stage_name is None
        ):
            data = data.model_copy(update={'stage_name': existing.stage_name})
        return validate_report(
            kind,
            data,
            self.catalog.allowed(current),
            current or self.catalog.default_stage(interview_type),
        )

    async def write(
        self, event: TimelineEventModel, content: ReportContent
    ) -> StageReportModel | None:
        """Write ``content`` as ``event``'s report, replacing in place the
        one the event holds when the write happens (read under the
        event's lock, :meth:`StageReportRepository.save`, which refreshes
        ``event``). ``None``, and ``event`` refreshed, its ``occurred``
        untouched, when the event's kind under that lock is no longer
        ``content``'s."""
        report = await self.report_repo.save(event.id, event.user_id, content)
        if report is None:
            return None
        if not content.skipped and event.occurred is not True:
            event.occurred = True
        return report


def own_report(report: StageReportModel | None) -> OwnReportDTO | None:
    """The author's own view of ``report`` (topics and stage loaded)."""
    if report is None:
        return None
    # Named here, archived or not: the web lists only the active stages.
    stage = report.report_stage_type
    return OwnReportDTO(
        public_id=report.public_id,
        kind=ReportKind(report.kind),
        skipped=report.skipped,
        stage_type=stage.key if stage is not None else None,
        stage_type_name_en=stage.name_en if stage is not None else None,
        stage_type_name_pt_br=stage.name_pt_br if stage is not None else None,
        stage_name=report.stage_name,
        topics=[topic.label for topic in report.topics],
        difficulty=report.difficulty,
        notes=report.notes,
        how=report.how,
        feedback=report.feedback,
        negotiation=report.negotiation,
    )
