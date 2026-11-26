"""Command-line helpers.

    python -m app.cli create-admin --email you@techbuilder.in --name "Vaibhav"
"""

from __future__ import annotations

import argparse
import getpass
import sys

from app.db import session_scope
from app.models import User, UserRole
from app.security import hash_password, validate_password_strength


def create_admin(email: str, name: str) -> None:
    for _ in range(5):
        password = getpass.getpass("Password (hidden as you type): ")
        if error := validate_password_strength(password):
            print(f"  {error} Try again.")
            continue
        if getpass.getpass("Repeat password: ") != password:
            print("  Passwords don't match. Try again.")
            continue
        break
    else:
        sys.exit("Too many attempts.")
    with session_scope() as db:
        existing = db.query(User).filter(User.email == email.lower()).one_or_none()
        if existing:
            existing.role = UserRole.admin
            existing.password_hash = hash_password(password)
            existing.is_active = True
            print(f"Updated existing user {email} to admin.")
        else:
            db.add(User(email=email.lower(), name=name, password_hash=hash_password(password), role=UserRole.admin))
            print(f"Created admin {email}.")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("create-admin", help="Create (or reset) an admin user")
    p.add_argument("--email", required=True)
    p.add_argument("--name", required=True)
    args = parser.parse_args()
    if args.command == "create-admin":
        create_admin(args.email, args.name)


if __name__ == "__main__":
    main()
