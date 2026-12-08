"""The application timeline API (R-001..R-006, R-010, R-011, R-030).

Uses the ``async_client`` fixture (base user 1). Archived is
a 422 business-rule violation and closed a 409 that says to reopen, every
event carries ``interview_type``, and an application holds one initial
screening at most. End to end: router, use case, repository, Postgres.
"""

import logging
from datetime import UTC, date, datetime
from typing import Any

import pytest
import sqlalchemy as sa
from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.enums import (
    Currency,
    DeniedReason,
    EventType,
    InterviewType,
    SalaryPeriod,
)
from app.domain.models import (
    CycleModel,
    ReportStageTypeModel,
    StageReportModel,
    TimelineEventModel,
)
from app.main import app as main_app
from app.presentation.dependencies import get_current_user
from tests.integration import timeline_seed as ts

BASE = '/applications/1/timeline'
EVENT_KEYS = {
    'id',
    'application_id',
    'user_id',
    'event_type',
    'interview_type',
    'denied_reason',
    'event_date',
    'start_time',
    'end_time',
    'timezone',
    'observation',
    'salary_amount',
    'salary_currency',
    'salary_period',
    'created_at',
    'updated_at',
    # ADR-0029: null without the interview reports feature.
    'occurred',
    'report_status',
    'report',
}
# R-038/R-039: a non-interview event's response omits the three
# schedule keys entirely (not null - absent).
EVENT_KEYS_NON_INTERVIEW = EVENT_KEYS - {'start_time', 'end_time', 'timezone'}


def _plain(**overrides: object) -> dict:
    """A denied event with nothing but a date (its reason defaults to
    unknown): no salary, no schedule, no interview type."""
    data: dict = {'event_type': 'denied', 'event_date': '2025-12-02'}
    data.update(overrides)
    return data


def _offer(**overrides: object) -> dict:
    data: dict = {
        'event_type': 'offer',
        'event_date': '2025-12-05',
        'salary_period': 'annually',
        'salary_amount': '150000',
        'salary_currency': 'USD',
    }
    data.update(overrides)
    return data


def _interview(kind: str | None = None, **overrides: object) -> dict:
    data: dict = {'event_type': 'interview', 'event_date': '2025-12-03'}
    if kind is not None:
        data['interview_type'] = kind
    data.update(overrides)
    return data


def _denied(reason: str | None = None, **overrides: object) -> dict:
    data: dict = {'event_type': 'denied', 'event_date': '2025-12-08'}
    if reason is not None:
        data['denied_reason'] = reason
    data.update(overrides)
    return data


async def _row(engine: AsyncEngine, event_id: str) -> TimelineEventModel:
    maker = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with maker() as session:
        row = await session.scalar(
            select(TimelineEventModel).where(
                TimelineEventModel.id == int(event_id)
            )
        )
    assert row is not None
    return row


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


async def test_timeline_endpoints_require_authentication(
    async_client: AsyncClient, db_session: AsyncSession
):
    override = main_app.dependency_overrides.pop(get_current_user)
    try:
        responses = [
            await async_client.get(BASE),
            await async_client.post(BASE, json=_plain()),
            await async_client.put(f'{BASE}/1', json=_plain()),
            await async_client.delete(f'{BASE}/1'),
            await async_client.post('/applications/1/reopen'),
            await async_client.post('/applications/1/finalize'),
        ]
    finally:
        main_app.dependency_overrides[get_current_user] = override
    assert {r.status_code for r in responses} <= {401, 403}


# ---------------------------------------------------------------------------
# CRUD happy path (R-006)
# ---------------------------------------------------------------------------


async def test_full_crud_round_trip(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)

    create = await async_client.post(BASE, json=_plain(observation='kickoff'))
    assert create.status_code == 201, create.text
    body = create.json()
    assert set(body) == EVENT_KEYS_NON_INTERVIEW
    event_id = body['id']
    assert isinstance(body['id'], str)
    assert body['application_id'] == '1'
    assert body['user_id'] == str(ts.USER_ID)
    assert isinstance(body['created_at'], str)
    assert body['event_type'] == 'denied'
    assert body['interview_type'] is None
    assert body['observation'] == 'kickoff'
    assert body['salary_amount'] is None

    listing = await async_client.get(BASE)
    assert listing.status_code == 200
    assert [r['id'] for r in listing.json()] == [event_id]

    put = await async_client.put(
        f'{BASE}/{event_id}',
        json=_interview('technical', observation='call booked'),
    )
    assert put.status_code == 200
    updated = put.json()
    assert updated['event_type'] == 'interview'
    assert updated['interview_type'] == 'technical'
    assert updated['observation'] == 'call booked'
    assert updated['id'] == event_id
    assert updated['updated_at'] is not None

    delete = await async_client.delete(f'{BASE}/{event_id}')
    assert delete.status_code == 204
    assert (await async_client.get(BASE)).json() == []


