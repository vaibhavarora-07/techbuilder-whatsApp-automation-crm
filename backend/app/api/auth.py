"""Authentication: login, refresh-token rotation, logout, current user, password change.

Tokens live in httpOnly cookies, so JavaScript never sees them:
- tb_access: short-lived JWT (default 15 min), sent on every /api request
- tb_refresh: opaque random token (default 7 days), only sent to /api/auth, rotated on each use.
  Re-use of a rotated refresh token revokes the whole token family (theft detection).
"""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user
from app.models import RefreshToken, User, new_id
from app.schemas import ChangePasswordIn, LoginIn, UserOut
from app.security import (
    ACCESS_COOKIE,
    DUMMY_HASH,
    REFRESH_COOKIE,
    create_access_token,
    hash_password,
    hash_refresh_token,
    new_refresh_token,
    validate_password_strength,
    verify_password,
)
from app.services.ratelimit import login_limiter
from app.utils import as_utc, now_utc

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_auth_cookies(response: Response, access: str, refresh: str) -> None:
    s = get_settings()
    response.set_cookie(
        ACCESS_COOKIE, access, max_age=s.access_token_minutes * 60, httponly=True,
        secure=s.cookie_secure, samesite="lax", path="/api",
    )
    response.set_cookie(
        REFRESH_COOKIE, refresh, max_age=s.refresh_token_days * 86400, httponly=True,
        secure=s.cookie_secure, samesite="strict", path="/api/auth",
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/api")
    response.delete_cookie(REFRESH_COOKIE, path="/api/auth")


def _issue_session(db: Session, user: User, response: Response, request: Request, family_id: str | None = None) -> None:
    raw, token_hash = new_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            family_id=family_id or new_id(),
            expires_at=now_utc() + timedelta(days=get_settings().refresh_token_days),
            user_agent=(request.headers.get("user-agent") or "")[:255],
        )
    )
    _set_auth_cookies(response, create_access_token(user.id, user.role.value), raw)


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    if not get_settings().jwt_secret_ok:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Server setup incomplete: JWT_SECRET is missing or shorter than 32 characters. Set it in the hosting settings and redeploy.")
    ip = request.client.host if request.client else "unknown"
    key = f"{body.email.lower()}|{ip}"
    if login_limiter.is_blocked(key):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Try again in 15 minutes.")

    user = db.query(User).filter(User.email == body.email.lower()).one_or_none()
    # Always run a hash check so response time doesn't reveal whether the email exists.
    password_ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not user or not password_ok or not user.is_active:
        login_limiter.hit(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")

    login_limiter.reset(key)
    user.last_login_at = now_utc()
    _issue_session(db, user, response, request)
    db.commit()
    return user


@router.post("/refresh", response_model=UserOut)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(REFRESH_COOKIE)
    if not raw:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No session")

    token = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(raw)).one_or_none()
    if token is None:
        _clear_auth_cookies(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")

    if token.revoked_at is not None:
        # A rotated token was replayed: assume theft and kill the whole family.
        db.query(RefreshToken).filter(
            RefreshToken.family_id == token.family_id, RefreshToken.revoked_at.is_(None)
        ).update({RefreshToken.revoked_at: now_utc()})
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session revoked")

    user = db.get(User, token.user_id)
    if as_utc(token.expires_at) < now_utc() or user is None or not user.is_active:
        token.revoked_at = now_utc()
        db.commit()
        _clear_auth_cookies(response)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")

    token.revoked_at = now_utc()
    _issue_session(db, user, response, request, family_id=token.family_id)
    db.commit()
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(REFRESH_COOKIE)
    if raw:
        token = db.query(RefreshToken).filter(RefreshToken.token_hash == hash_refresh_token(raw)).one_or_none()
        if token and token.revoked_at is None:
            token.revoked_at = now_utc()
            db.commit()
    _clear_auth_cookies(response)
    response.status_code = 204
    return response


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.post("/change-password", status_code=204)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is incorrect")
    if error := validate_password_strength(body.new_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, error)
    user.password_hash = hash_password(body.new_password)
    user.password_changed_at = now_utc()
    # Sign out every other session, then issue a fresh one for this browser.
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).update(
        {RefreshToken.revoked_at: now_utc()}
    )
    db.flush()
    _issue_session(db, user, response, request)
    db.commit()
    response.status_code = 204
    return response
