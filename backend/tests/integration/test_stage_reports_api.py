"""Stage reports on the web routes (ADR-0029, R-001..R-013, R-036).

``async_client`` is user 1; ``interview_reports_beta`` seeds the feature
row and enrols that user. End to end: router, use case, repository,
Postgres.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application.dto.application import FinalizeOutcomeDTO
from app.application.dto.stage_report import (
    PendingAnswerDTO,
    ReportInputDTO,
    ReportRequestDTO,
)
from app.application.dto.timeline_event import (
    CreateTimelineEventDTO,
    UpdateTimelineEventDTO,
)
from app.application.use_cases.applications.finalize_application import (
    FinalizeApplicationWithOutcomeUseCase,
)
from app.application.use_cases.applications.read_model import (
    ApplicationReadModel,
)
from app.application.use_cases.stage_reports.put_report import (
    PutStageReportUseCase,
)
from app.application.use_cases.timeline_events.create import (
    CreateTimelineEventUseCase,
)
from app.application.use_cases.timeline_events.update import (
    UpdateTimelineEventUseCase,
)
from app.core.enums import DeniedReason, EventType, ReportStatus
from app.core.error_codes import ErrorCode
from app.core.exceptions import ResourceNotFound
from app.domain.models import (
    CycleModel,
    InterviewTypeModel,
    ReportStageTypeModel,
    StageReportModel,
    StageReportTopicModel,
    TimelineEventModel,
)
from app.domain.repositories.application_repository import (
    ApplicationRepository,
)
from app.domain.repositories.stage_report_repository import (
    ReportContent,
    StageReportRepository,
)
from app.domain.repositories.timeline_event_repository import (
    TimelineEventRepository,
)
from tests.features_seed import seed_interview_reports_feature
from tests.integration import timeline_seed as ts
from tests.interview_types_seed import SEED_STAGE_TYPES

BASE = '/applications/1/timeline'
NOT_FOUND = {'detail': 'Not Found', 'code': 'GEN-1001'}

INTERVIEW_REPORT = {
    'topics': ['System design', '  SQL ', 'sql', 'Kafka'],
    'difficulty': 4,
    'notes': 'They care about trade-offs.',
}
OFFER_REPORT = {
    'how': 'call',
    'negotiation': 'some',
    'difficulty': 3,
    'notes': 'Two weeks from final to offer.',
}
DENIED_REPORT = {
    'how': 'email',
    'feedback': 'generic',
    'difficulty': 2,
    'notes': 'A form email.',
}


def _report_url(event_id: int, app_id: int = ts.APP_ID) -> str:
    return f'/applications/{app_id}/timeline/{event_id}/report'


async def _seed(db_session: AsyncSession, *events, **app_fields) -> None:
    await ts.seed(
        db_session, *ts.catalog(), ts.application(**app_fields), *events
    )


async def _event(db_session: AsyncSession, event_id: int):
    db_session.expire_all()
    return await db_session.get(TimelineEventModel, event_id)


async def _reports(db_session: AsyncSession) -> list[StageReportModel]:
    db_session.expire_all()
    rows = await db_session.scalars(select(StageReportModel))
    return list(rows.all())


# --- the gate (R-036, ADR-0018) ------------------------------------------------


async def test_without_the_feature_row_every_report_route_is_unknown(
    async_client: AsyncClient, db_session: AsyncSession
):
    await _seed(db_session, ts.event(10))
    stages = await async_client.get('/report-stage-types')
    report = await async_client.put(_report_url(10), json={'skipped': True})
    assert (stages.status_code, stages.json()) == (404, NOT_FOUND)
    assert (report.status_code, report.json()) == (404, NOT_FOUND)


async def test_a_user_off_the_beta_list_gets_the_unknown_route(
    async_client: AsyncClient, db_session: AsyncSession
):
    await seed_interview_reports_feature(db_session)
    await _seed(db_session, ts.event(10))
    answer = await async_client.put(_report_url(10), json={'skipped': True})
    slash = await async_client.get('/report-stage-types/')
    assert (answer.status_code, answer.json()) == (404, NOT_FOUND)
    assert (slash.status_code, slash.json()) == (404, NOT_FOUND)


async def test_an_admin_has_the_feature_like_any_user(
    admin_client: AsyncClient, db_session: AsyncSession
):
    await seed_interview_reports_feature(db_session)
    answer = await admin_client.get('/report-stage-types')
    assert answer.status_code == 200


# --- GET /report-stage-types -----------------------------------------------------


async def test_stage_types_are_the_active_rows_other_last_with_topics(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await db_session.execute(
        update(ReportStageTypeModel)
        .where(ReportStageTypeModel.key == 'cultural')
        .values(archived_at=datetime.now(UTC))
    )
    # Other sorts first by its own order: it is still listed last.
    await db_session.execute(
        update(ReportStageTypeModel)
        .where(ReportStageTypeModel.key == 'other')
        .values(sort_order=0)
    )
    await db_session.commit()
    answer = await async_client.get('/report-stage-types')
    assert answer.status_code == 200
    keys = [row['key'] for row in answer.json()]
    assert 'cultural' not in keys
    assert keys[-1] == 'other'
    assert keys[0] == 'screening'
    technical = next(r for r in answer.json() if r['key'] == 'technical')
    assert set(technical) == {
        'key',
        'name_en',
        'name_pt_br',
        'is_system',
        'topics',
    }
    seeded = next(row for row in SEED_STAGE_TYPES if row[0] == 'technical')
    assert technical['topics'] == [
        {'label_en': label_en, 'label_pt_br': label_pt_br}
        for label_en, label_pt_br in seeded[4]
    ]
    assert answer.json()[-1]['is_system'] is True


# --- PUT …/report: each kind -----------------------------------------------------


async def test_an_interview_report_prefills_its_stage_and_matches_topics(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=True)
    )
    answer = await async_client.put(_report_url(10), json=INTERVIEW_REPORT)
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body['kind'] == 'interview'
    assert body['skipped'] is False
    assert body['stage_type'] == 'technical'
    assert body['stage_name'] is None
    # Trimmed, the case-insensitive repeat dropped, order kept.
    assert body['topics'] == ['System design', 'SQL', 'Kafka']
    assert (body['difficulty'], body['notes']) == (4, INTERVIEW_REPORT['notes'])
    assert (body['how'], body['feedback'], body['negotiation']) == (
        None,
        None,
        None,
    )
    assert len(body['public_id']) == 22
    db_session.expire_all()
    topics = list(
        (
            await db_session.scalars(
                select(StageReportTopicModel).order_by(
                    StageReportTopicModel.position
                )
            )
        ).all()
    )
    # A suggestion is matched by its label; a typed topic is not.
    assert topics[0].report_stage_topic_id is not None
    assert topics[2].report_stage_topic_id is None


async def test_an_offer_and_a_denied_report(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(
        db_session,
        ts.event(
            10,
            event_type=EventType.OFFER,
            occurred=True,
            **ts.offer_salary('1000'),
        ),
        ts.event(11, event_type=EventType.DENIED, occurred=True),
    )
    offer = await async_client.put(_report_url(10), json=OFFER_REPORT)
    denied = await async_client.put(_report_url(11), json=DENIED_REPORT)
    assert offer.status_code == 200, offer.text
    assert offer.json()['kind'] == 'offer'
    assert offer.json()['negotiation'] == 'some'
    assert offer.json()['stage_type'] is None
    assert offer.json()['topics'] == []
    assert denied.status_code == 200, denied.text
    assert (denied.json()['how'], denied.json()['feedback']) == (
        'email',
        'generic',
    )
    # A report never holds a salary (R-011).
    assert 'salary' not in str(offer.json())


async def test_skip_answers_the_stage_and_carries_nothing(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(db_session, ts.event(10, occurred=False))
    answer = await async_client.put(_report_url(10), json={'skipped': True})
    assert answer.status_code == 200
    assert answer.json()['skipped'] is True
    assert answer.json()['difficulty'] is None
    # A skip does not say the stage happened.
    event = await _event(db_session, 10)
    assert event is not None
    assert event.occurred is False
    listed = await async_client.get(BASE)
    assert listed.json()[0]['report_status'] == 'skipped'


async def test_a_report_on_a_stage_logged_not_yet_says_it_happened(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=False)
    )
    answer = await async_client.put(_report_url(10), json=INTERVIEW_REPORT)
    assert answer.status_code == 200
    event = await _event(db_session, 10)
    assert event is not None
    assert event.occurred is True


async def test_replacing_a_report_keeps_its_public_id(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(db_session, ts.event(10, occurred=True))
    first = await async_client.put(_report_url(10), json={'skipped': True})
    second = await async_client.put(
        _report_url(10),
        json={**INTERVIEW_REPORT, 'stage_type': 'final'},
    )
    assert second.status_code == 200, second.text
    assert second.json()['public_id'] == first.json()['public_id']
    assert second.json()['stage_type'] == 'final'
    assert len(await _reports(db_session)) == 1


async def test_reports_work_on_closed_and_archived_applications(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        CycleModel(id=900, user_id=ts.USER_ID, name='Past'),
        ts.application(finalized_at=datetime.now(UTC)),
        ts.application(id=2, cycle_id=900),
        ts.event(10, occurred=True),
        ts.event(20, application_id=2, occurred=True),
    )
    closed = await async_client.put(
        _report_url(10), json={**INTERVIEW_REPORT, 'stage_type': 'final'}
    )
    archived = await async_client.put(
        _report_url(20, app_id=2), json={'skipped': True}
    )
    assert closed.status_code == 200, closed.text
    assert archived.status_code == 200, archived.text
    rows = {row.timeline_event_id: row for row in await _reports(db_session)}
    assert (rows[10].skipped, rows[10].difficulty) == (False, 4)
    assert rows[20].skipped is True

    # Changed on both: the closed one's report, the archived one's skip.
    changed = await async_client.put(
        _report_url(10),
        json={**INTERVIEW_REPORT, 'stage_type': 'final', 'difficulty': 2},
    )
    reported = await async_client.put(
        _report_url(20, app_id=2),
        json={**INTERVIEW_REPORT, 'stage_type': 'final'},
    )
    assert changed.status_code == 200, changed.text
    assert reported.status_code == 200, reported.text
    assert changed.json()['public_id'] == closed.json()['public_id']
    rows = {row.timeline_event_id: row for row in await _reports(db_session)}
    assert rows[10].difficulty == 2
    assert (rows[20].skipped, rows[20].notes) == (
        False,
        INTERVIEW_REPORT['notes'],
    )


async def test_another_users_event_is_not_found(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await ts.seed(
        db_session,
        *ts.catalog(),
        ts.application(id=2, user_id=ts.OTHER_USER_ID),
        ts.event(20, application_id=2, user_id=ts.OTHER_USER_ID),
    )
    answer = await async_client.put(
        _report_url(20, app_id=2), json={'skipped': True}
    )
    assert answer.status_code == 404
    assert answer.json()['code'] == 'EVT-1001'
    assert await _reports(db_session) == []


async def test_deleting_the_event_deletes_its_report(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(db_session, ts.event(10, occurred=True))
    await async_client.put(_report_url(10), json=INTERVIEW_REPORT)
    deleted = await async_client.delete(f'{BASE}/10')
    assert deleted.status_code == 204
    assert await _reports(db_session) == []
    db_session.expire_all()
    assert (
        list((await db_session.scalars(select(StageReportTopicModel))).all())
        == []
    )


# --- PUT …/report: refusals ------------------------------------------------------


async def test_unknown_prefills_other_which_needs_a_stage_name(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(db_session, ts.event(10, occurred=True))
    refused = await async_client.put(_report_url(10), json=INTERVIEW_REPORT)
    assert refused.status_code == 422
    assert refused.json()['code'] == 'EVT-1013'
    named = await async_client.put(
        _report_url(10), json={**INTERVIEW_REPORT, 'stage_name': 'Group'}
    )
    assert named.status_code == 200
    assert (named.json()['stage_type'], named.json()['stage_name']) == (
        'other',
        'Group',
    )
    # The user may pick another stage instead.
    picked = await async_client.put(
        _report_url(10), json={**INTERVIEW_REPORT, 'stage_type': 'technical'}
    )
    assert picked.json()['stage_name'] is None


@pytest.mark.parametrize(
    ('body', 'field'),
    [
        ({**INTERVIEW_REPORT, 'topics': []}, 'topics'),
        ({**INTERVIEW_REPORT, 'topics': [f't{n}' for n in range(9)]}, 'topics'),
        ({**INTERVIEW_REPORT, 'topics': ['x' * 41]}, 'topics'),
        ({**INTERVIEW_REPORT, 'difficulty': 0}, 'difficulty'),
        ({**INTERVIEW_REPORT, 'difficulty': 6}, 'difficulty'),
        ({**INTERVIEW_REPORT, 'difficulty': None}, 'difficulty'),
        ({**INTERVIEW_REPORT, 'notes': '   '}, 'notes'),
        ({**INTERVIEW_REPORT, 'notes': 'n' * 1001}, 'notes'),
        ({**INTERVIEW_REPORT, 'how': 'call'}, 'how'),
        ({'skipped': True, 'notes': 'x'}, 'notes'),
        (
            {
                **INTERVIEW_REPORT,
                'stage_type': 'other',
                'stage_name': 'n' * 41,
            },
            'stage_name',
        ),
    ],
)
async def test_an_incomplete_interview_report_names_its_field(
    async_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
    body,
    field,
):
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=True)
    )
    answer = await async_client.put(_report_url(10), json=body)
    assert answer.status_code == 422
    assert answer.json()['code'] == 'EVT-1016'
    assert answer.json()['params'] == {'field': field}
    assert await _reports(db_session) == []


@pytest.mark.parametrize(
    ('body', 'field'),
    [
        ({**OFFER_REPORT, 'how': 'in_interview'}, 'how'),
        ({**OFFER_REPORT, 'negotiation': None}, 'negotiation'),
        ({**OFFER_REPORT, 'feedback': 'none'}, 'feedback'),
        ({**OFFER_REPORT, 'topics': ['SQL']}, 'topics'),
    ],
)
async def test_an_offer_report_takes_only_its_own_fields(
    async_client: AsyncClient,
    db_session: AsyncSession,
    interview_reports_beta,
    body,
    field,
):
    await _seed(
        db_session,
        ts.event(
            10,
            event_type=EventType.OFFER,
            occurred=True,
            **ts.offer_salary('1000'),
        ),
    )
    answer = await async_client.put(_report_url(10), json=body)
    assert answer.status_code == 422
    assert answer.json()['params'] == {'field': field}


async def test_an_archived_or_unknown_stage_type_is_refused(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(db_session, ts.event(10, occurred=True))
    await db_session.execute(
        update(ReportStageTypeModel)
        .where(ReportStageTypeModel.key == 'cultural')
        .values(archived_at=datetime.now(UTC))
    )
    await db_session.commit()
    for key in ('cultural', 'nope'):
        answer = await async_client.put(
            _report_url(10), json={**INTERVIEW_REPORT, 'stage_type': key}
        )
        assert answer.status_code == 422
        assert answer.json()['code'] == 'EVT-1014'
        assert answer.json()['params'] == {'key': key}


async def test_an_archived_stage_stays_on_the_reports_that_hold_it(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(db_session, ts.event(10, occurred=True))
    await async_client.put(
        _report_url(10), json={**INTERVIEW_REPORT, 'stage_type': 'cultural'}
    )
    await db_session.execute(
        update(ReportStageTypeModel)
        .where(ReportStageTypeModel.key == 'cultural')
        .values(archived_at=datetime.now(UTC))
    )
    await db_session.commit()
    listed = await async_client.get(BASE)
    report = listed.json()[0]['report']
    assert report['stage_type'] == 'cultural'
    # Named on the user's own report: the web lists active stages only.
    cultural = next(row for row in SEED_STAGE_TYPES if row[0] == 'cultural')
    assert (report['stage_type_name_en'], report['stage_type_name_pt_br']) == (
        cultural[1],
        cultural[2],
    )
    # Changing that report keeps the stage it already holds.
    kept = await async_client.put(
        _report_url(10),
        json={**INTERVIEW_REPORT, 'stage_type': 'cultural', 'difficulty': 1},
    )
    assert kept.status_code == 200, kept.text
    assert kept.json()['stage_type_name_en'] == cultural[1]


async def test_remapping_an_interview_type_keeps_shared_reports_stage(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    """R-012: the report keeps its own copy; new reports pre-fill the new
    stage."""
    await _seed(
        db_session,
        ts.event(10, interview_type='technical', occurred=True),
        ts.event(
            11,
            interview_type='technical',
            occurred=True,
            event_date=date(2025, 12, 6),
        ),
    )
    first = await async_client.put(_report_url(10), json=INTERVIEW_REPORT)
    final_id = await db_session.scalar(
        select(ReportStageTypeModel.id).where(
            ReportStageTypeModel.key == 'final'
        )
    )
    await db_session.execute(
        update(InterviewTypeModel)
        .where(InterviewTypeModel.key == 'technical')
        .values(report_stage_type_id=final_id)
    )
    await db_session.commit()
    second = await async_client.put(_report_url(11), json=INTERVIEW_REPORT)
    listed = {e['id']: e for e in (await async_client.get(BASE)).json()}
    assert first.json()['stage_type'] == 'technical'
    assert listed['10']['report']['stage_type'] == 'technical'
    assert second.json()['stage_type'] == 'final'
    # Changed later with no stage sent, it keeps its own (edge case 23).
    changed = await async_client.put(
        _report_url(10), json={**INTERVIEW_REPORT, 'difficulty': 1}
    )
    assert changed.status_code == 200, changed.text
    assert (changed.json()['stage_type'], changed.json()['difficulty']) == (
        'technical',
        1,
    )


async def test_changing_an_other_report_keeps_its_stage_name(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(db_session, ts.event(10, occurred=True))
    named = await async_client.put(
        _report_url(10), json={**INTERVIEW_REPORT, 'stage_name': 'Panel'}
    )
    assert named.json()['stage_type'] == 'other'
    changed = await async_client.put(
        _report_url(10), json={**INTERVIEW_REPORT, 'difficulty': 5}
    )
    assert changed.status_code == 200, changed.text
    assert (changed.json()['stage_type'], changed.json()['stage_name']) == (
        'other',
        'Panel',
    )


async def test_an_answer_finds_the_row_another_answer_committed_first(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """Another first answer committed its row before this one took the
    event's lock: this one finds that row under the lock and replaces it
    in place, its ``public_id`` kept. One row, never a second insert on
    the unique event index (a 500)."""
    await _seed(db_session, ts.event(10, occurred=True))
    db_session.add(
        StageReportModel(
            timeline_event_id=10,
            user_id=ts.USER_ID,
            public_id='w' * 22,
            kind='interview',
            skipped=True,
        )
    )
    await db_session.commit()
    maker = async_sessionmaker(bind=async_engine, expire_on_commit=False)
    async with maker() as session:
        repo = StageReportRepository(session)
        content = ReportContent(
            kind='interview',
            skipped=False,
            report_stage_type_id=await session.scalar(
                select(ReportStageTypeModel.id).where(
                    ReportStageTypeModel.key == 'final'
                )
            ),
            stage_name=None,
            topics=(('SQL', None),),
            difficulty=3,
            notes='Later answer.',
            how=None,
            feedback=None,
            negotiation=None,
        )
        saved = await repo.save(10, ts.USER_ID, content)
        await repo.commit()
        assert saved is not None
        assert saved.public_id == 'w' * 22
    rows = await _reports(db_session)
    assert len(rows) == 1
    assert (rows[0].skipped, rows[0].notes) == (False, 'Later answer.')


async def test_a_save_keeps_the_callers_unflushed_change_to_the_event(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """``save`` reads the event afresh under its lock. A change the caller
    made to that event on the same session and has not flushed yet (the
    session does not autoflush) is written first and read back, never
    thrown away by the fresh read."""
    await _seed(db_session, ts.event(10, occurred=True))
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    async with maker() as session:
        event = await session.get(TimelineEventModel, 10)
        assert event is not None
        event.observation = 'Changed before the report.'
        repo = StageReportRepository(session)
        saved = await repo.save(
            10,
            ts.USER_ID,
            ReportContent(
                kind='interview',
                skipped=True,
                report_stage_type_id=None,
                stage_name=None,
                topics=(),
                difficulty=None,
                notes=None,
                how=None,
                feedback=None,
                negotiation=None,
            ),
        )
        assert saved is not None
        assert event.observation == 'Changed before the report.'
        await repo.commit()
    stored = await _event(db_session, 10)
    assert stored is not None
    assert stored.observation == 'Changed before the report.'
    rows = await _reports(db_session)
    assert [row.skipped for row in rows] == [True]


async def _until_one_waits_on_a_lock(async_engine) -> None:
    """Return once a session of this database waits on a lock. One
    connection per look: within a transaction ``pg_stat_activity`` is a
    snapshot taken at its first read, and never shows a later wait."""
    for _ in range(200):
        async with async_engine.connect() as conn:
            waiting = await conn.scalar(
                text(
                    'SELECT count(*) FROM pg_stat_activity WHERE '
                    "wait_event_type = 'Lock' "
                    'AND datname = current_database()'
                )
            )
        if waiting:
            return
        await asyncio.sleep(0.025)
    raise AssertionError('no session ever waited on a lock')


@asynccontextmanager
async def _waiting_on_a_lock(
    async_engine, task: asyncio.Task
) -> AsyncIterator[None]:
    """Enter once a session of this database waits on a lock while ``task``
    still runs. ``task`` ending first fails the test with what it ended
    with (a refusal that came before any lock), never with "no session
    ever waited". However the block ends, ``task`` is done when it is
    left: cancelled and awaited if it still runs, so it never outlives the
    test."""
    poller = asyncio.create_task(_until_one_waits_on_a_lock(async_engine))
    try:
        done, _ = await asyncio.wait(
            {task, poller}, return_when=asyncio.FIRST_COMPLETED
        )
        if task in done:
            raise AssertionError(
                f'it ended before it waited on a lock: {task.result()!r}'
            )
        poller.result()
        yield
    finally:
        for running in (poller, task):
            running.cancel()
        await asyncio.gather(poller, task, return_exceptions=True)


async def test_a_save_writes_the_callers_pending_rows_under_the_events_lock(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """``save`` locks the event before it writes what the caller left
    unflushed on another row (here an earlier stage's ``occurred``). An
    edit that holds the event's lock and then writes that other row goes
    through, and the save follows it. Writing the pending row first would
    hold it while waiting on the event: the two would deadlock (40P01, a
    500)."""
    await _seed(
        db_session,
        ts.event(10, occurred=True, event_date=date(2025, 12, 5)),
        ts.event(11, occurred=False, event_date=date(2025, 12, 2)),
    )
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    async with maker() as editing, maker() as writing:
        earlier = await writing.get(TimelineEventModel, 11)
        assert earlier is not None
        earlier.occurred = True
        held = await TimelineEventRepository(editing).get_by_id_and_user_id(
            10, ts.APP_ID, ts.USER_ID, lock=True
        )
        assert held is not None
        repo = StageReportRepository(writing)
        saving = asyncio.create_task(
            repo.save(
                10, ts.USER_ID, await _interview(writing, 'final', 'Mine.')
            )
        )
        async with _waiting_on_a_lock(async_engine, saving):
            await editing.execute(
                update(TimelineEventModel)
                .where(TimelineEventModel.id == 11)
                .values(observation='From the edit.')
            )
            await editing.commit()
            saved = await asyncio.wait_for(saving, timeout=10)
        assert saved is not None
        await repo.commit()
    stored = await _event(db_session, 11)
    assert stored is not None
    assert (stored.occurred, stored.observation) == (True, 'From the edit.')
    rows = await _reports(db_session)
    assert [(row.timeline_event_id, row.notes) for row in rows] == [
        (10, 'Mine.')
    ]


async def test_a_pending_change_to_an_event_deleted_meanwhile_is_not_found(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """The caller changed the event on its session, not yet flushed, and
    another session deleted the event and committed: the save is 404
    EVT-1001 before it writes anything, never a write that finds no row
    (``StaleDataError``, a 500)."""
    await _seed(db_session, ts.event(10, occurred=True))
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    async with maker() as session:
        event = await session.get(TimelineEventModel, 10)
        assert event is not None
        event.observation = 'Changed before the report.'
        await db_session.execute(
            delete(TimelineEventModel).where(TimelineEventModel.id == 10)
        )
        await db_session.commit()
        repo = StageReportRepository(session)
        with pytest.raises(ResourceNotFound) as caught:
            await repo.save(
                10, ts.USER_ID, await _interview(session, 'final', 'Mine.')
            )
        await repo.rollback()
    assert caught.value.code == ErrorCode.EVT_EVENT_NOT_FOUND
    assert await _reports(db_session) == []


async def test_an_edit_and_a_first_report_on_one_stage_queue_on_the_event(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """An edit that writes the event, then its report (the MCP edit with
    fields and a report), and a first report on the same Not yet stage
    (which sets ``occurred``) at the same moment: each locks the event
    before it claims the report row, so the report waits for the edit, no
    deadlock. Sessions without autoflush, as the app's."""
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=False)
    )
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    skip = ReportContent(
        kind='interview',
        skipped=True,
        report_stage_type_id=None,
        stage_name=None,
        topics=(),
        difficulty=None,
        notes=None,
        how=None,
        feedback=None,
        negotiation=None,
    )
    async with maker() as editing, maker() as reporting:
        events = TimelineEventRepository(editing)
        event = await events.get_by_id_and_user_id(10, ts.APP_ID, ts.USER_ID)
        assert event is not None
        # The edit has written the event, not yet its report.
        await events.update(
            event, {'observation': 'Panel of three.'}, commit=False
        )
        put = asyncio.create_task(
            PutStageReportUseCase(
                TimelineEventRepository(reporting),
                StageReportRepository(reporting),
            ).execute(
                ts.APP_ID,
                10,
                ts.USER_ID,
                ReportInputDTO.model_validate(INTERVIEW_REPORT),
            )
        )
        async with _waiting_on_a_lock(async_engine, put):
            edit_reports = StageReportRepository(editing)
            await edit_reports.save(10, ts.USER_ID, skip)
            await edit_reports.commit()
            shared = await asyncio.wait_for(put, timeout=10)
    rows = await _reports(db_session)
    assert len(rows) == 1
    # The report came second: it replaced the edit's skip in place.
    assert (rows[0].public_id, rows[0].skipped) == (shared.public_id, False)
    stored = await _event(db_session, 10)
    assert stored is not None
    assert (stored.occurred, stored.observation) == (True, 'Panel of three.')


