from app.application.dto.interview_type import (
    AdminInterviewTypeDTO,
    InterviewTypeUpdateDTO,
)
from app.application.use_cases.admin.interview_types.common import (
    admin_row_of,
    audit,
    get_or_404,
)
from app.application.use_cases.interview_types.rules import (
    system_locked,
    unknown_type,
)
from app.domain.repositories.interview_type_repository import (
    InterviewTypeRepository,
)
from app.domain.repositories.report_stage_type_repository import (
    ReportStageTypeRepository,
)


class UpdateInterviewTypeUseCase:
    """Rename an interview type and change the report stage type it
    pre-fills; the key never changes. A new stage must be active
    (EVT-1014); ``unknown`` always pre-fills ``other`` (ADM-1021).
    Reports already shared keep their own stage (they copy it)."""

    def __init__(
        self,
        interview_type_repo: InterviewTypeRepository,
        stage_type_repo: ReportStageTypeRepository,
    ) -> None:
        self.interview_type_repo = interview_type_repo
        self.stage_type_repo = stage_type_repo

    async def execute(
        self, key: str, data: InterviewTypeUpdateDTO, admin_id: int
    ) -> AdminInterviewTypeDTO:
        row = await get_or_404(self.interview_type_repo, key)
        changed: list[str] = []
        if data.name_en is not None and data.name_en != row.name_en:
            row.name_en = data.name_en
            changed.append('name_en')
        if data.name_pt_br is not None and data.name_pt_br != row.name_pt_br:
            row.name_pt_br = data.name_pt_br
            changed.append('name_pt_br')
        stage_key = data.report_stage_type
        if stage_key is not None and stage_key != row.report_stage_type.key:
            if row.is_system:
                raise system_locked()
            stage = await self.stage_type_repo.get_by_key(stage_key)
            if stage is None or stage.archived_at is not None:
                raise unknown_type(stage_key)
            row.report_stage_type_id = stage.id
            changed.append('report_stage_type')

        row = await self.interview_type_repo.save(row)
        audit('admin_update_interview_type', admin_id, key, fields=changed)
        return await admin_row_of(self.interview_type_repo, row)
