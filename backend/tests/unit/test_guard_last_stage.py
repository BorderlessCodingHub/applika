"""The last stage keeps its answer due (ADR-0029, R-028). Pure."""

from datetime import date

import pytest

from app.application.use_cases.stage_reports.answer_stage import ReportCatalog
from app.application.use_cases.stage_reports.guard_last_stage import (
    due_event,
    ensure_last_stage_answered,
)
from app.core.enums import EventType
from app.core.error_codes import ErrorCode
from app.core.exceptions import BusinessRuleViolation, ResourceConflict
from tests.unit.stage_fakes import FakeAnswer, FakeEvent

CATALOG = ReportCatalog(names={'technical': 'Technical', 'unknown': 'Unknown'})


def _event(
    id: int,
    day: int,
    occurred: bool | None,
    event_type: EventType = EventType.INTERVIEW,
) -> FakeEvent:
    return FakeEvent(
        id=id,
        event_date=date(2025, 12, day),
        occurred=occurred,
        event_type=event_type,
        interview_type=(
            'technical' if event_type is EventType.INTERVIEW else None
        ),
    )


@pytest.mark.parametrize('occurred', [False, True])
def test_a_due_last_stage_is_refused_naming_it(occurred):
    events = [_event(1, 2, True), _event(2, 6, occurred)]
    with pytest.raises(ResourceConflict) as caught:
        ensure_last_stage_answered(
            events, {1: FakeAnswer(skipped=True)}, set(), CATALOG
        )
    assert caught.value.code is ErrorCode.EVT_LAST_STAGE_UNANSWERED
    assert caught.value.params == {
        'stage': 'Technical interview',
        'date': '2025-12-06',
    }


def test_answering_it_in_the_same_call_passes():
    ensure_last_stage_answered([_event(2, 6, False)], {}, {2}, CATALOG)


@pytest.mark.parametrize('skipped', [True, False])
def test_an_answered_last_stage_passes(skipped):
    ensure_last_stage_answered(
        [_event(2, 6, True)], {2: FakeAnswer(skipped)}, set(), CATALOG
    )


def test_a_never_asked_stage_and_an_earlier_due_one_never_block():
    ensure_last_stage_answered(
        [_event(1, 2, True), _event(2, 6, None)], {}, set(), CATALOG
    )
    ensure_last_stage_answered([], {}, set(), CATALOG)


def test_an_outcome_is_named_by_its_type():
    with pytest.raises(ResourceConflict) as caught:
        ensure_last_stage_answered(
            [_event(3, 6, True, EventType.DENIED)], {}, set(), CATALOG
        )
    assert caught.value.params is not None
    assert caught.value.params['stage'] == 'Denied'


def test_a_pending_report_must_name_a_due_stage():
    events = [_event(1, 2, True), _event(2, 6, None), _event(3, 7, True)]
    answers = {3: FakeAnswer(skipped=False)}
    assert due_event(events, answers, 1).id == 1
    for event_id in (2, 3, 99):
        with pytest.raises(BusinessRuleViolation) as caught:
            due_event(events, answers, event_id)
        assert caught.value.code is ErrorCode.EVT_PENDING_REPORT_NOT_DUE


def test_the_refusal_is_transport_neutral():
    """The web's words; the MCP server adds how to send the answer."""
    with pytest.raises(ResourceConflict) as caught:
        ensure_last_stage_answered([_event(2, 6, False)], {}, set(), CATALOG)
    assert caught.value.message == (
        'The last stage, Technical interview (2025-12-06), has no report '
        'yet. Report it or skip it before you continue.'
    )
