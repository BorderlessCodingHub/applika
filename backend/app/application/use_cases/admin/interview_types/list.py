from app.application.dto.interview_type import AdminInterviewTypeDTO
from app.application.use_cases.admin.interview_types.common import admin_row
from app.domain.repositories.interview_type_repository import (
    InterviewTypeRepository,
)


class ListAdminInterviewTypesUseCase:
    """Every interview type, archived ones too, in the admins' order, with
    the events naming it."""

    def __init__(self, interview_type_repo: InterviewTypeRepository) -> None:
        self.interview_type_repo = interview_type_repo

    async def execute(self) -> list[AdminInterviewTypeDTO]:
        rows = await self.interview_type_repo.list_all()
        events = await self.interview_type_repo.count_events()
        return [admin_row(row, events.get(row.key, 0)) for row in rows]
