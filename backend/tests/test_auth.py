from app.models import RefreshToken
from app.security import REFRESH_COOKIE
from tests.conftest import ADMIN_PASSWORD, MEMBER_PASSWORD


def test_login_wrong_password_rejected(client, admin):
    r = client.post("/api/auth/login", json={"email": admin.email, "password": "nope"})
    assert r.status_code == 401
    assert client.get("/api/auth/me").status_code == 401


def test_login_and_me(admin_client, admin):
    r = admin_client.get("/api/auth/me")
    assert r.status_code == 200
    assert r.json()["email"] == admin.email
    assert "password_hash" not in r.json()


def test_unsafe_requests_need_csrf_header(admin_client):
    r = admin_client.post("/api/auth/logout", headers={"x-tb-csrf": ""})
    assert r.status_code == 403


def test_protected_routes_require_login(client):
    for path in ("/api/conversations", "/api/contacts", "/api/dashboard", "/api/settings", "/api/appointments"):
        assert client.get(path).status_code == 401, path


def test_refresh_rotates_and_detects_reuse(client, admin, db):
    client.post("/api/auth/login", json={"email": admin.email, "password": ADMIN_PASSWORD})
    old_refresh = client.cookies.get(REFRESH_COOKIE)

    r = client.post("/api/auth/refresh")
    assert r.status_code == 200
    new_refresh = client.cookies.get(REFRESH_COOKIE)
    assert new_refresh and new_refresh != old_refresh

    # Replaying the old (rotated) token revokes the whole family, including the new one.
    client.cookies.set(REFRESH_COOKIE, old_refresh, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401
    db.expire_all()
    assert db.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count() == 0


def test_logout_revokes_refresh_token(admin_client, db):
    assert admin_client.post("/api/auth/logout").status_code == 204
    db.expire_all()
    assert db.query(RefreshToken).filter(RefreshToken.revoked_at.is_(None)).count() == 0


def test_rate_limit_after_five_failures(client, admin):
    for _ in range(5):
        client.post("/api/auth/login", json={"email": admin.email, "password": "wrong"})
    r = client.post("/api/auth/login", json={"email": admin.email, "password": ADMIN_PASSWORD})
    assert r.status_code == 429


def test_only_admins_create_users(client, member):
    client.post("/api/auth/login", json={"email": member.email, "password": MEMBER_PASSWORD})
    r = client.post("/api/users", json={"email": "x@y.in", "name": "X", "password": "StrongPass123"})
    assert r.status_code == 403


def test_admin_creates_user_with_strong_password(admin_client):
    weak = admin_client.post("/api/users", json={"email": "new@techbuilder.in", "name": "New", "password": "short"})
    assert weak.status_code == 400
    ok = admin_client.post("/api/users", json={"email": "new@techbuilder.in", "name": "New", "password": "StrongPass123"})
    assert ok.status_code == 201
    assert ok.json()["role"] == "member"


def test_cannot_remove_last_admin(admin_client, admin):
    r = admin_client.patch(f"/api/users/{admin.id}", json={"role": "member"})
    assert r.status_code == 400


def test_change_password_invalidates_old_password(admin_client, admin, client):
    r = admin_client.post("/api/auth/change-password", json={"current_password": ADMIN_PASSWORD, "new_password": "BrandNewPass456"})
    assert r.status_code == 204
    assert admin_client.get("/api/auth/me").status_code == 200  # fresh session issued
    admin_client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": admin.email, "password": ADMIN_PASSWORD}).status_code == 401
    assert client.post("/api/auth/login", json={"email": admin.email, "password": "BrandNewPass456"}).status_code == 200


def test_health_reports_setup_problems_without_crashing(client, monkeypatch):
    from app.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "environment", "production")
    monkeypatch.setattr(s, "jwt_secret", "change-me-in-production-please-32+chars")
    body = client.get("/api/health").json()
    assert body["ok"] is False and body["database"] == "ok"
    assert any("JWT_SECRET" in p for p in body["problems"])
    assert any("No users yet" in p for p in body["problems"])
    r = client.post("/api/auth/login", json={"email": "a@b.in", "password": "x"})
    assert r.status_code == 503 and "JWT_SECRET" in r.json()["detail"]
