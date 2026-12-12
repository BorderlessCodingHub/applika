"""The dev sign-in page (``--page dev``, the local stack only): one equal
card per person of the dev roster, shown every time; "Continue as" and
"Forget this browser"; no email and password form; the badges, "Changed"
and the claims as the fake would sign them now; the filters' counts; the
empty roster; the page a sign-in that cannot start answers; the faces as
the id_token's ``picture``; and nothing loaded from anywhere but the fake.
Every account and credential is synthetic (``data/dev-accounts.json``).
"""

import json
import re
from typing import Any
from urllib.parse import urlsplit

import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient

from fake_auth import dev_page
from fake_auth.app import create_app
from fake_auth.avatars import avatar_svg
from fake_auth.provider import SESSION_COOKIE, FakeBorderless, load_config
from tests.flow import (
    BASE,
    CLIENT_SECRET,
    CONFIG,
    ISSUER,
    PROJECT_DIR,
    REDIRECT,
    answer,
    authorize_params,
    claims_of,
    exchange,
    grant,
)
from tests.page import Node, parse

DEV_CONFIG = load_config(PROJECT_DIR / 'data' / 'dev-accounts.json')
PEOPLE = DEV_CONFIG['accounts']
PUBLIC = 'http://127.0.0.1:8081'
AUTHORIZE = f'{ISSUER}/oauth2/authorize'
ANA = 'dev-ana-ribeiro'
GABI = 'dev-gabi-souza'
HELENA = 'dev-helena-prado'
IGOR = 'dev-igor-nunes'
ENVELOPE = {'iss', 'aud', 'iat', 'exp', 'nonce'}
COOKIE_CLEARED = f'{SESSION_COOKIE}=; Max-Age=0; Path=/; HttpOnly'


@pytest.fixture
def dev() -> FakeBorderless:
    return FakeBorderless(DEV_CONFIG, ISSUER, public_url=PUBLIC)


@pytest.fixture
def browser(dev: FakeBorderless) -> TestClient:
    return TestClient(
        create_app(dev, 'dev'), base_url=BASE, follow_redirects=False
    )


def open_page(client: TestClient, **override: Any) -> httpx.Response:
    return client.get(AUTHORIZE, params=authorize_params(**override))


def tree(client: TestClient, **override: Any) -> Node:
    response = open_page(client, **override)
    assert response.status_code == 200
    return parse(response.text)


def cards(root: Node) -> dict[str, Node]:
    return {card.attrs['data-sub']: card for card in root.all('article')}


def form_data(form: Node) -> dict[str, str]:
    return {
        node.attrs['name']: node.attrs['value'] for node in form.all('input')
    }


def card_sign_in(client: TestClient, root: Node, sub: str) -> httpx.Response:
    """The card's Sign in, as the browser submits it."""
    form = cards(root)[sub].one('form')
    return client.post(form.attrs['action'], data=form_data(form))


def badges(card: Node) -> list[str]:
    """The badges a card shows, in order."""
    return [
        badge.text
        for badge in card.all('span', class_='badge')
        if not badge.hidden
    ]


def signed_in_as(client: TestClient, sub: str) -> None:
    response = card_sign_in(client, tree(client), sub)
    assert 'code' in answer(response)


# --------------------------------------------------------------------------
# The roster
# --------------------------------------------------------------------------


def test_the_dev_roster_is_eight_made_up_people() -> None:
    memberships = [person.get('membership') for person in PEOPLE]

    assert len(PEOPLE) == 8
    assert memberships.count('PSP') == 3  # Ana, a second PSP member, Helena
    assert {'BASE', 'STARTER', 'FREE', None} <= set(memberships)
    assert [p['sub'] for p in PEOPLE if p.get('email_verified') is False] == [
        HELENA
    ]
    assert [p['sub'] for p in PEOPLE if p.get('deny')] == [IGOR]
    assert [p['sub'] for p in PEOPLE if p.get('membership') is None] == [GABI]
    allowed = {
        'sub',
        'email',
        'name',
        'preferred_username',
        'email_verified',
        'membership',
        'deny',
        'note',
    }
    for person in PEOPLE:
        assert set(person) <= allowed
        assert person['sub'].startswith('dev-')
        assert person['email'].endswith('@dev.applika.dev')
        assert person['note']
    assert not {p['sub'] for p in PEOPLE} & {
        a['sub'] for a in CONFIG['accounts']
    }
    assert DEV_CONFIG['client'] == CONFIG['client']


# The names email-validator refuses as special-use or reserved (RFC 6761 and
# its IANA registry): applika's sign-in validates the Borderless email with
# it and answers AUTH-1008 for an address on one of them, so a roster account
# on such a domain could never sign in.
SPECIAL_USE_NAMES = {'arpa', 'invalid', 'local', 'localhost', 'onion', 'test'}


@pytest.mark.parametrize(
    'accounts',
    [PEOPLE, CONFIG['accounts']],
    ids=['dev-accounts.json', 'accounts.json'],
)
def test_every_roster_email_is_one_applika_accepts(
    accounts: list[dict[str, Any]],
) -> None:
    for account in accounts:
        local, _, domain = account['email'].rpartition('@')
        labels = domain.lower().split('.')
        assert local, account['email']
        assert len(labels) >= 2, account['email']
        assert labels[-1] not in SPECIAL_USE_NAMES, account['email']
        assert len(account['email']) <= 100, account['email']


