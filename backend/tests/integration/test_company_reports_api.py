"""The company page and its report floor (ADR-0029, R-014..R-019).

``async_client`` is user 1; ``interview_reports_beta`` seeds the feature
row and enrols that user (admins have it as admins). Authors are seeded
straight into the tables (``company_reports_seed``). End to end: router,
use case, repository, Postgres.
"""

import re
from datetime import date
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import EventType, FlagReason
from app.domain.models import (
    ApplicationModel,
    CompanyModel,
    StageReportFlagModel,
    StageReportModel,
    TimelineEventModel,
)
from tests.base_db_setup import base_data
from tests.features_seed import (
    INTERVIEW_REPORTS_FEATURE_ID,
    enrol,
    seed_interview_reports_feature,
)
from tests.integration.company_reports_seed import (
    ADMIN_ID,
    COMPANY_ID,
    OTHER_IDS,
    SYSTEM_DESIGN_TOPIC,
    USER_ID,
    Report,
    Seeded,
    add_private_company,
    add_users,
    author,
    denied,
    offer,
)
from tests.integration.conftest import as_user

NOT_FOUND = {'detail': 'Not Found', 'code': 'GEN-1001'}
PROFILE = f'/companies/{COMPANY_ID}/profile'
REPORTS = f'/companies/{COMPANY_ID}/reports'
A, B, C = OTHER_IDS


def _flags(public_id: str) -> str:
    return f'/stage-reports/{public_id}/flags'


async def _three_authors(db_session: AsyncSession) -> list[Seeded]:
    """User 1 and two others, one technical report each."""
    await add_users(db_session, A, B)
    return [
        await author(db_session, USER_ID, Report(day=date(2026, 9, 3))),
        await author(db_session, A, Report(day=date(2026, 10, 7))),
        await author(db_session, B, Report(day=date(2026, 11, 12))),
    ]


def _texts(value: Any) -> list[str]:
    """Every string value in an answer, at any depth."""
    if isinstance(value, dict):
        return [text for item in value.values() for text in _texts(item)]
    if isinstance(value, list):
        return [text for item in value for text in _texts(item)]
    return [value] if isinstance(value, str) else []


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        found = {str(key) for key in value}
        for item in value.values():
            found |= _keys(item)
        return found
    if isinstance(value, list):
        found = set()
        for item in value:
            found |= _keys(item)
        return found
    return set()


async def _flag_as(
    client: AsyncClient, user_id: int, public_id: str, reason='abusive'
):
    async with as_user(user_id, f'u{user_id % 1000}'):
        return await client.post(_flags(public_id), json={'reason': reason})


# --- the gate (R-036, ADR-0018) --------------------------------------------------


async def _every_company_route(client: AsyncClient) -> list:
    """Each company route and its slash form, as user 1 asks them."""
    flag = {'reason': 'false'}
    return [
        await client.get(PROFILE),
        await client.get(f'{PROFILE}/'),
        await client.get(REPORTS),
        await client.get(f'{REPORTS}/'),
        await client.post(_flags('x' * 22), json=flag),
        await client.post(f'{_flags("x" * 22)}/', json=flag),
    ]


async def test_without_the_feature_every_company_route_is_unknown(
    async_client: AsyncClient, db_session: AsyncSession
):
    for response in await _every_company_route(async_client):
        assert (response.status_code, response.json()) == (404, NOT_FOUND)
    await seed_interview_reports_feature(db_session)
    # The row exists, user 1 is not on the list.
    for response in await _every_company_route(async_client):
        assert (response.status_code, response.json()) == (404, NOT_FOUND)


