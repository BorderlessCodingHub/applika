"""Admin "Flagged reports" (ADR-0029, R-020): admin only, not gated.

``admin_client`` is user 2 (an admin); ``async_client`` user 1. Reports
and flags are seeded straight into the tables, then flagged through the
route. End to end: router, use case, repository, Postgres.
"""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import StageReportFlagModel, StageReportModel
from tests.features_seed import INTERVIEW_REPORTS_FEATURE_ID, enrol
from tests.integration.company_reports_seed import (
    ADMIN_ID,
    COMPANY_ID,
    OTHER_IDS,
    USER_ID,
    Report,
    add_users,
    author,
)
from tests.integration.conftest import as_user

A, B, C = OTHER_IDS
LIST = '/admin/flagged-reports'


def _rule(public_id: str, action: str) -> str:
    return f'{LIST}/{public_id}/{action}'


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        found = {str(key) for key in value}
        for item in value.values():
            found |= _keys(item)
        return found
    if isinstance(value, list):
        found: set[str] = set()
        for item in value:
            found |= _keys(item)
        return found
    return set()


async def _flag(client: AsyncClient, user_id: int, public_id: str, **body):
    async with as_user(user_id, f'u{user_id % 1000}'):
        response = await client.post(
            f'/stage-reports/{public_id}/flags',
            json={'reason': 'abusive', **body},
        )
    assert response.status_code == 204
    return response


async def _seeded(db_session: AsyncSession) -> tuple[str, str]:
    """Three authors at Acme, A, B and C enrolled; two of the reports."""
    await add_users(db_session, A, B, C)
    for user_id in (A, B, C):
        await enrol(db_session, user_id, INTERVIEW_REPORTS_FEATURE_ID)
    await author(db_session, USER_ID)
    # A second report each: hiding one keeps the company above the floor.
    first = await author(
        db_session, A, Report(notes='Names the recruiter.'), Report()
    )
    second = await author(db_session, B, Report(), Report(notes='Fine.'))
    return first.public_ids[0], second.public_ids[0]


async def test_a_non_admin_is_refused(
    async_client: AsyncClient, interview_reports_beta
):
    for response in (
        await async_client.get(LIST),
        await async_client.post(_rule('x' * 22, 'restore')),
        await async_client.post(_rule('x' * 22, 'remove')),
    ):
        assert (response.status_code, response.json()['code']) == (
            403,
            'ADM-1001',
        )


async def test_the_screen_needs_no_feature(admin_client: AsyncClient):
    """Admin screens are not gated: no feature row, still answered."""
    response = await admin_client.get(LIST)
    assert (response.status_code, response.json()) == (200, [])


async def test_the_list_shows_company_content_reasons_never_who(
    async_client: AsyncClient,
    admin_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
):
    flagged, _ = await _seeded(db_session)
    await _flag(async_client, USER_ID, flagged, details='Names Ana.')
    await _flag(async_client, C, flagged, reason='identifies')

    items = (await admin_client.get(LIST)).json()
    assert len(items) == 1
    item = items[0]
    assert item['public_id'] == flagged
    assert item['company'] == {'id': str(COMPANY_ID), 'name': 'Acme Corp'}
    assert (item['notes'], item['stage_type'], item['month']) == (
        'Names the recruiter.',
        'technical',
        '2026-11',
    )
    assert (item['hidden'], item['removed']) == (False, False)
    assert sorted(
        (flag['reason'], flag['details'], flag['resolution'])
        for flag in item['flags']
    ) == [('abusive', 'Names Ana.', None), ('identifies', None, None)]
    keys = _keys(items)
    assert not {'user_id', 'author', 'flagged_by', 'username', 'email'} & keys
    text = (await admin_client.get(LIST)).text
    # The author (A) and a flagger (C); user 1 shares its id with Acme.
    for user_id in (A, C):
        assert str(user_id) not in text


async def test_open_hidden_and_all(
    async_client: AsyncClient,
    admin_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
):
    hidden, open_one = await _seeded(db_session)
    for user_id in (USER_ID, A, C):
        await _flag(async_client, user_id, hidden)
    await _flag(async_client, C, open_one)

    def ids(response) -> set[str]:
        return {item['public_id'] for item in response.json()}

    assert ids(await admin_client.get(LIST)) == {hidden, open_one}
    hidden_only = await admin_client.get(LIST, params={'status': 'hidden'})
    assert ids(hidden_only) == {hidden}
    assert hidden_only.json()[0]['hidden'] is True

    await admin_client.post(_rule(open_one, 'remove'))
    assert ids(await admin_client.get(LIST)) == {hidden}
    every = await admin_client.get(LIST, params={'status': 'all'})
    assert ids(every) == {hidden, open_one}
    bad = await admin_client.get(LIST, params={'status': 'gone'})
    assert (bad.status_code, bad.json()['code']) == (422, 'GEN-1003')


