from app.application.dto.interview_type import (
    AdminInterviewTypeDTO,
    InterviewTypeCreateDTO,
)
from app.application.use_cases.admin.interview_types.common import (
    admin_row,
    audit,
)
from app.application.use_cases.interview_types.rules import (
    key_taken,
    type_key,
    unknown_type,
)
from app.domain.repositories.interview_type_repository import (
    InterviewTypeRepository,
    TypeKeyTaken,
)
from app.domain.repositories.report_stage_type_repository import (
    ReportStageTypeRepository,
)


class CreateInterviewTypeUseCase:
    """A new interview type: its key made from the English name (ADM-1019
    when taken, archived rows included), the end of the list, pre-filling
    an active report stage type (EVT-1014 otherwise)."""

    def __init__(
        self,
        interview_type_repo: InterviewTypeRepository,
        stage_type_repo: ReportStageTypeRepository,
    ) -> None:
        self.interview_type_repo = interview_type_repo
        self.stage_type_repo = stage_type_repo

    async def execute(
        self, data: InterviewTypeCreateDTO, admin_id: int
    ) -> AdminInterviewTypeDTO:
        key = type_key(data.name_en)
        if await self.interview_type_repo.get_by_key(key) is not None:
            raise key_taken(key)
        stage = await self.stage_type_repo.get_by_key(data.report_stage_type)
        if stage is None or stage.archived_at is not None:
            raise unknown_type(data.report_stage_type)

        try:
            row = await self.interview_type_repo.create({
                'key': key,
                'name_en': data.name_en,
                'name_pt_br': data.name_pt_br,
                'sort_order': await self.interview_type_repo.next_sort_order(),
                'is_system': False,
                'report_stage_type_id': stage.id,
            })
        except TypeKeyTaken as error:
            raise key_taken(key) from error

        audit(
            'admin_create_interview_type',
            admin_id,
            key,
            report_stage_type=stage.key,
        )
        return admin_row(row, 0)
