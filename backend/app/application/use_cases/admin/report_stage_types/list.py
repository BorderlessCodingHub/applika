from app.application.dto.interview_type import AdminReportStageTypeDTO
from app.application.use_cases.admin.report_stage_types.common import (
    admin_row,
)
from app.domain.repositories.report_stage_type_repository import (
    ReportStageTypeRepository,
)


class ListAdminReportStageTypesUseCase:
    """Every report stage type, archived ones too, ``other`` last, with
    its topics, the interview types that pre-fill it and its reports."""

    def __init__(self, stage_type_repo: ReportStageTypeRepository) -> None:
        self.stage_type_repo = stage_type_repo

    async def execute(self) -> list[AdminReportStageTypeDTO]:
        rows = await self.stage_type_repo.list_all()
        pre_filled = await self.stage_type_repo.pre_filled_by()
        reports = await self.stage_type_repo.count_reports()
        return [
            admin_row(row, pre_filled.get(row.id, []), reports.get(row.id, 0))
            for row in rows
        ]
