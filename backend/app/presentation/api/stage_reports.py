"""Stage report routes (ADR-0029), behind ``interview_reports``.

Without the feature every route here is an unknown route (404 GEN-1001,
ADR-0018). A report belongs to the event's owner: another user's event is
404 EVT-1001 (ADR-0004), admins included. The report route works on a
closed or archived application too: sharing, changing or skipping a
report is not an edit of the application.

The company page reads a public company's reports, from every user, without
their author (the ADR-0029 exception to ADR-0004, content only), once they
come from three different users; a private or unknown company is 404
GEN-1001. A user flags a report they can see, once.
"""

from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.application.dto.stage_report import (
    CompanyReportsDTO,
    FlagInputDTO,
    ReportInputDTO,
)
from app.application.use_cases.stage_reports.company_reports import (
    GetCompanyProfileUseCase,
    ListCompanyReportsUseCase,
)
from app.application.use_cases.stage_reports.flag_report import (
    FlagReportUseCase,
)
from app.application.use_cases.stage_reports.list_stage_types import (
    ListReportStageTypesUseCase,
)
from app.application.use_cases.stage_reports.put_report import (
    PutStageReportUseCase,
)
from app.core.features import FeatureKey
from app.lib.types import SnowflakeID
from app.presentation.dependencies import (
    CurrentUserDp,
    StageReportRepositoryDp,
    TimelineEventRepositoryDp,
    require_feature,
)
from app.presentation.gated_slash import add_slash_twins
from app.presentation.schemas import DetailSchema
from app.presentation.schemas.stage_report import (
    CompanyProfileBelowFloor,
    CompanyProfileOut,
    CompanyReportsBelowFloor,
    CompanyReportsOut,
    FlagIn,
    OwnReport,
    PublishedReportOut,
    ReportStageTypeOut,
    StageReportIn,
)

# A report stage type key, or ``outcomes`` (offer and denied reports).
STAGE_FILTER = r'^[a-z0-9_]{1,40}$'
# ``secrets.token_urlsafe(16)``: 22 characters.
PUBLIC_ID = r'^[A-Za-z0-9_-]{1,64}$'

router = APIRouter(
    tags=['Stage reports'],
    dependencies=[require_feature(FeatureKey.INTERVIEW_REPORTS)],
    responses={'401': {'model': DetailSchema}},
)


@router.get('/report-stage-types', response_model=list[ReportStageTypeOut])
async def list_report_stage_types(report_repo: StageReportRepositoryDp):
    """The stages a new report may name, with their suggested topics:
    active rows, in the admins' order, ``other`` last."""
    return await ListReportStageTypesUseCase(report_repo).execute()


@router.put(
    '/applications/{application_id}/timeline/{event_id}/report',
    response_model=OwnReport,
    responses={
        '404': {'model': DetailSchema, 'description': 'Not found or not owned'},
        '422': {'description': 'Invalid or incomplete report'},
    },
)
async def put_stage_report(
    application_id: SnowflakeID,
    event_id: SnowflakeID,
    payload: StageReportIn,
    c_user: CurrentUserDp,
    timeline_repo: TimelineEventRepositoryDp,
    report_repo: StageReportRepositoryDp,
):
    """Share, change or skip the event's report. The event decides its
    kind; replacing a report keeps its ``public_id``."""
    use_case = PutStageReportUseCase(timeline_repo, report_repo)
    return await use_case.execute(
        application_id,
        event_id,
        c_user.id,
        ReportInputDTO(**payload.model_dump()),
    )


@router.get(
    '/companies/{company_id}/profile',
    response_model=CompanyProfileOut | CompanyProfileBelowFloor,
    responses={'404': {'model': DetailSchema, 'description': 'Not public'}},
)
async def get_company_profile(
    company_id: SnowflakeID, report_repo: StageReportRepositoryDp
):
    """The company's name and its reports' summary. Below the floor (the
    visible reports of fewer than ``min_authors`` different users, 3 by
    default) only ``enough_reports: false``: no count, no summary, for
    every caller. ``min_authors`` is the floor, sent in both shapes."""
    profile = await GetCompanyProfileUseCase(report_repo).execute(company_id)
    if profile.summary is None or profile.report_count is None:
        return CompanyProfileBelowFloor.model_validate(
            profile.model_dump(
                include={'id', 'name', 'url', 'enough_reports', 'min_authors'}
            )
        )
    return CompanyProfileOut.model_validate(profile.model_dump())


def _reports(page: CompanyReportsDTO):
    if page.total is None:
        return CompanyReportsBelowFloor(enough_reports=False, items=[])
    return CompanyReportsOut(
        enough_reports=True,
        items=[
            PublishedReportOut.model_validate(item.model_dump())
            for item in page.items
        ],
        total=page.total,
    )


@router.get(
    '/companies/{company_id}/reports',
    response_model=CompanyReportsOut | CompanyReportsBelowFloor,
    responses={'404': {'model': DetailSchema, 'description': 'Not public'}},
)
async def list_company_reports(
    company_id: SnowflakeID,
    c_user: CurrentUserDp,
    report_repo: StageReportRepositoryDp,
    stage: Annotated[
        str | None,
        Query(
            pattern=STAGE_FILTER,
            description='A report stage type key, or "outcomes" for the '
            'offer and denied reports. Left out: every report.',
        ),
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=20)] = 4,
):
    """The company's visible reports, newest stage first, without their
    author; the ones the caller flagged left out. Below the floor:
    ``{enough_reports: false, items: []}``."""
    page = await ListCompanyReportsUseCase(report_repo).execute(
        company_id, c_user.id, stage, offset, limit
    )
    return _reports(page)


@router.post(
    '/stage-reports/{public_id}/flags',
    status_code=204,
    response_class=Response,
    responses={
        '404': {'model': DetailSchema, 'description': 'Not a report you see'}
    },
)
async def flag_stage_report(
    public_id: Annotated[str, Path(pattern=PUBLIC_ID)],
    payload: FlagIn,
    c_user: CurrentUserDp,
    report_repo: StageReportRepositoryDp,
):
    """Flag a report on a company page, once: a repeat changes nothing.
    The caller stops seeing it; three users' flags hide it for everyone.
    Its author is not told."""
    await FlagReportUseCase(report_repo).execute(
        public_id, c_user.id, FlagInputDTO(**payload.model_dump())
    )
    return Response(status_code=204)


# ADR-0018: the slash forms hit the gate too, never Starlette's 307.
add_slash_twins(router)
