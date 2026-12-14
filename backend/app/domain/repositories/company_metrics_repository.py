"""A company's application counts across users (ADR-0032).

Drafts never count (ADR-0014) and a reply is the platform insights one:
any timeline event except a denial marked ghosted. The floor is the use
case's: this returns raw counts, never to a caller as is.
"""

from dataclasses import dataclass
from datetime import date

import sqlalchemy as sa
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DeniedReason, EventType
from app.domain.models import (
    ApplicationModel,
    CompanyModel,
    InterviewTypeModel,
    ReportStageTypeModel,
    TimelineEventModel,
)
from app.domain.repositories.application_filters import NOT_DRAFT
from app.domain.repositories.platform_insight_repository import REPLIED


def _has_event(*conditions):
    return (
        select(TimelineEventModel.id)
        .where(
            TimelineEventModel.application_id == ApplicationModel.id,
            *conditions,
        )
        .exists()
    )


_GHOSTED = sa.and_(
    TimelineEventModel.event_type == EventType.DENIED,
    TimelineEventModel.denied_reason == DeniedReason.GHOSTED,
)
# Concluded: an offer, or a denial that is not "ghosted".
_CONCLUDED = _has_event(
    TimelineEventModel.event_type.in_((EventType.OFFER, EventType.DENIED)),
    sa.not_(sa.func.coalesce(_GHOSTED, sa.false())),
)


def _score_columns(waiting_since: date):
    """Concluded applications, and the ones the score counts: concluded,
    ghosted, or applied on or before ``waiting_since``."""
    counted = sa.or_(
        _CONCLUDED,
        _has_event(_GHOSTED),
        ApplicationModel.application_date <= waiting_since,
    )
    return (
        func.count(ApplicationModel.id).filter(_CONCLUDED),
        func.count(ApplicationModel.id).filter(counted),
    )


@dataclass(frozen=True)
class CompanyCounts:
    applications: int
    users: int
    replied: int
    replied_users: int
    offered: int


@dataclass(frozen=True)
class StageCount:
    stage_type: str
    name_en: str
    name_pt_br: str
    applications: int


class CompanyMetricsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def top(
        self, min_users: int, limit: int, waiting_since: date
    ) -> list[tuple[int, str, int, int, int]]:
        """The public companies with most applications among those that
        ``min_users`` users applied to: id, name, applications, concluded
        and counted by the score."""
        total = func.count(ApplicationModel.id)
        rows = await self.session.execute(
            select(
                CompanyModel.id,
                CompanyModel.name,
                total,
                *_score_columns(waiting_since),
            )
            .join(
                ApplicationModel,
                ApplicationModel.company_id == CompanyModel.id,
            )
            .where(
                CompanyModel.is_public.is_(True),
                CompanyModel.is_active.is_(True),
                NOT_DRAFT,
            )
            .group_by(CompanyModel.id)
            .having(
                func.count(sa.distinct(ApplicationModel.user_id)) >= min_users
            )
            .order_by(total.desc(), CompanyModel.name.asc())
            .limit(limit)
        )
        return [(row[0], row[1], row[2], row[3], row[4]) for row in rows]

    async def counts(self, company_id: int) -> CompanyCounts:
        offered = (
            select(TimelineEventModel.id)
            .where(
                TimelineEventModel.application_id == ApplicationModel.id,
                TimelineEventModel.event_type == EventType.OFFER,
            )
            .exists()
        )
        row = (
            await self.session.execute(
                select(
                    func.count(ApplicationModel.id),
                    func.count(sa.distinct(ApplicationModel.user_id)),
                    func.count(ApplicationModel.id).filter(REPLIED),
                    func.count(sa.distinct(ApplicationModel.user_id)).filter(
                        REPLIED
                    ),
                    func.count(ApplicationModel.id).filter(offered),
                ).where(ApplicationModel.company_id == company_id, NOT_DRAFT)
            )
        ).one()
        return CompanyCounts(*row)

    async def stages(self, company_id: int) -> list[StageCount]:
        """Per report stage type, the applications with at least one
        interview of a type that stands for it, in the admins' order."""
        stmt = (
            select(
                ReportStageTypeModel.key,
                ReportStageTypeModel.name_en,
                ReportStageTypeModel.name_pt_br,
                func.count(sa.distinct(ApplicationModel.id)),
            )
            .select_from(ApplicationModel)
            .join(
                TimelineEventModel,
                TimelineEventModel.application_id == ApplicationModel.id,
            )
            .join(
                InterviewTypeModel,
                InterviewTypeModel.key == TimelineEventModel.interview_type,
            )
            .join(
                ReportStageTypeModel,
                ReportStageTypeModel.id
                == InterviewTypeModel.report_stage_type_id,
            )
            .where(ApplicationModel.company_id == company_id, NOT_DRAFT)
            .group_by(ReportStageTypeModel.id)
            .order_by(ReportStageTypeModel.sort_order)
        )
        rows = (await self.session.execute(stmt)).all()
        return [StageCount(*row) for row in rows]

    async def score_counts(
        self, waiting_since: date, company_id: int | None = None
    ) -> tuple[int, int]:
        """Concluded and counted applications, of one company or of all."""
        stmt = select(*_score_columns(waiting_since)).where(NOT_DRAFT)
        if company_id is not None:
            stmt = stmt.where(ApplicationModel.company_id == company_id)
        concluded, counted = (await self.session.execute(stmt)).one()
        return concluded, counted

    async def roles(self, company_id: int) -> list[str]:
        """The role typed on each application."""
        rows = await self.session.scalars(
            select(ApplicationModel.role).where(
                ApplicationModel.company_id == company_id, NOT_DRAFT
            )
        )
        return list(rows)

    async def median_days_to_reply(self, company_id: int) -> float | None:
        """Median days from applying to the first reply event."""
        first = (
            select(
                func.greatest(
                    func.min(TimelineEventModel.event_date)
                    - ApplicationModel.application_date,
                    0,
                ).label('days')
            )
            .select_from(ApplicationModel)
            .join(
                TimelineEventModel,
                TimelineEventModel.application_id == ApplicationModel.id,
            )
            .where(
                ApplicationModel.company_id == company_id,
                NOT_DRAFT,
                sa.not_(
                    sa.and_(
                        TimelineEventModel.event_type == EventType.DENIED,
                        TimelineEventModel.denied_reason
                        == DeniedReason.GHOSTED,
                    )
                ),
            )
            .group_by(ApplicationModel.id)
            .subquery()
        )
        median = await self.session.scalar(
            select(func.percentile_cont(0.5).within_group(first.c.days))
        )
        return None if median is None else float(median)
