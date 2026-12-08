"""Timeline tools (applika-cli ``applications timeline|add-event|edit-event|
delete-event``), over the use cases ``presentation/api/timeline_event.py``
runs.

``add_timeline_event`` with an ``offer`` or ``denied`` event and no
``keep_open`` closes the application with that outcome in one write, as
the CLI did (it called the finalize route). ``edit_timeline_event`` merges
what is sent onto the stored event, as the CLI did: fields that do not
apply to the resulting type are dropped.

Stage reports (ADR-0029, R-027..R-030), for a user with
``interview_reports``: the tools that write events carry the event and its
reports in one call (``occurred``, ``report``, ``pending_report``), one
transaction; there is no tool only for reports. Adding an event while the
last stage has no answer is refused (409 EVT-1017). ``edit_timeline_event``
sent only a ``report`` answers that stage as ``PUT …/report`` does, so it
works on a closed or archived application too. Every answer of the event
tools and of ``finalize_application`` lists the application's stages still
``pending`` (``pending_reports``) and, when there is one, ends with a
reminder to ask for it
(:func:`with_reports_nudge`, ``_meta['applika.dev/reports']``).
"""

from collections.abc import Callable, Sequence
from datetime import date
from decimal import Decimal
from typing import Any

from mcp import types
from pydantic import BaseModel, Field, field_serializer

from app.application.dto.application import FinalizeOutcomeDTO
from app.application.dto.stage_report import (
    PendingAnswerDTO,
    ReportInputDTO,
    ReportRequestDTO,
)
from app.application.dto.timeline_event import (
    CreateTimelineEventDTO,
    UpdateTimelineEventDTO,
)
from app.application.use_cases.applications.finalize_application import (
    FinalizeApplicationWithOutcomeUseCase,
)
from app.application.use_cases.applications.guards import ensure_mutable
from app.application.use_cases.stage_reports.answer_stage import load_catalog
from app.application.use_cases.stage_reports.put_report import (
    PutStageReportUseCase,
)
from app.application.use_cases.stage_reports.timeline_reports import (
    ensure_occurred_on_interview,
    ensure_reports_allowed,
)
from app.application.use_cases.timeline_events.create import (
    CreateTimelineEventUseCase,
)
from app.application.use_cases.timeline_events.delete import (
    DeleteTimelineEventUseCase,
)
from app.application.use_cases.timeline_events.list import (
    APPLICATION_NOT_FOUND,
    EVENT_NOT_FOUND,
    ListTimelineEventsUseCase,
)
from app.application.use_cases.timeline_events.update import (
    UpdateTimelineEventUseCase,
)
from app.config.logging import logger
from app.core.enums import EventType, ReportStatus
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.core.mcp_scopes import McpScope
from app.domain.repositories.application_repository import (
    ApplicationRepository,
)
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)
from app.domain.repositories.timeline_event_repository import (
    TimelineEventRepository,
)
from app.lib.types import SnowflakeID
from app.presentation.mcp.registry import (
    DELETED_OUTPUT,
    McpTool,
    ToolContext,
    any_of_output,
    deleted,
    json_result,
    list_output,
    object_output,
)
from app.presentation.mcp.tools.common import (
    ApplicationRef,
    ToolInput,
    partial_model,
    read_model,
)
from app.presentation.schemas import BaseSchema
from app.presentation.schemas.application import (
    Application,
    FinalizeWithOutcome,
)
from app.presentation.schemas.stage_report import (
    PendingReportIn,
    StageReportIn,
)
from app.presentation.schemas.timeline_event import (
    TimelineEventCreate,
    TimelineEventFields,
    TimelineEventUpdate,
)

REPORTS_META_KEY = 'applika.dev/reports'


