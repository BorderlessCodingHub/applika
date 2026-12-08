"""Admin interview types and report stage types (ADR-0029; PRD 0024 R-021
to R-025, R-036, permissions).

Every route under ``/admin/interview-types`` and
``/admin/report-stage-types``: non-admins get 403 ADM-1001 and nothing is
gated; keys come from the English name and never change (409 ADM-1019 when
taken); a used type is archived, never deleted (409 ADM-1020); the system
rows ``unknown`` and ``other`` are locked (409 ADM-1021); a stage type an
interview type pre-fills cannot be archived (409 ADM-1022); topics stop at
12 (422 ADM-1023); remapping saves at once; a change reaches every user's
list at once. End to end against Postgres.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import (
    FeatureModel,
    ReportStageTopicModel,
    ReportStageTypeModel,
    StageReportModel,
)
from tests.base_db_setup import base_data
from tests.integration import timeline_seed as ts
from tests.integration.conftest import as_user
from tests.interview_types_seed import (
    SEED_INTERVIEW_TYPE_KEYS,
    SEED_STAGE_TYPE_KEYS,
)

TYPES = '/admin/interview-types'
STAGES = '/admin/report-stage-types'


def _type(**overrides: object) -> dict:
    data: dict = {
        'name_en': 'Pair programming',
        'name_pt_br': 'Programação em par',
        'report_stage_type': 'technical',
    }
    data.update(overrides)
    return data


def _topics(count: int) -> list[dict]:
    return [
        {'label_en': f'Topic {n}', 'label_pt_br': f'Tópico {n}'}
        for n in range(1, count + 1)
    ]


async def _rows(client: AsyncClient, route: str) -> dict[str, dict]:
    response = await client.get(route)
    assert response.status_code == 200, response.text
    return {row['key']: row for row in response.json()}


async def _keys(client: AsyncClient, route: str) -> list[str]:
    response = await client.get(route)
    return [row['key'] for row in response.json()]


async def _topic_ids(session: AsyncSession, stage_type_id: int) -> list[int]:
    """The suggested topics stored for a stage type, read from the table."""
    session.expire_all()
    result = await session.scalars(
        select(ReportStageTopicModel.id).where(
            ReportStageTopicModel.report_stage_type_id == stage_type_id
        )
    )
    return list(result.all())


# --------------------------------------------------------------------------
# Admin only, not gated (R-036; PRD 0024 permissions)
# --------------------------------------------------------------------------

EVERY_ROUTE = [
    ('GET', TYPES, None),
    ('POST', TYPES, _type()),
    ('PUT', f'{TYPES}/order', {'keys': ['unknown']}),
    ('PATCH', f'{TYPES}/technical', {'name_en': 'Tech'}),
    ('POST', f'{TYPES}/technical/archive', None),
    ('POST', f'{TYPES}/technical/restore', None),
    ('DELETE', f'{TYPES}/technical', None),
    ('GET', STAGES, None),
    ('POST', STAGES, {'name_en': 'Panel', 'name_pt_br': 'Painel'}),
    ('PUT', f'{STAGES}/order', {'keys': ['final']}),
    ('PATCH', f'{STAGES}/final', {'name_en': 'Final round'}),
    ('POST', f'{STAGES}/final/archive', None),
    ('POST', f'{STAGES}/final/restore', None),
    ('DELETE', f'{STAGES}/final', None),
]


@pytest.mark.parametrize(('method', 'route', 'body'), EVERY_ROUTE)
async def test_a_non_admin_gets_403_on_every_route(
    async_client: AsyncClient,
    db_session: AsyncSession,
    method: str,
    route: str,
    body: dict | None,
):
    response = await async_client.request(method, route, json=body)

    assert response.status_code == 403, route
    assert response.json()['code'] == 'ADM-1001'


async def test_the_admin_routes_need_no_feature_row(
    admin_client: AsyncClient, db_session: AsyncSession
):
    """R-036: the admin screens are not gated. ``create_all`` seeds no
    feature row at all, yet every list answers."""
    assert await db_session.scalar(select(FeatureModel.id)) is None

    assert (await admin_client.get(TYPES)).status_code == 200
    assert (await admin_client.get(STAGES)).status_code == 200


# --------------------------------------------------------------------------
# Interview types: list, create, key (R-021, R-024, R-025)
# --------------------------------------------------------------------------


async def test_the_list_has_the_seeds_with_events_and_deletable(
    admin_client: AsyncClient, db_session: AsyncSession
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(801, interview_type='technical'),
        ts.event(802, interview_type='technical'),
    )

    response = await admin_client.get(TYPES)

    assert response.status_code == 200
    rows = response.json()
    assert [row['key'] for row in rows] == list(SEED_INTERVIEW_TYPE_KEYS)
    by_key = {row['key']: row for row in rows}
    assert by_key['technical']['events'] == 2
    assert by_key['cultural']['events'] == 0
    assert by_key['unknown']['is_system'] is True
    # The seven seeds are never deletable until Release C (rollback).
    assert {row['deletable'] for row in rows} == {False}


async def test_create_makes_the_key_from_the_english_name(
    admin_client: AsyncClient, db_session: AsyncSession
):
    response = await admin_client.post(
        TYPES, json=_type(name_en='  Café  com Código! ')
    )

    assert response.status_code == 201, response.text
    row = response.json()
    assert row['key'] == 'cafe_com_codigo'
    assert row['name_en'] == 'Café  com Código!'
    assert row['name_pt_br'] == 'Programação em par'
    assert row['report_stage_type'] == 'technical'
    assert (row['is_system'], row['archived']) == (False, False)
    assert (row['events'], row['deletable']) == (0, True)
    # It joins the end of the list.
    assert (await _keys(admin_client, TYPES))[-1] == 'cafe_com_codigo'


async def test_a_taken_key_is_adm_1019_archived_rows_included(
    admin_client: AsyncClient, db_session: AsyncSession
):
    await admin_client.post(TYPES, json=_type())
    await admin_client.post(f'{TYPES}/pair_programming/archive')

    again = await admin_client.post(
        TYPES, json=_type(name_en='Pair-Programming')
    )
    seeded = await admin_client.post(TYPES, json=_type(name_en='Technical'))

    for response in (again, seeded):
        assert response.status_code == 409
        assert response.json()['code'] == 'ADM-1019'
    assert again.json()['params'] == {'key': 'pair_programming'}


async def test_a_name_with_no_letter_or_digit_is_refused(
    admin_client: AsyncClient, db_session: AsyncSession
):
    response = await admin_client.post(TYPES, json=_type(name_en='!!!'))

    assert response.status_code == 422
    assert response.json()['code'] == 'GEN-1003'


async def test_both_names_and_a_stage_are_required(
    admin_client: AsyncClient, db_session: AsyncSession
):
    for missing in ('name_en', 'name_pt_br', 'report_stage_type'):
        body = _type()
        del body[missing]
        response = await admin_client.post(TYPES, json=body)
        assert response.status_code == 422, missing
    too_long = await admin_client.post(TYPES, json=_type(name_pt_br='x' * 41))
    assert too_long.status_code == 422


@pytest.mark.parametrize('stage', ['no_such_stage', 'panel'])
async def test_create_needs_an_active_stage_type(
    admin_client: AsyncClient, db_session: AsyncSession, stage: str
):
    """There is no None stage (R-023): an unknown or archived stage type is
    EVT-1014."""
    await admin_client.post(
        STAGES, json={'name_en': 'Panel', 'name_pt_br': 'P'}
    )
    await admin_client.post(f'{STAGES}/panel/archive')

    response = await admin_client.post(
        TYPES, json=_type(report_stage_type=stage)
    )

    assert response.status_code == 422
    assert response.json()['code'] == 'EVT-1014'
    assert 'pair_programming' not in await _keys(admin_client, TYPES)


# --------------------------------------------------------------------------
# Rename and remap: the key never changes, a remap saves at once
# --------------------------------------------------------------------------


async def test_rename_and_remap_keep_the_key(
    admin_client: AsyncClient, db_session: AsyncSession
):
    response = await admin_client.patch(
        f'{TYPES}/hiring_manager',
        json={
            'name_en': 'Manager chat',
            'name_pt_br': 'Conversa com gestor',
            'report_stage_type': 'cultural',
        },
    )

    assert response.status_code == 200, response.text
    row = response.json()
    assert row['key'] == 'hiring_manager'
    assert (row['name_en'], row['name_pt_br']) == (
        'Manager chat',
        'Conversa com gestor',
    )
    assert row['report_stage_type'] == 'cultural'
    stages = await _rows(admin_client, STAGES)
    assert stages['cultural']['pre_filled_by'] == ['cultural', 'hiring_manager']
    assert stages['manager']['pre_filled_by'] == []


async def test_a_remap_alone_saves_at_once_and_changes_nothing_else(
    admin_client: AsyncClient, db_session: AsyncSession
):
    response = await admin_client.patch(
        f'{TYPES}/take_home', json={'report_stage_type': 'technical'}
    )

    assert response.status_code == 200
    row = response.json()
    assert row['report_stage_type'] == 'technical'
    assert row['name_en'] == 'Take-home'
    listed = await _rows(admin_client, TYPES)
    assert listed['take_home']['report_stage_type'] == 'technical'


async def test_a_remap_to_an_archived_stage_is_evt_1014(
    admin_client: AsyncClient, db_session: AsyncSession
):
    await admin_client.post(
        STAGES, json={'name_en': 'Panel', 'name_pt_br': 'P'}
    )
    await admin_client.post(f'{STAGES}/panel/archive')

    response = await admin_client.patch(
        f'{TYPES}/final', json={'report_stage_type': 'panel'}
    )

    assert response.status_code == 422
    assert response.json()['code'] == 'EVT-1014'


async def test_unknown_always_pre_fills_other(
    admin_client: AsyncClient, db_session: AsyncSession
):
    """R-023: Unknown pre-fills Other; its names may be edited."""
    remap = await admin_client.patch(
        f'{TYPES}/unknown', json={'report_stage_type': 'technical'}
    )
    rename = await admin_client.patch(
        f'{TYPES}/unknown', json={'name_en': 'Not sure'}
    )

    assert remap.status_code == 409
    assert remap.json()['code'] == 'ADM-1021'
    assert rename.status_code == 200
    assert rename.json()['report_stage_type'] == 'other'


async def test_an_unknown_key_in_the_path_is_404(
    admin_client: AsyncClient, db_session: AsyncSession
):
    for method, route in (
        ('PATCH', f'{TYPES}/nope'),
        ('POST', f'{TYPES}/nope/archive'),
        ('DELETE', f'{TYPES}/nope'),
        ('PATCH', f'{STAGES}/nope'),
        ('DELETE', f'{STAGES}/nope'),
    ):
        response = await admin_client.request(
            method, route, json={} if method == 'PATCH' else None
        )
        assert response.status_code == 404, route
        assert response.json()['code'] == 'GEN-1001', route


# --------------------------------------------------------------------------
# Reorder (R-021, R-026)
# --------------------------------------------------------------------------


async def test_reorder_sets_the_admins_order(
    admin_client: AsyncClient, db_session: AsyncSession
):
    await admin_client.post(TYPES, json=_type())

    response = await admin_client.put(
        f'{TYPES}/order', json={'keys': ['technical', 'pair_programming']}
    )

    assert response.status_code == 204
    keys = await _keys(admin_client, TYPES)
    assert keys[:2] == ['technical', 'pair_programming']
    rest = [k for k in SEED_INTERVIEW_TYPE_KEYS if k != 'technical']
    assert keys[2:] == rest
    rows = (await admin_client.get(TYPES)).json()
    assert [row['sort_order'] for row in rows] == list(range(1, 9))


async def test_reorder_refuses_unknown_and_repeated_keys(
    admin_client: AsyncClient, db_session: AsyncSession
):
    unknown = await admin_client.put(
        f'{TYPES}/order', json={'keys': ['technical', 'nope']}
    )
    repeated = await admin_client.put(
        f'{TYPES}/order', json={'keys': ['final', 'final']}
    )

    assert unknown.status_code == 422
    assert unknown.json()['code'] == 'EVT-1014'
    assert repeated.status_code == 422
    assert repeated.json()['code'] == 'GEN-1003'
    assert await _keys(admin_client, TYPES) == list(SEED_INTERVIEW_TYPE_KEYS)


# --------------------------------------------------------------------------
# Archive, restore, delete (R-021, R-023, R-024)
# --------------------------------------------------------------------------


async def test_archive_and_restore(
    admin_client: AsyncClient, db_session: AsyncSession
):
    archived = await admin_client.post(f'{TYPES}/cultural/archive')
    again = await admin_client.post(f'{TYPES}/cultural/archive')

    assert archived.status_code == 200
    assert archived.json()['archived'] is True
    assert again.status_code == 200
    restored = await admin_client.post(f'{TYPES}/cultural/restore')
    assert restored.status_code == 200
    assert restored.json()['archived'] is False


async def test_unknown_is_never_archived_or_deleted(
    admin_client: AsyncClient, db_session: AsyncSession
):
    for method, route in (
        ('POST', f'{TYPES}/unknown/archive'),
        ('POST', f'{TYPES}/unknown/restore'),
        ('DELETE', f'{TYPES}/unknown'),
    ):
        response = await admin_client.request(method, route)
        assert response.status_code == 409, route
        assert response.json()['code'] == 'ADM-1021', route


async def test_an_unused_type_is_deleted(
    admin_client: AsyncClient, db_session: AsyncSession
):
    await admin_client.post(TYPES, json=_type())

    response = await admin_client.delete(f'{TYPES}/pair_programming')

    assert response.status_code == 204
    assert 'pair_programming' not in await _keys(admin_client, TYPES)


async def test_a_used_type_is_archived_never_deleted(
    admin_client: AsyncClient, db_session: AsyncSession
):
    """R-024. The user picks the new type, then the admin tries to delete
    it: 409 ADM-1020; archiving it keeps the event's key."""
    await ts.seed_open_application(db_session)
    await admin_client.post(TYPES, json=_type())
    user = base_data()['user']
    async with as_user(user.id, user.username):
        event = await admin_client.post(
            '/applications/1/timeline',
            json={
                'event_type': 'interview',
                'event_date': '2025-12-05',
                'interview_type': 'pair_programming',
            },
        )
    assert event.status_code == 201, event.text
    assert (await _rows(admin_client, TYPES))['pair_programming'][
        'deletable'
    ] is False

    deleted = await admin_client.delete(f'{TYPES}/pair_programming')
    assert deleted.status_code == 409
    assert deleted.json()['code'] == 'ADM-1020'

    archived = await admin_client.post(f'{TYPES}/pair_programming/archive')
    assert archived.status_code == 200
    async with as_user(user.id, user.username):
        listed = await admin_client.get('/applications/1/timeline')
    assert [e['interview_type'] for e in listed.json()] == ['pair_programming']