async def test_an_edit_and_a_replacing_answer_on_one_stage_queue_on_the_event(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """A Not yet stage already answered with a skip: an edit that writes
    the event, then the stage's report (the MCP edit with fields and a
    report), and another report that replaces the skip (and sets
    ``occurred``) at the same moment. The replacing answer locks the
    event before it reads the event and its report, so it waits for the
    edit: no deadlock, and the later answer replaces the edit's in place,
    every column and topic of it."""
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=False)
    )
    db_session.add(
        StageReportModel(
            timeline_event_id=10,
            user_id=ts.USER_ID,
            public_id='s' * 22,
            kind='interview',
            skipped=True,
        )
    )
    await db_session.commit()
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    async with maker() as editing, maker() as reporting:
        edited = ReportContent(
            kind='interview',
            skipped=False,
            report_stage_type_id=await editing.scalar(
                select(ReportStageTypeModel.id).where(
                    ReportStageTypeModel.key == 'final'
                )
            ),
            stage_name=None,
            topics=(('SQL', None),),
            difficulty=2,
            notes='From the edit.',
            how=None,
            feedback=None,
            negotiation=None,
        )
        events = TimelineEventRepository(editing)
        edit_reports = StageReportRepository(editing)
        event = await events.get_by_id_and_user_id(10, ts.APP_ID, ts.USER_ID)
        assert event is not None
        # The edit has read its timeline's reports and written the event
        # (its row locked), not yet its answer.
        held = (await edit_reports.for_events([10], ts.USER_ID))[10]
        assert held.skipped is True
        await events.update(
            event, {'observation': 'Panel of three.'}, commit=False
        )
        put = asyncio.create_task(
            PutStageReportUseCase(
                TimelineEventRepository(reporting),
                StageReportRepository(reporting),
            ).execute(
                ts.APP_ID,
                10,
                ts.USER_ID,
                ReportInputDTO.model_validate(INTERVIEW_REPORT),
            )
        )
        async with _waiting_on_a_lock(async_engine, put):
            await edit_reports.save(10, ts.USER_ID, edited)
            await edit_reports.commit()
            shared = await asyncio.wait_for(put, timeout=10)
    rows = await _reports(db_session)
    assert len(rows) == 1
    assert (rows[0].public_id, rows[0].skipped) == ('s' * 22, False)
    # The report came second: it replaced the edit's answer in place,
    # every column and every topic, nothing of the edit's left beside it.
    assert (rows[0].notes, rows[0].difficulty) == (
        INTERVIEW_REPORT['notes'],
        4,
    )
    # Checked against the edit's committed report, as if it came after it:
    # a replacing report that names no stage keeps the one the report
    # holds (R-012), the edit's Final, not the Technical a first report
    # on this stage would take.
    assert await _stage_key(db_session, rows[0]) == 'final'
    assert await _topics(db_session, rows[0].id) == [
        (0, 'System design'),
        (1, 'SQL'),
        (2, 'Kafka'),
    ]
    assert shared.public_id == 's' * 22
    assert shared.topics == ['System design', 'SQL', 'Kafka']
    stored = await _event(db_session, 10)
    assert stored is not None
    assert (stored.occurred, stored.observation) == (True, 'Panel of three.')


