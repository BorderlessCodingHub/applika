"""``GET /interview-types`` (ADR-0029): every row, archived ones too, in the
admins' order. The picker offers the active ones; an event keeps showing
an archived type's name."""

from app.application.dto.interview_type import InterviewTypeDTO
from app.domain.repositories.interview_type_repository import (
    InterviewTypeRepository,
)


class ListInterviewTypesUseCase:
    def __init__(self, interview_type_repo: InterviewTypeRepository) -> None:
        self.interview_type_repo = interview_type_repo

    async def execute(self) -> list[InterviewTypeDTO]:
        rows = await self.interview_type_repo.list_all()
        return [InterviewTypeDTO.of(row) for row in rows]