async def test_put_is_a_full_replacement(
    async_client: AsyncClient, db_session: AsyncSession
):
    # the schedule is interview-only, so the "full body" this PUT
    # replaces from is an interview - the switch to note below both drops
    # observation (the original rule this test pins) and the schedule.
    await ts.seed_open_application(db_session)
    created = await async_client.post(
        BASE,
        json=_interview(
            'technical',
            observation='x',
            timezone='UTC',
            start_time='09:00',
            end_time='10:00',
        ),
    )
    assert created.status_code == 201, created.text

    put = await async_client.put(
        f'{BASE}/{created.json()["id"]}', json=_plain()
    )

    assert put.status_code == 200
    body = put.json()
    assert body['observation'] is None
    # A non-interview event's response omits the schedule keys entirely.
    assert 'timezone' not in body
    assert 'start_time' not in body
    assert 'end_time' not in body


@pytest.mark.parametrize(
    'body', [_interview(), _offer(), _plain()], ids=lambda b: b['event_type']
)
async def test_each_event_type_is_stored(
    async_client: AsyncClient, db_session: AsyncSession, async_engine, body
):
    """ADR-0020: exactly one of the three types per event."""
    await ts.seed_open_application(db_session)
    response = await async_client.post(BASE, json=body)
    assert response.status_code == 201
    assert response.json()['event_type'] == body['event_type']
    row = await _row(async_engine, response.json()['id'])
    assert row.event_type.value == body['event_type']


