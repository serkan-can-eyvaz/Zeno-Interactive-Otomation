"""Create the first Owner account.

Usage (inside the backend container)::

    docker compose exec backend python -m app.cli.bootstrap \
        --username owner --email owner@example.com \
        --first-name Owner --last-name Account

The password is read from ``BOOTSTRAP_OWNER_PASSWORD`` or prompted securely.
The command refuses to run once the database contains any user, so it cannot
overwrite an existing installation.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import sys

from app.db.seed import seed_roles
from app.db.session import SessionLocal
from app.services.bootstrap_service import BootstrapError, create_first_owner


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create the initial Zeno Control Center owner account."
    )
    parser.add_argument(
        "--username",
        default=os.environ.get("BOOTSTRAP_OWNER_USERNAME"),
        required=not os.environ.get("BOOTSTRAP_OWNER_USERNAME"),
        help="Owner username (or BOOTSTRAP_OWNER_USERNAME).",
    )
    parser.add_argument(
        "--email",
        default=os.environ.get("BOOTSTRAP_OWNER_EMAIL"),
        required=not os.environ.get("BOOTSTRAP_OWNER_EMAIL"),
        help="Owner email (or BOOTSTRAP_OWNER_EMAIL).",
    )
    parser.add_argument(
        "--first-name",
        default=os.environ.get("BOOTSTRAP_OWNER_FIRST_NAME", "Owner"),
    )
    parser.add_argument(
        "--last-name",
        default=os.environ.get("BOOTSTRAP_OWNER_LAST_NAME", "Account"),
    )
    return parser


def _resolve_password() -> str:
    password = os.environ.get("BOOTSTRAP_OWNER_PASSWORD")
    if password:
        return password

    if not sys.stdin.isatty():
        raise BootstrapError(
            "No password provided. Set BOOTSTRAP_OWNER_PASSWORD or run "
            "interactively so the password can be prompted."
        )

    first = getpass.getpass("Owner password: ")
    second = getpass.getpass("Repeat owner password: ")
    if first != second:
        raise BootstrapError("Passwords do not match.")
    return first


async def _run(args: argparse.Namespace, password: str) -> int:
    async with SessionLocal() as db:
        await seed_roles(db)
        await db.commit()
        try:
            user = await create_first_owner(
                db,
                username=args.username,
                email=args.email,
                password=password,
                first_name=args.first_name,
                last_name=args.last_name,
            )
        except BootstrapError as exc:
            print(f"Bootstrap failed: {exc}", file=sys.stderr)
            return 2

    print(f"Owner account created: {user.username} <{user.email}>")
    print("Bootstrap is now disabled; the command will refuse further runs.")
    return 0


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()
    try:
        password = _resolve_password()
    except BootstrapError as exc:
        print(f"Bootstrap failed: {exc}", file=sys.stderr)
        return 2
    return asyncio.run(_run(args, password))


if __name__ == "__main__":
    raise SystemExit(main())
