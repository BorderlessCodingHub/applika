"""A public company's reports on its page (ADR-0029, R-015..R-017).

``GET /companies/{id}/profile`` and ``GET /companies/{id}/reports``. A
private or unknown company is an unknown page (404 GEN-1001, ADR-0014).
Below the report floor (the company's visible reports come from fewer
than ``REPORT_MIN_AUTHORS`` users) nothing about its reports is sent, for
every caller, the authors and the admins included: no content, no count,
no summary, only ``enough_reports: false``. Above it every visible report
shows, unmarked, the caller's own included; the reports the caller flagged
leave the caller's list only, never the count.
"""

from collections import Counter

from app.application.dto.stage_report import (
    CompanyProfileDTO,
    CompanyReportsDTO,
    CompanySummaryDTO,
    OutcomesDTO,
    PublishedReportDTO,
    StageSummaryDTO,
    TopicCountDTO,
)
from app.config.settings import envs
from app.core.enums import ReportKind
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.core.features import NOT_FOUND_DETAIL
from app.domain.models import CompanyModel
from app.domain.repositories.stage_report_repository import (
    OutcomeRow,
    PublishedReport,
    StageReportRepository,
)

# The summary's topics: the most named ones.
TOP_TOPICS = 8


def published(report: PublishedReport) -> PublishedReportDTO:
    return PublishedReportDTO(
        public_id=report.public_id,
        kind=ReportKind(report.kind),
        stage_type=report.stage_type,
        stage_type_name_en=report.stage_type_name_en,
        stage_type_name_pt_br=report.stage_type_name_pt_br,
        stage_name=report.stage_name,
        topics=list(report.topics),
        difficulty=report.difficulty,
        notes=report.notes,
        how=report.how,
        feedback=report.feedback,
        negotiation=report.negotiation,
        month=report.month,
    )


def outcomes(rows: list[OutcomeRow]) -> OutcomesDTO:
    denied_how: Counter[str] = Counter()
    feedback: Counter[str] = Counter()
    offer_how: Counter[str] = Counter()
    for row in rows:
        if row.kind == ReportKind.DENIED.value:
            denied_how[row.how] += row.count
            if row.feedback is not None:
                feedback[row.feedback] += row.count
        else:
            offer_how[row.how] += row.count
    return OutcomesDTO(
        denied_how=dict(denied_how),
        feedback=dict(feedback),
        offer_how=dict(offer_how),
    )


class CompanyReports:
    """The company and whether it passes the floor, read once per call."""

    def __init__(
        self,
        report_repo: StageReportRepository,
        min_authors: int | None = None,
    ) -> None:
        self.report_repo = report_repo
        self.min_authors = (
            envs.REPORT_MIN_AUTHORS if min_authors is None else min_authors
        )

    async def company(self, company_id: int) -> CompanyModel:
        company = await self.report_repo.public_company(company_id)
        if company is None:
            raise ResourceNotFound(NOT_FOUND_DETAIL, ErrorCode.GEN_NOT_FOUND)
        return company

    async def enough(self, company_id: int) -> tuple[bool, int]:
        """Whether the company passes the floor, and its visible
        reports."""
        floor = await self.report_repo.company_floor(company_id)
        return floor.authors >= self.min_authors, floor.reports


class GetCompanyProfileUseCase(CompanyReports):
    async def execute(self, company_id: int) -> CompanyProfileDTO:
        company = await self.company(company_id)
        enough, count = await self.enough(company_id)
        profile = CompanyProfileDTO(
            id=company.id,
            name=company.name,
            url=company.url,
            enough_reports=enough,
            min_authors=self.min_authors,
        )
        if not enough:
            return profile
        stages = await self.report_repo.company_stages(company_id)
        topics = await self.report_repo.company_topics(company_id, TOP_TOPICS)
        delivered = await self.report_repo.company_outcomes(company_id)
        return profile.model_copy(
            update={
                'report_count': count,
                'summary': CompanySummaryDTO(
                    stages=[
                        StageSummaryDTO(
                            stage_type=row.stage_type,
                            name_en=row.name_en,
                            name_pt_br=row.name_pt_br,
                            avg_difficulty=row.avg_difficulty,
                            reports=row.reports,
                        )
                        for row in stages
                    ],
                    top_topics=[
                        TopicCountDTO(
                            label=row.label,
                            label_en=row.label_en,
                            label_pt_br=row.label_pt_br,
                            count=row.count,
                        )
                        for row in topics
                    ],
                    outcomes=outcomes(delivered),
                ),
            }
        )


class ListCompanyReportsUseCase(CompanyReports):
    async def execute(
        self,
        company_id: int,
        viewer_id: int,
        stage: str | None,
        offset: int,
        limit: int,
    ) -> CompanyReportsDTO:
        """Newest stage first. ``stage``: a report stage type key, or
        ``outcomes`` for the offer and denied reports; left out: every
        report."""
        await self.company(company_id)
        enough, _ = await self.enough(company_id)
        if not enough:
            return CompanyReportsDTO(enough_reports=False, items=[])
        items, total = await self.report_repo.company_reports(
            company_id, viewer_id, stage, offset, limit
        )
        return CompanyReportsDTO(
            enough_reports=True,
            items=[published(item) for item in items],
            total=total,
        )
