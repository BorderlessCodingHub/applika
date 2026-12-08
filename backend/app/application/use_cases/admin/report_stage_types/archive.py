from app.application.dto.interview_type import AdminReportStageTypeDTO
from app.application.use_cases.admin.report_stage_types.common import (
    admin_row_of,
    audit,
    get_or_404,
)
from app.application.use_cases.interview_types.rules import (
    stage_pre_filled,
    system_locked,
)
from app.domain.repositories.report_stage_type_repository import (
    ReportStageTypeRepository,
)


class SetReportStageTypeArchivedUseCase:
    """Archive (``archived=True``) or restore a report stage type. An
    archived one leaves the report's Stage chips; reports filed under it
    keep it. ``other`` is never archived (ADM-1021), and neither is a stage
    type an interview type pre-fills (ADM-1022: remap those first).
    Idempotent."""

    def __init__(self, stage_type_repo: ReportStageTypeRepository) -> None:
        self.stage_type_repo = stage_type_repo

    async def execute(
        self, key: str, archived: bool, admin_id: int
    ) -> AdminReportStageTypeDTO:
        row = await get_or_404(self.stage_type_repo, key)
        if row.is_system:
            raise system_locked()
        if (
            archived
            and row.archived_at is None
            and await self.stage_type_repo.is_pre_filled(row.id)
        ):
            raise stage_pre_filled()
        row = await self.stage_type_repo.set_archived(row, archived)
        audit(
            'admin_archive_report_stage_type'
            if archived
            else 'admin_restore_report_stage_type',
            admin_id,
            key,
        )
        return await admin_row_of(self.stage_type_repo, row)
