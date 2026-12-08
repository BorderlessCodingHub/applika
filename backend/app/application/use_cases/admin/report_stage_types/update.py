from app.application.dto.interview_type import (
    AdminReportStageTypeDTO,
    ReportStageTypeUpdateDTO,
)
from app.application.use_cases.admin.report_stage_types.common import (
    admin_row_of,
    audit,
    check_topics,
    get_or_404,
)
from app.domain.repositories.report_stage_type_repository import (
    ReportStageTypeRepository,
)


class UpdateReportStageTypeUseCase:
    """Rename a report stage type and replace its suggested topics (at most
    12, ADM-1023); the key never changes. New reports see the change;
    reports already shared keep what they hold."""

    def __init__(self, stage_type_repo: ReportStageTypeRepository) -> None:
        self.stage_type_repo = stage_type_repo

    async def execute(
        self, key: str, data: ReportStageTypeUpdateDTO, admin_id: int
    ) -> AdminReportStageTypeDTO:
        if data.topics is not None:
            check_topics(data.topics)
        row = await get_or_404(self.stage_type_repo, key)
        changed: list[str] = []
        if data.name_en is not None and data.name_en != row.name_en:
            row.name_en = data.name_en
            changed.append('name_en')
        if data.name_pt_br is not None and data.name_pt_br != row.name_pt_br:
            row.name_pt_br = data.name_pt_br
            changed.append('name_pt_br')
        if data.topics is not None:
            changed.append('topics')
        row = await self.stage_type_repo.save(row, data.topics)
        audit('admin_update_report_stage_type', admin_id, key, fields=changed)
        return await admin_row_of(self.stage_type_repo, row)
