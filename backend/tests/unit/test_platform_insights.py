"""The platform insights floors and order (ADR-0029, R-033..R-035).
Pure: what counts as a reply, drafts and cycles are the query's, tested in
``tests/integration/test_insights_api.py``."""

import pytest

from app.application.use_cases.insights.platform_insights import (
    InsightFloors,
    everyone,
    platform_insights,
    you,
)
from app.config.settings import envs
from app.domain.repositories.platform_insight_repository import (
    PlatformCounts,
)

FLOORS = InsightFloors(applications=20, users=5)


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


def test_the_floors_come_from_the_settings():
    assert InsightFloors.from_settings() == InsightFloors(
        applications=envs.INSIGHTS_MIN_APPLICATIONS,
        users=envs.INSIGHTS_MIN_USERS,
    )
    assert (envs.INSIGHTS_MIN_APPLICATIONS, envs.INSIGHTS_MIN_USERS) == (20, 5)


@pytest.mark.parametrize(
    ('applications', 'users', 'shown'),
    [(19, 5, False), (20, 5, True), (20, 4, False), (19, 4, False)],
)
def test_everyones_rate_needs_20_applications_from_5_users(
    applications, users, shown
):
    rate = everyone(_counts(applications, users, replied=5), FLOORS)
    assert (rate is not None) is shown
    if rate is not None:
        assert (rate.applications, rate.replied, rate.users) == (
            applications,
            5,
            users,
        )
        assert rate.rate == pytest.approx(5 / applications)


def test_30_applications_from_4_users_show_no_number_however_many_are_yours():
    """PRD 0024 edge case: "Not enough data yet", even when the user's own
    count is high."""
    [item] = platform_insights(
        [_counts(30, 4, replied=12, own=27, own_replied=11)], FLOORS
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
        _counts(20, 5, replied=10, name='Referral', platform_id=2),
        _counts(3, 1, name='Gupy', platform_id=3),
    ]
    items = platform_insights(rows, FLOORS)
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
