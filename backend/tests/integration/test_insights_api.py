"""Job platform insights (ADR-0029, ADR-0031, R-031..R-034, R-036).

``async_client`` is user 1; ``platform_insights_beta`` seeds the feature
row and enrols that user. Applications are seeded straight into the
tables. End to end: router, use case, repository, Postgres.
"""

from datetime import date
from typing import Any

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DeniedReason, EventType
from app.domain.models import (
    ApplicationModel,
    CycleModel,
    PlatformModel,
    TimelineEventModel,
    UserModel,
)
from tests.base_db_setup import base_data
from tests.features_seed import seed_platform_insights_feature
from tests.integration.timeline_seed import offer_salary

URL = '/insights/platforms'
NOT_FOUND = {'detail': 'Not Found', 'code': 'GEN-1001'}
USER_ID = 1
LINKEDIN = base_data()['plat_linkedin'].id
OTHERS = tuple(9_500_000_000_000_001 + n for n in range(6))
GUPY = 9_500_000_000_000_100
MINE_PRIVATE = 9_500_000_000_000_101
THEIRS_PRIVATE = 9_500_000_000_000_102
ID_BASE = 9_500_000_000_100_000
_next = {'id': ID_BASE}


def _id() -> int:
    _next['id'] += 1
    return _next['id']


async def _users(session: AsyncSession, *user_ids: int) -> None:
    for user_id in user_ids:
        session.add(
            UserModel(
                id=user_id,
                username=f'p{user_id % 1000}',
                email=f'p{user_id % 1000}@user.com',
            )
        )
    await session.commit()


async def _platforms(session: AsyncSession) -> None:
    session.add_all([
        PlatformModel(id=GUPY, name='Gupy', is_public=True),
        PlatformModel(
            id=MINE_PRIVATE,
            name='My referral',
            is_public=False,
            created_by=USER_ID,
        ),
        PlatformModel(
            id=THEIRS_PRIVATE,
            name='Their referral',
            is_public=False,
            created_by=OTHERS[0],
        ),
    ])
    await session.commit()


async def _apps(
    session: AsyncSession,
    user_id: int,
    count: int,
    platform_id: int = LINKEDIN,
    event: EventType | None = None,
    denied_reason: DeniedReason | None = None,
    **fields: Any,
) -> None:
    """``count`` applications of ``user_id``, each with one ``event``."""
    for _ in range(count):
        app_id = _id()
        session.add(
            ApplicationModel(
                id=app_id,
                user_id=user_id,
                platform_id=platform_id,
                company_name='Acme Corp',
                role='Engineer',
                mode='active',
                application_date=date(2026, 10, 1),
                **fields,
            )
        )
        await session.flush()
        if event is not None:
            values: dict[str, Any] = {
                'id': _id(),
                'application_id': app_id,
                'user_id': user_id,
                'event_type': event,
                'event_date': date(2026, 10, 9),
            }
            if event is EventType.INTERVIEW:
                values['interview_type'] = 'technical'
            if event is EventType.DENIED:
                values['denied_reason'] = denied_reason or DeniedReason.UNKNOWN
            if event is EventType.OFFER:
                values.update(offer_salary('10'))
            session.add(TimelineEventModel(**values))
    await session.commit()


def _by_name(body: dict) -> dict[str, dict]:
    return {row['name']: row for row in body['items']}


async def test_without_the_feature_the_route_is_unknown(
    async_client: AsyncClient, db_session: AsyncSession
):
    for path in (URL, f'{URL}/', '/insights/platforms//'):
        response = await async_client.get(path)
        assert (response.status_code, response.json()) == (404, NOT_FOUND)
    await seed_platform_insights_feature(db_session)
    assert (await async_client.get(URL)).json() == NOT_FOUND


async def test_everyones_rate_needs_3_users_and_no_number_of_applications(
    async_client: AsyncClient, db_session: AsyncSession, platform_insights_beta
):
    await _users(db_session, *OTHERS)
    await _platforms(db_session)
    # LinkedIn: one application each from 3 users, 1 replied.
    await _apps(db_session, OTHERS[0], 1, event=EventType.INTERVIEW)
    await _apps(db_session, OTHERS[1], 1)
    await _apps(db_session, USER_ID, 1)
    # Gupy: 21 applications from 2 users.
    await _apps(db_session, OTHERS[0], 20, platform_id=GUPY)
    await _apps(db_session, USER_ID, 1, platform_id=GUPY)

    body = _by_name((await async_client.get(URL)).json())
    linkedin = body['Linkedin']
    assert linkedin['everyone'] == {
        'applications': 3,
        'replied': 1,
        'rate': 1 / 3,
        'users': 3,
    }
    assert linkedin['you'] == {
        'applications': 1,
        'replied': 0,
        'rate': 0.0,
        'users': None,
    }
    assert body['Gupy']['everyone'] is None
    assert body['Gupy']['you']['applications'] == 1

    await _apps(db_session, OTHERS[1], 1, platform_id=GUPY)
    response = await async_client.get(URL)
    body = _by_name(response.json())
    assert (
        body['Gupy']['everyone']['applications'],
        body['Gupy']['everyone']['users'],
    ) == (22, 3)
    # The users behind a rate are a number, never named.
    for user_id in OTHERS:
        assert str(user_id) not in response.text
        assert f'p{user_id % 1000}@user.com' not in response.text


