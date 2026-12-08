"""Update-timeline-event use case (R-006; stage reports, ADR-0029)."""

from app.application.dto.stage_report import ReportRequestDTO
from app.application.dto.timeline_event import (
    TimelineEventDTO,
    UpdateTimelineEventDTO,
)
from app.application.use_cases.applications.guards import ensure_mutable
from app.application.use_cases.stage_reports.timeline_reports import (
    TimelineReports,
    edited_occurred,
    ensure_occurred_on_interview,
    ensure_reports_allowed,
    stale_report,
)
from app.application.use_cases.timeline_events.list import (
    APPLICATION_NOT_FOUND,
    EVENT_NOT_FOUND,
)
from app.application.use_cases.timeline_events.rules import (
    ensure_interview_type,
    ensure_one_initial_screening,
    normalize_event,
)
from app.config.logging import logger
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.domain.models import StageReportModel, TimelineEventModel
from app.domain.repositories.application_repository import (
    ApplicationRepository,
)
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)
from app.domain.repositories.timeline_event_repository import (
    TimelineEventRepository,
)


class UpdateTimelineEventUseCase:
    """Replace an event of one of the acting user's own applications.

    A PUT full replacement, not a patch: the rules are cross-field on
    ``event_type``, so the whole event is written every time. Order:
    application ownership (404), the write guards (archived 422, closed
    409), event ownership (404), the event rules (422), ``occurred`` (422
    GEN-1003 without the reports feature, EVT-1011 off an interview), the
    interview type (422 EVT-1014 for a newly chosen key that is unknown or
    archived; the key the event already holds is kept), one initial
    screening per application (409, the event itself excluded), then the
    event's own report (EVT-1012, its content). An edit is never refused
    for a stage still due: only adding an event or closing is (R-028).
    ``occurred`` left out keeps the stored answer (and without the feature
    it is never written, nor answered: ``null``). A type change that
    changes the report's kind (an interview becoming an offer or a denial,
    or back) with no new report deletes the old one, with or without the
    feature: the stage reads pending again and is asked anew. The event and
    its report are written in one transaction. Logged as
    ``timeline_event.updated``.
    """

    def __init__(
        self,
        application_repo: ApplicationRepository,
        timeline_event_repo: TimelineEventRepository,
        report_repo: StageReportRepository | None = None,
    ) -> None:
        self.application_repo = application_repo
        self.timeline_event_repo = timeline_event_repo
        self.report_repo = report_repo

    async def execute(
        self,
        event_id: int,
        application_id: int,
        user_id: int,
        dto: UpdateTimelineEventDTO,
        reports: ReportRequestDTO | None = None,
    ) -> TimelineEventDTO:
        reports = reports or ReportRequestDTO()
        application = await self.application_repo.get_by_id_and_user_id(
            application_id, user_id
        )
        if application is None:
            raise ResourceNotFound(
                APPLICATION_NOT_FOUND, ErrorCode.APP_APPLICATION_NOT_FOUND
            )

        ensure_mutable(application)

        event = await self.timeline_event_repo.get_by_id_and_user_id(
            event_id, application_id, user_id
        )
        if event is None:
            raise ResourceNotFound(
                EVENT_NOT_FOUND, ErrorCode.EVT_EVENT_NOT_FOUND
            )

        dto = normalize_event(dto)
        ensure_reports_allowed(reports, dto.occurred)
        ensure_occurred_on_interview(dto.event_type, dto.occurred)
        await ensure_interview_type(
            self.timeline_event_repo, dto, current=event.interview_type
        )
        await ensure_one_initial_screening(
            self.timeline_event_repo, application_id, dto, replacing_id=event_id
        )

        if not reports.enabled or self.report_repo is None:
            # The stored answer is kept as it is: a user who lost the
            # feature never clears it, and is never shown it.
            event = await self._update_without_reports(
                event, dto.model_dump(exclude={'occurred'}), user_id
            )
            self._log(event.id, application_id, user_id, event.event_type)
            return TimelineEventDTO.model_validate(event).model_copy(
                update={'occurred': None}
            )

        dto = dto.model_copy(
            update={
                'occurred': edited_occurred(
                    dto.event_type, dto.occurred, event.occurred
                )
            }
        )

        timeline = await TimelineReports.load(
            self.report_repo, self.timeline_event_repo, application_id, user_id
        )
        own = timeline.check_own(
            dto.event_type,
            dto.interview_type,
            dto.occurred,
            reports.report,
            timeline.reports.get(event.id),
        )
        try:
            event = await self.timeline_event_repo.update(
                event, dto.model_dump(), commit=False
            )
            if own is None:
                await timeline.drop_stale(event)
            else:
                await timeline.write_own(event, own)
            await timeline.commit()
        except Exception:
            await self.report_repo.rollback()
            raise
        self._log(event.id, application_id, user_id, event.event_type)
        return await timeline.view(event)

    async def _update_without_reports(
        self, event: TimelineEventModel, changes: dict, user_id: int
    ) -> TimelineEventModel:
        """The edit alone, or with the report its new type makes stale,
        in one transaction."""
        stale: StageReportModel | None = None
        event_type = changes['event_type']
        if self.report_repo is not None and event_type != event.event_type:
            reports = await self.report_repo.for_events([event.id], user_id)
            stale = stale_report(reports.get(event.id), event_type)
        if stale is None or self.report_repo is None:
            return await self.timeline_event_repo.update(event, changes)
        try:
            event = await self.timeline_event_repo.update(
                event, changes, commit=False
            )
            await self.report_repo.delete(stale)
            await self.report_repo.commit()
        except Exception:
            await self.report_repo.rollback()
            raise
        return event

    @staticmethod
    def _log(event_id, application_id, user_id, event_type) -> None:
        logger.info(
            'timeline_event.updated',
            extra={
                'extra_data': {
                    'event': 'timeline_event.updated',
                    'timeline_event_id': event_id,
                    'application_id': application_id,
                    'user_id': user_id,
                    'event_type': event_type.value,
                }
            },
        )
