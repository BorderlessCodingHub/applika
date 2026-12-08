from collections.abc import Sequence

from app.application.use_cases.admin.report_stage_types.common import audit
from app.application.use_cases.interview_types.rules import unknown_type
from app.core.enums import SYSTEM_REPORT_STAGE_TYPE
from app.domain.repositories.report_stage_type_repository import (
    ReportStageTypeRepository,
)


class ReorderReportStageTypesUseCase:
    """The order of the report's Stage chips. ``keys`` lead in the order
    given, the rows they leave out follow in their current order, and
    ``other`` is always last. A key with no row is EVT-1014."""

    def __init__(self, stage_type_repo: ReportStageTypeRepository) -> None:
        self.stage_type_repo = stage_type_repo

    async def execute(self, keys: Sequence[str], admin_id: int) -> None:
        current = [row.key for row in await self.stage_type_repo.list_all()]
        for key in keys:
            if key not in current:
                raise unknown_type(key)
        order = [
            key
            for key in [*keys, *(k for k in current if k not in keys)]
            if key != SYSTEM_REPORT_STAGE_TYPE
        ]
        if SYSTEM_REPORT_STAGE_TYPE in current:
            order.append(SYSTEM_REPORT_STAGE_TYPE)
        await self.stage_type_repo.reorder(order)
        audit('admin_reorder_report_stage_types', admin_id, ','.join(order))
