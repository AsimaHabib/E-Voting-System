"""Voter-facing election endpoints and the voting endpoint."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import audit
from ..database import get_db
from ..deps import get_vote_token_claims, require_voter
from ..models import (
    STATUS_VERIFIED,
    Ballot,
    Candidate,
    Election,
    User,
    VerificationSession,
    VoteRecord,
    utcnow,
)
from ..schemas import CandidateOut, ElectionOut, ReceiptOut, VoteIn, VoteOut
from ..security import new_receipt_code
from ..ratelimit import rate_limit

router = APIRouter(prefix="/api", tags=["elections"])


def election_out(e: Election, *, with_candidates: bool = False, has_voted: bool | None = None) -> ElectionOut:
    return ElectionOut(
        id=e.id,
        title=e.title,
        description=e.description,
        start_at=e.start_at,
        end_at=e.end_at,
        status=e.status(),
        results_published=e.results_published,
        candidate_count=len(e.candidates),
        has_voted=has_voted,
        candidates=[CandidateOut.model_validate(c) for c in e.candidates] if with_candidates else None,
    )


@router.get("/elections", response_model=list[ElectionOut])
def list_elections(user: User = Depends(require_voter), db: Session = Depends(get_db)):
    elections = db.scalars(select(Election).where(Election.is_cancelled.is_(False)).order_by(Election.start_at.desc())).all()
    voted = set(db.scalars(select(VoteRecord.election_id).where(VoteRecord.user_id == user.id)).all())
    return [election_out(e, has_voted=e.id in voted) for e in elections]


@router.get("/elections/{election_id}", response_model=ElectionOut)
def get_election(election_id: str, user: User = Depends(require_voter), db: Session = Depends(get_db)):
    e = db.get(Election, election_id)
    if e is None or e.is_cancelled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Election not found")
    has_voted = db.scalar(
        select(func.count()).select_from(VoteRecord).where(VoteRecord.election_id == e.id, VoteRecord.user_id == user.id)
    ) > 0
    return election_out(e, with_candidates=True, has_voted=has_voted)


def tally(db: Session, e: Election) -> dict:
    counts = dict(
        db.execute(
            select(Ballot.candidate_id, func.count()).where(Ballot.election_id == e.id).group_by(Ballot.candidate_id)
        ).all()
    )
    participants = db.scalar(select(func.count()).select_from(VoteRecord).where(VoteRecord.election_id == e.id)) or 0
    total = sum(counts.values())
    rows = [
        {
            "candidate_id": c.id,
            "name": c.name,
            "party": c.party,
            "photo_url": c.photo_url,
            "votes": counts.get(c.id, 0),
            "percent": round(100 * counts.get(c.id, 0) / total, 2) if total else 0.0,
        }
        for c in e.candidates
    ]
    rows.sort(key=lambda r: (-r["votes"], r["name"]))
    eligible = db.scalar(
        select(func.count()).select_from(User).where(User.role == "voter", User.verification_status == STATUS_VERIFIED)
    ) or 0
    return {
        "election_id": e.id,
        "title": e.title,
        "total_ballots": total,
        "participants": participants,
        "integrity_ok": total == participants,  # ballots and participation records must agree
        "eligible_voters": eligible,
        "turnout_percent": round(100 * participants / eligible, 2) if eligible else 0.0,
        "candidates": rows,
    }


@router.get("/elections/{election_id}/results")
def published_results(election_id: str, user: User = Depends(require_voter), db: Session = Depends(get_db)):
    e = db.get(Election, election_id)
    if e is None or e.is_cancelled or e.status() != "closed" or not e.results_published:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Results are not published")
    return tally(db, e)


# ------------------------------------------------------------------- voting
def _validate_vote_session(db: Session, user: User, claims: dict) -> VerificationSession:
    if claims.get("sub") != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Verification does not belong to this account")
    session = db.get(VerificationSession, claims.get("sid"))
    if session is None or session.user_id != user.id or session.expires_at <= utcnow():
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Verification expired. Please verify your identity again.")
    if session.consumed:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This verification has already been used. Verify again to vote.")
    return session


@router.post(
    "/votes",
    response_model=VoteOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("vote", 10, 60))],
)
def cast_vote(
    payload: VoteIn,
    request: Request,
    user: User = Depends(require_voter),
    claims: dict = Depends(get_vote_token_claims),
    db: Session = Depends(get_db),
):
    from ..config import get_settings

    settings = get_settings()
    election = db.get(Election, payload.election_id)
    if election is None or election.is_cancelled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Election not found")
    now = utcnow()
    st = election.status(now)
    if st != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, f"This election is not open for voting ({st})")
    if user.verification_status != STATUS_VERIFIED or not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not eligible to vote")

    # Duplicate handling. Same request_id => idempotent replay of the same submission.
    existing = db.scalar(
        select(VoteRecord).where(VoteRecord.election_id == election.id, VoteRecord.user_id == user.id)
    )
    if existing is not None:
        if existing.request_id == payload.request_id:
            return VoteOut(election_id=election.id, receipt_code=existing.receipt_code, voted_at=existing.voted_at,
                           replayed=True, message="Your vote was already recorded.")
        audit.log(db, "vote.duplicate_attempt", actor=user, request=request, target_type="election",
                  target_id=election.id, commit=True)
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already voted in this election")

    candidate = db.get(Candidate, payload.candidate_id)
    if candidate is None or candidate.election_id != election.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Candidate does not belong to this election")

    session = _validate_vote_session(db, user, claims)

    # --- single atomic transaction: consume verification + participation record + anonymous ballot
    try:
        if settings.vote_session_single_use:
            res = db.execute(
                update(VerificationSession)
                .where(VerificationSession.id == session.id, VerificationSession.consumed.is_(False))
                .values(consumed=True)
            )
            if res.rowcount != 1:
                db.rollback()
                raise HTTPException(status.HTTP_409_CONFLICT, "This verification has already been used")
        record = VoteRecord(
            election_id=election.id, user_id=user.id, receipt_code=new_receipt_code(),
            request_id=payload.request_id, voted_at=now,
        )
        db.add(record)
        db.add(Ballot(election_id=election.id, candidate_id=candidate.id))  # no user link, no timestamp
        db.flush()
        # NOTE: audit detail deliberately contains no candidate information.
        audit.log(db, "vote.cast", actor=user, request=request, target_type="election", target_id=election.id,
                  detail={"method": claims.get("method")})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "You have already voted in this election") from None
    return VoteOut(election_id=election.id, receipt_code=record.receipt_code, voted_at=record.voted_at,
                   message="Your vote has been recorded securely.")


@router.get("/votes/mine", response_model=list[ReceiptOut])
def my_receipts(user: User = Depends(require_voter), db: Session = Depends(get_db)):
    rows = db.execute(
        select(VoteRecord, Election.title)
        .join(Election, Election.id == VoteRecord.election_id)
        .where(VoteRecord.user_id == user.id)
        .order_by(VoteRecord.voted_at.desc())
    ).all()
    return [
        ReceiptOut(election_id=r.election_id, election_title=title, receipt_code=r.receipt_code, voted_at=r.voted_at)
        for r, title in rows
    ]