class TimelineEvent(TimelineEventFields):
    """The REST event, with ``salary_amount`` a JSON number, as every
    salary on an application is. The REST body keeps its fixed 2-decimal
    string, which the web parses; a model reading this answer is better
    served by the same number type the application tools answer."""

    @field_serializer('salary_amount')
    def _serialize_salary(self, value: Decimal | None) -> float | None:
        return None if value is None else float(value)


class PendingReport(BaseSchema):
    """A stage of the application that happened (or was overtaken by a
    later event) and has no report yet."""

    event_id: SnowflakeID
    event_type: EventType
    interview_type: str | None = None
    event_date: date


# The words about reports sit on the field, so a caller without the
# feature, whose schema loses the field, reads none of them (R-030).
PENDING_REPORTS_DESCRIPTION = (
    "The application's stages that still have no report (an earlier one "
    'included): ask the user for each. null when they could not be read: '
    'call list_timeline.'
)


class TimelineEventAnswer(TimelineEvent):
    """The event as written."""

    pending_reports: list[PendingReport] | None = Field(
        default=[], description=PENDING_REPORTS_DESCRIPTION
    )


class ClosedApplication(Application):
    """The application an outcome closed."""

    pending_reports: list[PendingReport] | None = Field(
        default=[], description=PENDING_REPORTS_DESCRIPTION
    )


# Which stored fields survive an edit, by the event's resulting type.
_INTERVIEW_ONLY = ('interview_type', 'start_time', 'end_time', 'timezone')
_OFFER_ONLY = ('salary_amount', 'salary_currency', 'salary_period')
_DENIED_ONLY = ('denied_reason',)


class AddTimelineEventIn(TimelineEventCreate):
    application_id: SnowflakeID
    # An offer or denied event closes the application unless this is true.
    keep_open: bool = False
    # ADR-0029: this event's report, and the earlier stage's answer.
    report: StageReportIn | None = None
    pending_report: PendingReportIn | None = None


EditTimelineEventIn = partial_model(
    'EditTimelineEventIn',
    TimelineEventUpdate,
    {
        'application_id': (SnowflakeID, ...),
        'event_id': (SnowflakeID, ...),
        'report': (StageReportIn | None, None),
    },
)


# --- stage reports (ADR-0029) ---------------------------------------------------


def report_request(
    ctx: ToolContext,
    report: StageReportIn | None,
    pending: PendingReportIn | None = None,
) -> ReportRequestDTO:
    return ReportRequestDTO(
        enabled=ctx.caller.has_reports,
        report=(
            None if report is None else ReportInputDTO(**report.model_dump())
        ),
        pending=(
            None
            if pending is None
            else PendingAnswerDTO(
                event_id=pending.event_id,
                report=ReportInputDTO(
                    **pending.model_dump(exclude={'event_id'})
                ),
            )
        ),
    )


# What to ask about each kind of stage (the fields its report holds).
_ASK = {
    EventType.INTERVIEW: (
        'the topics, the difficulty 1-5 and what the next candidate should know'
    ),
    EventType.OFFER: (
        "how the offer came, the room to negotiate, the whole process's "
        'difficulty 1-5 and notes'
    ),
    EventType.DENIED: (
        'how they told the user, whether they gave feedback, the whole '
        "process's difficulty 1-5 and notes"
    ),
}


def reports_nudge(
    pending: Sequence[PendingReport], label: Callable[[PendingReport], str]
) -> str:
    """The reminder an answer ends with while a stage waits for its
    report (R-029), each stage with what its report asks. English: the AI
    app speaks the user's language."""
    stages = '; '.join(
        f'{label(item)}, {item.event_date.isoformat()} '
        f'(event_id {item.event_id}): ask for {_ASK[item.event_type]}'
        for item in pending
    )
    return (
        f'Report pending: {stages}. Ask the user in one message, then send '
        'it as pending_report with the next add_timeline_event or '
        'finalize_application, or now as report with edit_timeline_event. '
        'They may skip it ("skipped": true); never invent a report.'
    )


