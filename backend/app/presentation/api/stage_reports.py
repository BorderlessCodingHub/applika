"""Stage report routes (ADR-0029), behind ``interview_reports``.

Without the feature every route here is an unknown route (404 GEN-1001,
ADR-0018). A report belongs to the event's owner: another user's event is
404 EVT-1001 (ADR-0004), admins included. The report route works on a
closed or archived application too: sharing, changing or skipping a
report is not an edit of the application.
"""

from fastapi import APIRouter

from app.application.dto.stage_report import ReportInputDTO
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
    OwnReport,
    ReportStageTypeOut,
    StageReportIn,
)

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


# ADR-0018: the slash forms hit the gate too, never Starlette's 307.
add_slash_twins(router)
