"""Administrator endpoints. Admins can see participation, never individual ballot choices."""
import os
import uuid
from datetime import timedelta

import cv2
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import audit
from ..config import get_settings
from ..database import get_db
from ..deps import mask_cnic, require_admin
from ..iris.imageio import ImageRejected, decode_image
from ..models import (
    STATUS_ENROLLED,
    STATUS_PENDING,
    STATUS_REJECTED,
    STATUS_VERIFIED,
    AuditLog,
    Ballot,
    Candidate,
    Election,
    FallbackRequest,
    User,
    VoteRecord,
    utcnow,
)
from ..schemas import (
    AuditOut,
    CandidateIn,
    CandidateOut,
    ElectionIn,
    ElectionOut,
    ElectionUpdate,
    VoterAdminOut,
)
from ..security import hmac_code, new_fallback_code
from .elections import election_out, tally

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _voter_row(u: User) -> VoterAdminOut:
    return VoterAdminOut(
        id=u.id, full_name=u.full_name, cnic_masked=mask_cnic(u.cnic), email=u.email, phone=u.phone,
        voter_id=u.voter_id, verification_status=u.verification_status, is_active=u.is_active,
        biometric_enrolled=u.template is not None, created_at=u.created_at,
    )


def _get_election(db: Session, election_id: str) -> Election:
    e = db.get(Election, election_id)
    if e is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Election not found")
    return e


def _require_editable(e: Election) -> None:
    """Elections are frozen once voting has started, to protect integrity."""
    if e.status() != "upcoming":
        raise HTTPException(status.HTTP_409_CONFLICT, "This election has started or ended and can no longer be edited")


# ------------------------------------------------------------------- stats
@router.get("/stats")
def stats(db: Session = Depends(get_db)):
    now = utcnow()
    total_voters = db.scalar(select(func.count()).select_from(User).where(User.role == "voter")) or 0
    verified = db.scalar(
        select(func.count()).select_from(User).where(User.role == "voter", User.verification_status == STATUS_VERIFIED)
    ) or 0
    total_elections = db.scalar(select(func.count()).select_from(Election).where(Election.is_cancelled.is_(False))) or 0
    active = db.scalar(
        select(func.count()).select_from(Election).where(
            Election.is_cancelled.is_(False), Election.start_at <= now, Election.end_at > now
        )
    ) or 0
    started = db.scalar(
        select(func.count()).select_from(Election).where(Election.is_cancelled.is_(False), Election.start_at <= now)
    ) or 0
    total_votes = db.scalar(select(func.count()).select_from(VoteRecord)) or 0
    denominator = verified * started
    day = func.date(VoteRecord.voted_at)
    series = db.execute(select(day, func.count()).group_by(day).order_by(day).limit(60)).all()
    return {
        "total_voters": total_voters,
        "verified_voters": verified,
        "unverified_voters": total_voters - verified,
        "pending_approval": db.scalar(
            select(func.count()).select_from(User).where(User.verification_status == STATUS_ENROLLED)
        ) or 0,
        "total_elections": total_elections,
        "active_elections": active,
        "total_votes_cast": total_votes,
        # votes cast / (verified voters x elections that have started)
        "participation_percent": round(100 * total_votes / denominator, 2) if denominator else 0.0,
        "pending_fallback_requests": db.scalar(
            select(func.count()).select_from(FallbackRequest).where(FallbackRequest.status == "pending")
        ) or 0,
        "turnout_by_day": [{"date": str(d), "votes": n} for d, n in series],
    }


# --------------------------------------------------------------- elections
@router.get("/elections", response_model=list[ElectionOut])
def list_elections(db: Session = Depends(get_db)):
    return [election_out(e) for e in db.scalars(select(Election).order_by(Election.start_at.desc())).all()]


