"""What every admin report stage type use case shares."""

from collections.abc import Sequence

from app.application.dto.interview_type import AdminReportStageTypeDTO
from app.application.use_cases.interview_types.rules import (
    not_found,
    too_many_topics,
)
from app.config.logging import logger
from app.core.enums import MAX_STAGE_TOPICS
from app.domain.models import ReportStageTypeModel
from app.domain.repositories.report_stage_type_repository import (
    ReportStageTypeRepository,
)


def check_topics(topics: Sequence[tuple[str, str]]) -> None:
    """At most 12 suggested topics (ADM-1023)."""
    if len(topics) > MAX_STAGE_TOPICS:
        raise too_many_topics(MAX_STAGE_TOPICS)


def admin_row(
    row: ReportStageTypeModel, pre_filled_by: list[str], reports: int
) -> AdminReportStageTypeDTO:
    return AdminReportStageTypeDTO.of(
        row,
        pre_filled_by=pre_filled_by,
        reports=reports,
        deletable=not row.is_system and not pre_filled_by and reports == 0,
    )


async def admin_row_of(
    repo: ReportStageTypeRepository, row: ReportStageTypeModel
) -> AdminReportStageTypeDTO:
    pre_filled = (await repo.pre_filled_by()).get(row.id, [])
    reports = (await repo.count_reports()).get(row.id, 0)
    return admin_row(row, pre_filled, reports)


async def get_or_404(
    repo: ReportStageTypeRepository, key: str
) -> ReportStageTypeModel:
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
                'report_stage_type': key,
                **fields,
            }
        },
    )
