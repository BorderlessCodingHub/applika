"""Where each timeline event stands on its stage report (ADR-0029). Pure.

* A report row answers the stage: ``skipped`` when the user skipped it,
  else ``reported``.
* No row and ``occurred`` NULL: never asked (an event logged before stage
  reports, or before the user had them): no status, never due.
* An interview logged as not happened, with nothing after it on the
  timeline: ``not_yet``.
* Anything else without a row is ``pending``: it happened (an offer or a
  denial always has), or a later event overtook it.

"The last stage" is the event that comes last in the timeline's own order:
``event_date``, ``start_time`` with nulls first, ``created_at``, ``id``
(``timeline_order`` in ``timeline_event_repository.py``).
"""

from collections.abc import Mapping, Sequence
from datetime import date, datetime, time
from typing import Protocol

from app.core.enums import EventType, ReportStatus

# The statuses a stage is asked about.
DUE = frozenset({ReportStatus.PENDING, ReportStatus.NOT_YET})


class StageEvent(Protocol):
    @property
    def id(self) -> int: ...
    @property
    def event_type(self) -> EventType: ...
    @property
    def occurred(self) -> bool | None: ...
    @property
    def event_date(self) -> date: ...
    @property
    def start_time(self) -> time | None: ...
    @property
    def created_at(self) -> datetime: ...


class TypedStageEvent(StageEvent, Protocol):
    """A stage that names its interview type (the refusal names it)."""

    @property
    def interview_type(self) -> str | None: ...


class StageAnswer(Protocol):
    @property
    def skipped(self) -> bool: ...


def timeline_key(event: StageEvent) -> tuple:
    """The timeline's order as a sort key (nulls first for the time)."""
    return (
        event.event_date,
        event.start_time is not None,
        event.start_time or time.min,
        event.created_at,
        event.id,
    )


def in_timeline_order[E: StageEvent](events: Sequence[E]) -> list[E]:
    ordered = list(events)
    ordered.sort(key=timeline_key)
    return ordered


def last_stage[E: StageEvent](events: Sequence[E]) -> E | None:
    """The event that comes last on the timeline, or ``None``."""
    last: E | None = None
    for event in events:
        if last is None or timeline_key(event) > timeline_key(last):
            last = event
    return last


def report_status(
    event: StageEvent, answer: StageAnswer | None, has_later: bool
) -> ReportStatus | None:
    """One event's status; ``has_later``: another event follows it."""
    if answer is not None:
        return ReportStatus.SKIPPED if answer.skipped else ReportStatus.REPORTED
    if event.occurred is None:
        return None
    if (
        event.event_type is EventType.INTERVIEW
        and event.occurred is False
        and not has_later
    ):
        return ReportStatus.NOT_YET
    return ReportStatus.PENDING


def report_statuses(
    events: Sequence[StageEvent], answers: Mapping[int, StageAnswer]
) -> dict[int, ReportStatus | None]:
    """``event id -> status`` for a whole timeline."""
    ordered = in_timeline_order(events)
    last = len(ordered) - 1
    return {
        event.id: report_status(event, answers.get(event.id), index < last)
        for index, event in enumerate(ordered)
    }