# The reminder when the stages could not be read after a committed write.
PENDING_UNREAD = (
    'The stages still waiting for a report could not be read. Call '
    'list_timeline for this application and ask the user about each stage '
    'whose report_status is pending, in one message; never invent a '
    'report.'
)


def with_reports_nudge(answer: types.CallToolResult) -> types.CallToolResult:
    """``answer`` with its reports reminder (set in ``_meta`` by the tool)
    as the last text block."""
    nudge = (answer.meta or {}).get(REPORTS_META_KEY)
    if not isinstance(nudge, str):
        return answer
    return answer.model_copy(
        update={
            'content': [
                *answer.content,
                types.TextContent(type='text', text=nudge),
            ]
        }
    )


async def pending_reports(
    ctx: ToolContext, application_id: int
) -> list[PendingReport]:
    events = await ListTimelineEventsUseCase(
        ApplicationRepository(ctx.session),
        TimelineEventRepository(ctx.session),
        StageReportRepository(ctx.session),
    ).execute(application_id, ctx.user_id, reports_enabled=True)
    return [
        PendingReport.model_validate({
            'event_id': event.id,
            'event_type': event.event_type,
            'interview_type': event.interview_type,
            'event_date': event.event_date,
        })
        for event in events
        if event.report_status is ReportStatus.PENDING
    ]


async def with_pending_reports(
    ctx: ToolContext,
    application_id: int,
    answer: TimelineEventAnswer | ClosedApplication,
) -> BaseModel | types.CallToolResult:
    """A write's answer, with the stages still pending and, when there is
    one, the reminder. A caller without the feature gets the answer as
    is (the registry takes the report fields out).

    The write is committed by now: should reading the stages fail, the
    answer carries ``pending_reports: null`` and a reminder to call
    ``list_timeline``, rather than report a stored write as failed (an AI
    app would retry it and log the event twice)."""
    if not ctx.caller.has_reports:
        return answer
    try:
        pending = await pending_reports(ctx, application_id)
        catalog = await load_catalog(StageReportRepository(ctx.session))
    except Exception as exc:
        await ctx.session.rollback()
        logger.error(
            'MCP pending reports unread',
            exc_info=exc,
            extra={
                'extra_data': {
                    'event': 'mcp_pending_reports_failed',
                    'application_id': application_id,
                    'error': type(exc).__name__,
                }
            },
        )
        unread = json_result(
            answer.model_copy(update={'pending_reports': None})
        )
        return unread.model_copy(
            update={'meta': {REPORTS_META_KEY: PENDING_UNREAD}}
        )
    result = json_result(answer.model_copy(update={'pending_reports': pending}))
    if not pending:
        return result
    nudge = reports_nudge(
        pending,
        lambda item: catalog.label(item.event_type, item.interview_type),
    )
    return result.model_copy(update={'meta': {REPORTS_META_KEY: nudge}})


class EventRef(ToolInput):
    application_id: SnowflakeID
    event_id: SnowflakeID


async def list_timeline(
    ctx: ToolContext, args: ApplicationRef
) -> list[TimelineEvent]:
    use_case = ListTimelineEventsUseCase(
        ApplicationRepository(ctx.session),
        TimelineEventRepository(ctx.session),
        StageReportRepository(ctx.session),
    )
    events = await use_case.execute(
        args.application_id, ctx.user_id, ctx.caller.has_reports
    )
    return [TimelineEvent.model_validate(event) for event in events]