async def test_unknown_event_type_is_422(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    response = await async_client.post(BASE, json=_plain(event_type='applied'))
    assert response.status_code == 422


async def test_list_is_ordered_by_date_then_start_time_nulls_first(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    await ts.seed(
        db_session,
        ts.event(3, event_date=date(2025, 12, 5)),
        ts.event(
            2,
            event_date=date(2025, 12, 4),
            event_type=EventType.INTERVIEW,
            interview_type=InterviewType.UNKNOWN,
            start_time=datetime(2025, 1, 1, 15).time(),
            end_time=datetime(2025, 1, 1, 16).time(),
        ),
        ts.event(1, event_date=date(2025, 12, 4)),
        ts.event(4, event_date=date(2025, 12, 1)),
    )

    listing = await async_client.get(BASE)

    assert [r['id'] for r in listing.json()] == ['4', '1', '2', '3']


# ---------------------------------------------------------------------------
# Interview type (R-002, R-003)
# ---------------------------------------------------------------------------


async def test_interview_without_type_is_stored_as_unknown(
    async_client: AsyncClient, db_session: AsyncSession, async_engine
):
    await ts.seed_open_application(db_session)

    response = await async_client.post(BASE, json=_interview())

    assert response.status_code == 201
    assert response.json()['interview_type'] == 'unknown'
    row = await _row(async_engine, response.json()['id'])
    assert row.interview_type == InterviewType.UNKNOWN.value


@pytest.mark.parametrize('kind', [k.value for k in InterviewType])
async def test_every_interview_type_is_accepted(
    async_client: AsyncClient, db_session: AsyncSession, kind
):
    await ts.seed_open_application(db_session)
    response = await async_client.post(BASE, json=_interview(kind))
    assert response.status_code == 201
    assert response.json()['interview_type'] == kind


@pytest.mark.parametrize('event_type', ['denied'])
async def test_interview_type_on_non_interview_is_422(
    async_client: AsyncClient, db_session: AsyncSession, event_type
):
    await ts.seed_open_application(db_session)
    response = await async_client.post(
        BASE, json=_plain(event_type=event_type, interview_type='technical')
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Denied reason (R-033..R-036)
# ---------------------------------------------------------------------------


async def test_denied_without_reason_is_stored_as_unknown(
    async_client: AsyncClient, db_session: AsyncSession, async_engine
):
    await ts.seed_open_application(db_session)

    response = await async_client.post(BASE, json=_denied())

    assert response.status_code == 201
    assert response.json()['denied_reason'] == 'unknown'
    row = await _row(async_engine, response.json()['id'])
    assert row.denied_reason is DeniedReason.UNKNOWN


@pytest.mark.parametrize('reason', [r.value for r in DeniedReason])
async def test_every_denied_reason_is_accepted(
    async_client: AsyncClient, db_session: AsyncSession, reason
):
    await ts.seed_open_application(db_session)
    response = await async_client.post(BASE, json=_denied(reason))
    assert response.status_code == 201
    assert response.json()['denied_reason'] == reason


@pytest.mark.parametrize('event_type', ['interview', 'offer'])
async def test_denied_reason_on_non_denied_is_422(
    async_client: AsyncClient, db_session: AsyncSession, event_type
):
    await ts.seed_open_application(db_session)
    extra = _offer() if event_type == 'offer' else {'event_date': '2025-12-03'}
    body = {**extra, 'event_type': event_type, 'denied_reason': 'ghosted'}
    response = await async_client.post(BASE, json=body)
    assert response.status_code == 422


async def test_denied_changed_to_another_type_must_drop_the_reason(
    async_client: AsyncClient, db_session: AsyncSession
):
    """PRD 0008 pattern (already true of ``interview_type``): the reason
    goes in the same request that changes the event away from denied."""
    await ts.seed_open_application(db_session)
    created = await async_client.post(BASE, json=_denied('skills_mismatch'))
    event_id = created.json()['id']

    put = await async_client.put(f'{BASE}/{event_id}', json=_interview())

    assert put.status_code == 200
    assert put.json()['denied_reason'] is None


# ---------------------------------------------------------------------------
# Dates, times, timezone, observation (R-004)
# ---------------------------------------------------------------------------


async def test_scheduled_event_persists_its_scheduling_fields(
    async_client: AsyncClient, db_session: AsyncSession, async_engine
):
    await ts.seed_open_application(db_session)
    long_tz = 'America/Argentina/ComodRivadavia' + '/x' * 30

    response = await async_client.post(
        BASE,
        json=_interview(
            'cultural',
            start_time='09:00',
            end_time='10:30',
            timezone=long_tz[:100],
            observation='Panel',
        ),
    )

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body['start_time'], body['end_time']) == ('09:00:00', '10:30:00')
    assert body['timezone'] == long_tz[:100]
    row = await _row(async_engine, body['id'])
    assert row.timezone == long_tz[:100]
    assert row.observation == 'Panel'


@pytest.mark.parametrize(
    'times',
    [
        {'start_time': '09:00'},
        {'end_time': '10:00'},
        {'start_time': '10:00', 'end_time': '10:00'},
        {'start_time': '11:00', 'end_time': '10:00'},
    ],
)
async def test_bad_schedule_is_422(
    async_client: AsyncClient, db_session: AsyncSession, times
):
    # An interview event, so this pins pairing/ordering, not the (separate)
    # schedule-only-on-interview rule (R-038/R-039).
    await ts.seed_open_application(db_session)
    response = await async_client.post(BASE, json=_interview(**times))
    assert response.status_code == 422


async def test_timezone_over_100_and_observation_over_5000_are_422(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    too_long_tz = await async_client.post(
        BASE, json=_interview(timezone='x' * 101)
    )
    too_long_obs = await async_client.post(
        BASE, json=_plain(observation='x' * 5001)
    )
    assert (too_long_tz.status_code, too_long_obs.status_code) == (422, 422)


@pytest.mark.parametrize(
    'field',
    [
        {'start_time': '09:00', 'end_time': '10:00'},
        {'timezone': 'America/Sao_Paulo'},
    ],
)
async def test_schedule_on_non_interview_is_422(
    async_client: AsyncClient, db_session: AsyncSession, field
):
    """R-038/R-039, API-level sibling of
    ``test_interview_type_on_non_interview_is_422``: POST and PUT both
    refuse a non-null schedule field on a non-interview event."""
    await ts.seed_open_application(db_session)

    post = await async_client.post(BASE, json=_plain(**field))
    assert post.status_code == 422, post.text

    created = await async_client.post(BASE, json=_plain())
    assert created.status_code == 201, created.text
    put = await async_client.put(
        f'{BASE}/{created.json()["id"]}', json=_plain(**field)
    )
    assert put.status_code == 422, put.text


async def test_event_before_the_application_date_is_allowed(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    response = await async_client.post(
        BASE, json=_plain(event_date='2020-01-01')
    )
    assert response.status_code == 201


# ---------------------------------------------------------------------------
# Offer salary invariant (R-005, R-031)
# ---------------------------------------------------------------------------


async def test_create_offer_persists_salary_trio_as_strings(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)

    response = await async_client.post(BASE, json=_offer())

    assert response.status_code == 201
    body = response.json()
    assert body['event_type'] == 'offer'
    assert body['interview_type'] is None
    assert body['salary_period'] == 'annually'
    assert body['salary_currency'] == 'USD'
    assert body['salary_amount'] == '150000.00'


async def test_offer_accepts_annual_and_a_new_currency(
    async_client: AsyncClient, db_session: AsyncSession, async_engine
):
    """R-031: `annual` stored and returned as annually; SEK is accepted."""
    await ts.seed_open_application(db_session)

    response = await async_client.post(
        BASE, json=_offer(salary_period='annual', salary_currency='SEK')
    )

    assert response.status_code == 201, response.text
    assert response.json()['salary_period'] == 'annually'
    assert response.json()['salary_currency'] == 'SEK'
    row = await _row(async_engine, response.json()['id'])
    assert row.salary_period is SalaryPeriod.ANNUALLY
    maker = async_sessionmaker(bind=async_engine)
    async with maker() as session:
        label = await session.scalar(
            text(
                'SELECT salary_period::text FROM timeline_events WHERE id = :id'
            ),
            {'id': int(response.json()['id'])},
        )
    assert label == 'ANNUALLY'


@pytest.mark.parametrize(
    'missing', ['salary_period', 'salary_amount', 'salary_currency']
)
async def test_offer_missing_any_salary_field_returns_422(
    async_client: AsyncClient, db_session: AsyncSession, missing
):
    await ts.seed_open_application(db_session)
    body = _offer()
    body.pop(missing)
    response = await async_client.post(BASE, json=body)
    assert response.status_code == 422


@pytest.mark.parametrize(
    'salary_field',
    [
        {'salary_period': 'monthly'},
        {'salary_amount': '1000'},
        {'salary_currency': 'USD'},
    ],
)
async def test_non_offer_with_salary_field_returns_422(
    async_client: AsyncClient, db_session: AsyncSession, salary_field
):
    await ts.seed_open_application(db_session)
    response = await async_client.post(
        BASE, json=_plain(event_type='interview', **salary_field)
    )
    assert response.status_code == 422


async def test_offer_hourly_period_returns_422(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    response = await async_client.post(
        BASE, json=_offer(salary_period='hourly')
    )
    assert response.status_code == 422


async def test_offer_changed_to_interview_must_drop_the_salary(
    async_client: AsyncClient, db_session: AsyncSession
):
    """PRD 0008 edge case: the salary goes in the same change."""
    await ts.seed_open_application(db_session)
    created = await async_client.post(BASE, json=_offer())
    url = f'{BASE}/{created.json()["id"]}'

    kept = await async_client.put(
        url,
        json=_interview(
            salary_amount='150000',
            salary_currency='USD',
            salary_period='annually',
        ),
    )
    dropped = await async_client.put(url, json=_interview())

    assert kept.status_code == 422
    assert dropped.status_code == 200
    assert dropped.json()['salary_amount'] is None
    assert dropped.json()['salary_currency'] is None


# ---------------------------------------------------------------------------
# DB CHECKs mirrored in the ORM (the create_all schema = R1's)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ('fields', 'constraint'),
    [
        ({'event_type': EventType.OFFER}, 'ck_timeline_events_offer_salary'),
        (
            {
                'event_type': EventType.DENIED,
                'salary_period': SalaryPeriod.MONTHLY,
                'salary_amount': 1000,
                'salary_currency': Currency.USD,
            },
            'ck_timeline_events_offer_salary',
        ),
        (
            {'event_type': EventType.INTERVIEW, 'interview_type': None},
            'ck_timeline_events_interview_type',
        ),
        (
            {
                'event_type': EventType.DENIED,
                'interview_type': InterviewType.FINAL,
            },
            'ck_timeline_events_interview_type',
        ),
        (
            {'event_type': EventType.DENIED, 'denied_reason': None},
            'ck_timeline_events_denied_reason',
        ),
        (
            {
                'event_type': EventType.INTERVIEW,
                'denied_reason': DeniedReason.GHOSTED,
            },
            'ck_timeline_events_denied_reason',
        ),
    ],
)
async def test_db_checks_back_the_rules(
    async_engine: AsyncEngine, db_session: AsyncSession, fields, constraint
):
    await ts.seed_open_application(db_session)
    maker = async_sessionmaker(bind=async_engine, expire_on_commit=False)
    async with maker() as session:
        session.add(ts.event(9, **fields))
        with pytest.raises(IntegrityError) as exc:
            await session.commit()
    assert constraint in str(exc.value)


async def test_db_unique_index_backs_one_initial_screening(
    async_engine: AsyncEngine, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    screening: dict[str, Any] = {
        'event_type': EventType.INTERVIEW,
        'interview_type': InterviewType.INITIAL_SCREENING,
    }
    await ts.seed(db_session, ts.event(1, **screening))
    maker = async_sessionmaker(bind=async_engine, expire_on_commit=False)
    async with maker() as session:
        session.add(ts.event(2, **screening))
        with pytest.raises(IntegrityError) as exc:
            await session.commit()
    assert 'uq_timeline_events_one_initial_screening' in str(exc.value)


async def test_salaryperiod_type_keeps_the_legacy_label(
    async_engine: AsyncEngine, db_session: AsyncSession
):
    maker = async_sessionmaker(bind=async_engine)
    async with maker() as session:
        rows = await session.execute(
            text(
                'SELECT e.enumlabel FROM pg_enum e '
                'JOIN pg_type t ON t.oid = e.enumtypid '
                "WHERE t.typname = 'salaryperiod'"
            )
        )
        labels = {r[0] for r in rows}
    assert labels == {'HOURLY', 'MONTHLY', 'ANNUAL', 'ANNUALLY'}


# ---------------------------------------------------------------------------
# One initial screening per application (R-030)
# ---------------------------------------------------------------------------


async def test_second_initial_screening_is_409(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)

    first = await async_client.post(BASE, json=_interview('initial_screening'))
    second = await async_client.post(BASE, json=_interview('initial_screening'))
    other = await async_client.post(BASE, json=_interview('technical'))

    assert first.status_code == 201
    assert second.status_code == 409
    assert second.json()['detail'] == (
        'This application already has an initial screening interview; '
        'an application can have only one'
    )
    assert other.status_code == 201


async def test_put_into_a_second_initial_screening_is_409_but_itself_is_ok(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    first = await async_client.post(BASE, json=_interview('initial_screening'))
    other = await async_client.post(BASE, json=_interview('unknown'))

    same = await async_client.put(
        f'{BASE}/{first.json()["id"]}',
        json=_interview('initial_screening', observation='rescheduled'),
    )
    second = await async_client.put(
        f'{BASE}/{other.json()["id"]}', json=_interview('initial_screening')
    )

    assert same.status_code == 200
    assert second.status_code == 409


async def test_initial_screening_is_per_application(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed(
        db_session, *ts.catalog(), ts.application(), ts.application(2)
    )

    one = await async_client.post(BASE, json=_interview('initial_screening'))
    two = await async_client.post(
        '/applications/2/timeline', json=_interview('initial_screening')
    )

    assert (one.status_code, two.status_code) == (201, 201)


# ---------------------------------------------------------------------------
# Ownership (ADR 0004)
# ---------------------------------------------------------------------------


async def test_cross_user_access_returns_404(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(id=77, user_id=ts.OTHER_USER_ID),
        ts.event(78, application_id=77, user_id=ts.OTHER_USER_ID),
    )
    base = '/applications/77/timeline'

    assert (await async_client.get(base)).status_code == 404
    assert (await async_client.post(base, json=_plain())).status_code == 404
    assert (
        await async_client.put(f'{base}/78', json=_plain())
    ).status_code == 404
    assert (await async_client.delete(f'{base}/78')).status_code == 404


async def test_event_scoped_to_owning_application(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed(
        db_session, *ts.catalog(), ts.application(), ts.application(2)
    )
    created = await async_client.post(BASE, json=_plain())
    event_id = created.json()['id']

    other_app = '/applications/2/timeline'
    assert (
        await async_client.put(f'{other_app}/{event_id}', json=_plain())
    ).status_code == 404
    assert (
        await async_client.delete(f'{other_app}/{event_id}')
    ).status_code == 404


async def test_missing_application_and_event_are_404(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    assert (
        await async_client.get('/applications/999/timeline')
    ).status_code == 404
    assert (
        await async_client.put(f'{BASE}/999', json=_plain())
    ).status_code == 404
    assert (await async_client.delete(f'{BASE}/999')).status_code == 404


# ---------------------------------------------------------------------------
# Write guards: closed 409, archived 422 (R-010, R-011)
# ---------------------------------------------------------------------------


async def test_writes_on_closed_application_conflict_then_reopen_lifts_it(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    created = await async_client.post(BASE, json=_plain())
    event_id = created.json()['id']
    await async_client.post('/applications/1/finalize')

    post = await async_client.post(BASE, json=_plain())
    put = await async_client.put(f'{BASE}/{event_id}', json=_plain())
    delete = await async_client.delete(f'{BASE}/{event_id}')

    assert (post.status_code, put.status_code, delete.status_code) == (
        409,
        409,
        409,
    )
    for response in (post, put, delete):
        assert 'Reopen the application to edit it' in response.json()['detail']
    # Reads stay allowed on a closed application.
    assert (await async_client.get(BASE)).status_code == 200

    assert (
        await async_client.post('/applications/1/reopen')
    ).status_code == 200
    assert (await async_client.post(BASE, json=_plain())).status_code == 201


async def test_writes_on_archived_application_are_422(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        CycleModel(id=900, user_id=ts.USER_ID, name='Past'),
        ts.application(
            cycle_id=900, finalized_at=datetime(2025, 12, 9, tzinfo=UTC)
        ),
        ts.event(5),
    )

    post = await async_client.post(BASE, json=_plain())
    put = await async_client.put(f'{BASE}/5', json=_plain())
    delete = await async_client.delete(f'{BASE}/5')
    reopen = await async_client.post('/applications/1/reopen')

    assert {post.status_code, put.status_code, delete.status_code} == {422}
    assert reopen.status_code == 422
    assert 'archived' in post.json()['detail']
    assert (await async_client.get(BASE)).status_code == 200


# ---------------------------------------------------------------------------
# Audit
# ---------------------------------------------------------------------------


async def test_write_paths_emit_audit_events(
    async_client: AsyncClient, db_session: AsyncSession, caplog
):
    await ts.seed_open_application(db_session)

    with caplog.at_level(logging.INFO, logger='app'):
        created = await async_client.post(BASE, json=_plain())
        event_id = created.json()['id']
        await async_client.put(f'{BASE}/{event_id}', json=_plain())
        await async_client.delete(f'{BASE}/{event_id}')

    events = [
        getattr(r, 'extra_data', {}).get('event')
        for r in caplog.records
        if hasattr(r, 'extra_data')
    ]
    assert 'timeline_event.created' in events
    assert 'timeline_event.updated' in events
    assert 'timeline_event.deleted' in events


# ---------------------------------------------------------------------------
# The Application's derived fields follow the timeline (R-019)
# ---------------------------------------------------------------------------


async def test_application_list_derives_the_last_event(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    await async_client.post(BASE, json=_interview('initial_screening'))
    await async_client.post(BASE, json=_offer(salary_amount='4200.50'))

    [application] = (await async_client.get('/applications')).json()

    offer = (await async_client.get(BASE)).json()[-1]
    assert application['last_event'] == {
        'id': offer['id'],
        'event_type': 'offer',
        'interview_type': None,
        'denied_reason': None,
        'date': '2025-12-05',
    }
    assert 'last_step' not in application
    # The fields only applika-cli read are gone (ADR-0028).
    assert 'salary_offer' not in application
    assert 'feedback' not in application
    assert application['finalized'] is False
    assert application['finalized_at'] is None


# ---------------------------------------------------------------------------
# Three event types (ADR-0020): note and feedback are invalid values
# ---------------------------------------------------------------------------


async def _event_rows(engine: AsyncEngine) -> list[tuple]:
    maker = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with maker() as session:
        rows = await session.scalars(
            select(TimelineEventModel).order_by(TimelineEventModel.id)
        )
        return [
            (
                row.id,
                row.event_type,
                row.interview_type,
                row.event_date,
                row.observation,
                row.updated_at,
            )
            for row in rows
        ]


def _assert_enum_error(response) -> None:
    assert response.status_code == 422, response.text
    errors = response.json()['detail']
    assert [(e['type'], e['loc'][-1]) for e in errors] == [
        ('enum', 'event_type')
    ]


@pytest.mark.parametrize('retired', ['note', 'feedback'])
async def test_post_of_a_retired_type_is_422_and_writes_nothing(
    async_client: AsyncClient,
    db_session: AsyncSession,
    async_engine: AsyncEngine,
    retired: str,
):
    await ts.seed_open_application(db_session)

    response = await async_client.post(
        BASE, json={'event_type': retired, 'event_date': '2025-12-02'}
    )

    _assert_enum_error(response)
    assert await _event_rows(async_engine) == []


@pytest.mark.parametrize('retired', ['note', 'feedback'])
async def test_put_of_a_retired_type_is_422_and_leaves_the_event(
    async_client: AsyncClient,
    db_session: AsyncSession,
    async_engine: AsyncEngine,
    retired: str,
):
    await ts.seed_open_application(db_session)
    created = await async_client.post(BASE, json=_interview(observation='kept'))
    assert created.status_code == 201, created.text
    before = await _event_rows(async_engine)

    response = await async_client.put(
        f'{BASE}/{created.json()["id"]}',
        json={'event_type': retired, 'event_date': '2025-12-09'},
    )

    _assert_enum_error(response)
    assert await _event_rows(async_engine) == before
    assert before[0][1:3] == (EventType.INTERVIEW, InterviewType.UNKNOWN)


async def test_openapi_lists_exactly_three_event_types(
    async_client: AsyncClient,
):
    schema = (await async_client.get('/openapi.json')).json()
    assert schema['components']['schemas']['EventType']['enum'] == [
        'interview',
        'offer',
        'denied',
    ]


def test_the_model_mirrors_the_event_type_check():
    """create_all builds ``ck_timeline_events_event_type`` with the
    migration's text."""
    checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in TimelineEventModel.__table_args__
        if isinstance(constraint, sa.CheckConstraint)
    }
    assert checks['ck_timeline_events_event_type'] == (
        "event_type IN ('interview', 'offer', 'denied')"
    )


# ---------------------------------------------------------------------------
# Stage reports (ADR-0029, R-001..R-004, R-028): "Has it happened?" and the
# last stage's answer before the next update.
# ---------------------------------------------------------------------------


def _report_url(event_id: int | str) -> str:
    return f'{BASE}/{event_id}/report'


async def test_occurred_without_the_feature_is_a_validation_error(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    answer = await async_client.post(BASE, json=_interview(occurred=True))
    assert answer.status_code == 422
    assert answer.json()['code'] == 'GEN-1003'


async def test_without_the_feature_an_update_is_never_refused_for_a_report(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(10, occurred=False),
    )
    answer = await async_client.post(BASE, json=_interview('technical'))
    assert answer.status_code == 201, answer.text
    body = answer.json()
    assert (body['occurred'], body['report_status'], body['report']) == (
        None,
        None,
        None,
    )


async def test_an_interview_left_unanswered_is_not_yet_and_has_no_report(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed_open_application(db_session)
    answer = await async_client.post(BASE, json=_interview('technical'))
    assert answer.status_code == 201, answer.text
    assert answer.json()['occurred'] is False
    assert answer.json()['report_status'] == 'not_yet'
    assert answer.json()['report'] is None


async def test_an_interview_that_happened_is_pending_until_reported(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed_open_application(db_session)
    answer = await async_client.post(
        BASE, json=_interview('technical', occurred=True)
    )
    assert answer.json()['occurred'] is True
    assert answer.json()['report_status'] == 'pending'


@pytest.mark.parametrize(
    'body', [_offer(occurred=True), _denied(occurred=False)]
)
async def test_occurred_belongs_to_interviews_only(
    async_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
    body,
):
    await ts.seed_open_application(db_session)
    answer = await async_client.post(BASE, json=body)
    assert answer.status_code == 422
    assert answer.json()['code'] == 'EVT-1011'


async def test_offers_and_denials_always_happened(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed_open_application(db_session)
    answer = await async_client.post(BASE, json=_denied())
    assert answer.json()['occurred'] is True
    assert answer.json()['report_status'] == 'pending'


@pytest.mark.parametrize('occurred', [False, True])
async def test_the_next_update_is_refused_while_the_last_stage_is_due(
    async_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
    occurred,
):
    """R-028 widened: logged Not yet, or happened with no answer."""
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(
            10,
            interview_type='technical',
            occurred=occurred,
            event_date=date(2025, 12, 3),
        ),
    )
    refused = await async_client.post(
        BASE, json=_interview('final', event_date='2025-12-10')
    )
    assert refused.status_code == 409
    assert refused.json() == {
        'detail': (
            'The last stage, Technical interview (2025-12-03), has no report '
            'yet. Report it or skip it before you continue.'
        ),
        'code': 'EVT-1017',
        'params': {'stage': 'Technical interview', 'date': '2025-12-03'},
    }
    listed = await async_client.get(BASE)
    assert len(listed.json()) == 1

    await async_client.put(_report_url(10), json={'skipped': True})
    accepted = await async_client.post(
        BASE, json=_interview('final', event_date='2025-12-10')
    )
    assert accepted.status_code == 201, accepted.text
    statuses = {
        e['id']: e['report_status']
        for e in (await async_client.get(BASE)).json()
    }
    # Skipped is never asked again.
    assert statuses['10'] == 'skipped'


async def test_an_earlier_stage_still_due_never_blocks(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(10, occurred=True, event_date=date(2025, 12, 2)),
        ts.event(11, occurred=False, event_date=date(2025, 12, 3)),
    )
    await async_client.put(_report_url(11), json={'skipped': True})
    accepted = await async_client.post(
        BASE, json=_interview('final', event_date='2025-12-10')
    )
    assert accepted.status_code == 201
    statuses = {
        e['id']: e['report_status']
        for e in (await async_client.get(BASE)).json()
    }
    assert statuses['10'] == 'pending'


async def test_an_edit_is_never_refused_and_keeps_occurred_unless_sent(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(10, occurred=True, event_date=date(2025, 12, 2)),
        ts.event(11, occurred=False, event_date=date(2025, 12, 3)),
    )
    kept = await async_client.put(
        f'{BASE}/10', json=_interview('technical', event_date='2025-12-02')
    )
    assert kept.status_code == 200, kept.text
    assert kept.json()['occurred'] is True
    happened = await async_client.put(
        f'{BASE}/11',
        json=_interview('final', event_date='2025-12-03', occurred=True),
    )
    assert happened.json()['occurred'] is True
    assert happened.json()['report_status'] == 'pending'


async def test_an_edit_without_the_feature_never_clears_occurred(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(10, occurred=False),
    )
    edited = await async_client.put(f'{BASE}/10', json=_interview('technical'))
    assert edited.status_code == 200, edited.text
    # The stored answer is kept, and never shown without the feature.
    assert edited.json()['occurred'] is None
    db_session.expire_all()
    stored = await db_session.get(TimelineEventModel, 10)
    assert stored is not None
    assert stored.occurred is False


# --- an edit that changes the report's kind (D1) --------------------------------

INTERVIEW_REPORT = {
    'stage_type': 'technical',
    'topics': ['SQL'],
    'difficulty': 3,
    'notes': 'Joins and indexes.',
}
OFFER_REPORT = {
    'how': 'call',
    'negotiation': 'some',
    'difficulty': 3,
    'notes': 'Two weeks from final to offer.',
}


async def _stored_reports(db_session: AsyncSession) -> list[StageReportModel]:
    db_session.expire_all()
    return list((await db_session.scalars(select(StageReportModel))).all())


async def test_an_interview_turned_denied_drops_its_report_and_asks_again(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(10, interview_type='technical', occurred=True),
    )
    shared = await async_client.put(_report_url(10), json=INTERVIEW_REPORT)
    assert shared.status_code == 200, shared.text

    edited = await async_client.put(
        f'{BASE}/10', json=_denied(event_date='2025-12-05')
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()['report_status'] == 'pending'
    assert edited.json()['report'] is None
    assert await _stored_reports(db_session) == []
    listed = (await async_client.get(BASE)).json()
    assert listed[0]['report_status'] == 'pending'
    # R-004: the Denied report is asked now, and takes a denial's fields.
    denied = await async_client.put(
        _report_url(10),
        json={
            'how': 'email',
            'feedback': 'none',
            'difficulty': 2,
            'notes': 'A form email.',
        },
    )
    assert denied.status_code == 200, denied.text
    assert denied.json()['kind'] == 'denied'


async def test_an_offer_turned_interview_drops_its_report(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(
            10,
            event_type=EventType.OFFER,
            occurred=True,
            **ts.offer_salary('1000'),
        ),
    )
    await async_client.put(_report_url(10), json=OFFER_REPORT)
    edited = await async_client.put(
        f'{BASE}/10', json=_interview('final', event_date='2025-12-05')
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()['occurred'] is True
    assert edited.json()['report_status'] == 'pending'
    assert await _stored_reports(db_session) == []


async def test_a_skip_of_another_kind_is_dropped_too(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(10, interview_type='technical', occurred=True),
    )
    await async_client.put(_report_url(10), json={'skipped': True})
    edited = await async_client.put(f'{BASE}/10', json=_offer())
    assert edited.status_code == 200, edited.text
    assert edited.json()['report_status'] == 'pending'
    assert await _stored_reports(db_session) == []


async def test_another_interview_type_keeps_the_report_and_its_stage(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(10, interview_type='technical', occurred=True),
    )
    shared = await async_client.put(_report_url(10), json=INTERVIEW_REPORT)
    edited = await async_client.put(
        f'{BASE}/10', json=_interview('final', event_date='2025-12-05')
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()['report_status'] == 'reported'
    assert edited.json()['report']['public_id'] == shared.json()['public_id']
    assert edited.json()['report']['stage_type'] == 'technical'
    assert len(await _stored_reports(db_session)) == 1


async def test_without_the_feature_a_kind_change_keeps_the_report(
    async_client: AsyncClient, db_session: AsyncSession
):
    """D8, edge case 27: a user who lost the feature keeps their shared
    reports, whatever an edit does to the event, and reads none of them."""
    technical = await db_session.scalar(
        select(ReportStageTypeModel.id).where(
            ReportStageTypeModel.key == 'technical'
        )
    )
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(10, interview_type='technical', occurred=True),
        StageReportModel(
            timeline_event_id=10,
            user_id=ts.USER_ID,
            public_id='p' * 22,
            kind='interview',
            skipped=False,
            report_stage_type_id=technical,
            difficulty=4,
            notes='Joins and indexes.',
        ),
    )

    def snapshot(rows: list[StageReportModel]) -> list[tuple]:
        return [
            (
                row.id,
                row.timeline_event_id,
                row.public_id,
                row.kind,
                row.skipped,
                row.report_stage_type_id,
                row.difficulty,
                row.notes,
                row.updated_at,
            )
            for row in rows
        ]

    before = snapshot(await _stored_reports(db_session))
    assert len(before) == 1
    for body in (
        _interview('final', event_date='2025-12-05'),
        _denied(),
        _offer(),
    ):
        edited = await async_client.put(f'{BASE}/10', json=body)
        assert edited.status_code == 200, edited.text
        answer = edited.json()
        assert (
            answer['occurred'],
            answer['report_status'],
            answer['report'],
        ) == (None, None, None), body
        assert snapshot(await _stored_reports(db_session)) == before, body
    listed = (await async_client.get(BASE)).json()
    assert (
        listed[0]['occurred'],
        listed[0]['report_status'],
        listed[0]['report'],
    ) == (None, None, None)
    db_session.expire_all()
    stored = await db_session.get(TimelineEventModel, 10)
    assert stored is not None
    assert stored.event_type is EventType.OFFER
