"""Contact timeline logging."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Activity


def log_activity(
    db: Session,
    contact_id: str,
    kind: str,
    description: str,
    *,
    actor: str = "system",
    actor_user_id: str | None = None,
    data: dict | None = None,
) -> Activity:
    item = Activity(
        contact_id=contact_id,
        kind=kind,
        description=description,
        actor=actor,
        actor_user_id=actor_user_id,
        data=data,
    )
    db.add(item)
    return item
