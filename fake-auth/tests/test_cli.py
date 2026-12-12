"""``python -m fake_auth``: its flags, their defaults, and what it hands
uvicorn. Its request log line carries the method and the path only."""

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from fake_auth import __main__ as cli
from fake_auth.app import create_app
from fake_auth.provider import FakeBorderless
from tests.flow import CONFIG, ISSUER, PROJECT_DIR, basic


def test_the_issuer_is_required(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.parse_args([])
    assert '--issuer' in capsys.readouterr().err


def test_the_defaults() -> None:
    args = cli.parse_args(['--issuer', ISSUER])

    assert args.page == 'e2e'
    assert args.config == PROJECT_DIR / 'data' / 'accounts.json'
    assert args.config.is_file()
    assert args.host == '0.0.0.0'
    assert args.port == 8081
    assert args.public_url is None
    assert args.access_ttl == 3600


def test_every_flag(tmp_path: Path) -> None:
    config = tmp_path / 'accounts.json'
    args = cli.parse_args([
        '--config',
        str(config),
        '--host',
        '127.0.0.1',
        '--port',
        '9001',
        '--issuer',
        ISSUER,
        '--public-url',
        'http://127.0.0.1:8181',
        '--access-ttl',
        '2',
    ])

    assert args.config == config
    assert args.host == '127.0.0.1'
    assert args.port == 9001
    assert args.public_url == 'http://127.0.0.1:8181'
    assert args.access_ttl == 2


def test_the_dev_page_reads_the_dev_roster_by_default(tmp_path) -> None:
    args = cli.parse_args(['--issuer', ISSUER, '--page', 'dev'])

    assert args.page == 'dev'
    assert args.config == PROJECT_DIR / 'data' / 'dev-accounts.json'
    assert args.config.is_file()

    config = tmp_path / 'mine.json'
    chosen = cli.parse_args([
        '--issuer',
        ISSUER,
        '--page',
        'dev',
        '--config',
        str(config),
    ])
    assert chosen.config == config


def test_an_unknown_page_flag_is_refused(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.parse_args(['--issuer', ISSUER, '--page', 'nope'])
    assert "invalid choice: 'nope'" in capsys.readouterr().err


def test_main_serves_the_dev_page(monkeypatch, capsys) -> None:
    served: dict[str, Any] = {}
    monkeypatch.setattr(
        cli.uvicorn, 'run', lambda app, **_: served.update(app=app)
    )

    cli.main(['--issuer', ISSUER, '--page', 'dev'])

    app = served['app']
    fake = app.state.provider
    assert app.state.page == 'dev'
    assert fake.avatars is True
    assert [a['sub'] for a in fake.public_accounts()][0] == 'dev-ana-ribeiro'
    assert len(fake.public_accounts()) == 8
    assert 'dev page' in capsys.readouterr().err


def test_main_serves_the_fake_with_no_access_log(monkeypatch, capsys) -> None:
    served: dict[str, Any] = {}

    def run(app: FastAPI, **options: Any) -> None:
        served['app'] = app
        served.update(options)

    monkeypatch.setattr(cli.uvicorn, 'run', run)
    cli.main([
        '--issuer',
        'http://borderless-fake:8081/api/auth/',
        '--public-url',
        'http://127.0.0.1:8181',
        '--access-ttl',
        '2',
        '--port',
        '9002',
    ])

    assert served['host'] == '0.0.0.0'
    assert served['port'] == 9002
    assert served['access_log'] is False
    fake = served['app'].state.provider
    assert fake.issuer == 'http://borderless-fake:8081/api/auth'
    assert fake.public_url == 'http://127.0.0.1:8181'
    assert fake.access_ttl == 2
    assert [a['sub'] for a in fake.public_accounts()] == [
        a['sub'] for a in CONFIG['accounts']
    ]
    assert served['app'].state.page == 'e2e'
    assert fake.avatars is False
    err = capsys.readouterr().err
    assert 'fake Borderless on port 9002' in err
    assert 'issuer http://borderless-fake:8081/api/auth' in err


def test_main_reads_the_config_it_is_given(monkeypatch, tmp_path) -> None:
    config = tmp_path / 'accounts.json'
    config.write_text(
        '{"client": {"client_id": "c", "client_secret": "s",'
        ' "redirect_uris": []}, "accounts": [{"sub": "only", "email": "o@x"}]}'
    )
    served: dict[str, Any] = {}
    monkeypatch.setattr(
        cli.uvicorn, 'run', lambda app, **_: served.update(app=app)
    )

    cli.main(['--issuer', ISSUER, '--config', str(config)])

    fake = served['app'].state.provider
    assert list(fake.accounts) == ['only']


def test_an_unknown_page_is_refused() -> None:
    with pytest.raises(ValueError, match='unknown page'):
        create_app(FakeBorderless(CONFIG, ISSUER), page='nope')


def test_the_log_line_is_method_and_path_only(capsys) -> None:
    client = TestClient(create_app(FakeBorderless(CONFIG, ISSUER)))

    client.post(
        f'{ISSUER}/oauth2/token?secret=in-query',
        data={'grant_type': 'refresh_token', 'refresh_token': 'tok-123'},
        headers={'Authorization': basic()},
    )
    err = capsys.readouterr().err

    assert err == 'fake-borderless POST /api/auth/oauth2/token\n'