def test_eight_equal_cards_each_signs_its_person_in(browser) -> None:
    root = tree(browser)
    found = cards(root)

    assert list(found) == [person['sub'] for person in PEOPLE]
    labels = [
        card.one('button', type='submit').attrs['aria-label']
        for card in found.values()
    ]
    assert labels == [
        'Sign in as Ana',
        'Sign in as Bruno',
        'Sign in as Carla',
        'Sign in as Diego',
        'Sign in as Gabi',
        'Sign in as Helena',
        'Sign in as Igor',
        'Sign in as Júlia',
    ]
    for sub, card in found.items():
        form = card.one('form')
        assert form.attrs['method'] == 'post'
        assert form.attrs['action'] == '/api/auth/oauth2/authorize'
        assert form_data(form) == {**authorize_params(), 'account': sub}
        assert card.one('img').attrs['src'] == f'/__fake/avatars/{sub}.svg'
        assert card.one('img').attrs['width'] == '56'


def test_a_card_signs_in_in_one_click_like_the_e2e_buttons(browser) -> None:
    response = card_sign_in(browser, tree(browser), ANA)
    back = answer(response)

    assert set(back) == {'code', 'state', 'iss'}
    assert back['state'] == 'state-1'
    assert response.headers['set-cookie'].startswith(f'{SESSION_COOKIE}=')
    tokens = exchange(browser, back['code']).json()
    claims = claims_of(browser, tokens['id_token'])
    assert claims['sub'] == ANA
    assert claims['borderless_membership'] == 'PSP'


def test_every_card_has_the_same_slots(browser) -> None:
    def slots(node: Node) -> list[Any]:
        # The membership badge's colour is the one class that differs.
        return [
            (
                child.tag,
                sorted(c for c in child.classes if not c.startswith('badge-')),
                child.attrs.get('data-badge'),
                child.attrs.get('data-action'),
                slots(child),
            )
            for child in node.children
            if isinstance(child, Node) and child.tag != 'input'
        ]

    shapes = {json.dumps(slots(card)) for card in cards(tree(browser)).values()}

    assert len(shapes) == 1


def test_the_lines_are_cut_and_whole_on_hover(browser, dev) -> None:
    long = 'x' * 200
    browser.post(
        '/__fake/accounts',
        json={
            'sub': f'dev-{long}',
            'email': f'{long}@dev.applika.dev',
            'name': f'Long {long}',
            'preferred_username': long,
        },
    )
    card = cards(tree(browser))[f'dev-{long}']

    for value in (f'Long {long}', f'@{long}', f'{long}@dev.applika.dev'):
        node = next(n for n in card.walk() if n.attrs.get('title') == value)
        assert 'clip' in node.classes
        assert node.text == value
    sub = card.one('span', class_='mono')
    assert {'clip'} <= sub.classes
    assert sub.attrs['title'] == f'dev-{long}'
    assert sub.text == f'dev-{long}'
    note = card.one('p', class_='note')
    assert 'clamp2' in note.classes


def test_the_facts_rows_hold_only_a_term_and_its_detail(browser) -> None:
    """Each row of a card's <dl> is a <div> of one <dt> and one <dd>, as
    HTML allows: the icon, the value and the verified check sit in the
    <dd>."""
    emails = {person['sub']: person['email'] for person in PEOPLE}
    found = cards(tree(browser))

    assert set(found) == set(emails)
    for sub_value, card in found.items():
        rows = [c for c in card.one('dl').children if isinstance(c, Node)]
        assert [row.tag for row in rows] == ['div', 'div']
        for row in rows:
            parts = [c for c in row.children if isinstance(c, Node)]
            assert [part.tag for part in parts] == ['dt', 'dd']
            assert not [c for c in row.children if isinstance(c, str)]
        email, sub = (row.one('dd') for row in rows)
        assert [c.tag for c in email.children if isinstance(c, Node)] == [
            'svg',
            'span',
            'span',
        ]
        assert email.one(data_badge='verified').parent is email
        value = email.one('span', class_='clip')
        assert value.text == value.attrs['title'] == emails[sub_value]
        assert [c.tag for c in sub.children if isinstance(c, Node)] == [
            'svg',
            'span',
        ]
        assert sub.one('span', class_='mono').text == sub_value


# --------------------------------------------------------------------------
# What a card shows, and never shows
# --------------------------------------------------------------------------


def test_the_badges_of_each_person(browser) -> None:
    found = cards(tree(browser))

    assert badges(found[ANA]) == ['PSP']
    assert badges(found['dev-bruno-tavares']) == ['BASE']
    assert badges(found['dev-carla-mendes']) == ['STARTER']
    assert badges(found['dev-diego-alves']) == ['FREE']
    assert badges(found[GABI]) == ['No membership']
    assert badges(found[HELENA]) == ['PSP', 'Email not verified']
    assert badges(found[IGOR]) == ['BASE', 'Refuses sign-in']
    membership = found[GABI].one(data_badge='membership')
    assert 'badge-dash' in membership.classes
    assert 'badge-primary' in found[ANA].one(data_badge='membership').classes
    assert 'badge-accent' in found[IGOR].one(data_badge='membership').classes
    for sub, card in found.items():
        assert card.one(data_badge='verified').hidden is (sub == HELENA)