async def test_a_private_or_unknown_company_is_an_unknown_page(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    private = await add_private_company(db_session)
    for company_id in (private, 9_999_999):
        for path in ('profile', 'reports'):
            response = await async_client.get(f'/companies/{company_id}/{path}')
            assert (response.status_code, response.json()) == (404, NOT_FOUND)


# --- the floor (R-016) -----------------------------------------------------------


async def test_two_authors_send_no_content_no_count_no_summary(
    async_client: AsyncClient,
    admin_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
):
    """Below the floor, for an author too, and for an admin."""
    await add_users(db_session, A)
    await author(db_session, USER_ID)
    await author(db_session, A)
    # Both clients share one user override: say who asks.
    for user_id, is_admin in ((USER_ID, False), (A, False), (ADMIN_ID, True)):
        if user_id == A:
            await enrol(db_session, A, INTERVIEW_REPORTS_FEATURE_ID)
        async with as_user(user_id, f'u{user_id % 1000}', is_admin=is_admin):
            profile = (await async_client.get(PROFILE)).json()
            listed = (await admin_client.get(REPORTS)).json()
        assert profile == {
            'id': str(COMPANY_ID),
            'name': 'Acme Corp',
            'url': 'https://www.linkedin.com/company/acme',
            'enough_reports': False,
            # The floor itself, the rule the page states: not a count.
            'min_authors': 3,
        }
        assert listed == {'enough_reports': False, 'items': []}


async def test_one_author_with_many_reports_stays_below(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await add_users(db_session, A)
    await author(db_session, USER_ID, *[Report() for _ in range(6)])
    await author(db_session, A)
    assert (await async_client.get(PROFILE)).json()['enough_reports'] is False


async def test_a_third_author_shows_every_visible_report_at_once(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await add_users(db_session, A, B)
    await author(db_session, USER_ID)
    await author(db_session, A, Report(), offer())
    assert (await async_client.get(PROFILE)).json()['enough_reports'] is False
    await author(db_session, B, denied())

    profile = (await async_client.get(PROFILE)).json()
    assert profile['enough_reports'] is True
    assert profile['min_authors'] == 3
    assert profile['report_count'] == 4
    listed = (await async_client.get(REPORTS)).json()
    assert listed['enough_reports'] is True
    assert listed['total'] == 4
    assert len(listed['items']) == 4


@pytest.mark.parametrize(
    'gone', [{'skipped': True}, {'hidden': True}, {'removed': True}]
)
async def test_skipped_hidden_and_removed_reports_do_not_count(
    async_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
    gone,
):
    await add_users(db_session, A, B)
    await author(db_session, USER_ID)
    await author(db_session, A)
    await author(db_session, B, Report(**gone))
    assert (await async_client.get(PROFILE)).json()['enough_reports'] is False


async def test_a_report_whose_event_changed_type_does_not_count(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    """A user without the feature turned the interview into an offer: the
    interview report it kept describes a stage that is no longer there."""
    await add_users(db_session, A, B)
    await author(db_session, USER_ID)
    await author(db_session, A)
    await author(
        db_session,
        B,
        Report(event_type=EventType.OFFER, kind='interview', topics=()),
    )
    assert (await async_client.get(PROFILE)).json()['enough_reports'] is False


async def test_drafts_and_reports_without_a_company_do_not_count(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await add_users(db_session, A, B)
    await author(db_session, USER_ID)
    await author(db_session, A)
    await author(db_session, B, company_id=None)
    await author(db_session, B, is_draft=True)
    assert (await async_client.get(PROFILE)).json()['enough_reports'] is False


async def test_a_report_without_a_company_counts_once_it_gets_one(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    """PRD 0024 edge case: the report is kept while the application has
    no company, and counts once it names a public one."""
    await add_users(db_session, A, B)
    await author(db_session, USER_ID)
    await author(db_session, A)
    later = await author(db_session, B, company_id=None)
    assert (await async_client.get(PROFILE)).json()['enough_reports'] is False
    await db_session.execute(
        update(ApplicationModel)
        .where(ApplicationModel.id == later.app_id)
        .values(company_id=COMPANY_ID)
    )
    await db_session.commit()
    profile = (await async_client.get(PROFILE)).json()
    assert (profile['enough_reports'], profile['report_count']) == (True, 3)
    listed = (await async_client.get(REPORTS)).json()
    assert later.public_ids[0] in {i['public_id'] for i in listed['items']}


async def test_reports_at_a_private_company_show_once_it_is_public(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    """PRD 0024 edge case: the reports are kept; no page while private."""
    private = await add_private_company(db_session)
    await add_users(db_session, A, B)
    for user_id in (USER_ID, A, B):
        await author(db_session, user_id, company_id=private)
    profile = f'/companies/{private}/profile'
    assert (await async_client.get(profile)).status_code == 404
    await db_session.execute(
        update(CompanyModel)
        .where(CompanyModel.id == private)
        .values(is_public=True)
    )
    await db_session.commit()
    assert (await async_client.get(profile)).json()['enough_reports'] is True


# --- what a report shows (R-016, permissions) --------------------------------------


async def test_answers_carry_no_author_no_ids_no_role_no_date(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    seeded = await _three_authors(db_session)
    profile = await async_client.get(PROFILE)
    listed = await async_client.get(REPORTS)
    texts = profile.text + listed.text
    forbidden = {
        'user_id',
        'author',
        'username',
        'email',
        'application_id',
        'timeline_event_id',
        'event_id',
        'event_date',
        'role',
        'created_at',
        'updated_at',
        'date',
    }
    assert not forbidden & _keys(profile.json())
    assert not forbidden & _keys(listed.json())
    # User 1's id is the company's too (both 1): it is looked for by its
    # name and email instead; the other authors by all three.
    numbers = {str(A), str(B)}
    for item in seeded:
        numbers |= {str(item.app_id)}
        numbers |= {str(i) for i in item.event_ids + item.report_ids}
    for number in numbers:
        assert number not in texts
    user = base_data()['user']
    words = {user.username, user.email}
    # ``add_users`` names them ``author<n>``, ``author<n>@user.com``.
    words |= {f'author{n % 1000}' for n in (A, B)}
    words |= {'@user.com'}
    for word in words:
        assert word not in texts
    assert 'secret team' not in texts
    # No exact day anywhere: every text of both answers is scanned.
    for text in _texts(profile.json()) + _texts(listed.json()):
        assert not re.search(r'\d{4}-\d{2}-\d{2}', text), text
    items = listed.json()['items']
    assert {item['month'] for item in items} == {
        '2026-09',
        '2026-10',
        '2026-11',
    }
    for item in items:
        assert re.fullmatch(r'\d{4}-\d{2}', item['month'])
        assert re.fullmatch(r'[A-Za-z0-9_-]{22}', item['public_id'])
        assert set(item) == {
            'public_id',
            'kind',
            'stage_type',
            'stage_type_name_en',
            'stage_type_name_pt_br',
            'stage_name',
            'topics',
            'difficulty',
            'notes',
            'how',
            'feedback',
            'negotiation',
            'month',
        }


async def test_the_users_own_report_shows_unmarked(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    seeded = await _three_authors(db_session)
    items = (await async_client.get(REPORTS)).json()['items']
    mine = next(i for i in items if i['public_id'] == seeded[0].public_ids[0])
    others = next(i for i in items if i['public_id'] == seeded[1].public_ids[0])
    assert set(mine) == set(others)


async def test_the_summary_and_the_list(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await add_users(db_session, A, B)
    own = await author(
        db_session,
        USER_ID,
        Report(stage='screening', difficulty=2, topics=(('Salary', None),)),
        Report(difficulty=4, day=date(2026, 11, 20)),
    )
    await author(
        db_session,
        A,
        Report(
            difficulty=3,
            # A pt-BR user picked the same suggestion; another typed SQL.
            topics=(
                ('Design de sistemas', SYSTEM_DESIGN_TOPIC),
                ('sql', None),
            ),
        ),
        denied(day=date(2026, 10, 1)),
        Report(
            stage='other',
            stage_name='Panel',
            difficulty=5,
            topics=(('SQL', None),),
        ),
    )
    await author(
        db_session, B, offer(), denied(how='no_answer', feedback='none')
    )

    profile = (await async_client.get(PROFILE)).json()
    assert profile['report_count'] == 7
    summary = profile['summary']
    assert summary['stages'] == [
        {
            'stage_type': 'screening',
            'name_en': 'Screening',
            'name_pt_br': 'Triagem',
            'avg_difficulty': 2.0,
            'reports': 1,
        },
        {
            'stage_type': 'technical',
            'name_en': 'Technical',
            'name_pt_br': 'Técnica',
            'avg_difficulty': 3.5,
            'reports': 2,
        },
        {
            'stage_type': 'other',
            'name_en': 'Other',
            'name_pt_br': 'Outro',
            'avg_difficulty': 5.0,
            'reports': 1,
        },
    ]
    topics = {t['label'].casefold(): t for t in summary['top_topics']}
    design = next(
        t for t in summary['top_topics'] if t['label_en'] == 'System design'
    )
    assert (design['count'], design['label_pt_br']) == (2, 'Design de sistemas')
    assert topics['sql']['count'] == 2
    assert topics['salary']['count'] == 1
    assert summary['outcomes'] == {
        'denied_how': {'email': 1, 'no_answer': 1},
        'feedback': {'specific': 1, 'none': 1},
        'offer_how': {'call': 1},
    }

    first = (await async_client.get(REPORTS)).json()
    assert first['total'] == 7
    assert len(first['items']) == 4
    rest = (await async_client.get(REPORTS, params={'offset': 4})).json()
    assert len(rest['items']) == 3
    # Newest first across both pages: the 2026-11-20 stage leads, and no
    # month comes after an older one.
    months = [item['month'] for item in first['items'] + rest['items']]
    assert months == sorted(months, reverse=True)
    assert months[-1] == '2026-10'
    assert first['items'][0]['public_id'] == own.public_ids[1]
    assert {i['public_id'] for i in first['items']}.isdisjoint({
        i['public_id'] for i in rest['items']
    })

    other = (await async_client.get(REPORTS, params={'stage': 'other'})).json()[
        'items'
    ]
    assert [(i['stage_type'], i['stage_name']) for i in other] == [
        ('other', 'Panel')
    ]
    outcomes = (
        await async_client.get(REPORTS, params={'stage': 'outcomes'})
    ).json()
    assert outcomes['total'] == 3
    assert {i['kind'] for i in outcomes['items']} == {'offer', 'denied'}
    empty = (await async_client.get(REPORTS, params={'stage': 'final'})).json()
    assert empty == {'enough_reports': True, 'items': [], 'total': 0}


@pytest.mark.parametrize(
    'params',
    [{'limit': 0}, {'limit': 21}, {'offset': -1}, {'stage': 'Not a key'}],
)
async def test_bad_paging_or_stage_is_a_validation_error(
    async_client: AsyncClient, interview_reports_beta, params
):
    response = await async_client.get(REPORTS, params=params)
    assert (response.status_code, response.json()['code']) == (
        422,
        'GEN-1003',
    )


# --- flags (R-018, R-019) -----------------------------------------------------------


async def test_a_flag_hides_the_report_for_its_flagger_only(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    seeded = await _three_authors(db_session)
    await enrol(db_session, A, INTERVIEW_REPORTS_FEATURE_ID)
    target = seeded[1].public_ids[0]
    response = await async_client.post(
        _flags(target), json={'reason': 'identifies', 'details': 'A name.'}
    )
    assert (response.status_code, response.content) == (204, b'')
    # A repeat is the same 204 and stores nothing new.
    again = await async_client.post(_flags(target), json={'reason': 'other'})
    assert again.status_code == 204

    mine = (await async_client.get(REPORTS)).json()
    assert target not in {i['public_id'] for i in mine['items']}
    assert mine['total'] == 2
    # The count and the floor never lose it.
    profile = (await async_client.get(PROFILE)).json()
    assert (profile['enough_reports'], profile['report_count']) == (True, 3)
    async with as_user(A, 'author'):
        theirs = (await async_client.get(REPORTS)).json()
    assert target in {i['public_id'] for i in theirs['items']}

    flags = (await db_session.scalars(select(StageReportFlagModel))).all()
    assert [(f.user_id, f.reason, f.details) for f in flags] == [
        (USER_ID, 'identifies', 'A name.')
    ]


async def test_three_users_hide_a_report_for_everyone_and_the_floor_drops(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    """R-019, and the edge case: a hidden report can put the company back
    below the floor."""
    await add_users(db_session, A, B, C)
    for user_id in (A, B, C):
        await enrol(db_session, user_id, INTERVIEW_REPORTS_FEATURE_ID)
    seeded = await _three_authors_with(db_session)
    target = seeded[2].public_ids[0]
    for user_id in (USER_ID, A):
        assert (await _flag_as(async_client, user_id, target)).status_code == (
            204
        )
    assert (await async_client.get(PROFILE)).json()['enough_reports'] is True
    assert (await _flag_as(async_client, C, target)).status_code == 204

    db_session.expire_all()
    stored = await db_session.scalar(
        select(StageReportModel).where(StageReportModel.public_id == target)
    )
    assert stored is not None
    assert stored.hidden_at is not None
    assert (await async_client.get(PROFILE)).json() == {
        'id': str(COMPANY_ID),
        'name': 'Acme Corp',
        'url': 'https://www.linkedin.com/company/acme',
        'enough_reports': False,
        'min_authors': 3,
    }
    # Now nobody sees it: a new flag is 404.
    response = await _flag_as(async_client, B, target)
    assert (response.status_code, response.json()['code']) == (
        404,
        'EVT-1018',
    )


async def _three_authors_with(db_session: AsyncSession) -> list[Seeded]:
    return [
        await author(db_session, USER_ID),
        await author(db_session, A),
        await author(db_session, B),
    ]


async def test_flagging_a_report_nobody_can_see_is_not_found(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await add_users(db_session, A)
    seeded = await author(db_session, A)
    below = await async_client.post(
        _flags(seeded.public_ids[0]), json={'reason': 'false'}
    )
    unknown = await async_client.post(
        _flags('n' * 22), json={'reason': 'false'}
    )
    for response in (below, unknown):
        assert response.status_code == 404
        assert response.json() == {
            'detail': 'Report not found',
            'code': 'EVT-1018',
        }


@pytest.mark.parametrize('reason', list(FlagReason))
async def test_each_reason_is_taken_with_500_characters_of_details(
    async_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
    reason,
):
    seeded = await _three_authors(db_session)
    response = await async_client.post(
        _flags(seeded[1].public_ids[0]),
        json={'reason': reason.value, 'details': 'x' * 500},
    )
    assert (response.status_code, response.content) == (204, b'')
    flags = (await db_session.scalars(select(StageReportFlagModel))).all()
    assert [(f.reason, len(f.details or '')) for f in flags] == [
        (reason.value, 500)
    ]


@pytest.mark.parametrize(
    'body',
    [
        {'reason': 'boring'},
        {},
        {'reason': 'other', 'details': 'x' * 501},
        {'reason': 'other', 'user_id': 1},
    ],
)
async def test_a_bad_flag_is_a_validation_error(
    async_client: AsyncClient, interview_reports_beta, body
):
    response = await async_client.post(_flags('n' * 22), json=body)
    assert (response.status_code, response.json()['code']) == (
        422,
        'GEN-1003',
    )


async def test_the_flag_answer_never_says_who_wrote_it(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    """Flagging one's own report is the same 204: the page never says
    which reports are the caller's."""
    seeded = await _three_authors(db_session)
    own = await async_client.post(
        _flags(seeded[0].public_ids[0]), json={'reason': 'other'}
    )
    other = await async_client.post(
        _flags(seeded[1].public_ids[0]), json={'reason': 'other'}
    )
    assert (own.status_code, own.content) == (other.status_code, other.content)


async def test_a_kind_change_takes_a_flagged_report_and_its_flags(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    """Its author turns the interview into a denial through the edit: the
    interview report, flagged twice and still counted, is deleted with its
    flags (the stage is asked anew), and the company drops below the
    floor."""
    seeded = await _three_authors(db_session)
    await add_users(db_session, C)
    for user_id in (A, C):
        await enrol(db_session, user_id, INTERVIEW_REPORTS_FEATURE_ID)
    own = seeded[0]
    for user_id in (A, C):
        flagged = await _flag_as(async_client, user_id, own.public_ids[0])
        assert flagged.status_code == 204
    profile = (await async_client.get(PROFILE)).json()
    assert (profile['enough_reports'], profile['report_count']) == (True, 3)

    edited = await async_client.put(
        f'/applications/{own.app_id}/timeline/{own.event_ids[0]}',
        json={'event_type': 'denied', 'event_date': '2026-09-03'},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()['report_status'] == 'pending'
    db_session.expire_all()
    gone = await db_session.scalar(
        select(StageReportModel).where(
            StageReportModel.public_id == own.public_ids[0]
        )
    )
    assert gone is None
    assert (await db_session.scalars(select(StageReportFlagModel))).all() == []
    profile = (await async_client.get(PROFILE)).json()
    assert profile['enough_reports'] is False
    assert 'report_count' not in profile


async def test_deleting_the_event_takes_the_report_and_its_flags(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    seeded = await _three_authors(db_session)
    await async_client.post(
        _flags(seeded[1].public_ids[0]), json={'reason': 'other'}
    )
    await db_session.execute(
        delete(TimelineEventModel).where(
            TimelineEventModel.id == seeded[1].event_ids[0]
        )
    )
    await db_session.commit()
    assert (await db_session.scalars(select(StageReportFlagModel))).all() == []
    assert (await async_client.get(PROFILE)).json()['enough_reports'] is False
