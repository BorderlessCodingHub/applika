"""Stage-report repository (ADR-0029): a user's own reports.

The constructor takes an ``AsyncSession``. A report is written together
with the timeline write that asks for it (the event, the stage still due,
the close), in one transaction: the writes here only ``flush``, and the use
case ends the unit with :meth:`StageReportRepository.commit`, which rolls
everything back on failure. Every read is scoped to the owner (ADR-0004).

A report keeps its ``public_id`` for life: replacing its content rewrites
the row in place, never a new row. Two first answers to one stage at the
same moment write one row: the later one replaces the earlier in place, as
two answers one after the other would (``uq_stage_reports_timeline_event_id``
is never a 500). Every writer takes the event's row before the report's:
an edit of the event and a report that sets ``occurred`` queue on it, never
deadlock.
"""

import secrets
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import case, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import SYSTEM_REPORT_STAGE_TYPE
from app.domain.models import (
    InterviewTypeModel,
    ReportStageTypeModel,
    StageReportModel,
    StageReportTopicModel,
    TimelineEventModel,
)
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
        existing: StageReportModel | None,
    ) -> StageReportModel:
        """Create the event's report, or replace ``existing`` in place
        (its ``public_id`` kept). Flushes only: the caller commits."""
        report = existing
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

    async def _claim(
        self, timeline_event_id: int, user_id: int, content: ReportContent
    ) -> StageReportModel:
        """The event's report row, made now as an empty skip, or the one a
        concurrent first answer made a moment ago (``ON CONFLICT DO
        NOTHING`` waits for it): :meth:`save` then writes into it.

        The event's row is locked first (``FOR NO KEY UPDATE``, what an
        UPDATE of it takes), so every writer locks the event, then claims
        the report: an edit that wrote the event and a report that will set
        its ``occurred`` wait for each other in that one order."""
        await self.session.execute(
            select(TimelineEventModel.id)
            .where(TimelineEventModel.id == timeline_event_id)
            .with_for_update(key_share=True)
        )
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
        report = await self.session.scalar(
            self._select().where(
                StageReportModel.timeline_event_id == timeline_event_id,
                StageReportModel.user_id == user_id,
            )
        )
        assert report is not None
        return report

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