def test_changed_compares_with_the_file(browser) -> None:
    browser.post(f'/__fake/accounts/{ANA}', json={'membership': 'FREE'})
    browser.post(f'/__fake/accounts/{IGOR}', json={'deny': False})

    found = cards(tree(browser))
    assert badges(found[ANA]) == ['FREE', 'Changed']
    assert badges(found[IGOR]) == ['BASE', 'Changed']
    assert badges(found[HELENA]) == ['PSP', 'Email not verified']
    ana = found[ANA].attrs
    assert json.loads(ana['data-state']) == {
        'membership': 'FREE',
        'email_verified': True,
        'deny': False,
    }
    assert json.loads(ana['data-file'])['membership'] == 'PSP'

    # Back to the file's values: not changed any more.
    browser.post(f'/__fake/accounts/{ANA}', json={'membership': 'PSP'})
    assert badges(cards(tree(browser))[ANA]) == ['PSP']


def test_an_account_the_file_does_not_hold_is_never_changed(browser) -> None:
    browser.post(
        '/__fake/accounts', json={'sub': 'bl-extra', 'email': 'e@x.test'}
    )
    browser.post('/__fake/accounts/bl-extra', json={'deny': True})

    card = cards(tree(browser))['bl-extra']
    assert card.attrs['data-file'] == 'null'
    assert badges(card) == ['No membership', 'Refuses sign-in']
    # No name: the card shows the sub, and the first name is the sub.
    assert card.one('h2').text == 'bl-extra'
    assert card.one('button', type='submit').attrs['aria-label'] == (
        'Sign in as bl-extra'
    )


def test_claims_are_what_the_fake_signs_now_and_never_a_token(
    browser,
) -> None:
    browser.post(f'/__fake/accounts/{ANA}', json={'membership': None})
    browser.post(f'/__fake/accounts/{HELENA}', json={'email_verified': True})
    grants = {sub: grant(browser, sub) for sub in (ANA, HELENA)}
    response = open_page(browser)
    found = cards(parse(response.text))

    for sub, tokens in grants.items():
        signed = claims_of(browser, tokens['id_token'])
        shown = json.loads(found[sub].attrs['data-claims'])
        # The claims the fake signs, in the order it writes them.
        assert list(shown.items()) == [
            (k, v) for k, v in signed.items() if k not in ENVELOPE
        ]
        for name in ('access_token', 'refresh_token', 'id_token'):
            assert tokens[name] not in response.text
    assert 'borderless_membership' not in json.loads(
        found[ANA].attrs['data-claims']
    )
    assert CLIENT_SECRET not in response.text
    for word in ('password', 'seedRefreshToken', 'access_token', 'admin'):
        assert word not in response.text


def test_the_claims_dialog(browser) -> None:
    root = tree(browser)
    dialog = root.one('dialog', id='claims')

    assert {'modal', 'modal-bottom', 'md:modal-middle'} <= dialog.classes
    text = ' '.join(dialog.text.split())
    assert '’s id_token claims' in text
    assert 'What the fake signs now, changes included.' in text
    assert 'Plus iss, aud, iat, exp and nonce. No token value is shown.' in text
    assert 'Sign in as' in text
    assert dialog.one('pre', class_='claims')
    buttons = cards(root)[HELENA].all('button', data_action='claims')
    assert buttons[0].attrs['aria-label'] == 'Show Helena’s id_token claims'
    assert buttons[0].attrs['title'] == 'id_token claims'


# --------------------------------------------------------------------------
# The browser's session: never back on its own
# --------------------------------------------------------------------------


def test_the_page_never_sends_anyone_back_on_its_own(browser) -> None:
    signed_in_as(browser, ANA)

    for prompt in (None, 'login', 'consent'):
        response = open_page(browser, prompt=prompt)
        assert response.status_code == 200
        assert 'location' not in response.headers
        assert len(cards(parse(response.text))) == 8


def test_continue_as_names_the_session_person(browser) -> None:
    assert not tree(browser).all('section', aria_label='This browser')

    signed_in_as(browser, ANA)
    root = tree(browser)
    bar = root.one('section', aria_label='This browser')

    text = ' '.join(bar.text.split())
    assert 'This browser is signed in to the fake as Ana Ribeiro.' in text
    assert 'The dev page asks every time, so you can switch.' in text
    assert bar.one('b').text == 'Ana Ribeiro'
    assert bar.one('button', type='submit').text == 'Continue as Ana'
    assert bar.one('button', data_action='forget').text == 'Forget this browser'
    assert form_data(bar.one('form')) == {**authorize_params(), 'account': ANA}
    assert bar.one('img').attrs['src'] == f'/__fake/avatars/{ANA}.svg'
    # Continue as: one click, back to Applika as Ana.
    form = bar.one('form')
    back = answer(browser.post(form.attrs['action'], data=form_data(form)))
    assert 'code' in back


def test_continue_as_someone_who_now_refuses_sends_the_refusal(
    browser,
) -> None:
    signed_in_as(browser, ANA)
    browser.post(f'/__fake/accounts/{ANA}', json={'deny': True})

    bar = tree(browser).one('section', aria_label='This browser')
    form = bar.one('form')
    back = answer(browser.post(form.attrs['action'], data=form_data(form)))

    assert back['error'] == 'access_denied'
    assert 'code' not in back


def test_an_unverified_email_still_gets_a_code(browser) -> None:
    browser.post(f'/__fake/accounts/{ANA}', json={'email_verified': False})
    back = answer(card_sign_in(browser, tree(browser), ANA))

    claims = claims_of(
        browser, exchange(browser, back['code']).json()['id_token']
    )
    assert claims['email_verified'] is False


