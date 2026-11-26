"""Team user management (admins only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_admin
from app.models import RefreshToken, User, UserRole
from app.schemas import UserCreate, UserOut, UserUpdate
from app.security import hash_password, validate_password_strength
from app.utils import now_utc

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(User).order_by(User.created_at).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "A user with this email already exists")
    if error := validate_password_strength(body.password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, error)
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password), role=body.role)
    db.add(user)
    db.commit()
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")

    demoting_or_disabling = (body.role == UserRole.member) or (body.is_active is False)
    if demoting_or_disabling and user.role == UserRole.admin:
        active_admins = db.query(User).filter(User.role == UserRole.admin, User.is_active.is_(True)).count()
        if active_admins <= 1:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "There must be at least one active admin")

    if body.name is not None:
        user.name = body.name.strip()
    if body.role is not None:
        user.role = body.role
    if body.is_active is not None:
        user.is_active = body.is_active
    if body.password:
        if error := validate_password_strength(body.password):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, error)
        user.password_hash = hash_password(body.password)
        user.password_changed_at = now_utc()

    if body.is_active is False or body.password:
        db.query(RefreshToken).filter(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).update(
            {RefreshToken.revoked_at: now_utc()}
        )
    db.commit()
    return user
