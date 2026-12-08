"""Admin "Flagged reports" (ADR-0029, R-020): the reports users flagged,
with their company, content, reasons and details, never their author or
their flaggers. Admin only, not gated."""

from app.application.dto.stage_report import (
    FlaggedCompanyDTO,
    FlaggedReportDTO,
    ReviewFlagDTO,
)
from app.application.use_cases.stage_reports.company_reports import (
    published,
)
from app.core.enums import FlagReason, FlagResolution
from app.domain.repositories.stage_report_repository import (
    FlaggedReport,
    StageReportRepository,
)


def flagged_report(item: FlaggedReport) -> FlaggedReportDTO:
    company = None
    if item.company_id is not None and item.company_name is not None:
        company = FlaggedCompanyDTO(id=item.company_id, name=item.company_name)
    return FlaggedReportDTO(
        **published(item.report).model_dump(),
        company=company,
        hidden=item.hidden,
        removed=item.removed,
        flags=[
            ReviewFlagDTO(
                reason=FlagReason(flag.reason),
                details=flag.details,
                created_at=flag.created_at,
                resolution=(
                    FlagResolution(flag.resolution)
                    if flag.resolution is not None
                    else None
                ),
            )
            for flag in item.flags
        ],
    )


class ListFlaggedReportsUseCase:
    def __init__(self, report_repo: StageReportRepository) -> None:
        self.report_repo = report_repo

    async def execute(self, status: str) -> list[FlaggedReportDTO]:
        """``open`` (the default): an open flag, not removed; ``hidden``:
        hidden by flags, not removed; ``all``: every report ever
        flagged."""
        return [
            flagged_report(item)
            for item in await self.report_repo.flagged(status)
        ]