def test_prompt_none_answers_as_today(browser) -> None:
    response = open_page(browser, prompt='none')
    assert answer(response)['error'] == 'login_required'

    signed_in_as(browser, ANA)
    response = open_page(browser, prompt='none')
    assert 'code' in answer(response)

    browser.post(f'/__fake/accounts/{ANA}', json={'deny': True})
    assert answer(open_page(browser, prompt='none'))['error'] == (
        'access_denied'
    )


def test_forget_this_browser_drops_the_session_and_its_cookie(
    browser, dev
) -> None:
    signed_in_as(browser, ANA)

    response = browser.post('/__fake/forget-browser')

    assert response.status_code == 200
    assert response.json() == {'forgotten': True}
    assert response.headers['set-cookie'] == COOKIE_CLEARED
    assert dev.sessions == {}
    assert not tree(browser).all('section', aria_label='This browser')
    again = browser.post('/__fake/forget-browser')
    assert again.json() == {'forgotten': False}
    assert again.headers['set-cookie'] == COOKIE_CLEARED


def test_a_session_cookie_the_fake_forgot_shows_no_bar(browser) -> None:
    browser.cookies.set(
        SESSION_COOKIE, 'not-a-session', domain='borderless.test'
    )
    assert not tree(browser).all('section', aria_label='This browser')


# --------------------------------------------------------------------------
# No email and password form
# --------------------------------------------------------------------------


def test_there_is_no_email_and_password_form(browser) -> None:
    root = tree(browser)

    for node in root.all('input'):
        assert node.attrs.get('name') not in ('email', 'password')
        assert node.attrs.get('type') != 'password'
    assert not root.all('label', for_='email')


def test_a_dev_person_never_signs_in_by_email_and_password(browser) -> None:
    for password in ('', 'anything'):
        response = browser.post(
            AUTHORIZE,
            data={
                **authorize_params(),
                'email': 'ana.ribeiro@dev.applika.dev',
                'password': password,
            },
        )
        assert response.status_code == 401
        assert 'set-cookie' not in response.headers
        assert dev_page.UNKNOWN_PERSON in response.text


def test_a_card_of_someone_gone_is_401_with_the_cards(browser) -> None:
    response = browser.post(
        AUTHORIZE, data={**authorize_params(), 'account': 'dev-nobody'}
    )
    root = parse(response.text)

    assert response.status_code == 401
    assert root.one(role='alert').text == dev_page.UNKNOWN_PERSON
    assert len(cards(root)) == 8


# --------------------------------------------------------------------------
# Search and filters
# --------------------------------------------------------------------------


def test_the_filters_count_their_people(browser) -> None:
    root = tree(browser)
    group = root.one(role='group')
    counts = {
        tab.attrs['data-tab']: (tab.children[0], tab.one(data_count='').text)
        for tab in group.all('button')
    }

    assert group.attrs['aria-label'] == 'Filter by membership'
    assert counts == {
        'all': ('All ', '8'),
        'PSP': ('PSP ', '3'),
        'BASE': ('BASE ', '2'),
        'STARTER': ('STARTER ', '1'),
        'FREE': ('FREE ', '1'),
        'edge': ('Edge cases ', '3'),
    }
    assert group.one(data_tab='all').attrs['aria-pressed'] == 'true'


def test_the_counts_follow_the_changes(browser) -> None:
    browser.post(f'/__fake/accounts/{ANA}', json={'membership': None})
    group = tree(browser).one(role='group')

    assert group.one(data_tab='PSP').one(data_count='').text == '2'
    assert group.one(data_tab='edge').one(data_count='').text == '4'


def test_search_reads_name_username_and_email(browser) -> None:
    root = tree(browser)
    search = root.one('input', id='q')

    assert search.attrs['type'] == 'search'
    assert search.attrs['placeholder'] == 'Search name, @username or email'
    assert root.one('label', for_='q').text == 'Search people'
    assert cards(root)[ANA].attrs['data-search'] == (
        'ana ribeiro @ana.ribeiro ana.ribeiro@dev.applika.dev'
    )
    no_match = root.one(data_nomatch='')
    assert no_match.hidden
    assert 'No one matches this search and filter.' in no_match.text
    assert no_match.one('button').text == 'Show everyone'


# --------------------------------------------------------------------------
# The quick controls and the reset
# --------------------------------------------------------------------------


def test_the_quick_controls(browser) -> None:
    menu = tree(browser).one('dialog', id='menu')
    options = [
        (option.attrs['value'], option.text)
        for option in menu.one('select').all('option')
    ]

    assert options == [
        ('PSP', 'PSP'),
        ('BASE', 'BASE'),
        ('STARTER', 'STARTER'),
        ('FREE', 'FREE'),
        ('', 'No claim'),
    ]
    switches = menu.all('input', role='switch')
    assert [s.attrs['data-control'] for s in switches] == [
        'email_verified',
        'deny',
    ]
    text = ' '.join(menu.text.split())
    for line in (
        'Change for this run',
        'Membership',
        'Email verified',
        'Off: Applika refuses the sign-in.',
        'Refuse sign-in',
        'Borderless answers access_denied.',
        'End ’s sessions',
        'Applika’s next refresh fails, so signs in again.',
        'Undo changes to',
        'Changes last until Reset fake or a restart of the fake.',
    ):
        assert line in text
    assert menu.one(data_action='undo').hidden
    assert menu.one('h3').attrs['id'] == menu.attrs['aria-labelledby']


