"""Iris enrolment, iris verification (authorises a ballot) and the manual fallback process."""
import json
from datetime import timedelta

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import audit
from ..config import Settings, get_settings
from ..database import get_db
from ..deps import ensure_not_locked, require_voter
from ..iris import service as iris
from ..iris.encoding import codes_from_bytes, codes_to_bytes
from ..iris.imageio import ImageRejected, decode_image
from ..models import (
    STATUS_ENROLLED,
    STATUS_PENDING,
    STATUS_VERIFIED,
    BiometricTemplate,
    FallbackRequest,
    IrisChallenge,
    User,
    VerificationSession,
    utcnow,
)
from ..ratelimit import rate_limit
from ..schemas import (
    ChallengeIn,
    ChallengeOut,
    EnrollOut,
    FallbackRedeemIn,
    FallbackRequestIn,
    VerifyOut,
)
from ..security import (
    constant_time_equal,
    create_token,
    decrypt_bytes,
    encrypt_bytes,
    hmac_code,
    verify_password,
)

router = APIRouter(prefix="/api/biometric", tags=["biometric"])

# Failures that say something about the *person* (counted towards lockout), as opposed to
# camera/lighting problems (not counted, so honest users with poor cameras are not locked out).
_COUNTED_FAILURES = {"no_match", "liveness_failed"}


# ------------------------------------------------------------------ helpers
def _read_frames(files: list[UploadFile], settings: Settings, expected: int) -> list[np.ndarray]:
    if len(files) != expected:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Exactly {expected} frames are required")
    frames = []
    for f in files:
        data = f.file.read(settings.max_frame_bytes + 1)
        try:
            frames.append(decode_image(data, settings.max_frame_bytes))
        except ImageRejected as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid frame: {exc}") from None
    return frames


def _consume_challenge(db: Session, user: User, challenge_id: str, purpose: str) -> IrisChallenge:
    """Validate and atomically consume a single-use challenge."""
    ch = db.get(IrisChallenge, challenge_id)
    now = utcnow()
    if ch is None or ch.user_id != user.id or ch.purpose != purpose:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Unknown challenge")
    if ch.expires_at <= now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Challenge expired. Start again.")
    res = db.execute(
        update(IrisChallenge)
        .where(IrisChallenge.id == ch.id, IrisChallenge.consumed.is_(False))
        .values(consumed=True)
    )
    db.commit()
    if res.rowcount != 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "Challenge already used. Start again.")
    # Footage cannot have been captured faster than the schedule plays.
    min_elapsed = get_settings().challenge_min_elapsed_factor * ch.n_frames / ch.fps
    if (now - ch.created_at).total_seconds() < min_elapsed:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Capture was too fast. Start again.")
    return ch


def _issue_vote_session(db: Session, user: User, method: str) -> tuple[str, int]:
    s = get_settings()
    session = VerificationSession(
        user_id=user.id, method=method, expires_at=utcnow() + timedelta(minutes=s.vote_session_minutes)
    )
    db.add(session)
    db.flush()
    token = create_token(user.id, "vote", s.vote_session_minutes, sid=session.id, method=method)
    return token, s.vote_session_minutes * 60


# ------------------------------------------------------------------- routes
@router.get("/status")
def biometric_status(user: User = Depends(require_voter)):
    return {
        "enrolled": user.template is not None,
        "verification_status": user.verification_status,
        "locked_until": user.bio_locked_until,
    }


@router.post(
    "/challenge",
    response_model=ChallengeOut,
    dependencies=[Depends(rate_limit("challenge", 20, 60))],
)
def create_challenge(payload: ChallengeIn, user: User = Depends(require_voter), db: Session = Depends(get_db)):
    s = get_settings()
    ensure_not_locked(user.bio_locked_until, "Biometric verification is temporarily locked.")
    if payload.purpose == "enroll" and user.template is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Iris already enrolled. Ask an administrator to reset it.")
    if payload.purpose == "verify":
        if user.template is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Enrol your iris first")
        if user.verification_status != STATUS_VERIFIED:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Your registration has not been approved yet")
    stimulus = iris.new_stimulus(s)
    ch = IrisChallenge(
        user_id=user.id,
        purpose=payload.purpose,
        stimulus=json.dumps(stimulus),
        n_frames=s.challenge_frames,
        fps=s.challenge_fps,
        expires_at=utcnow() + timedelta(seconds=s.challenge_ttl_seconds),
    )
    db.add(ch)
    db.commit()
    return ChallengeOut(
        challenge_id=ch.id,
        purpose=ch.purpose,
        fps=ch.fps,
        n_frames=ch.n_frames,
        stimulus=stimulus,
        expires_in=s.challenge_ttl_seconds,
    )


