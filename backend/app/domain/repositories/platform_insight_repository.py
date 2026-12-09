"""Job platform reply counts across users (ADR-0029, R-031..R-034).

The constructor takes an ``AsyncSession``. One ``GROUP BY`` over
``applications`` (drafts never count, ADR-0014): per platform, every
user's applications, how many users sent them and how many got a reply,
and the caller's own share of each, over every cycle. A reply is any
timeline event on the application except a denial marked ghosted. The
platforms are every public one and the caller's private ones, whether
anyone applied there or not (all counts 0): which platforms are listed
never says who used them. The floors are the use case's: this returns raw
counts, never to a caller as is.
"""

from dataclasses import dataclass

import sqlalchemy as sa
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DeniedReason, EventType
from app.domain.models import (
    ApplicationModel,
    PlatformModel,
    TimelineEventModel,
)
from app.domain.repositories.application_filters import NOT_DRAFT
from app.domain.repositories.catalog_visibility import visible_to


@dataclass(frozen=True)
class PlatformCounts:
    platform_id: int
    name: str
    is_public: bool
    applications: int
    users: int
    replied: int
    own_applications: int
    own_replied: int


# The application got a reply: an interview, an offer or a denial that is
# not "ghosted" (R-032).
REPLIED = (
    select(TimelineEventModel.id)
    .where(
        TimelineEventModel.application_id == ApplicationModel.id,
        sa.not_(
            sa.and_(
                TimelineEventModel.event_type == EventType.DENIED,
                TimelineEventModel.denied_reason == DeniedReason.GHOSTED,
            )
        ),
    )
    .exists()
)


class PlatformInsightRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def counts(self, user_id: int) -> list[PlatformCounts]:
        own = ApplicationModel.user_id == user_id
        stmt = (
            select(
                PlatformModel.id,
                PlatformModel.name,
                PlatformModel.is_public,
                func.count(ApplicationModel.id),
                func.count(sa.distinct(ApplicationModel.user_id)),
                func.count(ApplicationModel.id).filter(REPLIED),
                func.count(ApplicationModel.id).filter(own),
                func.count(ApplicationModel.id).filter(own, REPLIED),
            )
            # From the platforms the caller can see: one nobody applied
            # through is a row of zeros, never left out.
            .outerjoin(
                ApplicationModel,
                sa.and_(
                    ApplicationModel.platform_id == PlatformModel.id,
                    NOT_DRAFT,
                ),
            )
            .where(visible_to(PlatformModel, user_id))
            .group_by(PlatformModel.id)
            .order_by(PlatformModel.name.asc(), PlatformModel.id.asc())
        )
        rows = (await self.session.execute(stmt)).all()
        return [
            PlatformCounts(
                platform_id=row[0],
                name=row[1],
                is_public=row[2],
                applications=row[3],
                users=row[4],
                replied=row[5],
                own_applications=row[6],
                own_replied=row[7],
            )
            for row in rows
        ]