async def test_30_applications_from_2_users_show_no_number(
    async_client: AsyncClient, db_session: AsyncSession, platform_insights_beta
):
    """PRD 0024 edge case: even when the user's own count is high."""
    await _users(db_session, *OTHERS)
    await _apps(db_session, USER_ID, 24, event=EventType.OFFER)
    await _apps(db_session, OTHERS[0], 6)
    body = (await async_client.get(URL)).json()
    assert body == {
        # The floor the rate needs, the rule the page states.
        'min_users': 3,
        'items': [
            {
                'platform_id': str(LINKEDIN),
                'name': 'Linkedin',
                'is_public': True,
                'everyone': None,
                'you': {
                    'applications': 24,
                    'replied': 24,
                    'rate': 1.0,
                    'users': None,
                },
            }
        ],
    }


async def test_a_reply_is_any_event_but_a_ghosted_denial(
    async_client: AsyncClient, db_session: AsyncSession, platform_insights_beta
):
    await _apps(db_session, USER_ID, 1, event=EventType.INTERVIEW)
    await _apps(db_session, USER_ID, 1, event=EventType.OFFER)
    await _apps(db_session, USER_ID, 1, event=EventType.DENIED)
    await _apps(
        db_session,
        USER_ID,
        1,
        event=EventType.DENIED,
        denied_reason=DeniedReason.ROLE_CLOSED,
    )
    await _apps(
        db_session,
        USER_ID,
        2,
        event=EventType.DENIED,
        denied_reason=DeniedReason.GHOSTED,
    )
    await _apps(db_session, USER_ID, 1)
    [row] = (await async_client.get(URL)).json()['items']
    assert (row['you']['applications'], row['you']['replied']) == (7, 4)


async def test_drafts_never_count_and_archived_cycles_do(
    async_client: AsyncClient, db_session: AsyncSession, platform_insights_beta
):
    cycle = CycleModel(id=_id(), user_id=USER_ID, name='Spring 2026')
    db_session.add(cycle)
    await db_session.commit()
    await _apps(db_session, USER_ID, 2, event=EventType.INTERVIEW)
    await _apps(
        db_session, USER_ID, 3, event=EventType.INTERVIEW, cycle_id=cycle.id
    )
    await _apps(db_session, USER_ID, 4, is_draft=True)
    [row] = (await async_client.get(URL)).json()['items']
    assert (row['you']['applications'], row['you']['replied']) == (5, 5)


async def test_every_public_platform_and_only_the_users_own_private_ones(
    async_client: AsyncClient, db_session: AsyncSession, platform_insights_beta
):
    """Every platform the user can see, whether anyone applied there or
    not: a listed platform never says that someone used it."""
    await _users(db_session, *OTHERS)
    await _platforms(db_session)
    await _apps(db_session, USER_ID, 1, platform_id=MINE_PRIVATE)
    await _apps(db_session, OTHERS[0], 3, platform_id=THEIRS_PRIVATE)
    await _apps(db_session, OTHERS[1], 2, platform_id=GUPY)
    # Drafts never count: LinkedIn stays a platform nobody applied through.
    await _apps(db_session, OTHERS[2], 2, is_draft=True)
    body = (await async_client.get(URL)).json()
    assert {(row['name'], row['is_public']) for row in body['items']} == {
        ('My referral', False),
        ('Gupy', True),
        ('Linkedin', True),
    }
    rows = _by_name(body)
    # Used by someone else or by nobody: the same row, no number at all.
    for name in ('Gupy', 'Linkedin'):
        assert (rows[name]['everyone'], rows[name]['you']) == (None, None)
    assert rows['My referral']['you']['applications'] == 1
    text = (await async_client.get(URL)).text
    for user_id in OTHERS:
        assert str(user_id) not in text
    assert 'Their referral' not in text


async def test_no_application_anywhere_still_lists_every_platform(
    async_client: AsyncClient, db_session: AsyncSession, platform_insights_beta
):
    await _users(db_session, *OTHERS)
    await _platforms(db_session)
    body = (await async_client.get(URL)).json()
    assert [row['name'] for row in body['items']] == [
        'Gupy',
        'Linkedin',
        'My referral',
    ]
    for row in body['items']:
        assert (row['everyone'], row['you']) == (None, None)


async def test_an_admin_has_it_as_an_admin(
    admin_client: AsyncClient, db_session: AsyncSession
):
    await seed_platform_insights_feature(db_session)
    assert (await admin_client.get(URL)).status_code == 200