@pytest.mark.parametrize(
    ('changes', 'line'),
    [
        ([], 'No account is changed right now.'),
        (
            [(ANA, {'membership': 'FREE'})],
            '1 changed account goes back to dev-accounts.json.',
        ),
        (
            [(ANA, {'membership': 'FREE'}), (IGOR, {'deny': False})],
            '2 changed accounts go back to dev-accounts.json.',
        ),
    ],
)
def test_the_reset_says_what_ends_and_how_many_go_back(
    browser, changes, line
) -> None:
    for sub, change in changes:
        browser.post(f'/__fake/accounts/{sub}', json=change)
    dialog = tree(browser).one('dialog', id='reset')

    # A bottom sheet on a phone, centred from 768 px up.
    assert {'modal', 'modal-bottom', 'md:modal-middle'} <= dialog.classes
    assert dialog.attrs['role'] == 'alertdialog'
    assert dialog.one('h2').text == 'Reset the fake?'
    text = ' '.join(dialog.text.split())
    assert (
        'Every account goes back to dev-accounts.json, and every grant, '
        'code and browser session ends.'
    ) in text
    assert 'The fake’s clock and log are cleared too.' in text
    assert dialog.one(data_fill='reset-line').text == line
    assert dialog.one('button', data_action='reset-confirm').text.strip() == (
        'Reset fake'
    )


def test_reset_fake_brings_the_roster_back(browser, dev) -> None:
    signed_in_as(browser, ANA)
    browser.post(f'/__fake/accounts/{ANA}', json={'membership': 'FREE'})

    browser.post('/__fake/reset')

    root = tree(browser)
    assert badges(cards(root)[ANA]) == ['PSP']
    assert not root.all('section', aria_label='This browser')


def test_a_change_in_one_tab_shows_in_the_other_at_its_next_load(
    dev,
) -> None:
    app = create_app(dev, 'dev')
    one = TestClient(app, base_url=BASE, follow_redirects=False)
    other = TestClient(app, base_url=BASE, follow_redirects=False)
    assert badges(cards(tree(other))[ANA]) == ['PSP']

    one.post(f'/__fake/accounts/{ANA}', json={'membership': 'BASE'})

    assert badges(cards(tree(other))[ANA]) == ['BASE', 'Changed']


# --------------------------------------------------------------------------
# The page itself
# --------------------------------------------------------------------------


def test_the_page_says_it_is_a_local_fake(browser) -> None:
    root = tree(browser)
    note = root.one(role='note')

    assert 'alert-warning' in note.classes
    assert note.one('b').text == 'Local development only.'
    text = ' '.join(note.text.split())
    assert (
        'This is not Borderless. Every account, membership and token here is '
        'made up, and nothing reaches the real Borderless.'
    ) in text
    assert (
        'Not Borderless: every account, membership and token here is made up.'
    ) in text
    assert root.one('h1').text == 'Choose who signs in to Applika'
    intro = ' '.join(root.one(class_='intro').text.split())
    assert f'Client applika-fake-client, back to {REDIRECT}' in intro


def test_the_header_names_the_fake_and_where_it_runs() -> None:
    fake = FakeBorderless(DEV_CONFIG, 'http://127.0.0.1:8081/api/auth')
    client = TestClient(
        create_app(fake, 'dev'),
        base_url='http://127.0.0.1:8081',
        follow_redirects=False,
    )
    response = client.get(
        '/api/auth/oauth2/authorize', params=authorize_params()
    )
    root = parse(response.text)

    assert root.one('title').text == 'Fake Borderless — dev sign-in'
    assert root.one(class_='brand-name').text == 'Fake Borderless'
    where = root.one(class_='brand-where')
    assert where.text == 'dev sign-in · 127.0.0.1:8081'
    # A phone shows the port only.
    assert where.one('span').classes == {'hide-phone'}
    reset = root.one('button', data_action='reset')
    assert reset.attrs['aria-label'] == 'Reset fake'
    assert reset.one('span', class_='hide-phone').text == 'Reset fake'


def test_the_empty_roster_says_how_to_add_people() -> None:
    fake = FakeBorderless({**DEV_CONFIG, 'accounts': []}, ISSUER)
    client = TestClient(create_app(fake, 'dev'), base_url=BASE)
    root = tree(client)

    assert not root.all('article')
    assert not root.all(data_nomatch='')
    empty = root.one(class_='empty')
    assert empty.one('h2').text == 'No accounts to show'
    text = ' '.join(empty.text.split())
    assert (
        'The fake read dev-accounts.json and found no accounts. Add some '
        'there, then restart the fake:'
    ) in text
    assert empty.one('code').text == 'docker compose restart borderless-fake'
    counts = {
        t.attrs['data-tab']: t.one(data_count='').text
        for t in root.all('button', class_='tab')
    }
    assert set(counts.values()) == {'0'}


def test_markup_from_an_account_is_plain_text(browser) -> None:
    browser.post(
        '/__fake/accounts',
        json={
            'sub': 'bl-x',
            'email': 'x@x.test',
            'name': '<img src=x onerror=alert(1)>',
            'preferred_username': '"><script>alert(1)</script>',
        },
    )
    response = open_page(browser)

    assert '<img src=x' not in response.text
    assert '<script>alert' not in response.text
    card = cards(parse(response.text))['bl-x']
    assert card.one('h2').text == '<img src=x onerror=alert(1)>'


