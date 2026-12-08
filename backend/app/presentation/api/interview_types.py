"""``GET /interview-types`` (ADR-0029): the managed interview types every
signed-in user reads. Not gated (ADR-0018: the list is not a feature)."""

from fastapi import APIRouter

from app.application.use_cases.interview_types.list import (
    ListInterviewTypesUseCase,
)
from app.presentation.dependencies import (
    CurrentUserDp,
    InterviewTypeRepositoryDp,
)
from app.presentation.schemas.interview_type import InterviewTypeOut

router = APIRouter(tags=['Interview types'])


@router.get('/interview-types', response_model=list[InterviewTypeOut])
async def list_interview_types(
    c_user: CurrentUserDp,
    interview_type_repo: InterviewTypeRepositoryDp,
):
    """Every interview type, archived ones too, in the admins' order. The
    picker offers the rows with ``archived`` false; an event that names an
    archived type keeps showing its name."""
    rows = await ListInterviewTypesUseCase(interview_type_repo).execute()
    return [InterviewTypeOut.model_validate(row.model_dump()) for row in rows]
