"""Test setup. Uses TEST_DATABASE_URL (Postgres recommended) or a local SQLite file."""

import os

os.environ.setdefault("DATABASE_URL", os.environ.get("TEST_DATABASE_URL", "sqlite:///./test.db"))
os.environ["AGENT_DEBOUNCE_SECONDS"] = "0"
os.environ["HUMANIZE_DELAYS"] = "false"
os.environ["ENABLE_SCHEDULER"] = "false"
os.environ["AUTO_MIGRATE"] = "false"
os.environ["LLM_PROVIDER"] = ""
os.environ["LLM_API_KEY"] = ""
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["INITIAL_ADMIN_EMAIL"] = ""
os.environ["WHATSAPP_PHONE_NUMBER_ID"] = ""
os.environ["WHATSAPP_ACCESS_TOKEN"] = ""
os.environ["WHATSAPP_APP_SECRET"] = ""
os.environ["GOOGLE_REFRESH_TOKEN"] = ""
os.environ["SMTP_HOST"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User, UserRole  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.services.agent import llm as llm_module  # noqa: E402
from app.services.ratelimit import login_limiter  # noqa: E402

ADMIN_PASSWORD = "AdminPass123"
MEMBER_PASSWORD = "MemberPass123"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    login_limiter._hits.clear()


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture
def admin(db):
    user = User(email="admin@techbuilder.in", name="Vaibhav", password_hash=hash_password(ADMIN_PASSWORD), role=UserRole.admin)
    db.add(user)
    db.commit()
    return user


@pytest.fixture
def member(db):
    user = User(email="member@techbuilder.in", name="Aman", password_hash=hash_password(MEMBER_PASSWORD), role=UserRole.member)
    db.add(user)
    db.commit()
    return user


class CsrfClient(TestClient):
    """TestClient that sends the CSRF header like the real frontend does."""

    def request(self, method, url, **kwargs):
        headers = kwargs.pop("headers", None) or {}
        headers.setdefault("x-tb-csrf", "1")
        return super().request(method, url, headers=headers, **kwargs)


@pytest.fixture
def client():
    with CsrfClient(app) as c:
        yield c


@pytest.fixture
def admin_client(client, admin):
    r = client.post("/api/auth/login", json={"email": admin.email, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
def scripted_llm():
    """Plug a scripted LLM into the agent. Append LLMTurn objects to `.turns`."""
    from app.services.agent.llm import LLMTurn  # noqa: F401

    class Scripted:
        def __init__(self):
            self.turns = []
            self.calls = []

        def complete(self, *, system, messages, tools):
            self.calls.append({"system": system, "messages": [dict(m) for m in messages]})
            if not self.turns:
                raise AssertionError("LLM called more times than scripted")
            return self.turns.pop(0)

    fake = Scripted()
    original = llm_module._llm_factory
    llm_module.set_llm_factory(lambda: fake)
    yield fake
    llm_module.set_llm_factory(original)