@router.post(
    "/enroll",
    response_model=EnrollOut,
    dependencies=[Depends(rate_limit("enroll", 6, 60))],
)
def enroll(
    request: Request,
    challenge_id: str = Form(...),
    frames: list[UploadFile] = File(...),
    user: User = Depends(require_voter),
    db: Session = Depends(get_db),
):
    s = get_settings()
    ensure_not_locked(user.bio_locked_until, "Biometric enrolment is temporarily locked.")
    if user.template is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Iris already enrolled. Ask an administrator to reset it.")
    ch = _consume_challenge(db, user, challenge_id, "enroll")
    images = _read_frames(frames, s, ch.n_frames)  # raw frames live in memory only
    decision = iris.enroll(images, json.loads(ch.stimulus), s)
    del images
    if not decision.ok:
        audit.log(
            db, "biometric.enroll_failed", actor=user, request=request, target_type="user", target_id=user.id,
            detail={"reason": decision.reason}, commit=True,
        )
        return EnrollOut(
            enrolled=False,
            verification_status=user.verification_status,
            message=iris.USER_MESSAGES.get(decision.reason, "Enrolment failed. Please try again."),
        )

    if s.iris_dedup_enabled:
        others = db.execute(select(BiometricTemplate.user_id, BiometricTemplate.encrypted_template)).all()

        def _iter():
            for uid, blob in others:
                try:
                    yield uid, codes_from_bytes(decrypt_bytes(blob), uid)
                except ValueError:
                    continue

        dup = iris.find_duplicate(decision.codes, _iter(), s)
        if dup is not None:
            audit.log(
                db, "biometric.duplicate_iris", actor=user, request=request, target_type="user", target_id=user.id,
                commit=True,
            )
            return EnrollOut(enrolled=False, verification_status=user.verification_status, message=iris.USER_MESSAGES["duplicate_iris"])

    blob = encrypt_bytes(codes_to_bytes(user.id, decision.codes))
    db.add(BiometricTemplate(user_id=user.id, encrypted_template=blob))
    if user.verification_status in (STATUS_PENDING, STATUS_ENROLLED):
        user.verification_status = STATUS_VERIFIED if s.auto_verify_on_enrollment else STATUS_ENROLLED
        if user.verification_status == STATUS_VERIFIED:
            user.verified_at = utcnow()
    audit.log(db, "biometric.enrolled", actor=user, request=request, target_type="user", target_id=user.id,
              detail={"codes": len(decision.codes)})
    db.commit()
    msg = (
        "Iris enrolled. You can now verify and vote."
        if user.verification_status == STATUS_VERIFIED
        else "Iris enrolled. Your registration is awaiting approval by the election office."
    )
    return EnrollOut(enrolled=True, verification_status=user.verification_status, message=msg, codes_stored=len(decision.codes))


