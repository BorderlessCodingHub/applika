"""Restore or remove a flagged report (ADR-0029, R-020).

Both resolve every open flag of the report. Restore shows it again: its
earlier flags stop counting toward hiding it, and the users who flagged it
still do not see it. Remove hides it for good and keeps it stored. A
report with no open flag (already restored or removed, or never flagged
since) is 409 ADM-1024; an unknown one 404 EVT-1018.
"""

from app.application.dto.stage_report import FlaggedReportDTO
from app.application.use_cases.admin.flagged_reports.list import (
    flagged_report,
)
from app.application.use_cases.stage_reports.flag_report import (
    report_not_found,
)
from app.core.enums import FlagResolution
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceConflict
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)

FLAGS_ALREADY_RESOLVED = "This report's flags are already resolved"


class ResolveFlaggedReportUseCase:
    def __init__(self, report_repo: StageReportRepository) -> None:
        self.report_repo = report_repo

    async def execute(
        self, public_id: str, admin_id: int, resolution: FlagResolution
    ) -> FlaggedReportDTO:
        try:
            found = await self.report_repo.lock_published(public_id)
            if found is None:
                raise report_not_found()
            report, _ = found
            if not await self.report_repo.open_flags(report.id):
                raise ResourceConflict(
                    FLAGS_ALREADY_RESOLVED,
                    ErrorCode.ADM_FLAGS_ALREADY_RESOLVED,
                )
            await self.report_repo.resolve(report, resolution, admin_id)
            await self.report_repo.commit()
        except Exception:
            await self.report_repo.rollback()
            raise
        return flagged_report(await self.report_repo.flagged_one(report.id))
