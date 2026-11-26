"""Database engine and session management."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


DB_CONFIG_ERROR: str | None = None
try:
    engine = _make_engine(get_settings().database_url)
except Exception as exc:  # noqa: BLE001 - a bad DATABASE_URL must not take the whole app down
    _raw = get_settings().database_url
    _shape = "it looks empty" if not _raw else "it should look like postgresql://user:password@host/dbname?sslmode=require"
    DB_CONFIG_ERROR = f"DATABASE_URL could not be read ({type(exc).__name__}): {_shape}"
    engine = _make_engine("sqlite://")
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """For background jobs: commit on success, roll back on error."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
