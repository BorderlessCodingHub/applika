"""What every admin interview type use case shares."""

from app.application.dto.interview_type import AdminInterviewTypeDTO
from app.application.use_cases.interview_types.rules import not_found
from app.config.logging import logger
from app.core.enums import InterviewType
from app.domain.models import InterviewTypeModel
from app.domain.repositories.interview_type_repository import (
    InterviewTypeRepository,
)

# The seven seeded keys. Until Release C retires the legacy column, the
# image before ADR-0029 still writes them through the sync trigger
# (revision ``8064c71d218a``), and a deleted one would fail the key's FK:
# none of them is deleted; archiving stays allowed.
SEEDED_KEYS = frozenset(member.value for member in InterviewType)


def is_deletable(row: InterviewTypeModel, events: int) -> bool:
    return not row.is_system and row.key not in SEEDED_KEYS and events == 0


def admin_row(row: InterviewTypeModel, events: int) -> AdminInterviewTypeDTO:
    return AdminInterviewTypeDTO(
        key=row.key,
        name_en=row.name_en,
        name_pt_br=row.name_pt_br,
        sort_order=row.sort_order,
        is_system=row.is_system,
        archived=row.archived_at is not None,
        report_stage_type=row.report_stage_type.key,
        events=events,
        deletable=is_deletable(row, events),
    )


async def admin_row_of(
    repo: InterviewTypeRepository, row: InterviewTypeModel
) -> AdminInterviewTypeDTO:
    events = (await repo.count_events()).get(row.key, 0)
    return admin_row(row, events)


async def get_or_404(
    repo: InterviewTypeRepository, key: str
) -> InterviewTypeModel:
    row = await repo.get_by_key(key)
    if row is None:
        raise not_found()
    return row


def audit(event: str, admin_id: int, key: str, **fields: object) -> None:
    logger.info(
        event,
        extra={
            'extra_data': {
                'event': event,
                'admin_id': admin_id,
                'interview_type': key,
                **fields,
            }
        },
    )
