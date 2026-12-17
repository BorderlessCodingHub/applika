"""A public company's application metrics (ADR-0032):
``GET /companies/{id}/metrics``.

Sent only when the company's applications come from
``COMPANY_METRICS_MIN_USERS`` different users; below that nothing but the
rule. The reply time needs that many users with a reply too, so it is never
one person's. Roles have no floor of their own (owner, 2026-12-13): the
company's is enough. Users are never counted out.
"""

from collections import Counter
from datetime import date, timedelta

from app.application.dto.company_metrics import (
    CompanyMetricsDTO,
    RoleCountDTO,
    StageRateDTO,
    TopCompanyDTO,
)
from app.config.settings import envs
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.core.features import NOT_FOUND_DETAIL
from app.domain.repositories.company_metrics_repository import (
    CompanyMetricsRepository,
)
from app.domain.repositories.stage_report_repository import (
    StageReportRepository,
)
from app.lib.company_score import WAITING_DAYS, company_score
from app.lib.role_names import role_key, role_label

TOP_ROLES = 3
TOP_COMPANIES = 10


def _rate(part: int, whole: int) -> float:
    return round(part / whole, 2)


def top_roles(roles: list[str]) -> list[RoleCountDTO]:
    """The titles with most applications, each written as most often
    typed."""
    groups: dict[str, list[str]] = {}
    for role in roles:
        key = role_key(role)
        if key is not None:
            groups.setdefault(key, []).append(role_label(role))
    largest = sorted(groups.items(), key=lambda g: (-len(g[1]), g[0]))
    named = []
    for _, labels in largest[:TOP_ROLES]:
        spellings = Counter(labels)
        name = min(spellings, key=lambda s: (-spellings[s], s))
        named.append(RoleCountDTO(name=name, applications=len(labels)))
    return named


def _waiting_since() -> date:
    return date.today() - timedelta(days=WAITING_DAYS)


async def _average(metrics_repo: CompanyMetricsRepository, since: date):
    """The share concluded across every application (0..1)."""
    concluded, counted = await metrics_repo.score_counts(since)
    return concluded / counted if counted else 0.0


class CompanyMetricsUseCase:
    def __init__(
        self,
        metrics_repo: CompanyMetricsRepository,
        report_repo: StageReportRepository,
        min_users: int | None = None,
    ) -> None:
        self.metrics_repo = metrics_repo
        self.report_repo = report_repo
        self.min_users = (
            envs.COMPANY_METRICS_MIN_USERS if min_users is None else min_users
        )

    async def execute(self, company_id: int) -> CompanyMetricsDTO:
        if await self.report_repo.public_company(company_id) is None:
            raise ResourceNotFound(NOT_FOUND_DETAIL, ErrorCode.GEN_NOT_FOUND)
        counts = await self.metrics_repo.counts(company_id)
        if counts.users < self.min_users or not counts.applications:
            return CompanyMetricsDTO(
                enough_data=False, min_users=self.min_users
            )
        total = counts.applications
        median = None
        if counts.replied_users >= self.min_users:
            median = await self.metrics_repo.median_days_to_reply(company_id)
        since = _waiting_since()
        average = await _average(self.metrics_repo, since)
        concluded, counted = await self.metrics_repo.score_counts(
            since, company_id
        )
        score = company_score(concluded, counted, average)
        return CompanyMetricsDTO(
            enough_data=True,
            score=score,
            average_score=round(100 * average),
            applications=total,
            top_roles=top_roles(await self.metrics_repo.roles(company_id)),
            min_users=self.min_users,
            response_rate=_rate(counts.replied, total),
            median_days_to_reply=median,
            stages=[
                StageRateDTO(
                    stage_type=stage.stage_type,
                    name_en=stage.name_en,
                    name_pt_br=stage.name_pt_br,
                    rate=_rate(stage.applications, total),
                )
                for stage in await self.metrics_repo.stages(company_id)
            ],
            offer_rate=_rate(counts.offered, total),
        )


class TopCompaniesUseCase:
    """``GET /companies/top``: the companies with most applications, under
    the same floor as their page."""

    def __init__(
        self,
        metrics_repo: CompanyMetricsRepository,
        min_users: int | None = None,
    ) -> None:
        self.metrics_repo = metrics_repo
        self.min_users = (
            envs.COMPANY_METRICS_MIN_USERS if min_users is None else min_users
        )

    async def execute(self) -> list[TopCompanyDTO]:
        since = _waiting_since()
        rows = await self.metrics_repo.top(self.min_users, TOP_COMPANIES, since)
        average = await _average(self.metrics_repo, since)
        return [
            TopCompanyDTO(
                id=id_,
                name=name,
                applications=applications,
                score=company_score(concluded, counted, average),
                average_score=round(100 * average),
            )
            for id_, name, applications, concluded, counted in rows
        ]
