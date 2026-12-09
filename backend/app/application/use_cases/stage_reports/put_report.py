"""Share, change or skip the report of one of the user's own events
(ADR-0029, R-008, R-013): ``PUT /applications/{id}/timeline/{event_id}/
report``.

Allowed whatever the application's state: a closed or archived
application's stages can still be reported (a report is not an edit of
the application). The event decides the report's kind. A report on a
stage logged as not happened says it happened (``occurred = true``).
"""

from app.application.dto.stage_report import OwnReportDTO, ReportInputDTO
from app.application.use_cases.stage_reports.answer_stage import (
    StageAnswerer,
    load_catalog,
    own_report,
)
from app.application.use_cases.timeline_events.list import EVENT_NOT_FOUND
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)
from app.domain.repositories.timeline_event_repository import (
    TimelineEventRepository,
)


class PutStageReportUseCase:
    """Order: the event, scoped to its application and its owner (404
    EVT-1001 for a missing or foreign one, ADR-0004) and locked, then the
    report's content (EVT-1013, EVT-1014, EVT-1016), then one write.

    The event is locked before its type and its report are read: an
    answer that waited on an edit checks itself against the event and the
    report the edit committed (a kind the edit changed, a stage it
    rewrote), not against what it read before it waited."""

    def __init__(
        self,
        timeline_event_repo: TimelineEventRepository,
        report_repo: StageReportRepository,
    ) -> None:
        self.timeline_event_repo = timeline_event_repo
        self.report_repo = report_repo

    async def execute(
        self,
        application_id: int,
        event_id: int,
        user_id: int,
        data: ReportInputDTO,
    ) -> OwnReportDTO:
        event = await self.timeline_event_repo.get_by_id_and_user_id(
            event_id, application_id, user_id, lock=True
        )
        if event is None:
            raise ResourceNotFound(
                EVENT_NOT_FOUND, ErrorCode.EVT_EVENT_NOT_FOUND
            )
        existing = (await self.report_repo.for_events([event.id], user_id)).get(
            event.id
        )
        answerer = StageAnswerer(
            self.report_repo, await load_catalog(self.report_repo)
        )
        content = answerer.check(
            event.event_type, event.interview_type, data, existing
        )
        try:
            report = await answerer.write(event, content)
            # Checked against the event as locked above: its kind is the
            # content's, so the write always lands.
            assert report is not None
            await self.report_repo.commit()
        except Exception:
            await self.report_repo.rollback()
            raise
        result = own_report(await self.report_repo.reload(report))
        assert result is not None
        return result
