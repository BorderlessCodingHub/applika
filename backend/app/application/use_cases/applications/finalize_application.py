"""Finalize-application use cases: close, reversibly (R-007, R-009, R-032).

Closing stamps
``applications.finalized_at`` with the server's current UTC time. Without an
outcome it asks for no step, no feedback and no salary: the outcome and any
offered salary live on the timeline (an offer or denied event), and there is
no Offer <-> Accepted rule any more (R-012). Reopen undoes it.

``FinalizeApplicationWithOutcomeUseCase`` (R-032) is the optional body:
an outcome event and ``finalized_at`` written atomically.

With the reports feature (ADR-0029, R-005, R-028) closing an open
application is refused while its last stage has no answer (409 EVT-1017),
unless the same call answers it (``pending``); the outcome event may carry
its own report. The close, the answers and the event share one
transaction.
"""

from datetime import UTC, datetime

from app.application.dto.application import ApplicationDTO, FinalizeOutcomeDTO
from app.application.dto.stage_report import ReportRequestDTO
from app.application.dto.timeline_event import CreateTimelineEventDTO
from app.application.use_cases.applications.guards import (
    CLOSED_MESSAGE,
    ensure_not_archived,
)
from app.application.use_cases.applications.read_model import (
    ApplicationReadModel,
)
from app.application.use_cases.stage_reports.timeline_reports import (
    TimelineReports,
    ensure_reports_allowed,
)
from app.application.use_cases.timeline_events.rules import (
    ensure_offer_period_allowed,
    normalize_event,
)
from app.application.validators.application_date import ensure_not_in_future
from app.config.logging import logger
from app.core.enums import EventType
from app.core.error_codes import ErrorCode
from app.core.exceptions import ApplicationFinalized, ResourceNotFound
from app.domain.models import ApplicationModel, TimelineEventModel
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


class FinalizeApplicationUseCase:
    """Close one of the acting user's own applications.

    A missing or foreign application is a 404 (ADR 0004). An archived one
    is refused (422, applika's code). A closed one is *not* refused:
    finalizing it again is an idempotent no-op that keeps the original
    ``finalized_at`` and returns the current state (R-009). A real close is
    logged as ``application.finalized``.
    """

    def __init__(
        self,
        application_repo: ApplicationRepository,
        read_model: ApplicationReadModel,
        timeline_event_repo: TimelineEventRepository | None = None,
        report_repo: StageReportRepository | None = None,
    ) -> None:
        self.application_repo = application_repo
        self.read_model = read_model
        self.timeline_event_repo = timeline_event_repo
        self.report_repo = report_repo

    async def execute(
        self,
        application_id: int,
        user_id: int,
        reports: ReportRequestDTO | None = None,
    ) -> ApplicationDTO:
        reports = reports or ReportRequestDTO()
        application = await self.application_repo.get_by_id_and_user_id(
            application_id, user_id
        )
        if application is None:
            raise ResourceNotFound(
                APPLICATION_NOT_FOUND, ErrorCode.APP_APPLICATION_NOT_FOUND
            )

        ensure_not_archived(application)
        ensure_reports_allowed(reports, None)

        timeline = await self._timeline(application, user_id, reports)
        if application.finalized_at is not None:
            # Already closed: idempotent, current state returned. A stage
            # answered in the same call is still kept (a closed
            # application's reports can be shared, changed or skipped).
            if timeline is not None and reports.pending is not None:
                timeline.check_pending(reports.pending)
                await self._write(timeline)
            return await self.read_model.one(application)

        if timeline is not None:
            timeline.guard(timeline.check_pending(reports.pending))

        finalized_at = datetime.now(UTC)
        try:
            if timeline is not None:
                await timeline.write_pending()
            application.finalized_at = finalized_at
            # Commits the whole unit: the answer and the close.
            application = await self.application_repo.update(application)
        except Exception:
            if self.report_repo is not None:
                await self.report_repo.rollback()
            raise

        logger.info(
            'application.finalized',
            extra={
                'extra_data': {
                    'event': 'application.finalized',
                    'application_id': application.id,
                    'user_id': user_id,
                    'finalized_at': finalized_at.isoformat(),
                }
            },
        )
        return await self.read_model.one(application)

    async def _timeline(
        self,
        application: ApplicationModel,
        user_id: int,
        reports: ReportRequestDTO,
    ) -> TimelineReports | None:
        if (
            not reports.enabled
            or self.report_repo is None
            or self.timeline_event_repo is None
        ):
            return None
        return await TimelineReports.load(
            self.report_repo, self.timeline_event_repo, application.id, user_id
        )

    async def _write(self, timeline: TimelineReports) -> None:
        try:
            await timeline.write_pending()
            await timeline.commit()
        except Exception:
            await timeline.report_repo.rollback()
            raise


