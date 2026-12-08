from app.application.dto.interview_type import (
    AdminReportStageTypeDTO,
    ReportStageTypeCreateDTO,
)
from app.application.use_cases.admin.report_stage_types.common import (
    admin_row,
    audit,
    check_topics,
)
from app.application.use_cases.interview_types.rules import (
    key_taken,
    type_key,
)
from app.domain.repositories.interview_type_repository import TypeKeyTaken
from app.domain.repositories.report_stage_type_repository import (
    ReportStageTypeRepository,
)


class CreateReportStageTypeUseCase:
    """A new report stage type: its key made from the English name
    (ADM-1019 when taken, archived rows included), at the end of the list
    just before ``other`` (its ``sort_order`` too), with at most 12
    suggested topics (ADM-1023)."""

    def __init__(self, stage_type_repo: ReportStageTypeRepository) -> None:
        self.stage_type_repo = stage_type_repo

    async def execute(
        self, data: ReportStageTypeCreateDTO, admin_id: int
    ) -> AdminReportStageTypeDTO:
        check_topics(data.topics)
        key = type_key(data.name_en)
        if await self.stage_type_repo.get_by_key(key) is not None:
            raise key_taken(key)
        place = await self.stage_type_repo.place_before_other()
        try:
            row = await self.stage_type_repo.create(
                {
                    'key': key,
                    'name_en': data.name_en,
                    'name_pt_br': data.name_pt_br,
                    'sort_order': place,
                    'is_system': False,
                },
                data.topics,
            )
        except TypeKeyTaken as error:
            raise key_taken(key) from error
        audit(
            'admin_create_report_stage_type',
            admin_id,
            key,
            topics=len(data.topics),
        )
        return admin_row(row, [], 0)