def test_the_page_is_never_cached_and_loads_only_from_the_fake(
    browser,
) -> None:
    response = open_page(browser)

    assert response.headers['cache-control'] == 'no-store'
    csp = response.headers['content-security-policy']
    assert "default-src 'none'" in csp
    assert "script-src 'self'" in csp
    assert "style-src 'self'" in csp
    assert "img-src 'self' data:" in csp


def no_url_from_elsewhere(text: str) -> None:
    root = parse(text)
    for node in root.walk():
        for name in ('src', 'href'):
            value = node.attrs.get(name)
            if value is not None:
                assert value.startswith('/__fake/') or value == 'data:,', value
        assert node.tag not in ('iframe', 'object', 'embed', 'base')
        assert 'style' not in node.attrs
        assert not any(name.startswith('on') for name in node.attrs)
    for script in root.all('script'):
        assert script.attrs['src'] == '/__fake/static/dev.js'
        assert not script.text
    assert '@import' not in text
    assert 'url(' not in text


def test_no_page_loads_anything_from_elsewhere(browser) -> None:
    signed_in_as(browser, ANA)
    pages = [
        open_page(browser),
        open_page(browser, redirect_uri='https://elsewhere.test/cb'),
        open_page(browser, client_id='someone-else'),
        browser.post(AUTHORIZE, data={**authorize_params(), 'account': 'x'}),
    ]
    for response in pages:
        assert response.headers['content-type'] == 'text/html; charset=utf-8'
        no_url_from_elsewhere(response.text)
    links = [
        node.attrs['href']
        for node in parse(pages[0].text).all('link', rel='stylesheet')
    ]
    assert links == ['/__fake/static/daisyui.css', '/__fake/static/app.css']


# --------------------------------------------------------------------------
# The page a sign-in that cannot start answers
# --------------------------------------------------------------------------


def test_an_unregistered_return_address_shows_what_to_fix(browser) -> None:
    sent = 'https://dev-tunnel.example.test/cb?x="><script>alert(1)</script>'
    response = open_page(browser, redirect_uri=sent)
    root = parse(response.text)

    assert response.status_code == 400
    assert 'location' not in response.headers
    assert '<script>alert' not in response.text
    assert root.one('h1').text == 'This sign-in can’t start'
    assert ' '.join(root.one(role='alert').text.split()) == (
        'redirect_uri is not registered for the client applika-fake-client.'
    )
    assert root.one('code', class_='sent').text == sent
    assert [li.text for li in root.one('ul').all('li')] == (
        DEV_CONFIG['client']['redirect_uris']
    )
    steps = ' '.join(root.one('ol').text.split())
    assert (
        'Set BORDERLESS_REDIRECT_URI in .env to a registered one, or' in steps
    )
    assert (
        'add yours to the client’s redirect_uris in dev-accounts.json, then '
        'run docker compose restart borderless-fake.'
    ) in steps
    assert response.headers['cache-control'] == 'no-store'
    # The same page on the form, and nothing sent back.
    posted = browser.post(
        AUTHORIZE,
        data={**authorize_params(redirect_uri=sent), 'account': ANA},
    )
    assert posted.status_code == 400
    assert 'This sign-in can’t start' in posted.text
    assert 'set-cookie' not in posted.headers


def test_an_unknown_client_shows_what_the_fake_expects(browser) -> None:
    response = open_page(browser, client_id='<b>someone-else</b>')
    root = parse(response.text)

    assert response.status_code == 400
    sent, expected = root.all('code', class_='sent')
    assert sent.text == '<b>someone-else</b>'
    assert '<b>someone-else' not in response.text
    heads = [h.text for h in root.one('section').all('h2')]
    assert heads == ['Applika sent', 'The fake expects', 'To fix it']
    assert expected.text == 'applika-fake-client'
    steps = [' '.join(li.text.split()) for li in root.one('ol').all('li')]
    assert steps == [
        'Set BORDERLESS_CLIENT_ID in .env to applika-fake-client, the '
        'fake’s made-up client, or',
        'point Applika at a real Borderless instead of the fake: its client '
        'id goes in .env only, never in a file git tracks.',
    ]
    # A real client id is a credential: the fix never puts one in the
    # roster file, which git tracks.
    assert 'dev-accounts.json' not in root.one('ol').text
    assert root.one(role='alert').one('b').text == 'Unknown client_id'


def test_a_missing_client_id_says_none_was_sent(browser) -> None:
    response = open_page(browser, client_id=None)

    assert response.status_code == 400
    assert 'No client_id.' in response.text


def test_the_e2e_page_keeps_its_one_line_error(client) -> None:
    response = client.get(
        AUTHORIZE, params=authorize_params(redirect_uri='https://x.test/')
    )
    assert response.status_code == 400
    assert '<p role="alert">redirect_uri is not registered</p>' in response.text
    assert 'can’t start' not in response.text


# --------------------------------------------------------------------------
# The faces, as the page and as the id_token's picture
# --------------------------------------------------------------------------


def test_the_dev_id_token_pictures_the_face(browser) -> None:
    claims = claims_of(browser, grant(browser, ANA)['id_token'])
    assert claims['picture'] == f'{PUBLIC}/__fake/avatars/{ANA}.svg'