SKIP = ReportContent(
    kind='interview',
    skipped=True,
    report_stage_type_id=None,
    stage_name=None,
    topics=(),
    difficulty=None,
    notes=None,
    how=None,
    feedback=None,
    negotiation=None,
)


async def _stage_key(
    db_session: AsyncSession, report: StageReportModel
) -> str | None:
    if report.report_stage_type_id is None:
        return None
    return await db_session.scalar(
        select(ReportStageTypeModel.key).where(
            ReportStageTypeModel.id == report.report_stage_type_id
        )
    )


async def _topics(
    db_session: AsyncSession, report_id: int
) -> list[tuple[int, str]]:
    rows = await db_session.execute(
        select(StageReportTopicModel.position, StageReportTopicModel.label)
        .where(StageReportTopicModel.stage_report_id == report_id)
        .order_by(StageReportTopicModel.position)
    )
    return [(position, label) for position, label in rows.all()]


async def test_a_skip_written_after_a_concurrent_report_stores_the_skip(
    async_client: AsyncClient,
    db_session: AsyncSession,
    async_engine,
    interview_reports_beta,
):
    """A writer read the stage's skip, then another shared a report and
    committed before this writer took the event's lock: ``save`` reads
    the row again under that lock, so the skip lands on the row as it now
    stands, the report's topics and words gone. (The writers lock the
    event before they read a report they replace; ``save`` holds to it
    all the same.)"""
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=True)
    )
    db_session.add(
        StageReportModel(
            timeline_event_id=10,
            user_id=ts.USER_ID,
            public_id='k' * 22,
            kind='interview',
            skipped=True,
        )
    )
    await db_session.commit()
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    async with maker() as late:
        repo = StageReportRepository(late)
        # The late writer's view: the skip, read before the other answer.
        held = (await repo.for_events([10], ts.USER_ID))[10]
        assert held.skipped is True
        shared = await async_client.put(_report_url(10), json=INTERVIEW_REPORT)
        assert shared.status_code == 200, shared.text
        saved = await repo.save(10, ts.USER_ID, SKIP)
        await repo.commit()
        assert saved is not None
        assert saved.public_id == 'k' * 22
    rows = await _reports(db_session)
    assert len(rows) == 1
    assert (rows[0].public_id, rows[0].skipped) == ('k' * 22, True)
    assert (rows[0].notes, rows[0].difficulty) == (None, None)
    assert rows[0].report_stage_type_id is None
    assert await _topics(db_session, rows[0].id) == []


