from app.application.use_cases.admin.interview_types.common import (
    SEEDED_KEYS,
    audit,
    get_or_404,
)
from app.application.use_cases.interview_types.rules import (
    in_use,
    system_locked,
)
from app.domain.repositories.interview_type_repository import (
    InterviewTypeInUse,
    InterviewTypeRepository,
)


class DeleteInterviewTypeUseCase:
    """Delete an interview type nothing uses. A system row is ADM-1021; a
    used one, or one of the seven seeded keys (the previous image still
    writes them until Release C), is ADM-1020: archive it instead."""

    def __init__(self, interview_type_repo: InterviewTypeRepository) -> None:
        self.interview_type_repo = interview_type_repo

    async def execute(self, key: str, admin_id: int) -> None:
        row = await get_or_404(self.interview_type_repo, key)
        if row.is_system:
            raise system_locked()
        if key in SEEDED_KEYS or await self.interview_type_repo.is_used(key):
            raise in_use()
        try:
            await self.interview_type_repo.delete(row)
        except InterviewTypeInUse as error:
            raise in_use() from error
        audit('admin_delete_interview_type', admin_id, key)
