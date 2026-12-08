from app.application.use_cases.admin.report_stage_types.common import (
    audit,
    get_or_404,
)
from app.application.use_cases.interview_types.rules import (
    in_use,
    system_locked,
)
from app.domain.repositories.report_stage_type_repository import (
    ReportStageTypeInUse,
    ReportStageTypeRepository,
)


class DeleteReportStageTypeUseCase:
    """Delete a report stage type nothing uses, its topics with it.
    ``other`` is ADM-1021; one an interview type pre-fills, or with a
    report filed under it, is ADM-1020: archive it instead."""

    def __init__(self, stage_type_repo: ReportStageTypeRepository) -> None:
        self.stage_type_repo = stage_type_repo

    async def execute(self, key: str, admin_id: int) -> None:
        row = await get_or_404(self.stage_type_repo, key)
        if row.is_system:
            raise system_locked()
        if await self.stage_type_repo.is_pre_filled(
            row.id
        ) or await self.stage_type_repo.has_reports(row.id):
            raise in_use()
        try:
            await self.stage_type_repo.delete(row)
        except ReportStageTypeInUse as error:
            raise in_use() from error
        audit('admin_delete_report_stage_type', admin_id, key)
