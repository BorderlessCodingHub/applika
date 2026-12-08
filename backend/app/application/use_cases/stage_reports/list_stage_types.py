"""``GET /report-stage-types`` (ADR-0029): the stages a new report may
name, with their suggested topics. Active rows only, in the admins'
order, ``other`` last."""

from app.domain.models import ReportStageTypeModel
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)


class ListReportStageTypesUseCase:
    def __init__(self, report_repo: StageReportRepository) -> None:
        self.report_repo = report_repo

    async def execute(self) -> list[ReportStageTypeModel]:
        stages, _ = await self.report_repo.load_catalog()
        return [row for row in stages if row.archived_at is None]
