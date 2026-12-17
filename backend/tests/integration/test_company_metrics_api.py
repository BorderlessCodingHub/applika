"""Company metrics and their floor (ADR-0032), open to every signed-in
user (ADR-0033). Authors are seeded straight into the tables
(``company_reports_seed``)."""

from datetime import date

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import DeniedReason
from tests.integration.company_reports_seed import (
    COMPANY_ID,
    OTHER_IDS,
    USER_ID,
    Report,
    add_private_company,
    add_users,
    author,
    denied,
    offer,
)

METRICS = f'/companies/{COMPANY_ID}/metrics'
A, B, _ = OTHER_IDS


async def test_a_user_with_no_feature_reaches_the_metrics_routes(
    async_client: AsyncClient,
):
    """No feature row exists at all: the routes answer, never the
    unknown-route 404."""
    metrics = await async_client.get(METRICS)
    assert metrics.json() == {'enough_data': False, 'min_users': 3}
    top = await async_client.get('/companies/top')
    assert (top.status_code, top.json()) == (200, [])


async def test_below_three_users_only_the_rule_is_sent(
    async_client: AsyncClient, db_session: AsyncSession
):
    await add_users(db_session, A)
    await author(db_session, USER_ID, Report())
    await author(db_session, A, Report())

    response = await async_client.get(METRICS)

    assert response.json() == {'enough_data': False, 'min_users': 3}


async def test_three_users_give_the_metrics_and_no_user_count(
    async_client: AsyncClient, db_session: AsyncSession
):
    await add_users(db_session, A, B)
    # Applications are dated by the seed; the replies differ in kind.
    await author(db_session, USER_ID, Report(day=date(2026, 11, 5)))
    await author(db_session, A, offer(day=date(2026, 11, 9)))
    await author(db_session, B, denied(day=date(2026, 11, 7)))

    body = (await async_client.get(METRICS)).json()

    assert set(body) == {
        'enough_data',
        'min_users',
        'response_rate',
        'median_days_to_reply',
        'stages',
        'offer_rate',
        'applications',
        'top_roles',
        'score',
        'average_score',
    }
    assert body['applications'] == 3
    assert body['response_rate'] == 1.0
    assert body['offer_rate'] == 0.33
    assert [(s['stage_type'], s['rate']) for s in body['stages']] == [
        ('technical', 0.33)
    ]
    assert body['median_days_to_reply'] is not None


async def test_a_ghosted_denial_is_no_reply_and_hides_the_time(
    async_client: AsyncClient, db_session: AsyncSession
):
    await add_users(db_session, A, B)
    ghosted = denied(extra={'denied_reason': DeniedReason.GHOSTED})
    await author(db_session, USER_ID, Report())
    await author(db_session, A, Report())
    await author(db_session, B, ghosted)

    body = (await async_client.get(METRICS)).json()

    assert body['response_rate'] == 0.67
    assert body['median_days_to_reply'] is None


async def test_the_top_list_holds_only_companies_above_the_floor(
    async_client: AsyncClient, db_session: AsyncSession
):
    await add_users(db_session, A, B)
    await author(db_session, USER_ID, Report())
    await author(db_session, A, Report())

    assert (await async_client.get('/companies/top')).json() == []

    await author(db_session, B, Report())
    body = (await async_client.get('/companies/top')).json()

    assert body == [
        {
            'id': str(COMPANY_ID),
            'name': 'Acme Corp',
            'applications': 3,
            'score': body[0]['average_score'],
            'average_score': body[0]['average_score'],
        }
    ]


async def test_a_private_company_is_an_unknown_page(
    async_client: AsyncClient, db_session: AsyncSession
):
    company_id = await add_private_company(db_session)

    response = await async_client.get(f'/companies/{company_id}/metrics')

    assert response.status_code == 404
