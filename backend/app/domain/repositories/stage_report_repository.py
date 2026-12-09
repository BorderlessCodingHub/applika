"""Stage-report repository (ADR-0029).

The constructor takes an ``AsyncSession``. A report is written together
with the timeline write that asks for it (the event, the stage still due,
the close), in one transaction: the writes here only ``flush``, and the use
case ends the unit with :meth:`StageReportRepository.commit`, which rolls
everything back on failure. The author's reads are scoped to the owner
(ADR-0004).

A report keeps its ``public_id`` for life: replacing its content rewrites
the row in place, never a new row. Two first answers to one stage at the
same moment write one row: the later one replaces the earlier in place, as
two answers one after the other would (``uq_stage_reports_timeline_event_id``
is never a 500). :meth:`StageReportRepository.save` locks the event's row
before it writes the report's, whether it creates the report or replaces
it: an edit of the event and a report that sets ``occurred`` queue on the
event, never deadlock. It writes nothing when the event's type no longer
gives the report's kind (an edit changed it after the report was checked).

The company page (ADR-0029, the one exception to ADR-0004, content only)
reads the *visible* reports of a public company: not skipped, not hidden
by flags, not removed, and of the kind their event has now (a user without
the feature who changes an event's type keeps a report of the old kind,
which describes a stage that is no longer there). Its rows carry no
author, no event or application id, no date but the month, no snowflake
id. A flag and an admin's ruling lock the report's row first, so the open
flags they count are the committed ones.
"""

import secrets
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime

import sqlalchemy as sa
from sqlalchemy import case, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import (
    SYSTEM_REPORT_STAGE_TYPE,
    FlagResolution,
    ReportKind,
)
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.domain.models import (
    ApplicationModel,
    CompanyModel,
    InterviewTypeModel,
    ReportStageTopicModel,
    ReportStageTypeModel,
    StageReportFlagModel,
    StageReportModel,
    StageReportTopicModel,
    TimelineEventModel,
)
from app.domain.repositories.application_filters import NOT_DRAFT
from app.lib.types import generate_snowflake_id

# ``secrets.token_urlsafe(16)`` is 22 characters: the column's width.
PUBLIC_ID_BYTES = 16


@dataclass(frozen=True)
class ReportContent:
    """What a report row holds, already validated."""

    kind: str
    skipped: bool
    report_stage_type_id: int | None
    stage_name: str | None
    # ``(label, report_stage_topic_id)`` in the order sent.
    topics: tuple[tuple[str, int | None], ...]
    difficulty: int | None
    notes: str | None
    how: str | None
    feedback: str | None
    negotiation: str | None


def new_public_id() -> str:
    return secrets.token_urlsafe(PUBLIC_ID_BYTES)


# What a write answers when its event left between the read and the write:
# EVT-1001's words (``timeline_events/list.py`` ``EVENT_NOT_FOUND``).
EVENT_GONE = 'Timeline event not found or not owned by user'

# The company page's stage filter that lists the offer and denied reports.
OUTCOMES = 'outcomes'


@dataclass(frozen=True)
class CompanyFloor:
    """A company's visible reports: how many, from how many users."""

    authors: int
    reports: int


@dataclass(frozen=True)
class StageSummaryRow:
    stage_type: str
    name_en: str
    name_pt_br: str
    avg_difficulty: float
    reports: int


@dataclass(frozen=True)
class TopicRow:
    """A topic the company's reports name: ``label`` as a user wrote it;
    ``label_en`` and ``label_pt_br`` when it matched a suggestion."""

    label: str
    label_en: str | None
    label_pt_br: str | None
    count: int


@dataclass(frozen=True)
class OutcomeRow:
    kind: str
    how: str
    feedback: str | None
    count: int


@dataclass(frozen=True)
class PublishedReport:
    """A report as other users read it: its content and its month."""

    public_id: str
    kind: str
    stage_type: str | None
    stage_type_name_en: str | None
    stage_type_name_pt_br: str | None
    stage_name: str | None
    topics: tuple[str, ...]
    difficulty: int | None
    notes: str | None
    how: str | None
    feedback: str | None
    negotiation: str | None
    month: str


@dataclass(frozen=True)
class FlagRow:
    reason: str
    details: str | None
    created_at: datetime
    resolution: str | None


