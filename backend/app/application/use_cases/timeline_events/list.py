"""List-timeline-events use case (R-006; report statuses, ADR-0029)."""

from app.application.dto.timeline_event import TimelineEventDTO
from app.application.use_cases.stage_reports.timeline_reports import views
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.domain.repositories.application_repository import (
    ApplicationRepository,
)
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)
from app.domain.repositories.timeline_event_repository import (
    TimelineEventRepository,
)

APPLICATION_NOT_FOUND = 'Application not found or not owned by user'
EVENT_NOT_FOUND = 'Timeline event not found or not owned by user'


class ListTimelineEventsUseCase:
    """List the events of one of the acting user's own applications.

    Ownership is checked against the parent application first: one that
    does not exist or belongs to another user is a 404 (ADR 0004). Reads are
    allowed whatever the lifecycle state; only writes are guarded. With the
    reports feature (``reports_enabled``) each event carries ``occurred``,
    its report status and the user's own report; without it, none of them
    (``occurred`` is ``null`` even when one was stored).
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
        self, application_id: int, user_id: int, reports_enabled: bool = False
    ) -> list[TimelineEventDTO]:
        application = await self.application_repo.get_by_id_and_user_id(
            application_id, user_id
        )
        if application is None:
            raise ResourceNotFound(
                APPLICATION_NOT_FOUND, ErrorCode.APP_APPLICATION_NOT_FOUND
            )

        events = await self.timeline_event_repo.list_by_application(
            application_id
        )
        if not reports_enabled or self.report_repo is None:
            return [
                TimelineEventDTO.model_validate(event).model_copy(
                    update={'occurred': None}
                )
                for event in events
            ]
        reports = await self.report_repo.for_events(
            [event.id for event in events], user_id
        )
        return views(events, reports)
