"""Flags and the admin's ruling (ADR-0029, R-018..R-020), over an
in-memory repository: three different users hide a report, a repeat counts
once, a restore makes earlier flags stop counting, a report the flagger
cannot see is 404 EVT-1018, a resolved report is 409 ADM-1024."""

from dataclasses import dataclass, field
from typing import Any, cast

import pytest

from app.application.dto.stage_report import FlagInputDTO
from app.application.use_cases.admin.flagged_reports.resolve import (
    ResolveFlaggedReportUseCase,
)
from app.application.use_cases.stage_reports.flag_report import (
    FlagReportUseCase,
)
from app.core.enums import FlagReason, FlagResolution
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceConflict, ResourceNotFound
from app.domain.repositories.stage_report_repository import (
    CompanyFloor,
    FlaggedReport,
    PublishedReport,
    StageReportRepository,
)

PUBLIC_ID = 'p' * 22
COMPANY_ID = 7
ADMIN_ID = 99


@dataclass
class FakeReport:
    id: int = 1
    public_id: str = PUBLIC_ID
    hidden: bool = False
    removed: bool = False
    visible: bool = True


@dataclass
class FakeFlag:
    user_id: int
    reason: str
    details: str | None
    resolution: str | None = None


@dataclass
class FakeReports:
    """``StageReportRepository`` in memory: one report at one company."""

    report: FakeReport = field(default_factory=FakeReport)
    company_public: bool = True
    company_id: int | None = COMPANY_ID
    authors: int = 3
    flags: list[FakeFlag] = field(default_factory=list)
    commits: int = 0
    rollbacks: int = 0

    async def lock_published(self, public_id: str):
        if public_id != self.report.public_id:
            return None
        return self.report, self.company_id

    async def has_flagged(self, report_id: int, user_id: int) -> bool:
        return any(flag.user_id == user_id for flag in self.flags)

    async def public_company(self, company_id: int):
        return object() if self.company_public else None

    async def is_visible(self, report_id: int) -> bool:
        return (
            self.report.visible
            and not self.report.hidden
            and not self.report.removed
        )

    async def company_floor(self, company_id: int) -> CompanyFloor:
        return CompanyFloor(authors=self.authors, reports=self.authors)

    async def add_flag(
        self, report_id: int, user_id: int, reason: str, details: str | None
    ) -> None:
        if not await self.has_flagged(report_id, user_id):
            self.flags.append(FakeFlag(user_id, reason, details))

    async def open_flags(self, report_id: int) -> int:
        return sum(1 for flag in self.flags if flag.resolution is None)

    async def hide(self, report) -> None:
        report.hidden = True

    async def resolve(self, report, resolution, admin_id: int) -> None:
        for flag in self.flags:
            if flag.resolution is None:
                flag.resolution = resolution.value
        if resolution is FlagResolution.RESTORE:
            report.hidden = False
        else:
            report.removed = True

    async def flagged_one(self, report_id: int) -> FlaggedReport:
        return FlaggedReport(
            report=PublishedReport(
                public_id=self.report.public_id,
                kind='interview',
                stage_type='technical',
                stage_type_name_en='Technical',
                stage_type_name_pt_br='Técnica',
                stage_name=None,
                topics=('SQL',),
                difficulty=4,
                notes='Notes.',
                how=None,
                feedback=None,
                negotiation=None,
                month='2026-11',
            ),
            company_id=self.company_id,
            company_name='Acme',
            hidden=self.report.hidden,
            removed=self.report.removed,
            flags=(),
        )

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


def _repo(fake: FakeReports) -> StageReportRepository:
    return cast(StageReportRepository, cast(Any, fake))


async def _flag(
    fake: FakeReports,
    user_id: int,
    public_id: str = PUBLIC_ID,
    details: str | None = None,
) -> None:
    await FlagReportUseCase(_repo(fake), min_authors=3, hide_flags=3).execute(
        public_id,
        user_id,
        FlagInputDTO(reason=FlagReason.ABUSIVE, details=details),
    )


async def _resolve(fake: FakeReports, resolution: FlagResolution):
    return await ResolveFlaggedReportUseCase(_repo(fake)).execute(
        PUBLIC_ID, ADMIN_ID, resolution
    )


async def test_three_different_users_hide_a_report():
    fake = FakeReports()
    await _flag(fake, 1)
    await _flag(fake, 2)
    assert fake.report.hidden is False
    await _flag(fake, 3)
    assert fake.report.hidden is True
    assert fake.commits == 3


async def test_a_repeat_counts_once():
    fake = FakeReports()
    for _ in range(3):
        await _flag(fake, 1)
    await _flag(fake, 2)
    assert [flag.user_id for flag in fake.flags] == [1, 2]
    assert fake.report.hidden is False


async def test_a_repeat_after_the_report_left_the_page_is_no_error():
    """The flagger no longer sees it (hidden by now): a repeat is still the
    same 204, never a 404 that says what happened."""
    fake = FakeReports()
    for user_id in (1, 2, 3):
        await _flag(fake, user_id)
    await _flag(fake, 1)
    assert len(fake.flags) == 3


async def test_after_a_restore_earlier_flags_stop_counting():
    fake = FakeReports()
    for user_id in (1, 2, 3):
        await _flag(fake, user_id)
    restored = await _resolve(fake, FlagResolution.RESTORE)
    assert (restored.hidden, fake.report.hidden) == (False, False)
    # The earlier flaggers' repeats change nothing; two new users do not
    # reach three open flags.
    for user_id in (1, 2, 3, 4, 5):
        await _flag(fake, user_id)
    assert fake.report.hidden is False
    await _flag(fake, 6)
    assert fake.report.hidden is True


async def test_details_are_trimmed_and_blank_is_none():
    fake = FakeReports()
    await _flag(fake, 1, details='  names the recruiter  ')
    await _flag(fake, 2, details='   ')
    assert [flag.details for flag in fake.flags] == [
        'names the recruiter',
        None,
    ]


@pytest.mark.parametrize(
    'unseen',
    [
        {'public_id': 'unknown'},
        {'company_public': False},
        {'company_id': None},
        {'authors': 2},
        {'report': FakeReport(visible=False)},
        {'report': FakeReport(hidden=True)},
        {'report': FakeReport(removed=True)},
    ],
)
async def test_a_report_the_user_cannot_see_is_not_found(unseen):
    public_id = unseen.pop('public_id', PUBLIC_ID)
    fake = FakeReports(**unseen)
    with pytest.raises(ResourceNotFound) as caught:
        await _flag(fake, 1, public_id=public_id)
    assert caught.value.code is ErrorCode.EVT_REPORT_NOT_FOUND
    assert fake.flags == []
    assert fake.rollbacks == 1


async def test_remove_hides_for_good_and_a_second_ruling_is_refused():
    fake = FakeReports()
    await _flag(fake, 1)
    removed = await _resolve(fake, FlagResolution.REMOVE)
    assert removed.removed is True
    assert [flag.resolution for flag in fake.flags] == ['remove']
    for resolution in FlagResolution:
        with pytest.raises(ResourceConflict) as caught:
            await _resolve(fake, resolution)
        assert caught.value.code is ErrorCode.ADM_FLAGS_ALREADY_RESOLVED


async def test_a_ruling_on_an_unknown_report_is_not_found():
    fake = FakeReports(report=FakeReport(public_id='other'))
    with pytest.raises(ResourceNotFound) as caught:
        await _resolve(fake, FlagResolution.RESTORE)
    assert caught.value.code is ErrorCode.EVT_REPORT_NOT_FOUND
