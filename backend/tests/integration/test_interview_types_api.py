"""Managed interview types on the user side (ADR-0029, PRD 0024 R-025,
R-026, edge case "An interview type is archived").

``GET /interview-types`` lists every row in the admins' order; the timeline
takes the managed key: an admin-created active key is accepted, an unknown
or a newly chosen archived key is 422 EVT-1014 (was GEN-1003), an edited
event keeps the archived key it holds; the agenda and the per-stage
statistics carry the key in the admins' order. End to end: router, use
case, repository, Postgres (``create_all`` plus the revision's seeds).
"""

from datetime import UTC, date, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import InterviewTypeModel, ReportStageTypeModel
from tests.integration import timeline_seed as ts
from tests.interview_types_seed import (
    SEED_INTERVIEW_TYPE_KEYS,
    SEED_INTERVIEW_TYPES,
)

BASE = '/applications/1/timeline'
ROW_KEYS = {
    'key',
    'name_en',
    'name_pt_br',
    'sort_order',
    'is_system',
    'archived',
    'report_stage_type',
}


def _interview(**overrides: object) -> dict:
    data: dict = {'event_type': 'interview', 'event_date': '2025-12-05'}
    data.update(overrides)
    return data


async def _add_type(
    session: AsyncSession,
    key: str,
    *,
    sort_order: int,
    archived: bool = False,
    stage: str = 'technical',
) -> None:
    stage_id = await session.scalar(
        select(ReportStageTypeModel.id).where(ReportStageTypeModel.key == stage)
    )
    assert stage_id is not None
    session.add(
        InterviewTypeModel(
            key=key,
            name_en=key.replace('_', ' ').capitalize(),
            name_pt_br=f'{key} pt',
            sort_order=sort_order,
            is_system=False,
            archived_at=datetime.now(UTC) if archived else None,
            report_stage_type_id=stage_id,
        )
    )
    await session.commit()


async def _archive(session: AsyncSession, key: str) -> None:
    await session.execute(
        update(InterviewTypeModel)
        .where(InterviewTypeModel.key == key)
        .values(archived_at=datetime.now(UTC))
    )
    await session.commit()


# --------------------------------------------------------------------------
# GET /interview-types
# --------------------------------------------------------------------------


async def test_list_has_todays_seven_types_with_todays_names(
    async_client: AsyncClient, db_session: AsyncSession, interview_types_seed
):
    """R-025: the seven seeds exist from the first day, in today's order,
    with today's names and the stage each pre-fills."""
    response = await async_client.get('/interview-types')

    assert response.status_code == 200
    rows = response.json()
    assert [row['key'] for row in rows] == list(interview_types_seed)
    for row, (key, name_en, name_pt_br, is_system, stage) in zip(
        rows, SEED_INTERVIEW_TYPES, strict=True
    ):
        assert set(row) == ROW_KEYS
        assert (row['key'], row['name_en'], row['name_pt_br']) == (
            key,
            name_en,
            name_pt_br,
        )
        assert row['is_system'] is is_system
        assert row['archived'] is False
        assert row['report_stage_type'] == stage
    assert rows[0]['key'] == 'unknown'
    assert rows[0]['report_stage_type'] == 'other'


async def test_list_keeps_archived_rows_in_the_admins_order(
    async_client: AsyncClient, db_session: AsyncSession
):
    """All rows, archived ones too: the picker filters, the events keep
    showing an archived type's name (R-026)."""
    await _add_type(db_session, 'pair_programming', sort_order=0)
    await _add_type(db_session, 'panel', sort_order=50, archived=True)

    rows = (await async_client.get('/interview-types')).json()

    keys = [row['key'] for row in rows]
    assert keys[0] == 'pair_programming'
    assert keys[-1] == 'panel'
    assert {row['key']: row['archived'] for row in rows}['panel'] is True


async def test_list_needs_a_signed_in_user(async_client: AsyncClient):
    from app.main import app as main_app
    from app.presentation.dependencies import get_current_user

    main_app.dependency_overrides.pop(get_current_user, None)

    response = await async_client.get('/interview-types')

    assert response.status_code == 401


# --------------------------------------------------------------------------
# The timeline takes the managed key
# --------------------------------------------------------------------------