async def test_a_write_after_a_concurrent_delete_makes_the_row_anew(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """A writer read the stage's report, then another transaction deleted
    that report and committed, the event's kind unchanged: the write finds
    no row under the event's lock and makes it anew (a new
    ``public_id``), never a 500 on a row that is gone. When the kind
    changed too, the write is dropped (the races below)."""
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=True)
    )
    db_session.add(
        StageReportModel(
            timeline_event_id=10,
            user_id=ts.USER_ID,
            public_id='g' * 22,
            kind='interview',
            skipped=True,
        )
    )
    await db_session.commit()
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    async with maker() as late:
        repo = StageReportRepository(late)
        held = (await repo.for_events([10], ts.USER_ID))[10]
        assert held.public_id == 'g' * 22
        await db_session.execute(
            delete(StageReportModel).where(
                StageReportModel.timeline_event_id == 10
            )
        )
        await db_session.commit()
        content = ReportContent(
            kind='interview',
            skipped=False,
            report_stage_type_id=await late.scalar(
                select(ReportStageTypeModel.id).where(
                    ReportStageTypeModel.key == 'final'
                )
            ),
            stage_name=None,
            topics=(('SQL', None), ('Kafka', None)),
            difficulty=3,
            notes='Written after the delete.',
            how=None,
            feedback=None,
            negotiation=None,
        )
        saved = await repo.save(10, ts.USER_ID, content)
        await repo.commit()
        assert saved is not None
        assert saved.public_id != 'g' * 22
    rows = await _reports(db_session)
    assert len(rows) == 1
    assert (rows[0].skipped, rows[0].notes) == (
        False,
        'Written after the delete.',
    )
    assert await _topics(db_session, rows[0].id) == [(0, 'SQL'), (1, 'Kafka')]


