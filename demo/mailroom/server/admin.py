"""Key management on the server. There is no web admin on purpose.

python -m mailroom.server.admin create-key --label "Company X"
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from .access import Access
from .settings import DemoSettings


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mailroom-admin", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create-key")
    create.add_argument("--label", required=True)
    create.add_argument("--days", type=int, default=30)
    create.add_argument("--daily-runs", type=int, default=10)
    commands.add_parser("list-keys")
    revoke = commands.add_parser("revoke-key")
    revoke.add_argument("id", type=int)
    extend = commands.add_parser("extend-key")
    extend.add_argument("id", type=int)
    extend.add_argument("--days", type=int, default=30)
    commands.add_parser("list-reports")
    delete = commands.add_parser("delete-report")
    delete.add_argument("id", type=int)
    args = parser.parse_args(argv)

    settings = DemoSettings.from_env()
    access = Access(
        settings.db_path,
        server_daily_runs=settings.server_daily_runs,
        daily_budget=settings.daily_budget,
    )
    try:
        match args.command:
            case "create-key":
                key = access.create_key(args.label, days=args.days, daily_runs=args.daily_runs)
                # The fragment is not sent to servers, so the key stays out of access logs.
                print(f"{settings.public_url}/#/letter?key={key}")
                print("Shown once. Only a hash is stored.", file=sys.stderr)
            case "list-keys":
                for key_info, used in access.list_keys():
                    state = "revoked" if key_info.revoked else f"until {key_info.expires_at}"
                    usage = f"{used}/{key_info.daily_runs} today"
                    print(key_info.id, usage, state, key_info.label, sep="\t")
            case "revoke-key":
                return _report(access.revoke_key(args.id))
            case "extend-key":
                expires = access.extend_key(args.id, args.days)
                print(expires or "not found")
                return 0 if expires else 1
            case "list-reports":
                for report in access.reports():
                    print(json.dumps(report, ensure_ascii=False))
            case "delete-report":
                return _report(access.delete_report(args.id))
    finally:
        access.close()
    return 0


def _report(found: bool) -> int:
    print("done" if found else "not found")
    return 0 if found else 1


if __name__ == "__main__":
    sys.exit(main())
