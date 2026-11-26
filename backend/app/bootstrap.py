"""Self-setup when the app starts: create/upgrade tables and the first admin.

This lets a hosted deploy (e.g. Vercel + Neon) come up without running any command
from your own computer. Both steps are safe to run on every start.
"""

from __future__ import annotations

import logging

from sqlalchemy import text

from app.config import BASE_DIR, get_settings
from app.db import SessionLocal, engine
from app.models import User, UserRole
from app.security import hash_password, validate_password_strength

log = logging.getLogger(__name__)
MIGRATION_LOCK_ID = 7_272_026  # any constant; serialises migrations across instances


def run_migrations() -> None:
    from alembic.config import Config

    from alembic import command

    cfg = Config(str(BASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE_DIR / "alembic"))
    with engine.connect() as conn:
        is_pg = conn.dialect.name == "postgresql"
        if is_pg:  # several serverless instances may start at once
            conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": MIGRATION_LOCK_ID})
        try:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
            conn.commit()
        finally:
            if is_pg:
                conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": MIGRATION_LOCK_ID})
                conn.commit()


def ensure_initial_admin() -> None:
    s = get_settings()
    if not (s.initial_admin_email and s.initial_admin_password):
        return
    with SessionLocal() as db:
        if db.query(User.id).first():
            return  # users already exist: never touch accounts from env vars
        if error := validate_password_strength(s.initial_admin_password):
            log.error("INITIAL_ADMIN_PASSWORD rejected: %s No admin created.", error)
            return
        db.add(User(
            email=s.initial_admin_email.strip().lower(),
            name=s.initial_admin_name.strip() or "Admin",
            password_hash=hash_password(s.initial_admin_password),
            role=UserRole.admin,
        ))
        db.commit()
        log.info("Created initial admin %s", s.initial_admin_email)


def bootstrap() -> None:
    s = get_settings()
    try:
        if s.auto_migrate:
            run_migrations()
        ensure_initial_admin()
    except Exception:  # noqa: BLE001 - keep the app up so /api/health and logs show the problem
        log.exception("Startup setup failed (check DATABASE_URL)")
