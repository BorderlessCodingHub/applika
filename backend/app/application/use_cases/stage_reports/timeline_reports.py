"""The reports part of a timeline write (ADR-0029), shared by add, edit
and close.

One write, one transaction: the guard, then the earlier stage's answer,
then the event, then its own report. Every check runs before the first
write, every write only flushes, and the use case commits once, so the
event and its reports are stored together or not at all.

Each answer is written under its event's lock, the event and its report
read afresh there (:meth:`StageReportRepository.save`). An earlier stage
that a concurrent edit turned into another kind (an interview into an
offer or a denial, or back) after this write checked its answer keeps no
answer from it: the stage is asked anew, and the write itself goes on, as
if the edit had come just after it.

Without ``interview_reports`` a write carries none of it: ``occurred``,
``report`` and ``pending_report`` are refused with 422 GEN-1003 (a value
the caller may not send, ADR-0018), nothing is guarded and ``occurred``
stays NULL. With it, an interview without ``occurred`` is not happened yet
and an offer or a denial always happened.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from app.application.dto.stage_report import (
    OwnReportDTO,
    PendingAnswerDTO,
    ReportInputDTO,
    ReportRequestDTO,
)
from app.application.dto.timeline_event import TimelineEventDTO
from app.application.use_cases.stage_reports.answer_stage import (
    ReportCatalog,
    StageAnswerer,
    load_catalog,
    own_report,
    report_kind,
)
from app.application.use_cases.stage_reports.guard_last_stage import (
    due_event,
    ensure_last_stage_answered,
)
from app.application.use_cases.stage_reports.report_state import (
    report_statuses,
)
from app.core.enums import EventType, ReportStatus
from app.core.error_codes import ErrorCode
from app.core.exceptions import BusinessRuleViolation
from app.domain.models import StageReportModel, TimelineEventModel
from app.domain.repositories.stage_report_repository import (
    ReportContent,
    StageReportRepository,
)
from app.domain.repositories.timeline_event_repository import (
    TimelineEventRepository,
)

NOT_AVAILABLE = (
    'occurred, report and pending_report need the interview reports feature'
)
OCCURRED_ONLY_ON_INTERVIEW = 'occurred is only allowed on interview events'
REPORT_NOT_HAPPENED = (
    'A report needs an interview that has happened: send occurred true, '
    'or skip the report'
)


def ensure_reports_allowed(
    request: ReportRequestDTO, occurred: bool | None
) -> None:
    """422 GEN-1003 for a report value sent without the feature."""
    if request.enabled:
        return
    if occurred is not None or request.report or request.pending:
        raise BusinessRuleViolation(
            NOT_AVAILABLE, ErrorCode.GEN_VALIDATION_FAILED
        )


def ensure_occurred_on_interview(
    event_type: EventType, occurred: bool | None
) -> None:
    """422 EVT-1011: ``occurred`` belongs to interviews only."""
    if occurred is not None and event_type is not EventType.INTERVIEW:
        raise BusinessRuleViolation(
            OCCURRED_ONLY_ON_INTERVIEW,
            ErrorCode.EVT_OCCURRED_ONLY_ON_INTERVIEW,
        )


def new_occurred(event_type: EventType, sent: bool | None) -> bool:
    """An added event's ``occurred``: an interview's answer (left out:
    not yet); an offer or a denial always happened."""
    if event_type is EventType.INTERVIEW:
        return bool(sent)
    return True


def edited_occurred(
    event_type: EventType, sent: bool | None, stored: bool | None
) -> bool | None:
    """An edited event's ``occurred``: the answer sent, else the stored
    one; an event that becomes an offer or a denial has happened (one never
    asked stays never asked)."""
    if sent is not None:
        return sent
    if event_type is not EventType.INTERVIEW and stored is False:
        return True
    return stored


def ensure_report_on_happened(
    event_type: EventType, occurred: bool | None, data: ReportInputDTO
) -> None:
    """422 EVT-1012: an interview's own report needs it to have happened;
    a skip is always an answer."""
    if (
        event_type is EventType.INTERVIEW
        and occurred is False
        and not data.skipped
    ):
        raise BusinessRuleViolation(
            REPORT_NOT_HAPPENED, ErrorCode.EVT_REPORT_NOT_HAPPENED
        )


def stale_report(
    report: StageReportModel | None, event_type: EventType
) -> StageReportModel | None:
    """``report`` when its kind no longer matches its event (an edit turned
    an interview into an offer or a denial, or back): it describes a stage
    that is not there any more."""
    if report is None or report.kind == report_kind(event_type).value:
        return None
    return report


@dataclass
class TimelineReports:
    """One application's timeline and its reports, for one write."""

    report_repo: StageReportRepository
    events: list[TimelineEventModel]
    reports: dict[int, StageReportModel]
    catalog: ReportCatalog
    _pending: tuple[TimelineEventModel, ReportContent] | None = field(
        default=None, init=False
    )

    @classmethod
    async def load(
        cls,
        report_repo: StageReportRepository,
        timeline_repo: TimelineEventRepository,
        application_id: int,
        user_id: int,
    ) -> 'TimelineReports':
        events = await timeline_repo.list_by_application(application_id)
        reports = await report_repo.for_events(
            [event.id for event in events], user_id
        )
        return cls(
            report_repo=report_repo,
            events=events,
            reports=reports,
            catalog=await load_catalog(report_repo),
        )

    @property
    def answerer(self) -> StageAnswerer:
        return StageAnswerer(self.report_repo, self.catalog)

    def check_pending(self, pending: PendingAnswerDTO | None) -> set[int]:
        """Check the earlier stage's answer (EVT-1015, then its content);
        the ids it answers."""
        if pending is None:
            return set()
        event = due_event(self.events, self.reports, pending.event_id)
        content = self.answerer.check(
            event.event_type,
            event.interview_type,
            pending.report,
            self.reports.get(event.id),
        )
        self._pending = (event, content)
        return {event.id}

    def guard(self, answered: set[int]) -> None:
        ensure_last_stage_answered(
            self.events, self.reports, answered, self.catalog
        )

    def check_own(
        self,
        event_type: EventType,
        interview_type: str | None,
        occurred: bool | None,
        data: ReportInputDTO | None,
        existing: StageReportModel | None = None,
    ) -> ReportContent | None:
        if data is None:
            return None
        ensure_report_on_happened(event_type, occurred, data)
        return self.answerer.check(event_type, interview_type, data, existing)

    async def write_pending(self) -> None:
        if self._pending is None:
            return
        await self._write(*self._pending)

    async def write_own(
        self, event: TimelineEventModel, content: ReportContent | None
    ) -> None:
        if content is None:
            return
        await self._write(event, content)

    async def _write(
        self, event: TimelineEventModel, content: ReportContent
    ) -> None:
        report = await self.answerer.write(event, content)
        if report is not None:
            self.reports[event.id] = report

    async def drop_stale(self, event: TimelineEventModel) -> None:
        """Delete ``event``'s report when an edit changed its kind and sent
        no new one: the stage reads pending again and is asked anew."""
        report = stale_report(self.reports.get(event.id), event.event_type)
        if report is None:
            return
        await self.report_repo.delete(report)
        del self.reports[event.id]

    async def commit(self) -> None:
        await self.report_repo.commit()

    async def view(self, event: TimelineEventModel) -> TimelineEventDTO:
        """``event`` as the answer shows it, its status counted over the
        timeline as it now stands."""
        events = [other for other in self.events if other.id != event.id]
        events.append(event)
        report = self.reports.get(event.id)
        if report is not None:
            report = await self.report_repo.reload(report)
            self.reports[event.id] = report
        status = report_statuses(events, self.reports)[event.id]
        return with_report(
            TimelineEventDTO.model_validate(event), status, report
        )


def with_report(
    event: TimelineEventDTO,
    status: ReportStatus | None,
    report: StageReportModel | None,
) -> TimelineEventDTO:
    own: OwnReportDTO | None = own_report(report)
    return event.model_copy(update={'report_status': status, 'report': own})


def views(
    events: Sequence[TimelineEventModel],
    reports: dict[int, StageReportModel],
) -> list[TimelineEventDTO]:
    """A whole timeline with each event's status and own report."""
    statuses = report_statuses(events, reports)
    return [
        with_report(
            TimelineEventDTO.model_validate(event),
            statuses[event.id],
            reports.get(event.id),
        )
        for event in events
    ]
