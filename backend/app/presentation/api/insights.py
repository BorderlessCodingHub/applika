"""Platform insights (ADR-0029, R-031..R-035), behind
``platform_insights``: without it the route is unknown (404 GEN-1001,
ADR-0018)."""

from fastapi import APIRouter

from app.application.use_cases.insights.platform_insights import (
    PlatformInsightsUseCase,
)
from app.core.features import FeatureKey
from app.presentation.dependencies import (
    CurrentUserDp,
    PlatformInsightRepositoryDp,
    require_feature,
)
from app.presentation.gated_slash import add_slash_twins
from app.presentation.schemas import DetailSchema
from app.presentation.schemas.insights import PlatformInsightsOut

router = APIRouter(
    prefix='/insights',
    tags=['Insights'],
    dependencies=[require_feature(FeatureKey.PLATFORM_INSIGHTS)],
    responses={'401': {'model': DetailSchema}},
)


@router.get('/platforms', response_model=PlatformInsightsOut)
async def list_platform_insights(
    c_user: CurrentUserDp, repo: PlatformInsightRepositoryDp
):
    """Each platform's reply rate for everyone (only when its applications
    come from ``min_users`` different users, 3 by default, however many
    there are; else ``null``, no number) and for the user (every cycle, no
    floor; ``null`` when they never applied there). A reply is
    any interview, offer or denial, except a denial marked ghosted; drafts
    never count. Every public platform and the user's private ones,
    whether anyone applied there or not, best for everyone first."""
    insights = await PlatformInsightsUseCase(repo).execute(c_user.id)
    return PlatformInsightsOut.model_validate(insights.model_dump())


# ADR-0018: the slash forms hit the gate too, never Starlette's 307.
add_slash_twins(router)