@pytest.mark.parametrize('key', ['technical', 'final', 'take_home'])
async def test_a_seeded_type_is_never_deleted_even_unused(
    admin_client: AsyncClient, db_session: AsyncSession, key: str
):
    """Until Release C the previous image still writes the seven seeded
    values through the sync trigger: a deleted one would fail the key's
    FK. Archive stays allowed."""
    deleted = await admin_client.delete(f'{TYPES}/{key}')
    archived = await admin_client.post(f'{TYPES}/{key}/archive')

    assert deleted.status_code == 409
    assert deleted.json()['code'] == 'ADM-1020'
    assert archived.status_code == 200


# --------------------------------------------------------------------------
# A change reaches every user's list at once (PRD 0024 permissions)
# --------------------------------------------------------------------------


async def test_a_change_reaches_every_users_list_at_once(
    admin_client: AsyncClient, db_session: AsyncSession
):
    user = base_data()['user']
    async with as_user(user.id, user.username):
        before = await admin_client.get('/interview-types')
    assert before.status_code == 200
    seen = {row['key']: row for row in before.json()}
    assert 'pair_programming' not in seen
    assert seen['cultural']['archived'] is False
    assert seen['final']['name_pt_br'] == 'Final'

    await admin_client.post(TYPES, json=_type())
    await admin_client.post(f'{TYPES}/cultural/archive')
    await admin_client.patch(
        f'{TYPES}/final', json={'name_pt_br': 'Rodada final'}
    )

    async with as_user(user.id, user.username):
        after = await admin_client.get('/interview-types')

    assert after.status_code == 200
    rows = {row['key']: row for row in after.json()}
    assert rows['pair_programming']['archived'] is False
    assert rows['pair_programming']['name_pt_br'] == 'Programação em par'
    assert rows['cultural']['archived'] is True
    assert rows['final']['name_pt_br'] == 'Rodada final'
    assert 'events' not in rows['final']


