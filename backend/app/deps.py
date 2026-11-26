"""FastAPI dependencies: authentication and role checks."""

from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User, UserRole
from app.security import ACCESS_COOKIE, decode_access_token
from app.utils import as_utc


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(ACCESS_COOKIE)
    payload = decode_access_token(token) if token else None
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    user = db.get(User, payload["sub"])
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    # Tokens issued before a password change are no longer valid.
    issued_at = payload.get("iat", 0)
    if as_utc(user.password_changed_at).timestamp() > issued_at + 1:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access required")
    return user