@pytest.mark.parametrize(
    'sub', ['a b', 'José Ñúñez', '<b>x|auth0', 'q?x=1#y', 'x' * 256]
)
def test_any_account_s_face_is_where_its_card_and_token_point(
    browser, sub
) -> None:
    created = browser.post(
        '/__fake/accounts', json={'sub': sub, 'email': 'odd@dev.applika.dev'}
    )
    assert created.status_code == 201
    src = cards(tree(browser))[sub].one('img').attrs['src']
    picture = claims_of(browser, grant(browser, sub)['id_token'])['picture']

    assert picture == f'{PUBLIC}{src}'
    for path in (src, urlsplit(picture).path):
        response = browser.get(path)
        assert response.status_code == 200, path
        assert response.text == avatar_svg(sub)


def test_without_a_public_url_the_picture_is_on_the_issuer() -> None:
    fake = FakeBorderless(DEV_CONFIG, ISSUER)
    client = TestClient(
        create_app(fake, 'dev'), base_url=BASE, follow_redirects=False
    )
    claims = claims_of(client, grant(client, ANA)['id_token'])
    assert claims['picture'] == f'{BASE}/__fake/avatars/{ANA}.svg'


def test_the_e2e_id_token_keeps_its_claims(client) -> None:
    claims = claims_of(client, grant(client)['id_token'])
    assert claims['picture'] is None


# --------------------------------------------------------------------------
# The page's own files, and what the e2e app does not serve
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ('name', 'media_type'),
    [
        ('daisyui.css', 'text/css; charset=utf-8'),
        ('app.css', 'text/css; charset=utf-8'),
        ('dev.js', 'text/javascript; charset=utf-8'),
    ],
)
def test_the_static_files(browser, name, media_type) -> None:
    response = browser.get(f'/__fake/static/{name}')

    assert response.status_code == 200
    assert response.headers['content-type'] == media_type
    assert response.content == (PROJECT_DIR / 'static' / name).read_bytes()


@pytest.mark.parametrize(
    'name', ['nope.css', 'daisyui.LICENSE', '..', '%2E%2E%2Fapp.css', 'x']
)
def test_anything_else_under_static_is_404(browser, name) -> None:
    response = browser.get(f'/__fake/static/{name}')
    assert response.status_code == 404
    assert response.json() == {'error': 'not_found'}


def test_daisyui_is_vendored_pinned_with_its_licence() -> None:
    css = (PROJECT_DIR / 'static' / 'daisyui.css').read_text(encoding='utf-8')
    licence = (PROJECT_DIR / 'static' / 'daisyui.LICENSE').read_text()

    assert css.startswith('/*! 🌼 daisyUI 5.6.14 - MIT License */')
    assert licence.startswith('MIT License')
    assert 'Pouya Saadeghi' in licence
    assert '@import' not in css
    for url in re.findall(r'url\(([^)]*)', css):
        assert url.startswith(('"data:', '%23')), url


def test_the_page_scripts_and_styles_reach_nothing_else() -> None:
    for name in ('app.css', 'dev.js'):
        text = (PROJECT_DIR / 'static' / name).read_text(encoding='utf-8')
        assert 'http' not in text
        assert '@import' not in text
        assert 'url(' not in text
    script = (PROJECT_DIR / 'static' / 'dev.js').read_text(encoding='utf-8')
    paths = set(re.findall(r"[`'](/__fake/[a-z-]+)", script))
    assert paths == {
        '/__fake/accounts',
        '/__fake/grants',
        '/__fake/reset',
        '/__fake/forget-browser',
    }
    assert 'innerHTML' not in script
    assert 'eval(' not in script


@pytest.mark.parametrize(
    ('method', 'path'),
    [
        ('GET', '/__fake/static/app.css'),
        ('GET', f'/__fake/avatars/{ANA}.svg'),
        ('POST', '/__fake/forget-browser'),
    ],
)
def test_the_e2e_app_serves_none_of_the_dev_routes(
    client, method, path
) -> None:
    response = client.request(method, path)
    assert response.status_code == 404
    assert response.json() == {'error': 'not_found'}


# --------------------------------------------------------------------------
# The layout rules the stylesheet carries (desktop and phone)
# --------------------------------------------------------------------------


def test_the_stylesheet_carries_the_design_rules() -> None:
    css = (PROJECT_DIR / 'static' / 'app.css').read_text(encoding='utf-8')
    flat = ' '.join(css.split())
    phone = flat[flat.index('@media (width < 768px)') :]

    assert '--radius-box: 0;' in flat
    assert '--size: 44px;' in flat
    assert '.tabs { --tab-height: 44px; }' in flat
    assert 'grid-template-columns: repeat(auto-fill, minmax(272px, 1fr));' in (
        flat
    )
    assert 'grid-auto-rows: 1fr;' in flat
    assert '@media (prefers-color-scheme: dark)' in flat
    assert 'ui-sans-serif, system-ui' in flat
    assert 'ui-monospace' in flat
    assert '-webkit-line-clamp: 2;' in flat
    assert 'text-overflow: ellipsis;' in flat
    # The badges: a fixed box of two 22 px rows and the gap, wrapping, the
    # same on every card; three rows where the card is too narrow for the
    # widest four in two, so no badge is ever cut off.
    assert (
        '.badges { height: 50px; display: flex; flex-wrap: wrap;'
        ' align-content: flex-start; gap: 6px; overflow: hidden; }'
    ) in flat
    assert '.badge { --size: 22px;' in flat
    # A facts row: the <dd> lays out the icon, the cut value and the check
    # on one line; the value gives way first.
    assert (
        '.facts dd { margin: 0; height: 100%; display: flex;'
        ' align-items: center; gap: 8px; }'
    ) in flat
    assert '.facts dd > .clip { flex: 0 1 auto; }' in flat
    assert 'container: person-body / inline-size;' in flat
    assert (
        '@container person-body (width < 254px) { .badges { height: 78px; } }'
    ) in flat
    # The filter tabs stay on one row, as wide as they need, and the row
    # scrolls sideways when it is wider than the page.
    assert '.tabs-scroll { max-width: 100%; overflow-x: auto; }' in flat
    assert '.tabs-box { flex-wrap: nowrap; width: max-content;' in flat
    # Phone: one column, search full width, the tabs scroll sideways, the
    # reset an icon button.
    assert 'grid-template-columns: minmax(0, 1fr);' in phone
    assert '.search { flex: none; max-width: none; }' in phone
    assert '.tabs-scroll { max-width: none; margin: 0 -16px;' in phone
    assert '.reset-open { width: var(--size); padding: 0; }' in phone
    assert '.hide-phone { display: none; }' in phone


