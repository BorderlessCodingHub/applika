"""Company metrics (ADR-0032), on the company page and so behind
``interview_reports``: without it the route is unknown (404 GEN-1001,
ADR-0018)."""

from fastapi import APIRouter

from app.application.use_cases.companies.company_metrics import (
    CompanyMetricsUseCase,
    TopCompaniesUseCase,
)
from app.core.features import FeatureKey
from app.lib.types import SnowflakeID
from app.presentation.dependencies import (
    CompanyMetricsRepositoryDp,
    StageReportRepositoryDp,
    require_feature,
)
from app.presentation.gated_slash import add_slash_twins
from app.presentation.schemas import DetailSchema
from app.presentation.schemas.company_metrics import (
    CompanyMetricsBelowFloor,
    CompanyMetricsOut,
    TopCompanyOut,
)

router = APIRouter(
    tags=['Companies'],
    dependencies=[require_feature(FeatureKey.INTERVIEW_REPORTS)],
    responses={'401': {'model': DetailSchema}},
)


@router.get('/companies/top', response_model=list[TopCompanyOut])
async def get_top_companies(metrics_repo: CompanyMetricsRepositoryDp):
    """The ten public companies with most applications, among those that
    ``min_users`` different users applied to."""
    companies = await TopCompaniesUseCase(metrics_repo).execute()
    return [TopCompanyOut.model_validate(c.model_dump()) for c in companies]


@router.get(
    '/companies/{company_id}/metrics',
    response_model=CompanyMetricsOut | CompanyMetricsBelowFloor,
    responses={'404': {'model': DetailSchema, 'description': 'Not public'}},
)
async def get_company_metrics(
    company_id: SnowflakeID,
    metrics_repo: CompanyMetricsRepositoryDp,
    report_repo: StageReportRepositoryDp,
):
    """Total applications, the most applied roles, response rate, share
    reaching each stage and median days to the first reply, across every
    user. Below the floor
    (applications from fewer than ``min_users`` different users, 3 by
    default) only ``enough_data: false``."""
    metrics = await CompanyMetricsUseCase(metrics_repo, report_repo).execute(
        company_id
    )
    if not metrics.enough_data:
        return CompanyMetricsBelowFloor(min_users=metrics.min_users)
    return CompanyMetricsOut.model_validate(metrics.model_dump())


# ADR-0018: the slash forms hit the gate too, never Starlette's 307.
add_slash_twins(router)