@dataclass(frozen=True)
class FlaggedReport:
    """A flagged report as an admin reviews it: its company, content and
    flags, never its author or its flaggers."""

    report: PublishedReport
    company_id: int | None
    company_name: str | None
    hidden: bool
    removed: bool
    flags: tuple[FlagRow, ...]


def month_of(day: date) -> str:
    return f'{day.year:04d}-{day.month:02d}'


def _published(report: StageReportModel, day: date) -> PublishedReport:
    stage = report.report_stage_type
    return PublishedReport(
        public_id=report.public_id,
        kind=report.kind,
        stage_type=stage.key if stage is not None else None,
        stage_type_name_en=stage.name_en if stage is not None else None,
        stage_type_name_pt_br=stage.name_pt_br if stage is not None else None,
        stage_name=report.stage_name,
        topics=tuple(topic.label for topic in report.topics),
        difficulty=report.difficulty,
        notes=report.notes,
        how=report.how,
        feedback=report.feedback,
        negotiation=report.negotiation,
        month=month_of(day),
    )


def _with_event_and_application(stmt):
    return stmt.join(
        TimelineEventModel,
        TimelineEventModel.id == StageReportModel.timeline_event_id,
    ).join(
        ApplicationModel,
        ApplicationModel.id == TimelineEventModel.application_id,
    )


# The report describes the stage its event is now (carry-over of D8).
_KIND_MATCHES_EVENT = StageReportModel.kind == sa.cast(
    TimelineEventModel.event_type, sa.String
)

# Shown on a company page: an answer with content, not hidden, not removed.
VISIBLE = (
    StageReportModel.skipped.is_(False),
    StageReportModel.hidden_at.is_(None),
    StageReportModel.removed_at.is_(None),
    _KIND_MATCHES_EVENT,
    NOT_DRAFT,
)


def _at_company(company_id: int) -> tuple[sa.ColumnElement[bool], ...]:
    return (ApplicationModel.company_id == company_id, *VISIBLE)


def _flagged_by(user_id: int) -> sa.ColumnElement[bool]:
    """``user_id`` flagged the report, open or resolved: they never see
    it again."""
    return (
        select(StageReportFlagModel.id)
        .where(
            StageReportFlagModel.stage_report_id == StageReportModel.id,
            StageReportFlagModel.user_id == user_id,
        )
        .exists()
    )


def _stage_filter(stage: str | None) -> tuple[sa.ColumnElement[bool], ...]:
    if stage is None:
        return ()
    if stage == OUTCOMES:
        return (
            StageReportModel.kind.in_([
                ReportKind.OFFER.value,
                ReportKind.DENIED.value,
            ]),
        )
    return (
        StageReportModel.kind == ReportKind.INTERVIEW.value,
        StageReportModel.report_stage_type_id
        == select(ReportStageTypeModel.id)
        .where(ReportStageTypeModel.key == stage)
        .scalar_subquery(),
    )


_OTHER_LAST = case(
    (ReportStageTypeModel.key == SYSTEM_REPORT_STAGE_TYPE, 1), else_=0
)


class StageReportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _select(self):
        # ``populate_existing``: a report this session just rewrote is read
        # back whole, its new topics and stage included.
        return (
            select(StageReportModel)
            .options(
                selectinload(StageReportModel.topics),
                selectinload(StageReportModel.report_stage_type),
            )
            .execution_options(populate_existing=True)
        )

    async def for_events(
        self, event_ids: Sequence[int], user_id: int
    ) -> dict[int, StageReportModel]:
        """``timeline_event_id -> report`` for the owner's events."""
        if not event_ids:
            return {}
        result = await self.session.scalars(
            self._select().where(
                StageReportModel.timeline_event_id.in_(event_ids),
                StageReportModel.user_id == user_id,
            )
        )
        return {row.timeline_event_id: row for row in result.all()}

    async def load_catalog(
        self,
    ) -> tuple[list[ReportStageTypeModel], list[InterviewTypeModel]]:
        """Every report stage type with its topics (``other`` last) and
        every interview type, archived rows included: what a report is
        checked against and pre-filled from."""
        stages = await self.session.scalars(
            select(ReportStageTypeModel)
            .options(selectinload(ReportStageTypeModel.topics))
            .order_by(
                case(
                    (ReportStageTypeModel.key == SYSTEM_REPORT_STAGE_TYPE, 1),
                    else_=0,
                ),
                ReportStageTypeModel.sort_order.asc(),
                ReportStageTypeModel.id.asc(),
            )
        )
        types = await self.session.scalars(
            select(InterviewTypeModel)
            .options(selectinload(InterviewTypeModel.report_stage_type))
            .order_by(
                InterviewTypeModel.sort_order.asc(),
                InterviewTypeModel.id.asc(),
            )
        )
        return list(stages.all()), list(types.all())

    async def save(
        self,
        timeline_event_id: int,
        user_id: int,
        content: ReportContent,
    ) -> StageReportModel | None:
        """Create the event's report, or replace the one it holds in place
        (its ``public_id`` kept). Flushes only: the caller commits.

        The event's row is locked first (``FOR NO KEY UPDATE``, what an
        UPDATE of it takes), before the report's row is created or
        rewritten: every writer locks the event, then the report, so an
        edit that wrote the event and an answer that will set its
        ``occurred`` wait for each other in that one order. The event and
        its report are read afresh under that lock: a writer that waited
        writes over what the one before it committed (its topics, a skip,
        or a row it deleted), never over the row it read before it waited.
        ``None``, and nothing written, when the event's type no longer
        gives ``content``'s kind: an edit turned it into another kind of
        stage after ``content`` was checked, and that stage is asked anew.
        An event deleted since it was read is 404 EVT-1001.

        What the caller changed on this session and not yet flushed (the
        session does not autoflush) is written once the event is locked,
        never before, so the fresh read under the lock returns it instead
        of throwing it away (:meth:`_lock_event`)."""
        event = await self._lock_event(timeline_event_id)
        if event.event_type is None or event.event_type.value != content.kind:
            return None
        report = await self._held(timeline_event_id, user_id)
        if report is None:
            report = await self._claim(timeline_event_id, user_id, content)
        report.topics.clear()
        report.kind = content.kind
        report.skipped = content.skipped
        report.report_stage_type_id = content.report_stage_type_id
        report.stage_name = content.stage_name
        report.difficulty = content.difficulty
        report.notes = content.notes
        report.how = content.how
        report.feedback = content.feedback
        report.negotiation = content.negotiation
        report.topics.extend(
            StageReportTopicModel(
                label=label,
                report_stage_topic_id=topic_id,
                position=position,
            )
            for position, (label, topic_id) in enumerate(content.topics)
        )
        await self.session.flush()
        return report

    async def _held(
        self, timeline_event_id: int, user_id: int
    ) -> StageReportModel | None:
        return await self.session.scalar(
            self._select().where(
                StageReportModel.timeline_event_id == timeline_event_id,
                StageReportModel.user_id == user_id,
            )
        )

    async def _claim(
        self, timeline_event_id: int, user_id: int, content: ReportContent
    ) -> StageReportModel:
        """The event's report row, made now as an empty skip: :meth:`save`
        then writes into it. The caller holds the event's lock and found no
        row under it, so no other writer can make one meanwhile; ``ON
        CONFLICT DO NOTHING`` is defensive, for a writer that would insert
        without that lock (none does): it waits for that row and writes
        into it, never a 500."""
        await self.session.execute(
            insert(StageReportModel)
            .values(
                id=generate_snowflake_id(),
                timeline_event_id=timeline_event_id,
                user_id=user_id,
                public_id=new_public_id(),
                kind=content.kind,
                skipped=True,
            )
            .on_conflict_do_nothing(
                constraint='uq_stage_reports_timeline_event_id'
            )
        )
        report = await self._held(timeline_event_id, user_id)
        assert report is not None
        return report

    async def _lock_event(self, timeline_event_id: int) -> TimelineEventModel:
        """The event, its row locked, read as it stands now (the session's
        copy refreshed: its type and ``occurred`` are what the writer it
        waited for left, or what this transaction wrote); 404 EVT-1001 when
        it is gone.

        In this order: the lock, read on the id alone (the session's copy
        and the caller's unflushed changes to it are left as they are), so
        no row is written before the event is locked; then those changes,
        to the event or to any other row, are written; then the event is
        read back over the session's copy. A pending change to an event
        deleted meanwhile is the 404, never a write that finds no row."""
        with self.session.no_autoflush:
            locked = await self.session.scalar(
                select(TimelineEventModel.id)
                .where(TimelineEventModel.id == timeline_event_id)
                .with_for_update(key_share=True)
            )
        if locked is None:
            raise ResourceNotFound(EVENT_GONE, ErrorCode.EVT_EVENT_NOT_FOUND)
        await self.session.flush()
        event = await self.session.scalar(
            select(TimelineEventModel)
            .where(TimelineEventModel.id == timeline_event_id)
            .execution_options(populate_existing=True)
        )
        # Locked above: no other transaction can delete it meanwhile.
        assert event is not None
        return event

    async def delete(self, report: StageReportModel) -> None:
        """Delete ``report`` and its topics. Flushes only: the caller
        commits."""
        await self.session.delete(report)
        await self.session.flush()

    async def reload(self, report: StageReportModel) -> StageReportModel:
        """``report`` read back with its topics and stage."""
        found = await self.session.scalar(
            self._select().where(StageReportModel.id == report.id)
        )
        assert found is not None
        return found

    async def commit(self) -> None:
        """End the unit of work the flushes above (and any other write on
        this session) belong to; nothing is kept when it fails."""
        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def rollback(self) -> None:
        await self.session.rollback()

    # --- the company page (ADR-0029) -----------------------------------------

    async def public_company(self, company_id: int) -> CompanyModel | None:
        """The company when it is public; ``None`` for a private or an
        unknown one (both read as an unknown page, ADR-0014)."""
        return await self.session.scalar(
            select(CompanyModel).where(
                CompanyModel.id == company_id,
                CompanyModel.is_public.is_(True),
            )
        )

    async def company_floor(self, company_id: int) -> CompanyFloor:
        """The company's visible reports and their distinct authors, in
        one query: what decides, for both company routes and the flag,
        whether anything is sent (``REPORT_MIN_AUTHORS``). Nobody's flags
        lower it: a report one user flagged still counts."""
        row = (
            await self.session.execute(
                _with_event_and_application(
                    select(
                        func.count(sa.distinct(StageReportModel.user_id)),
                        func.count(StageReportModel.id),
                    ).select_from(StageReportModel)
                ).where(*_at_company(company_id))
            )
        ).one()
        return CompanyFloor(authors=row[0], reports=row[1])

    async def company_stages(self, company_id: int) -> list[StageSummaryRow]:
        """Average difficulty and reports per stage, interview reports
        only, in the admins' order with ``other`` last."""
        stmt = (
            _with_event_and_application(
                select(
                    ReportStageTypeModel.key,
                    ReportStageTypeModel.name_en,
                    ReportStageTypeModel.name_pt_br,
                    func.avg(StageReportModel.difficulty),
                    func.count(StageReportModel.id),
                ).select_from(StageReportModel)
            )
            .join(
                ReportStageTypeModel,
                ReportStageTypeModel.id
                == StageReportModel.report_stage_type_id,
            )
            .where(
                *_at_company(company_id),
                StageReportModel.kind == ReportKind.INTERVIEW.value,
            )
            .group_by(ReportStageTypeModel.id)
            .order_by(
                _OTHER_LAST,
                ReportStageTypeModel.sort_order.asc(),
                ReportStageTypeModel.id.asc(),
            )
        )
        rows = (await self.session.execute(stmt)).all()
        return [
            StageSummaryRow(
                stage_type=key,
                name_en=name_en,
                name_pt_br=name_pt_br,
                avg_difficulty=round(float(average), 1),
                reports=count,
            )
            for key, name_en, name_pt_br, average, count in rows
        ]

    async def company_topics(
        self, company_id: int, limit: int
    ) -> list[TopicRow]:
        """The topics the company's reports name most, each counted once
        per report. A topic that matched a suggestion groups with every
        other report naming it, in either language, under the suggestion's
        English label; a typed one groups by its text, ignoring case."""
        group = func.lower(
            func.coalesce(
                ReportStageTopicModel.label_en, StageReportTopicModel.label
            )
        )
        count = func.count(sa.distinct(StageReportTopicModel.stage_report_id))
        stmt = (
            _with_event_and_application(
                select(
                    func.min(StageReportTopicModel.label),
                    func.min(ReportStageTopicModel.label_en),
                    func.min(ReportStageTopicModel.label_pt_br),
                    count,
                )
                .select_from(StageReportTopicModel)
                .join(
                    StageReportModel,
                    StageReportModel.id
                    == StageReportTopicModel.stage_report_id,
                )
            )
            .outerjoin(
                ReportStageTopicModel,
                ReportStageTopicModel.id
                == StageReportTopicModel.report_stage_topic_id,
            )
            .where(*_at_company(company_id))
            .group_by(group)
            .order_by(count.desc(), group.asc())
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return [
            TopicRow(
                label=label, label_en=label_en, label_pt_br=label_pt_br, count=n
            )
            for label, label_en, label_pt_br, n in rows
        ]

    async def company_outcomes(self, company_id: int) -> list[OutcomeRow]:
        """How the company's offers and denials were delivered."""
        stmt = (
            _with_event_and_application(
                select(
                    StageReportModel.kind,
                    StageReportModel.how,
                    StageReportModel.feedback,
                    func.count(StageReportModel.id),
                ).select_from(StageReportModel)
            )
            .where(
                *_at_company(company_id),
                StageReportModel.kind.in_([
                    ReportKind.OFFER.value,
                    ReportKind.DENIED.value,
                ]),
            )
            .group_by(
                StageReportModel.kind,
                StageReportModel.how,
                StageReportModel.feedback,
            )
        )
        rows = (await self.session.execute(stmt)).all()
        return [
            OutcomeRow(kind=kind, how=how, feedback=feedback, count=n)
            for kind, how, feedback, n in rows
        ]

    async def company_reports(
        self,
        company_id: int,
        viewer_id: int,
        stage: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[PublishedReport], int]:
        """One page of the company's visible reports, newest stage first,
        and how many the viewer's list holds. The viewer's own flags drop
        reports from this list only."""
        where = (
            *_at_company(company_id),
            *_stage_filter(stage),
            ~_flagged_by(viewer_id),
        )
        total = await self.session.scalar(
            _with_event_and_application(
                select(func.count(StageReportModel.id)).select_from(
                    StageReportModel
                )
            ).where(*where)
        )
        rows = (
            await self.session.execute(
                _with_event_and_application(
                    select(StageReportModel, TimelineEventModel.event_date)
                )
                .where(*where)
                .options(
                    selectinload(StageReportModel.topics),
                    selectinload(StageReportModel.report_stage_type),
                )
                .order_by(
                    TimelineEventModel.event_date.desc(),
                    StageReportModel.created_at.desc(),
                    StageReportModel.id.desc(),
                )
                .offset(offset)
                .limit(limit)
            )
        ).all()
        return [_published(report, day) for report, day in rows], total or 0

    # --- flags (R-018, R-019) ---------------------------------------------------

    async def lock_published(
        self, public_id: str
    ) -> tuple[StageReportModel, int | None] | None:
        """The report and its application's company, its row locked
        (``FOR NO KEY UPDATE``) until the caller commits: flags and an
        admin's ruling on one report queue on it."""
        row = (
            await self.session.execute(
                _with_event_and_application(
                    select(StageReportModel, ApplicationModel.company_id)
                )
                .where(StageReportModel.public_id == public_id)
                .with_for_update(key_share=True, of=StageReportModel)
            )
        ).first()
        if row is None:
            return None
        return row[0], row[1]

    async def is_visible(self, report_id: int) -> bool:
        """The report shows on a company page, floor aside."""
        found = await self.session.scalar(
            _with_event_and_application(
                select(StageReportModel.id).select_from(StageReportModel)
            ).where(StageReportModel.id == report_id, *VISIBLE)
        )
        return found is not None

    async def has_flagged(self, report_id: int, user_id: int) -> bool:
        found = await self.session.scalar(
            select(StageReportFlagModel.id).where(
                StageReportFlagModel.stage_report_id == report_id,
                StageReportFlagModel.user_id == user_id,
            )
        )
        return found is not None

    async def add_flag(
        self,
        report_id: int,
        user_id: int,
        reason: str,
        details: str | None,
    ) -> None:
        """One flag per user per report: a repeat changes nothing.
        Flushes only."""
        await self.session.execute(
            insert(StageReportFlagModel)
            .values(
                id=generate_snowflake_id(),
                stage_report_id=report_id,
                user_id=user_id,
                reason=reason,
                details=details,
            )
            .on_conflict_do_nothing(
                constraint='uq_stage_report_flags_report_user'
            )
        )

    async def open_flags(self, report_id: int) -> int:
        """Open flags on the report, one per user: the ones that hide it."""
        return (
            await self.session.scalar(
                select(func.count(StageReportFlagModel.id)).where(
                    StageReportFlagModel.stage_report_id == report_id,
                    StageReportFlagModel.resolved_at.is_(None),
                )
            )
        ) or 0

    async def hide(self, report: StageReportModel) -> None:
        if report.hidden_at is None:
            report.hidden_at = datetime.now(UTC)
        await self.session.flush()

    # --- admin review (R-020) --------------------------------------------------

    async def flagged(
        self, status: str, report_id: int | None = None
    ) -> list[FlaggedReport]:
        """Flagged reports for review, the latest flag first. ``open``:
        reports with an open flag, not removed; ``hidden``: hidden by
        flags, not removed; ``all``: every report ever flagged.
        ``report_id`` narrows it to one report."""
        any_flag = (
            select(StageReportFlagModel.id)
            .where(StageReportFlagModel.stage_report_id == StageReportModel.id)
            .exists()
        )
        open_flag = (
            select(StageReportFlagModel.id)
            .where(
                StageReportFlagModel.stage_report_id == StageReportModel.id,
                StageReportFlagModel.resolved_at.is_(None),
            )
            .exists()
        )
        where: tuple[sa.ColumnElement[bool], ...] = (any_flag,)
        if status == 'open':
            where = (open_flag, StageReportModel.removed_at.is_(None))
        elif status == 'hidden':
            where = (
                StageReportModel.hidden_at.is_not(None),
                StageReportModel.removed_at.is_(None),
            )
        if report_id is not None:
            where = (*where, StageReportModel.id == report_id)
        latest = (
            select(func.max(StageReportFlagModel.created_at))
            .where(StageReportFlagModel.stage_report_id == StageReportModel.id)
            .scalar_subquery()
        )
        rows = (
            await self.session.execute(
                _with_event_and_application(
                    select(
                        StageReportModel,
                        TimelineEventModel.event_date,
                        CompanyModel.id,
                        CompanyModel.name,
                    )
                )
                .outerjoin(
                    CompanyModel,
                    CompanyModel.id == ApplicationModel.company_id,
                )
                .where(*where)
                .options(
                    selectinload(StageReportModel.topics),
                    selectinload(StageReportModel.report_stage_type),
                )
                .order_by(latest.desc(), StageReportModel.id.desc())
            )
        ).all()
        flags = await self._flags([row[0].id for row in rows])
        return [
            FlaggedReport(
                report=_published(report, day),
                company_id=company_id,
                company_name=company_name,
                hidden=report.hidden_at is not None,
                removed=report.removed_at is not None,
                flags=flags.get(report.id, ()),
            )
            for report, day, company_id, company_name in rows
        ]

    async def flagged_one(self, report_id: int) -> FlaggedReport:
        """One flagged report as the review list shows it."""
        return (await self.flagged('all', report_id))[0]

    async def _flags(
        self, report_ids: Sequence[int]
    ) -> dict[int, tuple[FlagRow, ...]]:
        if not report_ids:
            return {}
        rows = await self.session.scalars(
            select(StageReportFlagModel)
            .where(StageReportFlagModel.stage_report_id.in_(report_ids))
            .order_by(
                StageReportFlagModel.created_at.desc(),
                StageReportFlagModel.id.desc(),
            )
        )
        found: dict[int, list[FlagRow]] = {}
        for flag in rows.all():
            found.setdefault(flag.stage_report_id, []).append(
                FlagRow(
                    reason=flag.reason,
                    details=flag.details,
                    created_at=flag.created_at,
                    resolution=flag.resolution,
                )
            )
        return {key: tuple(value) for key, value in found.items()}

    async def resolve(
        self,
        report: StageReportModel,
        resolution: FlagResolution,
        admin_id: int,
    ) -> None:
        """Resolve every open flag of ``report``: a restore shows it again
        (earlier flags stop counting), a remove hides it for good and keeps
        it stored. Flushes only."""
        await self.session.execute(
            update(StageReportFlagModel)
            .where(
                StageReportFlagModel.stage_report_id == report.id,
                StageReportFlagModel.resolved_at.is_(None),
            )
            .values(
                resolved_at=func.now(),
                resolution=resolution.value,
                resolved_by=admin_id,
            )
        )
        if resolution is FlagResolution.RESTORE:
            report.hidden_at = None
        else:
            report.removed_at = datetime.now(UTC)
        await self.session.flush()
