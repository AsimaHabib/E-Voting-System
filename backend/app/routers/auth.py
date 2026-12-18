"""Registration and login for voters and administrators."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import audit
from ..config import get_settings
from ..database import get_db
from ..deps import ensure_not_locked, get_current_user, user_out
from ..models import STATUS_PENDING, User, utcnow
from ..ratelimit import rate_limit
from ..schemas import AdminLoginIn, LoginIn, RegisterIn, TokenOut, UserOut
from ..security import create_token, hash_password, normalize_cnic, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])

_GENERIC_FAIL = "Invalid credentials"


def _issue(user: User) -> TokenOut:
    s = get_settings()
    return TokenOut(
        access_token=create_token(user.id, "access", s.access_token_minutes, role=user.role),
        expires_in=s.access_token_minutes * 60,
        user=user_out(user),
    )


@router.post(
    "/register",
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("register", 5, 60))],
)
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)):
    existing = db.scalar(
        select(User).where(
            or_(User.cnic == payload.cnic, User.email == payload.email.lower(), User.voter_id == payload.voter_id)
        )
    )
    if existing is not None:
        # Do not reveal which field collided (account enumeration).
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An account with these details already exists. Contact the election office if this is unexpected.",
        )
    user = User(
        role="voter",
        full_name=payload.full_name,
        cnic=payload.cnic,
        email=payload.email.lower(),
        phone=payload.phone,
        voter_id=payload.voter_id,
        password_hash=hash_password(payload.password),
        verification_status=STATUS_PENDING,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with these details already exists.") from None
    audit.log(db, "voter.register", actor=user, request=request, target_type="user", target_id=user.id)
    db.commit()
    return _issue(user)


def _find_voter(db: Session, identifier: str) -> User | None:
    ident = identifier.strip()
    conditions = [User.email == ident.lower(), User.voter_id == ident.upper()]
    try:
        conditions.append(User.cnic == normalize_cnic(ident))
    except ValueError:
        pass
    return db.scalar(select(User).where(User.role == "voter", or_(*conditions)))


def _authenticate(db: Session, user: User | None, password: str, request: Request) -> User:
    s = get_settings()
    if user is not None:
        ensure_not_locked(user.locked_until, "Too many failed sign-in attempts.")
    ok = verify_password(password, user.password_hash if user else None)
    if user is None or not ok:
        if user is not None:
            user.failed_login_count += 1
            if user.failed_login_count >= s.max_login_attempts:
                user.locked_until = utcnow() + timedelta(minutes=s.lockout_minutes)
                user.failed_login_count = 0
                audit.log(db, "auth.lockout", actor=user, request=request, target_type="user", target_id=user.id)
            audit.log(db, "auth.login_failed", actor=user, request=request, target_type="user", target_id=user.id)
            db.commit()
        else:
            audit.log(db, "auth.login_failed", request=request, detail={"known_account": False}, commit=True)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, _GENERIC_FAIL)
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been disabled")
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = utcnow()
    audit.log(db, "auth.login", actor=user, request=request, target_type="user", target_id=user.id)
    db.commit()
    return user


@router.post("/login", response_model=TokenOut, dependencies=[Depends(rate_limit("login", 10, 60))])
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = _authenticate(db, _find_voter(db, payload.identifier), payload.password, request)
    return _issue(user)


@router.post("/admin/login", response_model=TokenOut, dependencies=[Depends(rate_limit("admin-login", 5, 60))])
def admin_login(payload: AdminLoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.role == "admin", User.email == payload.email.lower()))
    user = _authenticate(db, user, payload.password, request)
    return _issue(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user_out(user)
