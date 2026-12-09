from app.application.dto.statistic import GeneralStatsDTO
from app.application.use_cases.user_stats.get_conversion_rate import (
    conversion_rate,
)
from app.core.enums import EventType, InterviewType
from app.domain.repositories.user_statistic_repository import (
    UserStatsRepository,
)


class GeneralStatisticsUseCase:
    """Totals for the dashboard (R-022).

    Offers and denials are the applications with at least one offer or
    denied event, counted independently: an application with both counts
    in both. Keyed on the event type, no longer on the "Offer"/"Denied"
    step names.

    The conversion rate is the applications with an initial screening
    interview over all applications. The owner, 2026-12-09: "change seuccess
    rate to conversion rate, instead os using offer use initial screening
    interview". ``success_rate`` (offers over all applications) stays in the
    response, deprecated, for clients that still read it.

    ``active`` (AC23) is the applications in the same scope/cycle
    as ``total_applications`` whose ``finalized_at`` is NULL — not closed,
    regardless of outcome.
    """

    def __init__(self, stats_repo: UserStatsRepository):
        self.stats_repo = stats_repo

    async def execute(
        self, user_id: int, cycle_id: int | None = None
    ) -> GeneralStatsDTO:
        total = await self.stats_repo.get_applications_count(user_id, cycle_id)
        reached = await self.stats_repo.count_applications_per_stage(
            user_id, cycle_id
        )
        active = await self.stats_repo.get_active_applications_count(
            user_id, cycle_id
        )
        offers = reached.get((EventType.OFFER, None), 0)
        denials = reached.get((EventType.DENIED, None), 0)
        screened = reached.get(
            (EventType.INTERVIEW, InterviewType.INITIAL_SCREENING.value), 0
        )
        return GeneralStatsDTO(
            active=active,
            denials=denials,
            offers=offers,
            success_rate=conversion_rate(total, offers),
            conversion_rate=conversion_rate(total, screened),
            total_applications=total,
        )
