"""Report statuses and the last stage (ADR-0029). Pure."""

from datetime import UTC, date, datetime, time

import pytest

from app.application.use_cases.stage_reports.report_state import (
    DUE,
    last_stage,
    report_status,
    report_statuses,
)
from app.core.enums import EventType, ReportStatus
from tests.unit.stage_fakes import FakeAnswer, FakeEvent


def _event(
    id: int,
    day: int = 5,
    event_type: EventType = EventType.INTERVIEW,
    occurred: bool | None = True,
    start: time | None = None,
) -> FakeEvent:
    return FakeEvent(
        id=id,
        event_date=date(2025, 12, day),
        occurred=occurred,
        event_type=event_type,
        start_time=start,
    )


@pytest.mark.parametrize(
    ('occurred', 'answer', 'has_later', 'status'),
    [
        (True, FakeAnswer(False), False, ReportStatus.REPORTED),
        (False, FakeAnswer(True), False, ReportStatus.SKIPPED),
        (None, FakeAnswer(False), False, ReportStatus.REPORTED),
        (None, None, False, None),
        (None, None, True, None),
        (False, None, False, ReportStatus.NOT_YET),
        (False, None, True, ReportStatus.PENDING),
        (True, None, False, ReportStatus.PENDING),
    ],
)
def test_each_status(occurred, answer, has_later, status):
    event = _event(1, occurred=occurred)
    assert report_status(event, answer, has_later) is status


@pytest.mark.parametrize('kind', [EventType.OFFER, EventType.DENIED])
def test_an_outcome_without_an_answer_is_pending_even_when_last(kind):
    event = _event(1, event_type=kind, occurred=True)
    assert report_status(event, None, False) is ReportStatus.PENDING


def test_a_not_happened_outcome_is_still_pending():
    # Only an interview can be "not yet".
    event = _event(1, event_type=EventType.OFFER, occurred=False)
    assert report_status(event, None, False) is ReportStatus.PENDING


def test_the_last_stage_follows_the_timelines_order():
    early = _event(1, day=3)
    no_time = _event(2, day=6)
    timed = _event(3, day=6, start=time(9))
    assert last_stage([timed, early, no_time]) is timed
    newer = FakeEvent(
        id=4,
        event_date=date(2025, 12, 6),
        start_time=time(9),
        created_at=datetime.now(UTC),
    )
    assert last_stage([newer, timed]) is newer
    assert last_stage([]) is None


def test_statuses_count_later_events_in_timeline_order_not_list_order():
    later = _event(2, day=9, occurred=False)
    earlier = _event(1, day=2, occurred=False)
    statuses = report_statuses([later, earlier], {})
    assert statuses == {1: ReportStatus.PENDING, 2: ReportStatus.NOT_YET}
    assert DUE == {ReportStatus.PENDING, ReportStatus.NOT_YET}