@router.post(
    "/verify",
    response_model=VerifyOut,
    dependencies=[Depends(rate_limit("verify", 10, 60))],
)
def verify(
    request: Request,
    challenge_id: str = Form(...),
    frames: list[UploadFile] = File(...),
    user: User = Depends(require_voter),
    db: Session = Depends(get_db),
):
    s = get_settings()
    ensure_not_locked(user.bio_locked_until, "Biometric verification is temporarily locked.")
    if user.verification_status != STATUS_VERIFIED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your registration has not been approved yet")
    if user.template is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Enrol your iris first")
    ch = _consume_challenge(db, user, challenge_id, "verify")
    images = _read_frames(frames, s, ch.n_frames)
    try:
        template = codes_from_bytes(decrypt_bytes(user.template.encrypted_template), user.id)
    except ValueError:
        audit.log(db, "biometric.template_unreadable", actor=user, request=request, target_type="user",
                  target_id=user.id, commit=True)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Biometric record unavailable. Contact the election office.") from None
    decision = iris.verify(images, json.loads(ch.stimulus), template, s)
    del images

    if decision.ok:
        user.bio_failed_count = 0
        token, ttl = _issue_vote_session(db, user, "iris")
        audit.log(db, "biometric.verified", actor=user, request=request, target_type="user", target_id=user.id,
                  detail={"method": "iris"})
        db.commit()
        return VerifyOut(verified=True, message="Identity verified. You may now vote.", vote_token=token, expires_in=ttl)

    remaining = None
    if decision.reason in _COUNTED_FAILURES:
        user.bio_failed_count += 1
        remaining = max(0, s.max_biometric_attempts - user.bio_failed_count)
        if user.bio_failed_count >= s.max_biometric_attempts:
            user.bio_locked_until = utcnow() + timedelta(minutes=s.biometric_lockout_minutes)
            user.bio_failed_count = 0
            audit.log(db, "biometric.lockout", actor=user, request=request, target_type="user", target_id=user.id)
    audit.log(db, "biometric.verify_failed", actor=user, request=request, target_type="user", target_id=user.id,
              detail={"reason": decision.reason, "liveness": decision.detail.get("liveness")})
    db.commit()
    return VerifyOut(
        verified=False,
        reason=decision.reason,
        message=iris.USER_MESSAGES.get(decision.reason, "Verification failed. Please try again."),
        attempts_remaining=remaining,
    )


# ----------------------------------------------------------------- fallback
@router.post("/fallback/request", status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(rate_limit("fallback-request", 5, 300))])
def fallback_request(payload: FallbackRequestIn, request: Request, user: User = Depends(require_voter),
                     db: Session = Depends(get_db)):
    """Accessibility / camera failure: ask the election office to verify you in person or by phone."""
    if user.verification_status != STATUS_VERIFIED:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your registration has not been approved yet")
    open_req = db.scalar(
        select(FallbackRequest).where(FallbackRequest.user_id == user.id, FallbackRequest.status.in_(["pending", "approved"]))
    )
    if open_req is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "You already have an open manual-verification request")
    fr = FallbackRequest(user_id=user.id, reason=payload.reason.strip())
    db.add(fr)
    audit.log(db, "fallback.requested", actor=user, request=request, target_type="fallback_request", target_id=fr.id)
    db.commit()
    return {"id": fr.id, "status": fr.status,
            "message": "Request sent. An election officer will verify your identity and give you a one-time code."}


@router.get("/fallback/mine")
def fallback_mine(user: User = Depends(require_voter), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(FallbackRequest).where(FallbackRequest.user_id == user.id).order_by(FallbackRequest.requested_at.desc()).limit(5)
    ).all()
    return [{"id": r.id, "status": r.status, "requested_at": r.requested_at, "decided_at": r.decided_at} for r in rows]


@router.post("/fallback/redeem", response_model=VerifyOut,
             dependencies=[Depends(rate_limit("fallback-redeem", 10, 300))])
def fallback_redeem(payload: FallbackRedeemIn, request: Request, user: User = Depends(require_voter),
                    db: Session = Depends(get_db)):
    """Exchange the officer-issued one-time code (plus the voter's password) for a vote session."""
    fr = db.scalar(
        select(FallbackRequest).where(FallbackRequest.user_id == user.id, FallbackRequest.status == "approved")
        .order_by(FallbackRequest.requested_at.desc())
    )
    deny = HTTPException(status.HTTP_403_FORBIDDEN, "Invalid or expired code")
    if fr is None or fr.code_hash is None or fr.code_expires_at is None:
        raise deny
    if fr.code_expires_at <= utcnow():
        fr.status = "expired"
        db.commit()
        raise deny
    if not verify_password(payload.password, user.password_hash):
        raise deny
    fr.attempts += 1
    if not constant_time_equal(hmac_code(payload.code), fr.code_hash):
        if fr.attempts >= 3:
            fr.status = "expired"
            audit.log(db, "fallback.code_burned", actor=user, request=request, target_type="fallback_request", target_id=fr.id)
        db.commit()
        raise deny
    fr.status = "redeemed"
    fr.redeemed_at = utcnow()
    token, ttl = _issue_vote_session(db, user, "fallback")
    audit.log(db, "biometric.verified", actor=user, request=request, target_type="user", target_id=user.id,
              detail={"method": "fallback"})
    db.commit()
    return VerifyOut(verified=True, message="Identity confirmed by the election office. You may now vote.",
                     vote_token=token, expires_in=ttl)