# --------------------------------------------------------------------------
# Report stage types (R-022, R-023, R-024)
# --------------------------------------------------------------------------


async def test_the_stage_list_has_the_seeds_other_last(
    admin_client: AsyncClient, db_session: AsyncSession
):
    rows = (await admin_client.get(STAGES)).json()

    assert [row['key'] for row in rows] == list(SEED_STAGE_TYPE_KEYS)
    other = rows[-1]
    assert (other['key'], other['is_system']) == ('other', True)
    assert other['pre_filled_by'] == ['unknown']
    technical = rows[1]
    assert technical['topics'][0] == {
        'label_en': 'System design',
        'label_pt_br': 'Design de sistemas',
    }
    assert len(technical['topics']) == 6
    assert technical['pre_filled_by'] == ['technical']
    assert (technical['reports'], technical['deletable']) == (0, False)


async def test_create_a_stage_type_with_topics_before_other(
    admin_client: AsyncClient, db_session: AsyncSession
):
    response = await admin_client.post(
        STAGES,
        json={
            'name_en': 'Case study',
            'name_pt_br': 'Estudo de caso',
            'topics': _topics(12),
        },
    )

    assert response.status_code == 201, response.text
    row = response.json()
    assert row['key'] == 'case_study'
    assert (row['name_en'], row['name_pt_br']) == (
        'Case study',
        'Estudo de caso',
    )
    assert len(row['topics']) == 12
    assert row['topics'][0] == {
        'label_en': 'Topic 1',
        'label_pt_br': 'Tópico 1',
    }
    assert (row['pre_filled_by'], row['reports'], row['deletable']) == (
        [],
        0,
        True,
    )
    rows = (await admin_client.get(STAGES)).json()
    assert [r['key'] for r in rows][-2:] == ['case_study', 'other']
    # It takes Other's place and Other moves to the end: sort_order agrees
    # with the list order, and Other's is the largest.
    orders = [r['sort_order'] for r in rows]
    assert orders == sorted(orders)
    assert len(set(orders)) == len(orders)
    assert rows[-2]['sort_order'] == len(SEED_STAGE_TYPE_KEYS)
    assert rows[-1]['sort_order'] == len(SEED_STAGE_TYPE_KEYS) + 1


