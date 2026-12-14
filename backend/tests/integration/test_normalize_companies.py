"""The backfill script (ADR-0032): what it links, moves and leaves."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.models import (
    ApplicationModel,
    CompanyAliasModel,
    CompanyModel,
)
from app.scripts.normalize_companies import normalize
from tests.base_db_setup import base_data

COMPANY_ID = base_data()['company_acme'].id


def _application(app_id: int, name: str, company_id: int | None = None):
    return ApplicationModel(
        id=app_id,
        user_id=1,
        platform_id=1,
        company_id=company_id,
        company_name=name,
        application_date=date(2026, 11, 1),
        role='Engineer',
        mode='active',
    )


async def _links(session: AsyncSession) -> dict[int, tuple[int | None, str]]:
    rows = await session.execute(
        select(
            ApplicationModel.id,
            ApplicationModel.company_id,
            ApplicationModel.company_name,
        )
    )
    return {row[0]: (row[1], row[2]) for row in rows}


async def test_it_links_spellings_and_keeps_the_typed_text(
    db_session: AsyncSession,
):
    db_session.add_all([
        _application(901, 'ACME CORP, Inc.'),
        _application(902, 'Acme Labs'),
        _application(903, 'Confidential'),
    ])
    await db_session.commit()

    done, _ = await normalize(db_session)
    links = await _links(db_session)

    assert done['applications_linked'] == 1
    assert links[901] == (COMPANY_ID, 'ACME CORP, Inc.')
    assert links[902][0] is None
    assert links[903][0] is None


async def test_it_moves_a_private_copy_and_a_mapped_alias(
    db_session: AsyncSession,
):
    db_session.add(
        CompanyModel(
            id=950,
            name='acme corp',
            url='https://www.linkedin.com/company/acme',
            is_public=False,
            created_by=1,
        )
    )
    await db_session.commit()
    db_session.add_all([
        _application(911, 'acme corp', 950),
        _application(912, 'Acme Labs'),
    ])
    await db_session.commit()

    await normalize(
        db_session,
        [{'alias': 'Acme Labs', 'company_id': str(COMPANY_ID)}],
    )
    links = await _links(db_session)
    alias = await db_session.scalar(select(CompanyAliasModel.alias_key))

    assert links[911][0] == COMPANY_ID
    assert links[912][0] == COMPANY_ID
    assert alias == 'acmelabs'
