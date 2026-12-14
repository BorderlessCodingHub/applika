"""Each job platform's reply rate across Applika against the user's own
(ADR-0029, ADR-0031, R-031..R-035): ``GET /insights/platforms``.

Everyone's rate covers all users and all time, and is sent only when its
applications come from ``INSIGHTS_MIN_USERS`` different users, however
many applications there are: below that the answer carries no number at
all (``everyone: null``), whatever the user's own count. The
user's own rate covers their applications in every cycle, with no floor;
``you: null`` when they never applied there. Every platform the user can
see is listed, whether anyone applied there or not. Best for everyone
first. The answer carries the floor: the page states the rule.
"""

from app.application.dto.insights import (
    PlatformInsightDTO,
    PlatformInsightsDTO,
    ReplyRateDTO,
)
from app.config.settings import envs
from app.domain.repositories.platform_insight_repository import (
    PlatformCounts,
    PlatformInsightRepository,
)


def _rate(replied: int, applications: int) -> float:
    return replied / applications if applications else 0.0


def everyone(counts: PlatformCounts, min_users: int) -> ReplyRateDTO | None:
    """Everyone's rate, or ``None`` below the floor."""
    if counts.users < min_users:
        return None
    return ReplyRateDTO(
        applications=counts.applications,
        replied=counts.replied,
        rate=_rate(counts.replied, counts.applications),
        users=counts.users,
    )


def you(counts: PlatformCounts) -> ReplyRateDTO | None:
    """The user's own rate, no floor; ``None`` with no application."""
    if not counts.own_applications:
        return None
    return ReplyRateDTO(
        applications=counts.own_applications,
        replied=counts.own_replied,
        rate=_rate(counts.own_replied, counts.own_applications),
    )


def platform_insights(
    rows: list[PlatformCounts], min_users: int
) -> list[PlatformInsightDTO]:
    """One row per platform, best for everyone first (platforms below the
    floor last), then by name."""
    items = [
        PlatformInsightDTO(
            platform_id=row.platform_id,
            name=row.name,
            is_public=row.is_public,
            everyone=everyone(row, min_users),
            you=you(row),
        )
        for row in rows
    ]
    return sorted(
        items,
        key=lambda item: (
            item.everyone is None,
            -(item.everyone.rate if item.everyone is not None else 0.0),
            item.name.casefold(),
        ),
    )


class PlatformInsightsUseCase:
    def __init__(
        self,
        repo: PlatformInsightRepository,
        min_users: int | None = None,
    ) -> None:
        self.repo = repo
        self.min_users = (
            envs.INSIGHTS_MIN_USERS if min_users is None else min_users
        )

    async def execute(self, user_id: int) -> PlatformInsightsDTO:
        return PlatformInsightsDTO(
            min_users=self.min_users,
            items=platform_insights(
                await self.repo.counts(user_id), self.min_users
            ),
        )
