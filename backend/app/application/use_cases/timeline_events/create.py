"""Create-timeline-event use case (R-006; stage reports, ADR-0029)."""

from app.application.dto.stage_report import ReportRequestDTO
from app.application.dto.timeline_event import (
    CreateTimelineEventDTO,
    TimelineEventDTO,
)
from app.application.use_cases.applications.guards import ensure_mutable
from app.application.use_cases.stage_reports.timeline_reports import (
    TimelineReports,
    ensure_occurred_on_interview,
    ensure_reports_allowed,
    new_occurred,
)
from app.application.use_cases.timeline_events.list import (
    APPLICATION_NOT_FOUND,
)
from app.application.use_cases.timeline_events.rules import (
    ensure_interview_type,
    ensure_one_initial_screening,
    normalize_event,
)
from app.config.logging import logger
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.domain.models import TimelineEventModel
from app.domain.repositories.application_repository import (
    ApplicationRepository,
)
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)
from app.domain.repositories.timeline_event_repository import (
    TimelineEventRepository,
)


class CreateTimelineEventUseCase:
    """Add an event to one of the acting user's own applications.

    ``user_id`` and ``application_id`` are stamped by the caller. Order:
    ownership (404), the write guards (archived 422, closed 409), the event
    rules (422), ``occurred`` (422 GEN-1003 without the reports feature,
    422 EVT-1011 off an interview), an active managed interview type (422
    EVT-1014), one initial screening per application (409), then, with the
    reports feature, the stage reports (:mod:`timeline_reports`): the
    earlier stage's answer (422 EVT-1015 for a stage not due, then its
    content), the last stage answered (409 EVT-1017, unless that answer is
    its own), the event's own report (EVT-1012, its content). Only then the
    writes, in one transaction. Logged as ``timeline_event.created``.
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
        data: CreateTimelineEventDTO,
        reports: ReportRequestDTO | None = None,
    ) -> TimelineEventDTO:
        reports = reports or ReportRequestDTO()
        application = await self.application_repo.get_by_id_and_user_id(
            data.application_id, data.user_id
        )
        if application is None:
            raise ResourceNotFound(
                APPLICATION_NOT_FOUND, ErrorCode.APP_APPLICATION_NOT_FOUND
            )

        ensure_mutable(application)
        data = normalize_event(data)
        ensure_reports_allowed(reports, data.occurred)
        ensure_occurred_on_interview(data.event_type, data.occurred)
        await ensure_interview_type(self.timeline_event_repo, data)
        await ensure_one_initial_screening(
            self.timeline_event_repo, data.application_id, data
        )

        if not reports.enabled or self.report_repo is None:
            event = await self.timeline_event_repo.create(data.model_dump())
            self._log(event)
            return TimelineEventDTO.model_validate(event)

        data = data.model_copy(
            update={'occurred': new_occurred(data.event_type, data.occurred)}
        )
        timeline = await TimelineReports.load(
            self.report_repo,
            self.timeline_event_repo,
            data.application_id,
            data.user_id,
        )
        answered = timeline.check_pending(reports.pending)
        timeline.guard(answered)
        own = timeline.check_own(
            data.event_type, data.interview_type, data.occurred, reports.report
        )

        try:
            await timeline.write_pending()
            event = await self.timeline_event_repo.create(
                data.model_dump(), commit=False
            )
            await timeline.write_own(event, own)
            await timeline.commit()
        except Exception:
            await self.report_repo.rollback()
            raise
        self._log(event)
        return await timeline.view(event)

    @staticmethod
    def _log(event: TimelineEventModel) -> None:
        logger.info(
            'timeline_event.created',
            extra={
                'extra_data': {
                    'event': 'timeline_event.created',
                    'timeline_event_id': event.id,
                    'application_id': event.application_id,
                    'user_id': event.user_id,
                    'event_type': event.event_type.value,
                }
            },
        )
