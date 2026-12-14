"""The platform insights floor and order (ADR-0031, R-033..R-035).
Pure: what counts as a reply, drafts and cycles are the query's, tested in
``tests/integration/test_insights_api.py``."""

import pytest

from app.application.use_cases.insights.platform_insights import (
    PlatformInsightsUseCase,
    everyone,
    platform_insights,
    you,
)
from app.config.settings import envs
from app.domain.repositories.platform_insight_repository import (
    PlatformCounts,
    PlatformInsightRepository,
)

MIN_USERS = 3


def _counts(
    applications: int,
    users: int,
    replied: int = 0,
    own: int = 0,
    own_replied: int = 0,
    name: str = 'LinkedIn',
    platform_id: int = 1,
) -> PlatformCounts:
    return PlatformCounts(
        platform_id=platform_id,
        name=name,
        is_public=True,
        applications=applications,
        users=users,
        replied=replied,
        own_applications=own,
        own_replied=own_replied,
    )


async def test_the_floor_comes_from_the_settings():
    class Nothing(PlatformInsightRepository):
        def __init__(self) -> None: ...

        async def counts(self, user_id: int) -> list[PlatformCounts]:
            return []

    insights = await PlatformInsightsUseCase(Nothing()).execute(1)
    assert insights.min_users == envs.INSIGHTS_MIN_USERS == MIN_USERS


@pytest.mark.parametrize(
    ('applications', 'users', 'shown'),
    [(3, 3, True), (4, 3, True), (2, 2, False), (40, 2, False)],
)
def test_everyones_rate_needs_3_users_and_no_number_of_applications(
    applications, users, shown
):
    rate = everyone(_counts(applications, users, replied=2), MIN_USERS)
    assert (rate is not None) is shown
    if rate is not None:
        assert (rate.applications, rate.replied, rate.users) == (
            applications,
            2,
            users,
        )
        assert rate.rate == pytest.approx(2 / applications)


def test_30_applications_from_2_users_show_no_number_however_many_are_yours():
    """PRD 0024 edge case: "Not enough data yet", even when the user's own
    count is high."""
    [item] = platform_insights(
        [_counts(30, 2, replied=12, own=27, own_replied=11)], MIN_USERS
    )
    assert item.everyone is None
    assert item.you is not None
    assert (item.you.applications, item.you.replied) == (27, 11)
    assert item.you.users is None


def test_your_rate_has_no_floor_and_is_none_without_an_application():
    assert you(_counts(1, 1)) is None
    rate = you(_counts(1, 1, own=1))
    assert rate is not None
    assert (rate.applications, rate.replied, rate.rate) == (1, 0, 0.0)


def test_best_for_everyone_first_and_below_the_floor_last():
    rows = [
        _counts(5, 2, own=3, name='Remotar', platform_id=4),
        _counts(40, 8, replied=10, name='LinkedIn', platform_id=1),
        _counts(4, 3, replied=2, name='Referral', platform_id=2),
        _counts(3, 1, name='Gupy', platform_id=3),
    ]
    items = platform_insights(rows, MIN_USERS)
    assert [item.name for item in items] == [
        'Referral',
        'LinkedIn',
        'Gupy',
        'Remotar',
    ]
    assert [item.everyone is None for item in items] == [
        False,
        False,
        True,
        True,
    ]