async def test_each_new_stage_type_lands_just_before_other(
    admin_client: AsyncClient, db_session: AsyncSession
):
    """Two creates in a row: each joins the end of the list, before Other,
    and sort_order keeps agreeing with the order the list answers."""
    for name_en, name_pt_br in (('Panel', 'Painel'), ('Case study', 'Caso')):
        created = await admin_client.post(
            STAGES, json={'name_en': name_en, 'name_pt_br': name_pt_br}
        )
        assert created.status_code == 201, created.text

    rows = (await admin_client.get(STAGES)).json()
    assert [r['key'] for r in rows][-3:] == ['panel', 'case_study', 'other']
    orders = [r['sort_order'] for r in rows]
    assert orders == sorted(orders)
    assert len(set(orders)) == len(orders)


async def test_thirteen_topics_are_adm_1023(
    admin_client: AsyncClient, db_session: AsyncSession
):
    created = await admin_client.post(
        STAGES,
        json={
            'name_en': 'Panel',
            'name_pt_br': 'Painel',
            'topics': _topics(13),
        },
    )
    edited = await admin_client.patch(
        f'{STAGES}/technical', json={'topics': _topics(13)}
    )

    for response in (created, edited):
        assert response.status_code == 422
        assert response.json()['code'] == 'ADM-1023'
        assert response.json()['params'] == {'max': 12}
    stages = await _rows(admin_client, STAGES)
    assert 'panel' not in stages
    assert len(stages['technical']['topics']) == 6


