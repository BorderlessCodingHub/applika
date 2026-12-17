"""Link existing applications to one row per company (ADR-0032).

Dry run by default: it changes nothing without ``--apply``.

    uv run python -m app.scripts.normalize_companies [--apply]
        [--mapping reviewed.csv] [--report unmatched.csv]

It never deletes a row and never rewrites ``applications.company_name``,
the text the user typed. It:

1. merges public companies with the same name key and address (the one with
   most applications stays; the others are set inactive);
2. moves applications off a private company that spells a public one at the
   same address;
3. links applications with no company to the one public company their text
   names.

``--mapping`` is a reviewed CSV with the header ``alias,company_id,name,url``:
each row records ``alias`` for an existing ``company_id``, or for the public
company ``name`` + ``url`` (created when missing). ``--report`` lists the
spellings left unlinked that three or more users typed, for that review.
"""

import argparse
import asyncio
import csv
from collections import defaultdict

from sqlalchemy import func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.db import AsyncLocalSession
from app.domain.models import (
    ApplicationModel,
    CompanyAliasModel,
    CompanyModel,
)
from app.lib.company_names import company_key, company_site
from app.lib.urls import normalize_company_url

REPORT_MIN_USERS = 3


def _rowcount(result: object) -> int:
    """The rows an ``UPDATE`` matched (a ``CursorResult`` at run time)."""
    assert isinstance(result, CursorResult)
    return result.rowcount


async def _apply_mapping(
    session: AsyncSession, rows: list[dict[str, str]]
) -> dict[str, int]:
    done = {'aliases': 0, 'companies_created': 0}
    for row in rows:
        key = company_key(row['alias'])
        if key is None:
            continue
        company_id = int(row['company_id']) if row.get('company_id') else None
        if company_id is None:
            url = normalize_company_url(row['url'])
            company = await session.scalar(
                select(CompanyModel).where(
                    CompanyModel.is_public.is_(True),
                    func.lower(CompanyModel.name)
                    == row['name'].strip().lower(),
                    CompanyModel.url == url,
                )
            )
            if company is None:
                company = CompanyModel(
                    name=row['name'].strip(), url=url, is_public=True
                )
                session.add(company)
                await session.flush()
                done['companies_created'] += 1
            company_id = company.id
        known = await session.scalar(
            select(CompanyAliasModel).where(CompanyAliasModel.alias_key == key)
        )
        if known is None:
            session.add(
                CompanyAliasModel(
                    company_id=company_id,
                    alias=row['alias'].strip(),
                    alias_key=key,
                )
            )
            done['aliases'] += 1
        await session.flush()
    return done


async def normalize(
    session: AsyncSession, mapping: list[dict[str, str]] | None = None
) -> tuple[dict[str, int], list[tuple[str, int, int]]]:
    """Run every step in the session's open transaction, which the caller
    commits or rolls back. Returns the counts and the unlinked spellings
    ``(name, applications, users)``."""
    done = await _apply_mapping(session, mapping or [])

    companies = list(
        await session.scalars(
            select(CompanyModel).where(CompanyModel.is_active.is_(True))
        )
    )
    counted = await session.execute(
        select(ApplicationModel.company_id, func.count()).group_by(
            ApplicationModel.company_id
        )
    )
    uses: dict[int | None, int] = {
        company_id: count for company_id, count in counted.all()
    }

    # 1. Public duplicates.
    groups: dict[tuple[str, str], list[CompanyModel]] = defaultdict(list)
    for company in companies:
        key, site = company_key(company.name), company_site(company.url)
        if company.is_public and key and site:
            groups[(key, site)].append(company)
    canonical: dict[tuple[str, str], CompanyModel] = {}
    done['duplicates_merged'] = done['applications_moved'] = 0
    for identity, rows in groups.items():
        rows.sort(key=lambda c: (-uses.get(c.id, 0), c.id))
        keep = canonical[identity] = rows[0]
        for extra in rows[1:]:
            moved = await session.execute(
                update(ApplicationModel)
                .where(ApplicationModel.company_id == extra.id)
                .values(company_id=keep.id)
            )
            await session.execute(
                update(CompanyAliasModel)
                .where(CompanyAliasModel.company_id == extra.id)
                .values(company_id=keep.id)
            )
            extra.is_active = False
            done['duplicates_merged'] += 1
            done['applications_moved'] += _rowcount(moved)

    # 2. Private rows that spell a public one.
    for company in companies:
        key, site = company_key(company.name), company_site(company.url)
        if company.is_public or not key or not site:
            continue
        target = canonical.get((key, site))
        if target is None:
            continue
        moved = await session.execute(
            update(ApplicationModel)
            .where(ApplicationModel.company_id == company.id)
            .values(company_id=target.id)
        )
        done['applications_moved'] += _rowcount(moved)

    # 3. Applications with no company.
    by_key: dict[str, set[int]] = defaultdict(set)
    active_public = {c.id for c in companies if c.is_public and c.is_active}
    for company in companies:
        key = company_key(company.name)
        if key and company.id in active_public:
            by_key[key].add(company.id)
    for alias in await session.scalars(select(CompanyAliasModel)):
        by_key[alias.alias_key] = {alias.company_id}

    unlinked = await session.execute(
        select(
            ApplicationModel.id,
            ApplicationModel.company_name,
            ApplicationModel.user_id,
        ).where(ApplicationModel.company_id.is_(None))
    )
    links: dict[int, list[int]] = defaultdict(list)
    left: dict[str, tuple[str, int, set[int]]] = {}
    for app_id, name, user_id in unlinked:
        key = company_key(name)
        if key is None:
            continue
        if len(by_key.get(key, ())) == 1:
            links[next(iter(by_key[key]))].append(app_id)
        else:
            first, count, users = left.get(key, (name, 0, set()))
            left[key] = (first, count + 1, users | {user_id})
    for company_id, app_ids in links.items():
        await session.execute(
            update(ApplicationModel)
            .where(ApplicationModel.id.in_(app_ids))
            .values(company_id=company_id)
        )
    done['applications_linked'] = sum(len(ids) for ids in links.values())

    unmatched = sorted(
        (
            (name, count, len(users))
            for name, count, users in left.values()
            if len(users) >= REPORT_MIN_USERS
        ),
        key=lambda row: -row[1],
    )
    done['unmatched_spellings'] = len(unmatched)
    return done, unmatched


async def _run(args: argparse.Namespace) -> None:
    mapping = None
    if args.mapping:
        with open(args.mapping, newline='', encoding='utf-8-sig') as file:
            mapping = list(csv.DictReader(file))
    async with AsyncLocalSession() as session:
        done, unmatched = await normalize(session, mapping)
        if args.apply:
            await session.commit()
        else:
            await session.rollback()
    if args.report:
        with open(args.report, 'w', newline='', encoding='utf-8') as file:
            writer = csv.writer(file)
            writer.writerow(['name', 'applications', 'users'])
            writer.writerows(unmatched)
    print('APPLIED' if args.apply else 'DRY RUN, nothing was written')
    for label, value in done.items():
        print(f'{label}: {value}')


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or '').split('\n')[0])
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--mapping')
    parser.add_argument('--report')
    asyncio.run(_run(parser.parse_args()))


if __name__ == '__main__':
    main()
