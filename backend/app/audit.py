"""Audit logging. Ballot choices are never recorded - this is enforced, not just promised."""
import json

from fastapi import Request
from sqlalchemy.orm import Session

from .models import AuditLog, User

# Any detail key containing one of these fragments is rejected outright.
_FORBIDDEN_FRAGMENTS = ("candidate", "choice", "ballot", "selection", "voted_for")


def client_ip(request: Request | None) -> str | None:
    if request is None or request.client is None:
        return None
    return request.client.host


def log(
    db: Session,
    action: str,
    *,
    actor: User | None = None,
    request: Request | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    detail: dict | None = None,
    commit: bool = False,
) -> None:
    detail = detail or {}
    for key in detail:
        if any(f in key.lower() for f in _FORBIDDEN_FRAGMENTS):
            raise ValueError(f"Audit detail key '{key}' is not allowed: ballot data must never be logged")
    db.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            actor_role=actor.role if actor else None,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip=client_ip(request),
            detail=json.dumps(detail, default=str)[:2000],
        )
    )
    if commit:
        db.commit()
