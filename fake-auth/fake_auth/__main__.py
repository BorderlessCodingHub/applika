"""Run the fake Borderless::

    python -m fake_auth --issuer http://127.0.0.1:8081/api/auth \\
        [--config data/accounts.json] [--host 0.0.0.0] [--port 8081] \\
        [--public-url http://127.0.0.1:8181] [--access-ttl 3600]

Every provider endpoint sits under the issuer's path. ``--public-url`` is
where the browser reaches the fake when the API reaches it by another host
(compose): discovery advertises the sign-in page there.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import uvicorn

from fake_auth.app import create_app
from fake_auth.provider import FakeBorderless, load_config

DEFAULT_CONFIG = Path(__file__).resolve().parents[1] / 'data' / 'accounts.json'


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog='python -m fake_auth',
        description='A fake Borderless OpenID Connect provider (ADR-0026)',
    )
    parser.add_argument('--config', type=Path, default=DEFAULT_CONFIG)
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--port', type=int, default=8081)
    parser.add_argument('--issuer', required=True)
    parser.add_argument('--public-url', default=None)
    parser.add_argument('--access-ttl', type=int, default=3600)
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    provider = FakeBorderless(
        load_config(args.config),
        args.issuer,
        public_url=args.public_url,
        access_ttl=args.access_ttl,
    )
    sys.stderr.write(
        f'fake Borderless on port {args.port}, issuer {provider.issuer}\n'
    )
    # uvicorn's access log prints the query string; the fake's own line
    # (fake_auth.app.RequestLine) prints the method and the path only.
    uvicorn.run(
        create_app(provider),
        host=args.host,
        port=args.port,
        access_log=False,
    )


if __name__ == '__main__':
    main()
