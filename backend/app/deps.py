"""Shared FastAPI dependencies: authentication and role-based access control."""
from datetime import datetime

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import User, utcnow
from .schemas import UserOut
from .security import decode_token

bearer = HTTPBearer(auto_error=False)


def mask_cnic(cnic: str | None) -> str | None:
    if not cnic or len(cnic) != 13:
        return None
    return f"{cnic[:5]}-*******-{cnic[-1]}"


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        role=user.role,
        full_name=user.full_name,
        cnic_masked=mask_cnic(user.cnic),
        email=user.email,
        phone=user.phone,
        voter_id=user.voter_id,
        verification_status=user.verification_status,
        is_active=user.is_active,
        biometric_enrolled=user.template is not None,
        created_at=user.created_at,
    )


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated", headers={"WWW-Authenticate": "Bearer"})
    claims = decode_token(creds.credentials, "access")
    user = db.get(User, claims["sub"])
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or disabled")
    # The role is always read from the database, never trusted from the token.
    return user


def require_voter(user: User = Depends(get_current_user)) -> User:
    if user.role != "voter":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Voter access only")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrator access only")
    return user


def get_vote_token_claims(
    x_vote_token: str | None = Header(default=None, alias="X-Vote-Token"),
) -> dict:
    if not x_vote_token:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Biometric verification required before voting",
        )
    return decode_token(x_vote_token, "vote")


def ensure_not_locked(until: datetime | None, message: str) -> None:
    if until is not None and until > utcnow():
        mins = max(1, int((until - utcnow()).total_seconds() // 60) + 1)
        raise HTTPException(status.HTTP_423_LOCKED, f"{message} Try again in about {mins} minute(s).")
