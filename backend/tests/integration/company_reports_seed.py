"""Seed helpers for the company page and flag tests (ADR-0029).

Each author is a user with one application at a company and one stage
report per event, shaped as the report route writes them. Ids are fixed
and far from every other seed, so a test can scan an answer for them.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DeniedReason, EventType
from app.domain.models import (
    ApplicationModel,
    CompanyModel,
    StageReportModel,
    StageReportTopicModel,
    TimelineEventModel,
    UserModel,
)
from tests.base_db_setup import base_data
from tests.integration.timeline_seed import offer_salary
from tests.interview_types_seed import (
    SEED_STAGE_TYPE_KEYS,
    STAGE_TYPE_ID_BASE,
    TOPIC_ID_BASE,
)

# Users 1 (``async_client``) and 2 (``admin_client``) come from
# ``base_data``; the others are added here.
USER_ID = 1
ADMIN_ID = 2
OTHER_IDS = (
    9_400_000_000_000_001,
    9_400_000_000_000_002,
    9_400_000_000_000_003,
)
COMPANY_ID = base_data()['company_acme'].id
PRIVATE_COMPANY_ID = 9_400_000_000_000_100
APP_ID_BASE = 9_400_000_000_001_000
EVENT_ID_BASE = 9_400_000_000_002_000
REPORT_ID_BASE = 9_400_000_000_003_000

STAMP = datetime(2026, 11, 20, tzinfo=UTC)

# "System design" and "SQL", the technical stage's suggestions.
SYSTEM_DESIGN_TOPIC = TOPIC_ID_BASE + 7
SQL_TOPIC = TOPIC_ID_BASE + 10


def stage_type_id(key: str) -> int:
    return STAGE_TYPE_ID_BASE + SEED_STAGE_TYPE_KEYS.index(key) + 1


async def add_users(session: AsyncSession, *user_ids: int) -> None:
    for user_id in user_ids:
        session.add(
            UserModel(
                id=user_id,
                username=f'author{user_id % 1000}',
                email=f'author{user_id % 1000}@user.com',
            )
        )
    await session.commit()


async def add_private_company(session: AsyncSession) -> int:
    session.add(
        CompanyModel(
            id=PRIVATE_COMPANY_ID,
            name='Hidden Inc',
            url='https://hidden.example',
            is_public=False,
            created_by=USER_ID,
        )
    )
    await session.commit()
    return PRIVATE_COMPANY_ID


@dataclass
class Report:
    """One event and its report. ``kind`` defaults to the event's."""

    event_type: EventType = EventType.INTERVIEW
    stage: str | None = 'technical'
    day: date = date(2026, 11, 5)
    difficulty: int = 4
    notes: str = 'They care about trade-offs.'
    topics: tuple[tuple[str, int | None], ...] = (
        ('System design', SYSTEM_DESIGN_TOPIC),
    )
    how: str | None = None
    feedback: str | None = None
    negotiation: str | None = None
    skipped: bool = False
    hidden: bool = False
    removed: bool = False
    kind: str | None = None
    stage_name: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Seeded:
    """What one author's seed wrote: the ids a scan looks for."""

    app_id: int
    event_ids: list[int]
    report_ids: list[int]
    public_ids: list[str]


_counter = {'app': 0, 'event': 0}


def offer(**fields: Any) -> Report:
    values: dict[str, Any] = {
        'event_type': EventType.OFFER,
        'stage': None,
        'topics': (),
        'how': 'call',
        'negotiation': 'some',
        'difficulty': 3,
        'notes': 'Two weeks from final to offer.',
    }
    values.update(fields)
    return Report(**values)


def denied(**fields: Any) -> Report:
    values: dict[str, Any] = {
        'event_type': EventType.DENIED,
        'stage': None,
        'topics': (),
        'how': 'email',
        'feedback': 'specific',
        'difficulty': 2,
        'notes': 'Named two gaps.',
    }
    values.update(fields)
    return Report(**values)


async def author(
    session: AsyncSession,
    user_id: int,
    *reports: Report,
    company_id: int | None = COMPANY_ID,
    is_draft: bool = False,
) -> Seeded:
    """One application of ``user_id`` at ``company_id`` with one event
    and one report per ``reports`` (an interview report by default)."""
    _counter['app'] += 1
    app_id = APP_ID_BASE + _counter['app']
    session.add(
        ApplicationModel(
            id=app_id,
            user_id=user_id,
            platform_id=base_data()['plat_linkedin'].id,
            company_id=company_id,
            company_name='Acme Corp',
            role='Staff Engineer at a secret team',
            mode='active',
            application_date=date(2026, 10, 1),
            is_draft=is_draft,
        )
    )
    await session.flush()
    seeded = Seeded(app_id=app_id, event_ids=[], report_ids=[], public_ids=[])
    for report in reports or (Report(),):
        _counter['event'] += 1
        event_id = EVENT_ID_BASE + _counter['event']
        report_id = REPORT_ID_BASE + _counter['event']
        public_id = f'pub{_counter["event"]:019d}'
        event: dict[str, Any] = {
            'id': event_id,
            'application_id': app_id,
            'user_id': user_id,
            'event_type': report.event_type,
            'event_date': report.day,
            'occurred': True,
        }
        if report.event_type is EventType.INTERVIEW:
            event['interview_type'] = 'technical'
        if report.event_type is EventType.DENIED:
            event['denied_reason'] = DeniedReason.UNKNOWN
        if report.event_type is EventType.OFFER:
            event.update(offer_salary('1000'))
        event.update(report.extra)
        session.add(TimelineEventModel(**event))
        await session.flush()
        content: dict[str, Any] = {}
        if not report.skipped:
            content = {
                'report_stage_type_id': (
                    stage_type_id(report.stage) if report.stage else None
                ),
                'stage_name': report.stage_name,
                'difficulty': report.difficulty,
                'notes': report.notes,
                'how': report.how,
                'feedback': report.feedback,
                'negotiation': report.negotiation,
            }
        session.add(
            StageReportModel(
                id=report_id,
                timeline_event_id=event_id,
                user_id=user_id,
                public_id=public_id,
                kind=report.kind or report.event_type.value,
                skipped=report.skipped,
                hidden_at=STAMP if report.hidden else None,
                removed_at=STAMP if report.removed else None,
                **content,
            )
        )
        await session.flush()
        if not report.skipped:
            for position, (label, topic_id) in enumerate(report.topics):
                session.add(
                    StageReportTopicModel(
                        stage_report_id=report_id,
                        report_stage_topic_id=topic_id,
                        label=label,
                        position=position,
                    )
                )
        seeded.event_ids.append(event_id)
        seeded.report_ids.append(report_id)
        seeded.public_ids.append(public_id)
    await session.commit()
    return seeded