def declarations(block: str) -> dict[str, str]:
    """A CSS block's ``name: value`` pairs."""
    found: dict[str, str] = {}
    for part in block.split(';'):
        name, colon, value = part.partition(':')
        if colon:
            found[name.strip()] = ' '.join(value.split())
    return found


def oklch(value: str) -> tuple[float, float, float]:
    """An ``oklch(L% C H)`` colour as numbers: daisyUI writes ``.016``
    where app.css writes ``0.016``."""
    match = re.fullmatch(r'oklch\((\S+)% (\S+) (\S+)\)', value)
    assert match, value
    lightness, chroma, hue = (float(n) for n in match.groups())
    return lightness, chroma, hue


def test_the_dark_tokens_are_daisyui_s_own() -> None:
    """app.css copies daisyUI's dark theme into its prefers-color-scheme
    block (the page has no switch to set data-theme); each colour is the
    one daisyui.css holds, and none is missing or added."""
    static = PROJECT_DIR / 'static'
    daisy = (static / 'daisyui.css').read_text(encoding='utf-8')
    css = (static / 'app.css').read_text(encoding='utf-8')
    css = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
    (theme,) = re.findall(r'\[data-theme=dark\]\{([^}]*)\}', daisy)
    (ours,) = re.findall(
        r'@media \(prefers-color-scheme: dark\) \{\s*:root \{([^}]*)\}', css
    )
    theme_tokens = declarations(theme)
    our_tokens = declarations(ours)
    colours = {name for name in theme_tokens if name.startswith('--color-')}

    assert len(colours) == 20
    assert set(our_tokens) == colours | {'color-scheme'}
    assert our_tokens['color-scheme'] == theme_tokens['color-scheme'] == 'dark'
    for name in sorted(colours):
        assert oklch(our_tokens[name]) == oklch(theme_tokens[name]), name


def test_the_menu_is_a_bottom_sheet_on_a_phone() -> None:
    script = (PROJECT_DIR / 'static' / 'dev.js').read_text(encoding='utf-8')

    assert "window.matchMedia('(width < 768px)')" in script
    assert "menu.className = 'quick modal modal-bottom';" in script
    assert 'menu.showModal();' in script
    assert "menu.className = 'quick';" in script
    assert 'menu.show();' in script


def test_the_menu_keeps_its_card_in_sight_until_it_closes() -> None:
    script = (PROJECT_DIR / 'static' / 'dev.js').read_text(encoding='utf-8')
    flat = ' '.join(script.split())
    settle = flat[flat.index('function settleMenu(focus)') :]
    settle = settle[: settle.index('function closeMenu')]

    # filter() shows the open menu's card whatever the tab or the search...
    assert 'const kept = menu.open ? current : null;' in flat
    assert 'person === kept ||' in flat
    # ...never leaves focus on a card it hid...
    assert (
        "if (document.activeElement?.closest('article.person')?.hidden) {"
        ' search.focus(); }'
    ) in flat
    # ...and runs again once the menu is closed, focus going back to the ⋯
    # button while its card shows, to the search otherwise.
    assert settle.index('current = null;') < settle.index('filter();')
    assert (
        "if (button.isConnected && !button.closest('article.person').hidden)"
        ' { button.focus(); } else { search.focus(); }'
    ) in settle


# --------------------------------------------------------------------------
# Only the local stack serves it
# --------------------------------------------------------------------------


def fake_command(compose: str) -> list[str]:
    """The `borderless-fake` service's command in a compose file."""
    lines = compose.splitlines()
    start = lines.index('  borderless-fake:')
    command = lines.index('    command:', start)
    args = []
    for line in lines[command + 1 :]:
        if not line.startswith('      - '):
            break
        args.append(line.removeprefix('      - ').strip('"'))
    return args


def test_only_the_local_stack_serves_the_dev_page() -> None:
    repo = PROJECT_DIR.parent
    local = fake_command((repo / 'docker-compose.yml').read_text())
    e2e = fake_command((repo / 'docker-compose.e2e.yml').read_text())
    backend = (repo / 'backend' / 'tests' / 'fake_auth.py').read_text()

    assert local[:2] == ['--page', 'dev']
    assert '--page' not in e2e
    # The backend's test container: the issuer only, today's page.
    assert ".with_command(['--issuer', ISSUER])" in backend
