from collections.abc import Sequence

from app.application.use_cases.admin.interview_types.common import audit
from app.application.use_cases.interview_types.rules import unknown_type
from app.domain.repositories.interview_type_repository import (
    InterviewTypeRepository,
)


class ReorderInterviewTypesUseCase:
    """The admins' order: the picker's and the statistics' stage order.

    ``keys`` lead in the order given; any row they leave out follows in its
    current order. A key with no row is EVT-1014."""

    def __init__(self, interview_type_repo: InterviewTypeRepository) -> None:
        self.interview_type_repo = interview_type_repo

    async def execute(self, keys: Sequence[str], admin_id: int) -> None:
        current = [row.key for row in await self.interview_type_repo.list_all()]
        for key in keys:
            if key not in current:
                raise unknown_type(key)
        order = [*keys, *(key for key in current if key not in keys)]
        await self.interview_type_repo.reorder(order)
        audit('admin_reorder_interview_types', admin_id, ','.join(order))
