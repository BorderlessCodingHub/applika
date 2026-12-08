"""Flag a report on a company page (ADR-0029, R-018, R-019):
``POST /stage-reports/{public_id}/flags``.

A user flags a report they can see, once: a repeat changes nothing (204).
They stop seeing it at once (``company_reports``), and its author is not
told. Open flags from ``REPORT_HIDE_FLAGS`` different users hide it for
everyone, in the same transaction. A report the caller cannot see (unknown,
skipped, hidden, removed, at a private company or one below the floor) is
404 EVT-1018. Their own report is flagged like any other: the page never
says which reports are theirs.

The report's row is locked first, so two flags at once count each other,
and a flag never lands between an admin's read and their ruling.
"""

from app.application.dto.stage_report import FlagInputDTO
from app.config.settings import envs
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.domain.models import StageReportModel
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)

REPORT_NOT_FOUND = 'Report not found'


def report_not_found() -> ResourceNotFound:
    return ResourceNotFound(REPORT_NOT_FOUND, ErrorCode.EVT_REPORT_NOT_FOUND)


class FlagReportUseCase:
    def __init__(
        self,
        report_repo: StageReportRepository,
        min_authors: int | None = None,
        hide_flags: int | None = None,
    ) -> None:
        self.report_repo = report_repo
        self.min_authors = (
            envs.REPORT_MIN_AUTHORS if min_authors is None else min_authors
        )
        self.hide_flags = (
            envs.REPORT_HIDE_FLAGS if hide_flags is None else hide_flags
        )

    async def execute(
        self, public_id: str, user_id: int, data: FlagInputDTO
    ) -> None:
        try:
            await self._flag(public_id, user_id, data)
            await self.report_repo.commit()
        except Exception:
            await self.report_repo.rollback()
            raise

    async def _flag(
        self, public_id: str, user_id: int, data: FlagInputDTO
    ) -> None:
        found = await self.report_repo.lock_published(public_id)
        if found is None:
            raise report_not_found()
        report, company_id = found
        if await self.report_repo.has_flagged(report.id, user_id):
            return
        if not await self._visible(report, company_id):
            raise report_not_found()
        details = (data.details or '').strip() or None
        await self.report_repo.add_flag(
            report.id, user_id, data.reason.value, details
        )
        if await self.report_repo.open_flags(report.id) >= self.hide_flags:
            await self.report_repo.hide(report)

    async def _visible(
        self, report: StageReportModel, company_id: int | None
    ) -> bool:
        """The report shows on its company's page right now."""
        if company_id is None:
            return False
        if await self.report_repo.public_company(company_id) is None:
            return False
        if not await self.report_repo.is_visible(report.id):
            return False
        floor = await self.report_repo.company_floor(company_id)
        return floor.authors >= self.min_authors
