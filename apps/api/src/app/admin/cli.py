"""Create the first admin: python -m app.admin.cli create-admin --email E --name N [--password-stdin]"""

import argparse
import asyncio
import getpass
import sys

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.db import SessionLocal
from app.core.errors import AppError
from app.core.security import hash_password, validate_password
from app.users.models import User
from app.users.repo import UserRepo


async def create_admin(db: AsyncSession, email: str, name: str, password: str) -> User:
    validate_password(password)
    user = await UserRepo(db).create(email, hash_password(password), name, role="admin")
    user.email_verified_at = clock.now()
    await db.commit()
    return user


async def run(email: str, name: str, password: str) -> None:
    async with SessionLocal() as db:
        user = await create_admin(db, email, name, password)
    print(f"Admin {user.email} created.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.admin.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    cmd = sub.add_parser("create-admin")
    cmd.add_argument("--email", required=True)
    cmd.add_argument("--name", required=True)
    cmd.add_argument("--password-stdin", action="store_true")
    args = parser.parse_args()
    password = sys.stdin.readline().rstrip("\n") if args.password_stdin else getpass.getpass()
    try:
        asyncio.run(run(args.email, args.name, password))
    except AppError as e:
        sys.exit(f"Error: {e.message}")


if __name__ == "__main__":
    main()