@router.post("/elections", response_model=ElectionOut, status_code=status.HTTP_201_CREATED)
def create_election(payload: ElectionIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    e = Election(title=payload.title.strip(), description=payload.description, start_at=payload.start_at,
                 end_at=payload.end_at, created_by=admin.id)
    db.add(e)
    db.flush()
    audit.log(db, "election.created", actor=admin, request=request, target_type="election", target_id=e.id)
    db.commit()
    return election_out(e, with_candidates=True)


@router.get("/elections/{election_id}", response_model=ElectionOut)
def get_election(election_id: str, db: Session = Depends(get_db)):
    return election_out(_get_election(db, election_id), with_candidates=True)


@router.put("/elections/{election_id}", response_model=ElectionOut)
def update_election(election_id: str, payload: ElectionUpdate, request: Request,
                    admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    e = _get_election(db, election_id)
    _require_editable(e)
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(e, k, v)
    if e.end_at <= e.start_at:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "End date must be after the start date")
    audit.log(db, "election.updated", actor=admin, request=request, target_type="election", target_id=e.id,
              detail={"fields": sorted(data)})
    db.commit()
    return election_out(e, with_candidates=True)


@router.delete("/elections/{election_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_election(election_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    e = _get_election(db, election_id)
    _require_editable(e)
    audit.log(db, "election.deleted", actor=admin, request=request, target_type="election", target_id=e.id)
    db.delete(e)
    db.commit()


@router.post("/elections/{election_id}/cancel", response_model=ElectionOut)
def cancel_election(election_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    e = _get_election(db, election_id)
    if e.status() == "closed":
        raise HTTPException(status.HTTP_409_CONFLICT, "A closed election cannot be cancelled")
    e.is_cancelled = True
    audit.log(db, "election.cancelled", actor=admin, request=request, target_type="election", target_id=e.id)
    db.commit()
    return election_out(e)


@router.post("/elections/{election_id}/publish-results", response_model=ElectionOut)
def publish_results(election_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    e = _get_election(db, election_id)
    if e.status() != "closed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Results can only be published after the election has closed")
    e.results_published = True
    e.results_published_at = utcnow()
    audit.log(db, "election.results_published", actor=admin, request=request, target_type="election", target_id=e.id)
    db.commit()
    return election_out(e)


@router.get("/elections/{election_id}/results")
def results(election_id: str, db: Session = Depends(get_db)):
    """Tallies are withheld from everyone, administrators included, until the election has closed."""
    e = _get_election(db, election_id)
    if e.status() != "closed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Results are not available until the election has closed")
    return {**tally(db, e), "results_published": e.results_published}


@router.get("/elections/{election_id}/participation")
def participation(election_id: str, db: Session = Depends(get_db)):
    """Turnout while voting is open - counts only, no choices."""
    e = _get_election(db, election_id)
    eligible = db.scalar(
        select(func.count()).select_from(User).where(User.role == "voter", User.verification_status == STATUS_VERIFIED)
    ) or 0
    voted = db.scalar(select(func.count()).select_from(VoteRecord).where(VoteRecord.election_id == e.id)) or 0
    return {"election_id": e.id, "status": e.status(), "eligible_voters": eligible, "votes_cast": voted,
            "turnout_percent": round(100 * voted / eligible, 2) if eligible else 0.0}


# -------------------------------------------------------------- candidates
@router.get("/elections/{election_id}/candidates", response_model=list[CandidateOut])
def list_candidates(election_id: str, db: Session = Depends(get_db)):
    return _get_election(db, election_id).candidates


@router.post("/elections/{election_id}/candidates", response_model=CandidateOut, status_code=status.HTTP_201_CREATED)
def add_candidate(election_id: str, payload: CandidateIn, request: Request,
                  admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    e = _get_election(db, election_id)
    _require_editable(e)
    if any(c.name.lower() == payload.name.strip().lower() for c in e.candidates):
        raise HTTPException(status.HTTP_409_CONFLICT, "A candidate with this name already exists in the election")
    c = Candidate(election_id=e.id, **{**payload.model_dump(), "name": payload.name.strip()})
    db.add(c)
    db.flush()
    audit.log(db, "candidate.added", actor=admin, request=request, target_type="election", target_id=e.id)
    db.commit()
    return c


@router.put("/candidates/{candidate_id}", response_model=CandidateOut)
def update_candidate(candidate_id: str, payload: CandidateIn, request: Request,
                     admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.get(Candidate, candidate_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Candidate not found")
    _require_editable(c.election)
    for k, v in payload.model_dump().items():
        setattr(c, k, v.strip() if k == "name" else v)
    audit.log(db, "candidate.updated", actor=admin, request=request, target_type="election", target_id=c.election_id)
    db.commit()
    return c


@router.delete("/candidates/{candidate_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_candidate(candidate_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    c = db.get(Candidate, candidate_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Candidate not found")
    _require_editable(c.election)
    audit.log(db, "candidate.deleted", actor=admin, request=request, target_type="election", target_id=c.election_id)
    db.delete(c)
    db.commit()


@router.post("/uploads/candidate-photo")
def upload_photo(file: UploadFile = File(...)):
    """Accept JPEG/PNG only; re-encode to a bounded JPEG (strips metadata and any embedded payload)."""
    s = get_settings()
    data = file.file.read(3_000_001)
    try:
        img = decode_image(data, 3_000_000, max_dim=6000)
    except ImageRejected as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    h, w = img.shape[:2]
    scale = min(1.0, 512 / max(h, w))
    if scale < 1:
        img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Image could not be processed")
    os.makedirs(s.upload_dir, exist_ok=True)
    name = f"{uuid.uuid4().hex}.jpg"
    with open(os.path.join(s.upload_dir, name), "wb") as fh:
        fh.write(buf.tobytes())
    return {"photo_url": f"/uploads/{name}"}


# ------------------------------------------------------------------ voters
@router.get("/voters")
def list_voters(
    status_filter: str | None = Query(default=None, alias="status", pattern="^(pending|enrolled|verified|rejected)$"),
    q: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(User).where(User.role == "voter")
    if status_filter:
        stmt = stmt.where(User.verification_status == status_filter)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(like), User.email.ilike(like), User.voter_id.ilike(like.upper()),
                              User.cnic.like(like.replace("-", ""))))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_voter_row(u) for u in rows], "total": total, "page": page, "page_size": page_size}


def _get_voter(db: Session, voter_id: str) -> User:
    u = db.get(User, voter_id)
    if u is None or u.role != "voter":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Voter not found")
    return u


@router.post("/voters/{voter_id}/approve", response_model=VoterAdminOut)
def approve_voter(voter_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _get_voter(db, voter_id)
    if u.template is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Voter has not enrolled an iris yet")
    u.verification_status = STATUS_VERIFIED
    u.verified_at = utcnow()
    audit.log(db, "voter.approved", actor=admin, request=request, target_type="user", target_id=u.id)
    db.commit()
    return _voter_row(u)


@router.post("/voters/{voter_id}/reject", response_model=VoterAdminOut)
def reject_voter(voter_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _get_voter(db, voter_id)
    u.verification_status = STATUS_REJECTED
    audit.log(db, "voter.rejected", actor=admin, request=request, target_type="user", target_id=u.id)
    db.commit()
    return _voter_row(u)


@router.post("/voters/{voter_id}/deactivate", response_model=VoterAdminOut)
def deactivate_voter(voter_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _get_voter(db, voter_id)
    u.is_active = False
    audit.log(db, "voter.deactivated", actor=admin, request=request, target_type="user", target_id=u.id)
    db.commit()
    return _voter_row(u)


@router.post("/voters/{voter_id}/reactivate", response_model=VoterAdminOut)
def reactivate_voter(voter_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _get_voter(db, voter_id)
    u.is_active = True
    u.locked_until = None
    u.bio_locked_until = None
    audit.log(db, "voter.reactivated", actor=admin, request=request, target_type="user", target_id=u.id)
    db.commit()
    return _voter_row(u)


@router.post("/voters/{voter_id}/reset-biometric", response_model=VoterAdminOut)
def reset_biometric(voter_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Delete the stored template so the voter can re-enrol (e.g. after an injury or a bad enrolment)."""
    u = _get_voter(db, voter_id)
    if u.template is not None:
        db.delete(u.template)
    u.verification_status = STATUS_PENDING
    u.verified_at = None
    audit.log(db, "voter.biometric_reset", actor=admin, request=request, target_type="user", target_id=u.id)
    db.commit()
    db.refresh(u)
    return _voter_row(u)


# --------------------------------------------------------------- fallback
def _fb_row(fr: FallbackRequest) -> dict:
    return {
        "id": fr.id, "user_id": fr.user_id, "reason": fr.reason, "status": fr.status,
        "requested_at": fr.requested_at, "decided_at": fr.decided_at,
        "voter_name": fr.user.full_name, "voter_cnic_masked": mask_cnic(fr.user.cnic), "voter_id": fr.user.voter_id,
    }


@router.get("/fallback-requests")
def list_fallback(db: Session = Depends(get_db)):
    rows = db.scalars(select(FallbackRequest).order_by(FallbackRequest.requested_at.desc()).limit(100)).all()
    return [_fb_row(r) for r in rows]


@router.post("/fallback-requests/{req_id}/approve")
def approve_fallback(req_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Approve AFTER verifying the voter's identity in person / by phone. The one-time code is shown once."""
    fr = db.get(FallbackRequest, req_id)
    if fr is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    if fr.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Request is already {fr.status}")
    code = new_fallback_code()
    fr.status = "approved"
    fr.code_hash = hmac_code(code)
    fr.code_expires_at = utcnow() + timedelta(minutes=30)
    fr.decided_by, fr.decided_at, fr.attempts = admin.id, utcnow(), 0
    audit.log(db, "fallback.approved", actor=admin, request=request, target_type="fallback_request", target_id=fr.id)
    db.commit()
    return {"id": fr.id, "code": code, "expires_in_minutes": 30,
            "note": "Give this code to the voter only after confirming their identity. It cannot be shown again."}


@router.post("/fallback-requests/{req_id}/deny")
def deny_fallback(req_id: str, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    fr = db.get(FallbackRequest, req_id)
    if fr is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    if fr.status != "pending":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Request is already {fr.status}")
    fr.status, fr.decided_by, fr.decided_at = "denied", admin.id, utcnow()
    audit.log(db, "fallback.denied", actor=admin, request=request, target_type="fallback_request", target_id=fr.id)
    db.commit()
    return {"id": fr.id, "status": fr.status}


# -------------------------------------------------------------------- audit
@router.get("/audit-logs")
def audit_logs(
    action: str | None = Query(default=None, max_length=60),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [AuditOut.model_validate(r) for r in rows], "total": total, "page": page, "page_size": page_size}