async def test_restore_shows_it_again_but_not_to_its_flaggers(
    async_client: AsyncClient,
    admin_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
):
    """PRD 0024 edge case: earlier flags stop counting; the users who
    flagged it still don't see it."""
    target, _ = await _seeded(db_session)
    for user_id in (USER_ID, A, C):
        await _flag(async_client, user_id, target)
    # Three flags hid it for everyone, B too, who never flagged it.
    async with as_user(B, 'author'):
        hidden = await async_client.get(f'/companies/{COMPANY_ID}/reports')
    assert hidden.json()['enough_reports'] is True
    assert target not in {i['public_id'] for i in hidden.json()['items']}

    restored = await admin_client.post(_rule(target, 'restore'))
    assert restored.status_code == 200
    body = restored.json()
    assert (body['hidden'], body['removed']) == (False, False)
    assert {flag['resolution'] for flag in body['flags']} == {'restore'}

    async with as_user(B, 'author'):
        seen = await async_client.get(f'/companies/{COMPANY_ID}/reports')
    assert target in {i['public_id'] for i in seen.json()['items']}
    # ``admin_client`` answers as the admin by default: say who asks.
    async with as_user(USER_ID, 'testuser'):
        mine = await async_client.get(f'/companies/{COMPANY_ID}/reports')
    assert target not in {i['public_id'] for i in mine.json()['items']}
    # One new flag does not hide it again.
    await _flag(async_client, B, target)
    db_session.expire_all()
    stored = await db_session.scalar(
        select(StageReportModel).where(StageReportModel.public_id == target)
    )
    assert stored is not None
    assert stored.hidden_at is None


async def test_remove_hides_it_for_good_and_keeps_it_stored(
    async_client: AsyncClient,
    admin_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
):
    target, _ = await _seeded(db_session)
    await _flag(async_client, C, target)
    removed = await admin_client.post(_rule(target, 'remove'))
    assert removed.status_code == 200
    assert removed.json()['removed'] is True

    async with as_user(B, 'author'):
        seen = await async_client.get(f'/companies/{COMPANY_ID}/reports')
    assert target not in {i['public_id'] for i in seen.json()['items']}
    db_session.expire_all()
    stored = await db_session.scalar(
        select(StageReportModel).where(StageReportModel.public_id == target)
    )
    assert stored is not None
    assert stored.removed_at is not None
    flags = (await db_session.scalars(select(StageReportFlagModel))).all()
    assert [(f.resolution, f.resolved_by) for f in flags] == [
        ('remove', ADMIN_ID)
    ]


async def test_a_removal_can_put_the_company_back_below_the_floor(
    async_client: AsyncClient,
    admin_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
):
    """PRD 0024 edge case: three authors, one report each; removing one
    leaves two, and the page says "Not enough reports yet" again."""
    await add_users(db_session, A, B, C)
    await enrol(db_session, C, INTERVIEW_REPORTS_FEATURE_ID)
    await author(db_session, USER_ID)
    target = (await author(db_session, A)).public_ids[0]
    await author(db_session, B)
    profile = f'/companies/{COMPANY_ID}/profile'
    async with as_user(USER_ID, 'testuser'):
        assert (await async_client.get(profile)).json()['report_count'] == 3
    await _flag(async_client, C, target)
    assert (await admin_client.post(_rule(target, 'remove'))).status_code == (
        200
    )
    async with as_user(USER_ID, 'testuser'):
        after = (await async_client.get(profile)).json()
        listed = await async_client.get(f'/companies/{COMPANY_ID}/reports')
    assert after['enough_reports'] is False
    assert 'report_count' not in after
    assert listed.json() == {'enough_reports': False, 'items': []}


@pytest.mark.parametrize('first', ['restore', 'remove'])
@pytest.mark.parametrize('second', ['restore', 'remove'])
async def test_a_second_ruling_is_refused(
    async_client: AsyncClient,
    admin_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
    first,
    second,
):
    target, _ = await _seeded(db_session)
    await _flag(async_client, C, target)
    assert (await admin_client.post(_rule(target, first))).status_code == 200
    response = await admin_client.post(_rule(target, second))
    assert response.status_code == 409
    assert response.json() == {
        'detail': "This report's flags are already resolved",
        'code': 'ADM-1024',
    }


async def test_a_ruling_on_an_unknown_report_is_not_found(
    admin_client: AsyncClient,
):
    response = await admin_client.post(_rule('n' * 22, 'restore'))
    assert (response.status_code, response.json()['code']) == (
        404,
        'EVT-1018',
    )