async def _interview(
    session: AsyncSession, stage: str, notes: str
) -> ReportContent:
    return ReportContent(
        kind='interview',
        skipped=False,
        report_stage_type_id=await session.scalar(
            select(ReportStageTypeModel.id).where(
                ReportStageTypeModel.key == stage
            )
        ),
        stage_name=None,
        topics=(('SQL', None),),
        difficulty=3,
        notes=notes,
        how=None,
        feedback=None,
        negotiation=None,
    )


def _edit(session: AsyncSession) -> UpdateTimelineEventUseCase:
    return UpdateTimelineEventUseCase(
        ApplicationRepository(session),
        TimelineEventRepository(session),
        StageReportRepository(session),
    )


async def test_an_edit_waits_for_a_first_answer_and_drops_it_as_stale(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """A first report on an interview (the report route) holds the
    event's lock, not yet committed, when an edit with no report (the MCP
    edit) turns that interview into a denial. The edit locks the event
    before it reads the stage's report: it waits, then finds the report
    the answer committed and deletes it as stale. Never a denial holding
    an interview report, ``reported`` for ever and asked no more."""
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=True)
    )
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    async with maker() as reporting, maker() as editing:
        events = TimelineEventRepository(reporting)
        held = await events.get_by_id_and_user_id(
            10, ts.APP_ID, ts.USER_ID, lock=True
        )
        assert held is not None
        answer = StageReportRepository(reporting)
        first = await _interview(reporting, 'technical', 'First answer.')
        assert await answer.save(10, ts.USER_ID, first) is not None
        edit = asyncio.create_task(
            _edit(editing).execute(
                10,
                ts.APP_ID,
                ts.USER_ID,
                UpdateTimelineEventDTO(
                    event_type=EventType.DENIED, event_date=date(2025, 12, 5)
                ),
                ReportRequestDTO(enabled=True),
            )
        )
        async with _waiting_on_a_lock(async_engine, edit):
            await answer.commit()
            edited = await asyncio.wait_for(edit, timeout=10)
    assert edited.event_type is EventType.DENIED
    assert (edited.report_status, edited.report) == (ReportStatus.PENDING, None)
    assert await _reports(db_session) == []
    stored = await _event(db_session, 10)
    assert stored is not None
    assert stored.event_type is EventType.DENIED


