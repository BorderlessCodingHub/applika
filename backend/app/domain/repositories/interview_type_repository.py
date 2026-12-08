"""Interview type repository (ADR-0029).

``interview_types`` is a shared, admin-managed table with no owner: every
signed-in user reads it, only admins write it. Rows come in the admins'
order (``sort_order``, then ``id``). The repository owns its commit and
rollback and returns ORM models.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.domain.models import InterviewTypeModel, TimelineEventModel


class InterviewTypeInUse(Exception):
    """A delete the database refused: an event names the key (FK
    ``fk_timeline_events_interview_type_key``, ``ON DELETE RESTRICT``)."""


class TypeKeyTaken(Exception):
    """An insert the database refused on a ``uq_*_key`` constraint: a
    concurrent create took the key first."""


def key_taken(error: IntegrityError) -> bool:
    return '_key' in str(error.orig) and 'uq_' in str(error.orig)


class InterviewTypeRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _select(self):
        # ``populate_existing``: a row this session just wrote is read back
        # whole, its stage type included, not from the identity map.
        return (
            select(InterviewTypeModel)
            .options(selectinload(InterviewTypeModel.report_stage_type))
            .execution_options(populate_existing=True)
        )

    async def list_all(self) -> list[InterviewTypeModel]:
        """Every row, archived ones too, in the admins' order."""
        result = await self.session.scalars(
            self._select().order_by(
                InterviewTypeModel.sort_order.asc(),
                InterviewTypeModel.id.asc(),
            )
        )
        return list(result.all())

    async def get_by_key(self, key: str) -> InterviewTypeModel | None:
        return await self.session.scalar(
            self._select().where(InterviewTypeModel.key == key)
        )

    async def next_sort_order(self) -> int:
        """One past the last row: a new type joins the end of the list."""
        last = await self.session.scalar(
            select(func.max(InterviewTypeModel.sort_order))
        )
        return int(last or 0) + 1

    async def count_events(self) -> dict[str, int]:
        """``key -> events`` naming it, every user's (admin screen)."""
        result = await self.session.execute(
            select(
                TimelineEventModel.interview_type,
                func.count(TimelineEventModel.id),
            )
            .where(TimelineEventModel.interview_type.is_not(None))
            .group_by(TimelineEventModel.interview_type)
        )
        return {
            key: int(count)
            for key, count in result.tuples().all()
            if key is not None
        }

    async def is_used(self, key: str) -> bool:
        """Whether any event names ``key``."""
        found = await self.session.scalar(
            select(TimelineEventModel.id)
            .where(TimelineEventModel.interview_type == key)
            .limit(1)
        )
        return found is not None

    async def create(self, values: dict[str, Any]) -> InterviewTypeModel:
        """Insert a row; a key taken meanwhile is :class:`TypeKeyTaken`."""
        key = values['key']
        self.session.add(InterviewTypeModel(**values))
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

    async def save(self, row: InterviewTypeModel) -> InterviewTypeModel:
        """Commit the changes made to ``row`` and read it back."""
        key = row.key
        await self._commit()
        saved = await self.get_by_key(key)
        assert saved is not None
        return saved

    async def set_archived(
        self, row: InterviewTypeModel, archived: bool
    ) -> InterviewTypeModel:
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
        await self._commit()

    async def delete(self, row: InterviewTypeModel) -> None:
        """Delete an unused row. An event written meanwhile makes the
        database refuse it: :class:`InterviewTypeInUse`."""
        key = row.key
        await self.session.delete(row)
        try:
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            raise InterviewTypeInUse(key) from error
        except Exception:
            await self.session.rollback()
            raise

    async def _commit(self) -> None:
        try:
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
