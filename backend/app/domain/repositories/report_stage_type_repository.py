"""Report stage type repository (ADR-0029).

``report_stage_types`` and their suggested topics are a shared,
admin-managed list. Rows come in the admins' order with the system row
``other`` always last. Topics are replaced as a whole on every save. The
repository owns its commit and rollback and returns ORM models.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.enums import SYSTEM_REPORT_STAGE_TYPE
from app.domain.models import (
    InterviewTypeModel,
    ReportStageTopicModel,
    ReportStageTypeModel,
    StageReportModel,
)
from app.domain.repositories.interview_type_repository import (
    TypeKeyTaken,
    key_taken,
)


class ReportStageTypeInUse(Exception):
    """A delete the database refused: an interview type pre-fills the stage
    type or a report is filed under it (both FKs ``ON DELETE RESTRICT``)."""


# (English label, Portuguese label), in the order the report shows them.
Topic = tuple[str, str]


class ReportStageTypeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _select(self):
        # ``populate_existing``: a row this session just wrote is read back
        # whole, its new topics included, not from the identity map.
        return (
            select(ReportStageTypeModel)
            .options(selectinload(ReportStageTypeModel.topics))
            .execution_options(populate_existing=True)
        )

    async def list_all(self) -> list[ReportStageTypeModel]:
        """Every row, archived ones too: the admins' order, ``other``
        last."""
        result = await self.session.scalars(
            self._select().order_by(
                case(
                    (ReportStageTypeModel.key == SYSTEM_REPORT_STAGE_TYPE, 1),
                    else_=0,
                ),
                ReportStageTypeModel.sort_order.asc(),
                ReportStageTypeModel.id.asc(),
            )
        )
        return list(result.all())

    async def get_by_key(self, key: str) -> ReportStageTypeModel | None:
        return await self.session.scalar(
            self._select().where(ReportStageTypeModel.key == key)
        )

    async def place_before_other(self) -> int:
        """The ``sort_order`` of a new row: just after every other row
        and before ``other``, which moves one step on, so ``sort_order``
        agrees with the list's order. ``other``'s move is committed with
        the create, and rolled back with it."""
        last = await self.session.scalar(
            select(func.max(ReportStageTypeModel.sort_order)).where(
                ReportStageTypeModel.key != SYSTEM_REPORT_STAGE_TYPE
            )
        )
        place = int(last or 0) + 1
        other = await self.session.scalar(
            select(ReportStageTypeModel).where(
                ReportStageTypeModel.key == SYSTEM_REPORT_STAGE_TYPE
            )
        )
        if other is not None:
            other.sort_order = place + 1
        return place

    async def pre_filled_by(self) -> dict[int, list[str]]:
        """``stage type id -> interview type keys`` that pre-fill it, every
        interview type (archived ones too), in the admins' order."""
        result = await self.session.execute(
            select(
                InterviewTypeModel.report_stage_type_id,
                InterviewTypeModel.key,
            ).order_by(
                InterviewTypeModel.sort_order.asc(),
                InterviewTypeModel.id.asc(),
            )
        )
        out: dict[int, list[str]] = {}
        for stage_id, key in result.tuples().all():
            out.setdefault(stage_id, []).append(key)
        return out

    async def is_pre_filled(self, stage_type_id: int) -> bool:
        found = await self.session.scalar(
            select(InterviewTypeModel.id)
            .where(InterviewTypeModel.report_stage_type_id == stage_type_id)
            .limit(1)
        )
        return found is not None

    async def count_reports(self) -> dict[int, int]:
        """``stage type id -> reports`` filed under it, every user's."""
        result = await self.session.execute(
            select(
                StageReportModel.report_stage_type_id,
                func.count(StageReportModel.id),
            )
            .where(StageReportModel.report_stage_type_id.is_not(None))
            .group_by(StageReportModel.report_stage_type_id)
        )
        return {
            stage_id: int(count)
            for stage_id, count in result.tuples().all()
            if stage_id is not None
        }

    async def has_reports(self, stage_type_id: int) -> bool:
        found = await self.session.scalar(
            select(StageReportModel.id)
            .where(StageReportModel.report_stage_type_id == stage_type_id)
            .limit(1)
        )
        return found is not None

    async def create(
        self, values: dict[str, Any], topics: Sequence[Topic]
    ) -> ReportStageTypeModel:
        """Insert a row and its topics; a key taken meanwhile is
        :class:`TypeKeyTaken`."""
        key = values['key']
        row = ReportStageTypeModel(**values)
        row.topics = _topic_rows(topics)
        self.session.add(row)
        try:
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            if key_taken(error):
                raise TypeKeyTaken(key) from error
            raise
        except Exception:
            await self.session.rollback()
            raise
        created = await self.get_by_key(key)
        assert created is not None
        return created

    async def save(
        self,
        row: ReportStageTypeModel,
        topics: Sequence[Topic] | None = None,
    ) -> ReportStageTypeModel:
        """Commit the changes made to ``row``; ``topics``, when given,
        replace its suggested topics as a whole."""
        key = row.key
        if topics is not None:
            row.topics = _topic_rows(topics)
        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        saved = await self.get_by_key(key)
        assert saved is not None
        return saved

    async def set_archived(
        self, row: ReportStageTypeModel, archived: bool
    ) -> ReportStageTypeModel:
        if archived and row.archived_at is None:
            row.archived_at = datetime.now(UTC)
        elif not archived:
            row.archived_at = None
        return await self.save(row)

    async def reorder(self, keys: Sequence[str]) -> None:
        """Give every row ``sort_order`` 1..n in the order of ``keys``,
        which names every row once."""
        rows = {row.key: row for row in await self.list_all()}
        for position, key in enumerate(keys, start=1):
            rows[key].sort_order = position
        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def delete(self, row: ReportStageTypeModel) -> None:
        """Delete an unused row and its topics. A pre-fill or a report
        written meanwhile makes the database refuse it:
        :class:`ReportStageTypeInUse`."""
        key = row.key
        await self.session.delete(row)
        try:
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            raise ReportStageTypeInUse(key) from error
        except Exception:
            await self.session.rollback()
            raise


def _topic_rows(topics: Sequence[Topic]) -> list[ReportStageTopicModel]:
    return [
        ReportStageTopicModel(
            label_en=label_en, label_pt_br=label_pt_br, sort_order=position
        )
        for position, (label_en, label_pt_br) in enumerate(topics, start=1)
    ]