async def test_an_edit_waits_for_an_answer_and_keeps_the_stage_it_chose(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """An answer that moves a Technical report to Final holds the event's
    lock, not yet committed, when an edit sends the stage's report again
    naming no stage (the MCP edit). The edit reads the report under the
    event's lock: it keeps the Final the answer committed (R-012), not
    the Technical it would have read before it waited."""
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=True)
    )
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    async with maker() as seeding:
        repo = StageReportRepository(seeding)
        technical = await _interview(seeding, 'technical', 'Seeded.')
        assert await repo.save(10, ts.USER_ID, technical) is not None
        await repo.commit()
    async with maker() as reporting, maker() as editing:
        events = TimelineEventRepository(reporting)
        held = await events.get_by_id_and_user_id(
            10, ts.APP_ID, ts.USER_ID, lock=True
        )
        assert held is not None
        answer = StageReportRepository(reporting)
        final = await _interview(reporting, 'final', 'Moved to Final.')
        assert await answer.save(10, ts.USER_ID, final) is not None
        edit = asyncio.create_task(
            _edit(editing).execute(
                10,
                ts.APP_ID,
                ts.USER_ID,
                UpdateTimelineEventDTO(
                    event_type=EventType.INTERVIEW,
                    interview_type='technical',
                    event_date=date(2025, 12, 5),
                    observation='Panel of three.',
                ),
                ReportRequestDTO(
                    enabled=True,
                    report=ReportInputDTO(
                        topics=['Kafka'], difficulty=2, notes='From the edit.'
                    ),
                ),
            )
        )
        async with _waiting_on_a_lock(async_engine, edit):
            await answer.commit()
            edited = await asyncio.wait_for(edit, timeout=10)
    assert edited.report is not None
    assert (edited.report.stage_type, edited.report.notes) == (
        'final',
        'From the edit.',
    )
    rows = await _reports(db_session)
    assert len(rows) == 1
    assert await _stage_key(db_session, rows[0]) == 'final'
    assert await _topics(db_session, rows[0].id) == [(0, 'Kafka')]


