"""Plain stand-ins for timeline events and their reports in the pure
stage-report tests (ADR-0029)."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time

from app.core.enums import EventType

CREATED = datetime(2025, 12, 1, tzinfo=UTC)


@dataclass(frozen=True)
class FakeEvent:
    id: int
    event_date: date
    occurred: bool | None = True
    event_type: EventType = EventType.INTERVIEW
    interview_type: str | None = 'technical'
    start_time: time | None = None
    created_at: datetime = CREATED


@dataclass(frozen=True)
class FakeAnswer:
    skipped: bool