async def add_timeline_event(
    ctx: ToolContext, args: AddTimelineEventIn
) -> BaseModel | types.CallToolResult:
    app_repo = ApplicationRepository(ctx.session)
    timeline_repo = TimelineEventRepository(ctx.session)
    report_repo = StageReportRepository(ctx.session)
    reports = report_request(ctx, args.report, args.pending_report)
    body = args.model_dump(
        exclude={'application_id', 'keep_open', 'report', 'pending_report'}
    )
    if args.event_type is not EventType.INTERVIEW and not args.keep_open:
        ensure_reports_allowed(reports, args.occurred)
        ensure_occurred_on_interview(args.event_type, args.occurred)
        outcome = FinalizeWithOutcome.model_validate({
            'outcome': args.event_type.value,
            'event_date': args.event_date,
            'observation': args.observation,
            'salary_amount': args.salary_amount,
            'salary_currency': args.salary_currency,
            'salary_period': args.salary_period,
            'denied_reason': args.denied_reason,
        })
        use_case = FinalizeApplicationWithOutcomeUseCase(
            app_repo, timeline_repo, read_model(ctx.session), report_repo
        )
        closed = await use_case.execute(
            args.application_id,
            ctx.user_id,
            FinalizeOutcomeDTO(**outcome.model_dump()),
            reports,
        )
        return await with_pending_reports(
            ctx, args.application_id, ClosedApplication.model_validate(closed)
        )
    use_case = CreateTimelineEventUseCase(app_repo, timeline_repo, report_repo)
    event = await use_case.execute(
        CreateTimelineEventDTO(
            user_id=ctx.user_id,
            application_id=args.application_id,
            **body,
        ),
        reports,
    )
    return await with_pending_reports(
        ctx, args.application_id, TimelineEventAnswer.model_validate(event)
    )


def _merged_event(sent: dict[str, Any], stored: Any) -> TimelineEventUpdate:
    """The full ``PUT`` body: what was sent, else what is stored when it
    still applies to the resulting type."""
    event_type = EventType(sent.get('event_type') or stored.event_type)
    keeps = {
        EventType.INTERVIEW: _INTERVIEW_ONLY,
        EventType.OFFER: _OFFER_ONLY,
        EventType.DENIED: _DENIED_ONLY,
    }[event_type]
    merged: dict[str, Any] = {'event_type': event_type}
    for field in TimelineEventUpdate.model_fields:
        if field == 'event_type':
            continue
        if field in sent:
            merged[field] = sent[field]
        elif field in ('event_date', 'observation') or field in keeps:
            merged[field] = getattr(stored, field)
    return TimelineEventUpdate.model_validate(merged)


# ``edit_timeline_event`` sent only these: a stage reported later.
_REPORT_ONLY = frozenset({'application_id', 'event_id', 'report'})


async def report_later(
    ctx: ToolContext, args: Any
) -> BaseModel | types.CallToolResult:
    """Share, change or skip one event's report, as ``PUT …/report`` does
    (``PutStageReportUseCase``): not an edit of the application, so a
    closed or archived one allows it (plan 0024: "report ≠ application
    edit"). Without the feature: 422 GEN-1003, as any report value."""
    reports = report_request(ctx, args.report)
    ensure_reports_allowed(reports, None)
    assert reports.report is not None
    await PutStageReportUseCase(
        TimelineEventRepository(ctx.session), StageReportRepository(ctx.session)
    ).execute(args.application_id, args.event_id, ctx.user_id, reports.report)
    events = await ListTimelineEventsUseCase(
        ApplicationRepository(ctx.session),
        TimelineEventRepository(ctx.session),
        StageReportRepository(ctx.session),
    ).execute(args.application_id, ctx.user_id, reports_enabled=True)
    event = next(event for event in events if event.id == args.event_id)
    return await with_pending_reports(
        ctx, args.application_id, TimelineEventAnswer.model_validate(event)
    )


