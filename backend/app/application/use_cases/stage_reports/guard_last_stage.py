"""The rule that keeps a due stage from being passed by (ADR-0029, R-028).

With the reports feature, adding an event or closing an open application
is refused while the last stage on the timeline has no answer (logged as
not happened, or happened with neither a report nor a skip), unless the
same write answers it. An earlier stage still due never blocks.

A ``pending_report`` may answer any stage of the application that is due
now; any other event is EVT-1015.
"""

from collections.abc import Collection, Mapping, Sequence

from app.application.use_cases.stage_reports.answer_stage import (
    ReportCatalog,
)
from app.application.use_cases.stage_reports.report_state import (
    DUE,
    StageAnswer,
    StageEvent,
    TypedStageEvent,
    last_stage,
    report_statuses,
)
from app.core.error_codes import ErrorCode
from app.core.exceptions import BusinessRuleViolation, ResourceConflict

LAST_STAGE_UNANSWERED = (
    'The last stage, {stage} ({date}), has no report yet. Ask the user how '
    'it went and send it as pending_report in this call, or send '
    'pending_report with "skipped": true if they would rather not share it.'
)
NOT_DUE = (
    'pending_report.event_id names no stage of this application that is '
    'waiting for its report'
)


def due_event[E: StageEvent](
    events: Sequence[E],
    reports: Mapping[int, StageAnswer],
    event_id: int,
) -> E:
    """The application's event ``event_id`` when it is due (EVT-1015)."""
    statuses = report_statuses(events, reports)
    for event in events:
        if event.id == event_id and statuses[event.id] in DUE:
            return event
    raise BusinessRuleViolation(NOT_DUE, ErrorCode.EVT_PENDING_REPORT_NOT_DUE)


def ensure_last_stage_answered(
    events: Sequence[TypedStageEvent],
    reports: Mapping[int, StageAnswer],
    answered: Collection[int],
    catalog: ReportCatalog,
) -> None:
    """Refuse (409 EVT-1017) while the last stage is due and this write
    does not answer it."""
    last = last_stage(events)
    if last is None or last.id in answered:
        return
    if report_statuses(events, reports)[last.id] not in DUE:
        return
    stage = catalog.stage_label(last)
    day = last.event_date.isoformat()
    raise ResourceConflict(
        LAST_STAGE_UNANSWERED.format(stage=stage, date=day),
        ErrorCode.EVT_LAST_STAGE_UNANSWERED,
        params={'stage': stage, 'date': day},
    )
