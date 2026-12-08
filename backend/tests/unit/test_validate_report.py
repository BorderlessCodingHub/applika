"""A stage report checked per kind (ADR-0029, R-009..R-011). Pure."""

from typing import Any

import pytest

from app.application.dto.stage_report import ReportInputDTO
from app.application.use_cases.stage_reports.validate_report import (
    CatalogStage,
    CatalogTopic,
    validate_report,
)
from app.core.enums import ReportKind
from app.core.error_codes import ErrorCode
from app.core.exceptions import BusinessRuleViolation

STAGES = {
    'technical': CatalogStage(
        id=1,
        key='technical',
        topics=(
            CatalogTopic(
                id=11,
                label_en='System design',
                label_pt_br='Design de sistemas',
            ),
            CatalogTopic(
                id=12, label_en='Live coding', label_pt_br='Código ao vivo'
            ),
        ),
    ),
    'other': CatalogStage(id=9, key='other'),
}
INTERVIEW: dict[str, Any] = {
    'topics': ['System design'],
    'difficulty': 3,
    'notes': 'Fine.',
}
OFFER: dict[str, Any] = {
    'how': 'meeting',
    'negotiation': 'didnt_try',
    'difficulty': 1,
    'notes': 'Ok',
}
DENIED: dict[str, Any] = {
    'how': 'no_answer',
    'feedback': 'none',
    'difficulty': 5,
    'notes': 'Ghost',
}


def _check(kind: ReportKind, data: dict[str, Any], default: str = 'technical'):
    return validate_report(
        kind, ReportInputDTO.model_validate(data), STAGES, default
    )


def _refused(
    kind: ReportKind, data: dict[str, Any], default: str = 'technical'
) -> BusinessRuleViolation:
    with pytest.raises(BusinessRuleViolation) as caught:
        _check(kind, data, default)
    return caught.value


def test_the_stage_defaults_to_the_interview_types_and_can_change():
    assert _check(ReportKind.INTERVIEW, INTERVIEW).report_stage_type_id == 1
    picked = _check(
        ReportKind.INTERVIEW,
        {**INTERVIEW, 'stage_type': 'other', 'stage_name': ' Panel '},
    )
    assert (picked.report_stage_type_id, picked.stage_name) == (9, 'Panel')


def test_other_needs_a_stage_name_and_any_other_stage_drops_it():
    error = _refused(ReportKind.INTERVIEW, INTERVIEW, default='other')
    assert error.code is ErrorCode.EVT_STAGE_NAME_REQUIRED
    kept = _check(ReportKind.INTERVIEW, {**INTERVIEW, 'stage_name': 'x'})
    assert kept.stage_name is None


def test_an_unknown_or_inactive_stage_is_evt_1014():
    error = _refused(ReportKind.INTERVIEW, {**INTERVIEW, 'stage_type': 'final'})
    assert error.code is ErrorCode.EVT_UNKNOWN_TYPE
    assert error.params == {'key': 'final'}


def test_topics_are_trimmed_deduped_and_matched_by_either_label():
    topics = [' código AO VIVO ', 'system design', 'System Design', '', 'Kafka']
    content = _check(ReportKind.INTERVIEW, {**INTERVIEW, 'topics': topics})
    assert content.topics == (
        ('código AO VIVO', 12),
        ('system design', 11),
        ('Kafka', None),
    )


@pytest.mark.parametrize(
    'topics',
    [[], ['  '], [f't{n}' for n in range(9)], ['x' * 41]],
)
def test_topic_bounds(topics):
    error = _refused(ReportKind.INTERVIEW, {**INTERVIEW, 'topics': topics})
    assert error.params == {'field': 'topics'}


def test_eight_topics_of_forty_characters_are_fine():
    topics = [f'{n}' + 'x' * 39 for n in range(8)]
    content = _check(ReportKind.INTERVIEW, {**INTERVIEW, 'topics': topics})
    assert len(content.topics) == 8


@pytest.mark.parametrize('difficulty', [0, 6, None])
def test_difficulty_is_one_to_five(difficulty):
    error = _refused(
        ReportKind.INTERVIEW, {**INTERVIEW, 'difficulty': difficulty}
    )
    assert error.code is ErrorCode.EVT_REPORT_INCOMPLETE
    assert error.params == {'field': 'difficulty'}


def test_notes_are_one_to_a_thousand_characters():
    long_notes = {**INTERVIEW, 'notes': 'n' * 1000}
    assert _check(ReportKind.INTERVIEW, long_notes).notes
    for notes in ('', '  ', 'n' * 1001, None):
        error = _refused(ReportKind.INTERVIEW, {**INTERVIEW, 'notes': notes})
        assert error.params == {'field': 'notes'}


def test_an_offer_and_a_denial_hold_their_own_answers():
    offer = _check(ReportKind.OFFER, OFFER)
    assert (offer.how, offer.negotiation, offer.feedback) == (
        'meeting',
        'didnt_try',
        None,
    )
    assert offer.report_stage_type_id is None
    denied = _check(ReportKind.DENIED, DENIED)
    assert (denied.how, denied.feedback, denied.negotiation) == (
        'no_answer',
        'none',
        None,
    )


@pytest.mark.parametrize(
    ('kind', 'data', 'field'),
    [
        (ReportKind.OFFER, {**OFFER, 'how': 'no_answer'}, 'how'),
        (ReportKind.OFFER, {**OFFER, 'feedback': 'none'}, 'feedback'),
        (ReportKind.DENIED, {**DENIED, 'negotiation': 'yes'}, 'negotiation'),
        (ReportKind.DENIED, {**DENIED, 'feedback': None}, 'feedback'),
        (
            ReportKind.DENIED,
            {**DENIED, 'stage_type': 'technical'},
            'stage_type',
        ),
        (
            ReportKind.INTERVIEW,
            {**INTERVIEW, 'negotiation': 'yes'},
            'negotiation',
        ),
    ],
)
def test_a_field_foreign_to_the_kind_is_refused(kind, data, field):
    assert _refused(kind, data).params == {'field': field}


def test_a_skip_carries_nothing():
    skipped = _check(ReportKind.DENIED, {'skipped': True})
    assert skipped.skipped is True
    assert (skipped.difficulty, skipped.notes, skipped.how) == (
        None,
        None,
        None,
    )
    refused = _refused(ReportKind.INTERVIEW, {'skipped': True, 'topics': ['x']})
    assert refused.params == {'field': 'topics'}
