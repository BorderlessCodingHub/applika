"""Admin "Flagged reports" (ADR-0029, R-020): admin only (``AdminUserDp``,
403 ADM-1001), not gated (ADR-0018). An admin sees each flagged report's
company, content, reasons and details, never its author or its flaggers,
and restores or removes it (409 ADM-1024 once its flags are resolved).
"""

from typing import Annotated, Any

from fastapi import APIRouter, Path, Query

from app.application.use_cases.admin.flagged_reports.list import (
    ListFlaggedReportsUseCase,
)
from app.application.use_cases.admin.flagged_reports.resolve import (
    ResolveFlaggedReportUseCase,
)
from app.core.enums import FlagResolution
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)
from app.presentation.dependencies import AdminUserDp, StageReportRepositoryDp
from app.presentation.schemas import DetailSchema
from app.presentation.schemas.stage_report import FlaggedReportOut

PUBLIC_ID = r'^[A-Za-z0-9_-]{1,64}$'

router = APIRouter(
    prefix='/admin',
    tags=['Admin - Flagged reports'],
    responses={'403': {'model': DetailSchema}},
)


@router.get('/flagged-reports', response_model=list[FlaggedReportOut])
async def list_flagged_reports(
    admin: AdminUserDp,
    report_repo: StageReportRepositoryDp,
    status: Annotated[
        str,
        Query(
            pattern='^(open|hidden|all)$',
            description='open: an open flag, not removed; hidden: hidden '
            'by flags, not removed; all: every report ever flagged.',
        ),
    ] = 'open',
):
    """Flagged reports, the latest flag first."""
    items = await ListFlaggedReportsUseCase(report_repo).execute(status)
    return [
        FlaggedReportOut.model_validate(item.model_dump()) for item in items
    ]


async def _resolve(
    public_id: str,
    admin_id: int,
    report_repo: StageReportRepository,
    resolution: FlagResolution,
) -> FlaggedReportOut:
    item = await ResolveFlaggedReportUseCase(report_repo).execute(
        public_id, admin_id, resolution
    )
    return FlaggedReportOut.model_validate(item.model_dump())


_RESOLVE_RESPONSES: dict[int | str, dict[str, Any]] = {
    '404': {'model': DetailSchema, 'description': 'Unknown report'},
    '409': {'model': DetailSchema, 'description': 'Flags already resolved'},
}


@router.post(
    '/flagged-reports/{public_id}/restore',
    response_model=FlaggedReportOut,
    responses=_RESOLVE_RESPONSES,
)
async def restore_flagged_report(
    public_id: Annotated[str, Path(pattern=PUBLIC_ID)],
    admin: AdminUserDp,
    report_repo: StageReportRepositoryDp,
):
    """Show the report again: its flags stop counting; the users who
    flagged it still do not see it."""
    return await _resolve(
        public_id, admin.id, report_repo, FlagResolution.RESTORE
    )


@router.post(
    '/flagged-reports/{public_id}/remove',
    response_model=FlaggedReportOut,
    responses=_RESOLVE_RESPONSES,
)
async def remove_flagged_report(
    public_id: Annotated[str, Path(pattern=PUBLIC_ID)],
    admin: AdminUserDp,
    report_repo: StageReportRepositoryDp,
):
    """Hide the report for good; it stays stored."""
    return await _resolve(
        public_id, admin.id, report_repo, FlagResolution.REMOVE
    )