class FinalizeApplicationWithOutcomeUseCase:
    """Close with an optional outcome event, atomically (R-032).

    ``data.outcome`` is always set here: a bodyless outcome is routed to
    :class:`FinalizeApplicationUseCase` instead (the existing idempotent
    close). Order: ownership (404), archived (422, ``ensure_not_archived``),
    already closed (409, the same message :func:`guards.ensure_mutable`
    uses for a timeline write), then the event date (defaults to today,
    422 in the future), then the offer's salary_period (``hourly`` refused,
    :func:`rules.ensure_offer_period_allowed` - fixed in plan 0008's
    remediation round 1, R-032, so this offer event is never valid where
    a ``/timeline`` write of the same shape would be refused), then one
    write: the outcome event and
    ``finalized_at`` share the request's session, the same pattern
    ``LegacyFinalizeApplicationUseCase`` uses, so
    ``TimelineEventRepository.create``'s commit carries the close too and a
    failed insert (e.g. the R-030 unique-index race, though an outcome event
    is never an interview) rolls both back - ``finalized_at`` is never
    written without its event.
    """

    def __init__(
        self,
        application_repo: ApplicationRepository,
        timeline_event_repo: TimelineEventRepository,
        read_model: ApplicationReadModel,
        report_repo: StageReportRepository | None = None,
    ) -> None:
        self.application_repo = application_repo
        self.timeline_event_repo = timeline_event_repo
        self.read_model = read_model
        self.report_repo = report_repo

    async def execute(
        self,
        application_id: int,
        user_id: int,
        data: FinalizeOutcomeDTO,
        reports: ReportRequestDTO | None = None,
    ) -> ApplicationDTO:
        reports = reports or ReportRequestDTO()
        application = await self.application_repo.get_by_id_and_user_id(
            application_id, user_id
        )
        if application is None:
            raise ResourceNotFound(
                APPLICATION_NOT_FOUND, ErrorCode.APP_APPLICATION_NOT_FOUND
            )

        ensure_not_archived(application)
        if application.finalized_at is not None:
            raise ApplicationFinalized(
                CLOSED_MESSAGE, ErrorCode.APP_APPLICATION_CLOSED
            )

        event_date = data.event_date or datetime.now(UTC).date()
        ensure_not_in_future(event_date, 'event_date')

        event_type = (
            EventType.OFFER if data.outcome == 'offer' else EventType.DENIED
        )
        event = normalize_event(
            CreateTimelineEventDTO.model_validate({
                'user_id': user_id,
                'application_id': application.id,
                'event_type': event_type,
                'interview_type': None,
                'denied_reason': data.denied_reason,
                'event_date': event_date,
                'observation': data.observation,
                'salary_amount': data.salary_amount,
                'salary_currency': data.salary_currency,
                'salary_period': data.salary_period,
            })
        )
        ensure_offer_period_allowed(event)
        ensure_reports_allowed(reports, None)

        if not reports.enabled or self.report_repo is None:
            application.finalized_at = datetime.now(UTC)
            created = await self.timeline_event_repo.create(event.model_dump())
            application = await self.application_repo.update(application)
        else:
            created, application = await self._close_with_reports(
                application, user_id, event, reports
            )

        logger.info(
            'application.finalized',
            extra={
                'extra_data': {
                    'event': 'application.finalized',
                    'outcome': data.outcome,
                    'application_id': application.id,
                    'user_id': user_id,
                    'timeline_event_id': created.id,
                }
            },
        )
        return await self.read_model.one(application)

    async def _close_with_reports(
        self,
        application: ApplicationModel,
        user_id: int,
        event: CreateTimelineEventDTO,
        reports: ReportRequestDTO,
    ) -> tuple[TimelineEventModel, ApplicationModel]:
        assert self.report_repo is not None
        event = event.model_copy(update={'occurred': True})
        timeline = await TimelineReports.load(
            self.report_repo, self.timeline_event_repo, application.id, user_id
        )
        timeline.guard(timeline.check_pending(reports.pending))
        own = timeline.check_own(event.event_type, None, True, reports.report)
        try:
            await timeline.write_pending()
            application.finalized_at = datetime.now(UTC)
            created = await self.timeline_event_repo.create(
                event.model_dump(), commit=False
            )
            await timeline.write_own(created, own)
            # Commits the whole unit: answers, event and close.
            application = await self.application_repo.update(application)
        except Exception:
            await self.report_repo.rollback()
            raise
        return created, application
