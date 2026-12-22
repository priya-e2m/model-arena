from __future__ import annotations

import argparse
import sys

from sqlalchemy import select

from app.db import SessionLocal
from app.models import User
from app.services.auth import hash_password


def create_user(email: str, password: str, display_name: str, is_admin: bool = False) -> User:
    norm_email = email.strip().lower()
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long.")
    db = SessionLocal()
    try:
        existing = db.execute(select(User).where(User.email == norm_email)).scalar_one_or_none()
        if existing:
            raise ValueError(f"User with email {norm_email} already exists.")
        user = User(
            email=norm_email,
            display_name=display_name.strip(),
            password_hash=hash_password(password),
            is_active=True,
            role="admin" if is_admin else "user",
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.cli", description="Model Arena CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    cu = subparsers.add_parser("create-user", help="Create a new user")
    cu.add_argument("--email", required=True, help="User email address")
    cu.add_argument("--password", required=True, help="User password (min 10 chars)")
    cu.add_argument("--display-name", required=True, help="Display name")
    cu.add_argument("--admin", action="store_true", help="Grant admin role")

    args = parser.parse_args(argv)
    if args.command == "create-user":
        try:
            user = create_user(
                email=args.email,
                password=args.password,
                display_name=args.display_name,
                is_admin=args.admin,
            )
            print(f"Created {user.role} user {user.email} (id={user.id})")
            return 0
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