async def test_topics_are_replaced_in_english_and_portuguese(
    admin_client: AsyncClient, db_session: AsyncSession
):
    response = await admin_client.patch(
        f'{STAGES}/technical',
        json={
            'name_en': 'Technical round',
            'topics': [
                {'label_en': 'Live coding', 'label_pt_br': 'Código ao vivo'},
                {'label_en': 'Debugging', 'label_pt_br': 'Depuração'},
            ],
        },
    )

    assert response.status_code == 200, response.text
    row = response.json()
    assert row['key'] == 'technical'
    assert row['name_en'] == 'Technical round'
    assert row['name_pt_br'] == 'Técnica'
    assert [t['label_en'] for t in row['topics']] == [
        'Live coding',
        'Debugging',
    ]
    assert row['topics'][1]['label_pt_br'] == 'Depuração'
    # Names alone leave the topics as they are.
    renamed = await admin_client.patch(
        f'{STAGES}/technical', json={'name_pt_br': 'Rodada técnica'}
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()['name_pt_br'] == 'Rodada técnica'
    assert renamed.json()['name_en'] == 'Technical round'
    assert len(renamed.json()['topics']) == 2


async def test_a_topic_needs_both_labels_of_at_most_40(
    admin_client: AsyncClient, db_session: AsyncSession
):
    for topic in (
        {'label_en': 'Only English'},
        {'label_en': 'x', 'label_pt_br': ''},
        {'label_en': 'x' * 41, 'label_pt_br': 'y'},
    ):
        response = await admin_client.patch(
            f'{STAGES}/technical', json={'topics': [topic]}
        )
        assert response.status_code == 422, topic
        assert response.json()['code'] == 'GEN-1003'


async def test_a_pre_filled_stage_type_is_adm_1022_on_archive(
    admin_client: AsyncClient, db_session: AsyncSession
):
    """R-024: remap first, then archive. An archived interview type still
    counts: restored, it would pre-fill an archived stage."""
    await admin_client.post(f'{TYPES}/final/archive')

    refused = await admin_client.post(f'{STAGES}/final/archive')
    assert refused.status_code == 409
    assert refused.json()['code'] == 'ADM-1022'

    await admin_client.patch(
        f'{TYPES}/final', json={'report_stage_type': 'other'}
    )
    archived = await admin_client.post(f'{STAGES}/final/archive')
    assert archived.status_code == 200
    assert archived.json()['archived'] is True
    restored = await admin_client.post(f'{STAGES}/final/restore')
    assert restored.json()['archived'] is False


async def test_other_is_locked(
    admin_client: AsyncClient, db_session: AsyncSession
):
    """R-023: Other is a system row, never archived or deleted, always
    last whatever the order sent."""
    for method, route in (
        ('POST', f'{STAGES}/other/archive'),
        ('POST', f'{STAGES}/other/restore'),
        ('DELETE', f'{STAGES}/other'),
    ):
        response = await admin_client.request(method, route)
        assert response.status_code == 409, route
        assert response.json()['code'] == 'ADM-1021', route

    reorder = await admin_client.put(
        f'{STAGES}/order', json={'keys': ['other', 'final', 'screening']}
    )
    assert reorder.status_code == 204
    keys = await _keys(admin_client, STAGES)
    assert keys[:2] == ['final', 'screening']
    assert keys[-1] == 'other'


async def test_a_stage_type_in_use_is_archived_never_deleted(
    admin_client: AsyncClient, db_session: AsyncSession
):
    """Pre-filled by an interview type, or with a report filed under it:
    409 ADM-1020. Unused: deleted with its topics."""
    pre_filled = await admin_client.delete(f'{STAGES}/screening')
    assert pre_filled.status_code == 409
    assert pre_filled.json()['code'] == 'ADM-1020'

    await admin_client.post(
        STAGES,
        json={'name_en': 'Panel', 'name_pt_br': 'Painel', 'topics': _topics(2)},
    )
    await admin_client.post(
        STAGES,
        json={
            'name_en': 'Case study',
            'name_pt_br': 'Estudo',
            'topics': _topics(3),
        },
    )
    case_study_id = await db_session.scalar(
        select(ReportStageTypeModel.id).where(
            ReportStageTypeModel.key == 'case_study'
        )
    )
    assert case_study_id is not None
    assert len(await _topic_ids(db_session, case_study_id)) == 3
    panel_id = await db_session.scalar(
        select(ReportStageTypeModel.id).where(
            ReportStageTypeModel.key == 'panel'
        )
    )
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(),
        ts.event(811, interview_type='technical'),
        StageReportModel(
            timeline_event_id=811,
            user_id=ts.USER_ID,
            public_id='public-id-for-a-test-1',
            kind='interview',
            skipped=False,
            report_stage_type_id=panel_id,
            difficulty=3,
            notes='Bring questions.',
        ),
    )
    stages = await _rows(admin_client, STAGES)
    assert (stages['panel']['reports'], stages['panel']['deletable']) == (
        1,
        False,
    )

    reported = await admin_client.delete(f'{STAGES}/panel')
    assert reported.status_code == 409
    assert reported.json()['code'] == 'ADM-1020'
    assert (await admin_client.post(f'{STAGES}/panel/archive')).status_code == (
        200
    )

    unused = await admin_client.delete(f'{STAGES}/case_study')
    assert unused.status_code == 204
    assert 'case_study' not in await _keys(admin_client, STAGES)
    # Its topics go with it.
    assert await _topic_ids(db_session, case_study_id) == []


