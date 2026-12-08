"""Audit row each time a signed-in user opens the app or website, or comes
back to it after a while (Audit log page, "app." filter). user.login only
marks a fresh Firebase sign-in, so someone who stays signed in for weeks
left no trace of using the app; these rows are that trace.

The client (frontend AuthContext.jsx) calls this once per launch/page load
and on returning after 5+ minutes in the background."""

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app import models
from app.audit import audit, display_name
from app.auth import get_app_user
from app.db import get_db

router = APIRouter(prefix="/api", tags=["audit-log"])

# Two tabs, or React StrictMode's double effect in development, can report
# the same opening twice within seconds; one row is enough.
_DUPLICATE_WINDOW = timedelta(seconds=60)


class AppOpen(BaseModel):
    trigger: Literal["launch", "resume"] = "launch"


@router.post("/app-open", status_code=204)
def record_app_open(
    body: AppOpen,
    user: models.User = Depends(get_app_user),
    db: Session = Depends(get_db),
) -> None:
    action = "app.open" if body.trigger == "launch" else "app.resume"
    recent = (
        db.query(models.AuditLog.id)
        .filter(
            models.AuditLog.actor_user_id == user.id,
            models.AuditLog.action == action,
            models.AuditLog.created_at >= datetime.now(timezone.utc) - _DUPLICATE_WINDOW,
        )
        .first()
    )
    if recent is not None:
        return
    audit(db, user, action, "user", user.id, label=display_name(user))
    db.commit()