async def test_an_admin_created_type_is_accepted_on_the_timeline(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    await _add_type(db_session, 'pair_programming', sort_order=8)

    response = await async_client.post(
        BASE, json=_interview(interview_type='pair_programming')
    )

    assert response.status_code == 201, response.text
    assert response.json()['interview_type'] == 'pair_programming'


@pytest.mark.parametrize('key', ['phone', 'Technical', 'x' * 40])
async def test_an_unknown_key_is_evt_1014(
    async_client: AsyncClient, db_session: AsyncSession, key: str
):
    """422 EVT-1014 where the fixed enum answered GEN-1003."""
    await ts.seed_open_application(db_session)

    response = await async_client.post(
        BASE, json=_interview(interview_type=key)
    )

    assert response.status_code == 422
    body = response.json()
    assert body['code'] == 'EVT-1014'
    assert body['params'] == {'key': key}


@pytest.mark.parametrize('key', ['', 'x' * 41])
async def test_a_key_outside_1_to_40_characters_is_gen_1003(
    async_client: AsyncClient, db_session: AsyncSession, key: str
):
    """The key is bounded as its column is (``String(40)``): an empty or
    longer one never reaches the lookup."""
    await ts.seed_open_application(db_session)

    response = await async_client.post(
        BASE, json=_interview(interview_type=key)
    )

    assert response.status_code == 422
    assert response.json()['code'] == 'GEN-1003'
    listed = await async_client.get(BASE)
    assert listed.json() == []


async def test_a_newly_chosen_archived_key_is_evt_1014(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    await _archive(db_session, 'take_home')

    created = await async_client.post(
        BASE, json=_interview(interview_type='take_home')
    )
    assert created.status_code == 422
    assert created.json()['code'] == 'EVT-1014'

    event = await async_client.post(
        BASE, json=_interview(interview_type='technical')
    )
    assert event.status_code == 201
    moved = await async_client.put(
        f'{BASE}/{event.json()["id"]}',
        json=_interview(interview_type='take_home'),
    )
    assert moved.status_code == 422
    assert moved.json()['code'] == 'EVT-1014'


async def test_an_archived_type_stays_on_its_events_and_an_edit_keeps_it(
    async_client: AsyncClient, db_session: AsyncSession
):
    """PRD 0024 edge case: an interview type is archived; events keep it
    and show it; editing such an event keeps it."""
    await ts.seed_open_application(db_session)
    created = await async_client.post(
        BASE, json=_interview(interview_type='cultural')
    )
    event_id = created.json()['id']
    await _archive(db_session, 'cultural')

    listed = (await async_client.get(BASE)).json()
    assert [e['interview_type'] for e in listed] == ['cultural']

    edited = await async_client.put(
        f'{BASE}/{event_id}',
        json=_interview(interview_type='cultural', observation='Rescheduled'),
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()['interview_type'] == 'cultural'
    assert edited.json()['observation'] == 'Rescheduled'


async def test_one_initial_screening_holds_by_key(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    first = await async_client.post(
        BASE, json=_interview(interview_type='initial_screening')
    )
    assert first.status_code == 201

    second = await async_client.post(
        BASE, json=_interview(interview_type='initial_screening')
    )

    assert second.status_code == 409
    assert second.json()['code'] == 'EVT-1010'


async def test_openapi_has_no_interview_type_enum(async_client: AsyncClient):
    """ADR-0029 Consequences: OpenAPI loses the ``interview_type`` enum."""
    schema = (await async_client.get('/openapi.json')).json()
    components = schema['components']['schemas']

    assert 'InterviewType' not in components
    for name in ('TimelineEventCreate', 'TimelineEventUpdate'):
        prop = components[name]['properties']['interview_type']
        assert 'enum' not in str(prop), name
        assert '$ref' not in str(prop), name


# --------------------------------------------------------------------------
# Agenda and per-stage statistics (R-026)
# --------------------------------------------------------------------------


async def test_the_agenda_carries_an_admin_created_key(
    async_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed_open_application(db_session)
    await _add_type(db_session, 'pair_programming', sort_order=8)
    today = date.today().isoformat()
    await async_client.post(
        BASE,
        json=_interview(interview_type='pair_programming', event_date=today),
    )

    agenda = (await async_client.get('/users/me/agenda')).json()

    assert [item['interview_type'] for item in agenda] == ['pair_programming']


async def test_statistics_stages_follow_the_admins_order(
    async_client: AsyncClient, db_session: AsyncSession
):
    """Every active type in ``sort_order``, then offer and denied; an
    archived type only while the user has events of it."""
    await ts.seed_open_application(db_session)
    await _add_type(db_session, 'pair_programming', sort_order=0)
    await _add_type(db_session, 'panel', sort_order=3, archived=True)
    await _add_type(db_session, 'case_study', sort_order=4, archived=True)
    await db_session.commit()
    # A case-study event written before the type was archived.
    await ts.seed(db_session, ts.event(901, interview_type='case_study'))

    for route in (
        '/applications/statistics/steps/conversion_rate',
        '/applications/statistics/steps/avarage_days',
    ):
        rows = (await async_client.get(route)).json()
        stages = [(row['event_type'], row['interview_type']) for row in rows]
        interview_keys = [key for kind, key in stages if kind == 'interview']
        assert interview_keys[0] == 'pair_programming', route
        assert 'case_study' in interview_keys, route
        assert 'panel' not in interview_keys, route
        assert set(SEED_INTERVIEW_TYPE_KEYS) <= set(interview_keys), route
        assert stages[-2:] == [('offer', None), ('denied', None)], route

    conversion = (
        await async_client.get('/applications/statistics/steps/conversion_rate')
    ).json()
    case_study = next(
        row for row in conversion if row['interview_type'] == 'case_study'
    )
    assert case_study['total_applications'] == 1
