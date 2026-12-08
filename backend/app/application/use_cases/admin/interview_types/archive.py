from app.application.dto.interview_type import AdminInterviewTypeDTO
from app.application.use_cases.admin.interview_types.common import (
    admin_row_of,
    audit,
    get_or_404,
)
from app.application.use_cases.interview_types.rules import system_locked
from app.domain.repositories.interview_type_repository import (
    InterviewTypeRepository,
)


class SetInterviewTypeArchivedUseCase:
    """Archive (``archived=True``) or restore an interview type. An
    archived type leaves the picker at once and stays on every event that
    names it. ``unknown`` is never archived (ADM-1021). Idempotent."""

    def __init__(self, interview_type_repo: InterviewTypeRepository) -> None:
        self.interview_type_repo = interview_type_repo

    async def execute(
        self, key: str, archived: bool, admin_id: int
    ) -> AdminInterviewTypeDTO:
        row = await get_or_404(self.interview_type_repo, key)
        if row.is_system:
            raise system_locked()
        row = await self.interview_type_repo.set_archived(row, archived)
        audit(
            'admin_archive_interview_type'
            if archived
            else 'admin_restore_interview_type',
            admin_id,
            key,
        )
        return await admin_row_of(self.interview_type_repo, row)
