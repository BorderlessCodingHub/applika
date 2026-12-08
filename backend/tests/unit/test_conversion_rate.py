"""UserConversionRateUseCase per stage (R-023, ADR-0029).

A stage is each interview type in the admins' order, then offer and
denied: with the seven seeds, nine rows, interview x 7, offer, denied. An
archived type is a stage only while the user has events of it.
"""

from unittest.mock import AsyncMock

from app.application.use_cases.user_stats.get_conversion_rate import (
    UserConversionRateUseCase,
)
from app.application.use_cases.user_stats.stages import stages
from app.core.enums import EventType, InterviewType
from app.domain.repositories.user_statistic_repository import (
    InterviewTypeStage,
)

SEEDED = [
    InterviewTypeStage(key=member.value, archived=False)
    for member in InterviewType
]


def _repo(reached, total=10, interview_types=None):
    repo = AsyncMock()
    repo.get_applications_count.return_value = total
    repo.count_applications_per_stage.return_value = reached
    repo.interview_types.return_value = (
        SEEDED if interview_types is None else interview_types
    )
    return repo


EXPECTED_ORDER = [
    ('interview', 'unknown'),
    ('interview', 'initial_screening'),
    ('interview', 'technical'),
    ('interview', 'cultural'),
    ('interview', 'hiring_manager'),
    ('interview', 'take_home'),
    ('interview', 'final'),
    ('offer', None),
    ('denied', None),
]


def test_the_seeded_stages_are_the_nine_in_order():
    assert [
        (event_type.value, interview_type)
        for event_type, interview_type in stages(SEEDED, {})
    ] == EXPECTED_ORDER


def test_stages_follow_the_admins_order_and_hide_unused_archived_ones():
    rows = [
        InterviewTypeStage(key='technical', archived=False),
        InterviewTypeStage(key='pair_programming', archived=False),
        InterviewTypeStage(key='panel', archived=True),
        InterviewTypeStage(key='case_study', archived=True),
    ]
    present = {(EventType.INTERVIEW, 'case_study')}

    assert [key for _, key in stages(rows, present)] == [
        'technical',
        'pair_programming',
        'case_study',
        None,
        None,
    ]


async def test_conversion_rate_with_data():
    repo = _repo({
        (EventType.INTERVIEW, InterviewType.INITIAL_SCREENING): 5,
        (EventType.INTERVIEW, InterviewType.TECHNICAL): 2,
        (EventType.OFFER, None): 1,
        # A former note or feedback is an interview of type unknown and
        # counts in that stage (ADR-0020).
        (EventType.INTERVIEW, InterviewType.UNKNOWN): 3,
    })

    use_case = UserConversionRateUseCase(repo)
    result = await use_case.execute(user_id=1)

    assert [
        (r.event_type.value, r.interview_type) for r in result
    ] == EXPECTED_ORDER
    by_stage = {(r.event_type, r.interview_type): r for r in result}
    screening = by_stage[(EventType.INTERVIEW, InterviewType.INITIAL_SCREENING)]
    assert screening.total_applications == 5
    assert screening.conversion_rate == 50.0
    assert by_stage[(EventType.OFFER, None)].conversion_rate == 10.0
    unknown = by_stage[(EventType.INTERVIEW, InterviewType.UNKNOWN)]
    assert unknown.total_applications == 3
    assert unknown.conversion_rate == 30.0
    assert by_stage[(EventType.DENIED, None)].total_applications == 0
    assert by_stage[(EventType.DENIED, None)].conversion_rate == 0


async def test_conversion_rate_empty_still_lists_every_stage():
    repo = _repo({}, total=0)

    use_case = UserConversionRateUseCase(repo)
    result = await use_case.execute(user_id=1)

    assert len(result) == 9
    assert all(r.total_applications == 0 for r in result)
    assert all(r.conversion_rate == 0 for r in result)


async def test_conversion_rate_rounds_to_one_decimal_and_passes_cycle():
    repo = _repo({(EventType.DENIED, None): 1}, total=3)

    result = await UserConversionRateUseCase(repo).execute(
        user_id=1, cycle_id=7
    )

    repo.count_applications_per_stage.assert_called_once_with(1, 7)
    assert result[-1].conversion_rate == 33.3


async def test_conversion_rate_carries_an_admin_created_type_in_order():
    """ADR-0029: a type an admin added and moved is a stage where the
    admins put it."""
    repo = _repo(
        {(EventType.INTERVIEW, 'pair_programming'): 4},
        interview_types=[
            {'key': 'unknown', 'archived': False},
            {'key': 'pair_programming', 'archived': False},
            {'key': 'technical', 'archived': False},
        ],
    )

    result = await UserConversionRateUseCase(repo).execute(user_id=1)

    assert [r.interview_type for r in result] == [
        'unknown',
        'pair_programming',
        'technical',
        None,
        None,
    ]
    assert result[1].total_applications == 4
    assert result[1].conversion_rate == 40.0