async def edit_timeline_event(
    ctx: ToolContext, args: Any
) -> BaseModel | types.CallToolResult:
    app_repo = ApplicationRepository(ctx.session)
    timeline_repo = TimelineEventRepository(ctx.session)
    # The REST PUT's order: the application (404), its locks (422/409),
    # then the event (404).
    application = await app_repo.get_by_id_and_user_id(
        args.application_id, ctx.user_id
    )
    if application is None:
        raise ResourceNotFound(
            APPLICATION_NOT_FOUND, ErrorCode.APP_APPLICATION_NOT_FOUND
        )
    if args.report is not None and args.model_fields_set <= _REPORT_ONLY:
        return await report_later(ctx, args)
    ensure_mutable(application)
    stored = await timeline_repo.get_by_id_and_user_id(
        args.event_id, args.application_id, ctx.user_id
    )
    if stored is None:
        raise ResourceNotFound(EVENT_NOT_FOUND, ErrorCode.EVT_EVENT_NOT_FOUND)
    fields = set(TimelineEventUpdate.model_fields) & args.model_fields_set
    payload = _merged_event(args.model_dump(include=fields), stored)
    use_case = UpdateTimelineEventUseCase(
        app_repo, timeline_repo, StageReportRepository(ctx.session)
    )
    event = await use_case.execute(
        args.event_id,
        args.application_id,
        ctx.user_id,
        UpdateTimelineEventDTO(**payload.model_dump()),
        report_request(ctx, args.report),
    )
    return await with_pending_reports(
        ctx, args.application_id, TimelineEventAnswer.model_validate(event)
    )


async def delete_timeline_event(
    ctx: ToolContext, args: EventRef
) -> dict[str, Any]:
    use_case = DeleteTimelineEventUseCase(
        ApplicationRepository(ctx.session),
        TimelineEventRepository(ctx.session),
    )
    await use_case.execute(args.event_id, args.application_id, ctx.user_id)
    return deleted()


TOOLS = (
    McpTool(
        name='list_timeline',
        title='List timeline',
        description=(
            "An application's timeline events (interview, offer, denied), "
            'oldest first.'
        ),
        scope=McpScope.READ,
        input_model=ApplicationRef,
        handler=list_timeline,
        output_schema=list_output(TimelineEvent),
        report_fields=True,
    ),
    McpTool(
        name='add_timeline_event',
        title='Add timeline event',
        description=(
            'Add an event to an open application: interview '
            '(interview_type, optional start_time/end_time/timezone), offer '
            '(salary_amount, salary_currency, salary_period monthly|'
            'annually) or denied (denied_reason). An offer or denied event '
            'also closes the application and answers it, unless keep_open '
            'is true; an interview answers the event. event_date may be in '
            'the future, except on an event that closes the application.'
        ),
        scope=McpScope.WRITE,
        input_model=AddTimelineEventIn,
        handler=add_timeline_event,
        output_schema=any_of_output(TimelineEventAnswer, ClosedApplication),
        report_fields=True,
        reports_note=(
            'With interview reports: occurred (interviews: has it '
            'happened?), report (this event\'s report, or {"skipped": true}) '
            'and pending_report (an earlier stage still due) go in this same '
            'call; while the last stage has no answer the call is refused '
            '(EVT-1017). See the guide, section 6.'
        ),
    ),
    McpTool(
        name='edit_timeline_event',
        title='Edit timeline event',
        description=(
            'Change a timeline event. Only the fields you send change; '
            'stored fields that no longer apply to the event type are '
            'dropped. Send a field as null to empty it.'
        ),
        scope=McpScope.WRITE,
        input_model=EditTimelineEventIn,
        handler=edit_timeline_event,
        output_schema=object_output(TimelineEventAnswer),
        report_fields=True,
        reports_note=(
            'With interview reports, report shares, changes or skips this '
            "event's report (a stage reported later); sent with only "
            'application_id and event_id, it works on a closed or archived '
            'application too.'
        ),
    ),
    McpTool(
        name='delete_timeline_event',
        title='Delete timeline event',
        description='Delete a timeline event for good. Ask the user first.',
        scope=McpScope.DELETE,
        input_model=EventRef,
        handler=delete_timeline_event,
        output_schema=DELETED_OUTPUT,
    ),
)
