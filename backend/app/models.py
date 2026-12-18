"""Database models.

PRIVACY DESIGN
--------------
Who voted and what was voted are stored in two tables that share NO link:

* ``vote_records``  (election_id, user_id, receipt, voted_at) -> proves *participation*
* ``ballots``       (random id, election_id, candidate_id)    -> holds the *choice*

``ballots`` has no user reference and no timestamp, and its primary key is a random
UUID, so neither a column join nor row ordering/time correlation links the two.
Both rows are written in one transaction so they always agree in count.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid.uuid4())


class UTCDateTime(TypeDecorator):
    """Always store UTC, always return timezone-aware UTC (SQLite drops tzinfo)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


# Verification status of a voter account
STATUS_PENDING = "pending"  # registered, iris not enrolled yet
STATUS_ENROLLED = "enrolled"  # iris enrolled, waiting for administrator approval
STATUS_VERIFIED = "verified"  # approved: eligible to vote
STATUS_REJECTED = "rejected"


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    role: Mapped[str] = mapped_column(String(10), default="voter", index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    cnic: Mapped[str | None] = mapped_column(String(13), unique=True, nullable=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    voter_id: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    verification_status: Mapped[str] = mapped_column(String(10), default=STATUS_PENDING, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    failed_login_count: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    bio_failed_count: Mapped[int] = mapped_column(Integer, default=0)
    bio_locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    template: Mapped["BiometricTemplate | None"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class BiometricTemplate(Base):
    """Encrypted iris template. Raw eye images are never stored."""

    __tablename__ = "biometric_templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    encrypted_template: Mapped[bytes] = mapped_column(LargeBinary)
    template_version: Mapped[int] = mapped_column(Integer, default=1)
    enrolled_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="template")


class Election(Base):
    __tablename__ = "elections"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    start_at: Mapped[datetime] = mapped_column(UTCDateTime)
    end_at: Mapped[datetime] = mapped_column(UTCDateTime)
    is_cancelled: Mapped[bool] = mapped_column(Boolean, default=False)
    results_published: Mapped[bool] = mapped_column(Boolean, default=False)
    results_published_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    candidates: Mapped[list["Candidate"]] = relationship(
        back_populates="election", cascade="all, delete-orphan", order_by="Candidate.display_order"
    )

    def status(self, now: datetime | None = None) -> str:
        now = now or utcnow()
        if self.is_cancelled:
            return "cancelled"
        if now < self.start_at:
            return "upcoming"
        if now >= self.end_at:
            return "closed"
        return "active"


class Candidate(Base):
    __tablename__ = "candidates"
    __table_args__ = (UniqueConstraint("election_id", "name", name="uq_candidate_name_per_election"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    election_id: Mapped[str] = mapped_column(ForeignKey("elections.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    party: Mapped[str] = mapped_column(String(150), default="Independent")
    bio: Mapped[str] = mapped_column(Text, default="")
    photo_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    election: Mapped[Election] = relationship(back_populates="candidates")


class VoteRecord(Base):
    """Proof that a voter participated. Contains NO candidate information."""

    __tablename__ = "vote_records"
    __table_args__ = (
        UniqueConstraint("election_id", "user_id", name="uq_one_vote_per_voter_per_election"),
        UniqueConstraint("user_id", "request_id", name="uq_vote_request_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    election_id: Mapped[str] = mapped_column(ForeignKey("elections.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    receipt_code: Mapped[str] = mapped_column(String(24), unique=True)
    request_id: Mapped[str] = mapped_column(String(64))
    voted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Ballot(Base):
    """The anonymous ballot. Deliberately has no user reference and no timestamp."""

    __tablename__ = "ballots"
    __table_args__ = (Index("ix_ballot_election_candidate", "election_id", "candidate_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    election_id: Mapped[str] = mapped_column(ForeignKey("elections.id"))
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id"))


class IrisChallenge(Base):
    """Single-use liveness challenge (randomised light stimulus schedule)."""

    __tablename__ = "iris_challenges"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    purpose: Mapped[str] = mapped_column(String(10))  # enroll | verify
    stimulus: Mapped[str] = mapped_column(Text)  # JSON list of 0/1 per frame
    n_frames: Mapped[int] = mapped_column(Integer)
    fps: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)


class VerificationSession(Base):
    """Created after a successful iris (or approved fallback) verification."""

    __tablename__ = "verification_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    method: Mapped[str] = mapped_column(String(10))  # iris | fallback
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)


class FallbackRequest(Base):
    """Accessibility / camera-failure fallback: manual identity verification by an administrator."""

    __tablename__ = "fallback_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(10), default="pending", index=True)
    # pending | approved | denied | redeemed | expired
    code_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    requested_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    redeemed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)

    user: Mapped[User] = relationship(foreign_keys=[user_id])


class AuditLog(Base):
    """Security audit trail. Never records ballot choices (enforced in audit.py)."""

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    actor_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    actor_role: Mapped[str | None] = mapped_column(String(10), nullable=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    target_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="{}")