async def test_a_new_interview_type_can_pre_fill_a_new_stage_type(
    admin_client: AsyncClient, db_session: AsyncSession
):
    await admin_client.post(
        STAGES, json={'name_en': 'Case study', 'name_pt_br': 'Estudo de caso'}
    )

    created = await admin_client.post(
        TYPES,
        json=_type(
            name_en='Case interview',
            name_pt_br='Entrevista de caso',
            report_stage_type='case_study',
        ),
    )

    assert created.status_code == 201
    stages = await _rows(admin_client, STAGES)
    assert stages['case_study']['pre_filled_by'] == ['case_interview']
    assert stages['case_study']['deletable'] is False


async def test_the_admin_writes_are_logged(
    admin_client: AsyncClient, db_session: AsyncSession, caplog
):
    import logging

    with caplog.at_level(logging.INFO, logger='app'):
        await admin_client.post(TYPES, json=_type())
        await admin_client.patch(
            f'{TYPES}/pair_programming', json={'report_stage_type': 'final'}
        )

    events = [
        getattr(r, 'extra_data', {}).get('event')
        for r in caplog.records
        if hasattr(r, 'extra_data')
    ]
    assert 'admin_create_interview_type' in events
    assert 'admin_update_interview_type' in events


def test_dates_stay_out_of_the_rows() -> None:
    """The rows carry keys, names and flags only: no snowflake id, no
    timestamps (ADR-0003 ids encode their creation time)."""
    from app.presentation.schemas.interview_type import (
        AdminInterviewTypeOut,
        AdminReportStageTypeOut,
        InterviewTypeOut,
    )

    for schema in (
        InterviewTypeOut,
        AdminInterviewTypeOut,
        AdminReportStageTypeOut,
    ):
        fields = set(schema.model_fields)
        assert fields.isdisjoint({'id', 'created_at', 'updated_at'})