def _add_answering_10(session: AsyncSession):
    return CreateTimelineEventUseCase(
        ApplicationRepository(session),
        TimelineEventRepository(session),
        StageReportRepository(session),
    ).execute(
        CreateTimelineEventDTO(
            user_id=ts.USER_ID,
            application_id=ts.APP_ID,
            event_type=EventType.INTERVIEW,
            interview_type='technical',
            event_date=date(2025, 12, 9),
        ),
        ReportRequestDTO(
            enabled=True,
            pending=PendingAnswerDTO(
                event_id=10,
                report=ReportInputDTO.model_validate(INTERVIEW_REPORT),
            ),
        ),
    )


def _close_answering_10(session: AsyncSession):
    events = TimelineEventRepository(session)
    return FinalizeApplicationWithOutcomeUseCase(
        ApplicationRepository(session),
        events,
        ApplicationReadModel(events),
        StageReportRepository(session),
    ).execute(
        ts.APP_ID,
        ts.USER_ID,
        FinalizeOutcomeDTO(outcome='denied', event_date=date(2025, 12, 9)),
        ReportRequestDTO(
            enabled=True,
            pending=PendingAnswerDTO(
                event_id=10,
                report=ReportInputDTO.model_validate(INTERVIEW_REPORT),
            ),
        ),
    )


