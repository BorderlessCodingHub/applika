"""Seed helpers for the beta features (ADR-0018).

``create_all`` builds the three tables but not revision ``641001baff09``'s
seed row, so :func:`seed_jobs_feature` inserts the ``jobs`` feature exactly
as the migration does: ``beta``, ``released_at`` NULL, no beta-list row and
no opt-out row. :func:`seed_cvs_feature` does the same for ``cvs`` with
revision ``f28e3d9705dd``'s name and description (its beta list is the
test's own business: ``enrol`` the users it needs).
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import (
    FeatureAdminOptOutModel,
    FeatureBetaUserModel,
    FeatureModel,
)

JOBS_FEATURE_ID = 8200000000000000001
JOBS_NAME = 'Job board'
JOBS_DESCRIPTION = 'Remote job list, CV fit and keyword tailoring (PRD 0012)'

CVS_FEATURE_ID = 8200000000000000002
CVS_NAME = 'CV builder'
CVS_DESCRIPTION = (
    'Master CVs, CV copies on applications and the new application with '
    'CV flow.'
)

INTERVIEW_REPORTS_FEATURE_ID = 8200000000000000003
INTERVIEW_REPORTS_NAME = 'Interview reports'
INTERVIEW_REPORTS_DESCRIPTION = (
    'A short report on each interview stage, offer and denial, asked when '
    'an application moves on, and shown without its author on the company '
    'page.'
)

PLATFORM_INSIGHTS_FEATURE_ID = 8200000000000000004
PLATFORM_INSIGHTS_NAME = 'Job platform insights'
PLATFORM_INSIGHTS_DESCRIPTION = (
    "Each job platform's reply rate across Applika, next to the user's own."
)


async def seed_jobs_feature(session: AsyncSession) -> int:
    session.add(
        FeatureModel(
            id=JOBS_FEATURE_ID,
            key='jobs',
            name=JOBS_NAME,
            description=JOBS_DESCRIPTION,
            stage='beta',
            released_at=None,
        )
    )
    await session.commit()
    return JOBS_FEATURE_ID


async def seed_cvs_feature(session: AsyncSession) -> int:
    session.add(
        FeatureModel(
            id=CVS_FEATURE_ID,
            key='cvs',
            name=CVS_NAME,
            description=CVS_DESCRIPTION,
            stage='beta',
            released_at=None,
        )
    )
    await session.commit()
    return CVS_FEATURE_ID


async def seed_interview_reports_feature(session: AsyncSession) -> int:
    """The ``interview_reports`` row as revision ``8064c71d218a`` seeds it
    (ADR-0029): ``beta``, no list row."""
    session.add(
        FeatureModel(
            id=INTERVIEW_REPORTS_FEATURE_ID,
            key='interview_reports',
            name=INTERVIEW_REPORTS_NAME,
            description=INTERVIEW_REPORTS_DESCRIPTION,
            stage='beta',
            released_at=None,
        )
    )
    await session.commit()
    return INTERVIEW_REPORTS_FEATURE_ID


async def seed_platform_insights_feature(session: AsyncSession) -> int:
    """The ``platform_insights`` row as revision ``8064c71d218a`` seeds it
    (ADR-0029): ``beta``, no list row."""
    session.add(
        FeatureModel(
            id=PLATFORM_INSIGHTS_FEATURE_ID,
            key='platform_insights',
            name=PLATFORM_INSIGHTS_NAME,
            description=PLATFORM_INSIGHTS_DESCRIPTION,
            stage='beta',
            released_at=None,
        )
    )
    await session.commit()
    return PLATFORM_INSIGHTS_FEATURE_ID


async def enrol(
    session: AsyncSession,
    user_id: int,
    feature_id: int = JOBS_FEATURE_ID,
    added_by: int | None = None,
) -> None:
    session.add(
        FeatureBetaUserModel(
            feature_id=feature_id, user_id=user_id, added_by=added_by
        )
    )
    await session.commit()


async def opt_out(
    session: AsyncSession, user_id: int, feature_id: int = JOBS_FEATURE_ID
) -> None:
    session.add(FeatureAdminOptOutModel(feature_id=feature_id, user_id=user_id))
    await session.commit()