@pytest.mark.parametrize(
    'write', [_add_answering_10, _close_answering_10], ids=['add', 'close']
)
async def test_an_answer_to_a_stage_an_edit_retyped_meanwhile_is_dropped(
    db_session: AsyncSession, async_engine, interview_reports_beta, write
):
    """An add or a close (the MCP tools) answers the interview that is
    the last stage with ``pending_report``. It checked that answer against
    the interview; then an edit turned the interview into a denial and
    committed before the answer was written. Under the event's lock the
    write finds a denial: it writes no interview report there (the denial
    stage is asked anew), and the add or the close still goes through."""
    await _seed(
        db_session, ts.event(10, interview_type='technical', occurred=True)
    )
    maker = async_sessionmaker(
        bind=async_engine, expire_on_commit=False, autoflush=False
    )
    async with maker() as editing, maker() as writing:
        events = TimelineEventRepository(editing)
        event = await events.get_by_id_and_user_id(
            10, ts.APP_ID, ts.USER_ID, lock=True
        )
        assert event is not None
        # The edit has written the denial, not yet committed it.
        await events.update(
            event,
            {
                'event_type': EventType.DENIED,
                'interview_type': None,
                'denied_reason': DeniedReason.UNKNOWN,
            },
            commit=False,
        )
        answer = asyncio.create_task(write(writing))
        async with _waiting_on_a_lock(async_engine, answer):
            await editing.commit()
            await asyncio.wait_for(answer, timeout=10)
    assert await _reports(db_session) == []
    stored = await _event(db_session, 10)
    assert stored is not None
    assert stored.event_type is EventType.DENIED
    db_session.expire_all()
    events_now = await db_session.scalars(
        select(TimelineEventModel).where(
            TimelineEventModel.application_id == ts.APP_ID
        )
    )
    assert len(events_now.all()) == 2


async def test_an_answer_whose_event_left_meanwhile_is_not_found(
    db_session: AsyncSession, async_engine, interview_reports_beta
):
    """The event was deleted between the read and the write: the answer
    is 404 EVT-1001, never a foreign-key 500."""
    await _seed(db_session, ts.event(10, occurred=True))
    maker = async_sessionmaker(bind=async_engine, expire_on_commit=False)
    async with maker() as session:
        repo = StageReportRepository(session)
        await db_session.execute(
            delete(TimelineEventModel).where(TimelineEventModel.id == 10)
        )
        await db_session.commit()
        content = ReportContent(
            kind='interview',
            skipped=True,
            report_stage_type_id=None,
            stage_name=None,
            topics=(),
            difficulty=None,
            notes=None,
            how=None,
            feedback=None,
            negotiation=None,
        )
        with pytest.raises(ResourceNotFound) as caught:
            await repo.save(10, ts.USER_ID, content)
        await repo.rollback()
    assert caught.value.code == ErrorCode.EVT_EVENT_NOT_FOUND
    assert await _reports(db_session) == []


async def test_the_route_answers_404_for_an_event_deleted_while_it_waited(
    async_client: AsyncClient,
    db_session: AsyncSession,
    async_engine,
    interview_reports_beta,
):
    """The event's delete is in flight when the answer arrives: the
    answer waits on the event's row, then finds it gone. The route says
    404 EVT-1001, never a foreign-key 500."""
    await _seed(db_session, ts.event(10, occurred=True))
    maker = async_sessionmaker(bind=async_engine, expire_on_commit=False)
    async with maker() as deleting:
        await deleting.execute(
            delete(TimelineEventModel).where(TimelineEventModel.id == 10)
        )
        answer = asyncio.create_task(
            async_client.put(_report_url(10), json=INTERVIEW_REPORT)
        )
        async with _waiting_on_a_lock(async_engine, answer):
            await deleting.commit()
            response = await asyncio.wait_for(answer, timeout=10)
    assert response.status_code == 404
    assert response.json()['code'] == 'EVT-1001'
    assert await _reports(db_session) == []


# --- statuses on the timeline (R-013) ---------------------------------------------


async def test_the_timeline_carries_each_stage_status_and_own_report(
    async_client: AsyncClient, db_session: AsyncSession, interview_reports_beta
):
    await _seed(
        db_session,
        ts.event(10, occurred=True, event_date=date(2025, 12, 2)),
        ts.event(11, occurred=False, event_date=date(2025, 12, 3)),
        ts.event(12, occurred=True, event_date=date(2025, 12, 4)),
        ts.event(13, occurred=None, event_date=date(2025, 12, 5)),
        ts.event(14, occurred=False, event_date=date(2025, 12, 6)),
        ts.event(15, occurred=True, event_date=date(2025, 12, 1)),
    )
    await async_client.put(_report_url(12), json={'skipped': True})
    await async_client.put(
        _report_url(10), json={**INTERVIEW_REPORT, 'stage_name': 'Panel'}
    )
    listed = {e['id']: e for e in (await async_client.get(BASE)).json()}
    assert listed['10']['report_status'] == 'reported'
    assert listed['10']['report']['stage_name'] == 'Panel'
    # Logged Not yet, then overtaken by a later event: due.
    assert listed['11']['report_status'] == 'pending'
    assert listed['12']['report_status'] == 'skipped'
    assert listed['12']['report']['skipped'] is True
    # Never asked (logged without the feature).
    assert listed['13']['report_status'] is None
    assert listed['14']['report_status'] == 'not_yet'
    assert listed['14']['occurred'] is False
    # Happened, with neither a report nor a skip: due.
    assert listed['15']['report_status'] == 'pending'
    assert listed['15']['occurred'] is True
    assert listed['15']['report'] is None


async def test_without_the_feature_the_timeline_has_no_status(
    async_client: AsyncClient, db_session: AsyncSession
):
    """A user who lost the feature sees no status, and keeps their
    reports."""
    await _seed(db_session, ts.event(10, occurred=True))
    db_session.add(
        StageReportModel(
            timeline_event_id=10,
            user_id=ts.USER_ID,
            public_id='p' * 22,
            kind='interview',
            skipped=True,
        )
    )
    await db_session.commit()
    listed = (await async_client.get(BASE)).json()
    assert listed[0]['report_status'] is None
    assert listed[0]['report'] is None
    # The stored answer stays, unseen.
    assert listed[0]['occurred'] is None
    assert len(await _reports(db_session)) == 1
