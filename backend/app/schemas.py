"""Pydantic request/response models."""
import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from .security import normalize_cnic

_PHONE_RE = re.compile(r"^\+?\d{10,15}$")
_VOTER_ID_RE = re.compile(r"^[A-Za-z0-9-]{6,20}$")


def _check_password(v: str) -> str:
    if len(v) < 10:
        raise ValueError("Password must be at least 10 characters")
    if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError("Password must contain at least one letter and one digit")
    if len(v) > 128:
        raise ValueError("Password is too long")
    return v


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    full_name: str = Field(min_length=3, max_length=120)
    cnic: str
    email: EmailStr
    phone: str
    voter_id: str
    password: str

    @field_validator("full_name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not re.match(r"^[^\d<>{}\[\]\\/]+$", v):
            raise ValueError("Name contains invalid characters")
        return v

    @field_validator("cnic")
    @classmethod
    def _cnic(cls, v: str) -> str:
        return normalize_cnic(v)

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        v = re.sub(r"[\s-]", "", v)
        if not _PHONE_RE.match(v):
            raise ValueError("Enter a valid phone number (10-15 digits)")
        return v

    @field_validator("voter_id")
    @classmethod
    def _voter_id(cls, v: str) -> str:
        v = v.strip().upper()
        if not _VOTER_ID_RE.match(v):
            raise ValueError("Voter ID must be 6-20 letters, digits or dashes")
        return v

    @field_validator("password")
    @classmethod
    def _pw(cls, v: str) -> str:
        return _check_password(v)


class LoginIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=255, description="Voter ID, CNIC or e-mail")
    password: str = Field(min_length=1, max_length=128)


class AdminLoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORM):
    id: str
    role: str
    full_name: str
    cnic_masked: str | None = None
    email: str
    phone: str | None
    voter_id: str | None
    verification_status: str
    is_active: bool
    biometric_enrolled: bool = False
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


# ----------------------------------------------------------------- biometric
class ChallengeIn(BaseModel):
    purpose: Literal["enroll", "verify"]


class ChallengeOut(BaseModel):
    challenge_id: str
    purpose: str
    fps: int
    n_frames: int
    stimulus: list[int]  # 1 = show bright screen, 0 = dark, one entry per frame
    expires_in: int


class EnrollOut(BaseModel):
    enrolled: bool
    verification_status: str
    message: str
    codes_stored: int = 0


class VerifyOut(BaseModel):
    verified: bool
    reason: str | None = None
    message: str
    vote_token: str | None = None
    expires_in: int | None = None
    attempts_remaining: int | None = None


class FallbackRequestIn(BaseModel):
    reason: str = Field(min_length=10, max_length=500)


class FallbackRedeemIn(BaseModel):
    code: str = Field(pattern=r"^\d{8}$")
    password: str = Field(min_length=1, max_length=128)


class FallbackRequestOut(ORM):
    id: str
    user_id: str
    reason: str
    status: str
    requested_at: datetime
    decided_at: datetime | None
    voter_name: str | None = None
    voter_cnic_masked: str | None = None
    voter_id: str | None = None


# ----------------------------------------------------------------- elections
class CandidateIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    party: str = Field(default="Independent", max_length=150)
    bio: str = Field(default="", max_length=2000)
    photo_url: str | None = Field(default=None, max_length=300)
    display_order: int = 0

    @field_validator("photo_url")
    @classmethod
    def _photo(cls, v: str | None) -> str | None:
        if v and not re.match(r"^(/uploads/[A-Za-z0-9._-]+|https://[^\s<>\"']+)$", v):
            raise ValueError("photo_url must be an uploaded file path or an https URL")
        return v


class CandidateOut(ORM):
    id: str
    election_id: str
    name: str
    party: str
    bio: str
    photo_url: str | None
    display_order: int


class ElectionIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(default="", max_length=4000)
    start_at: datetime
    end_at: datetime

    @model_validator(mode="after")
    def _dates(self) -> "ElectionIn":
        if self.end_at <= self.start_at:
            raise ValueError("End date must be after the start date")
        return self


class ElectionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    start_at: datetime | None = None
    end_at: datetime | None = None


class ElectionOut(BaseModel):
    id: str
    title: str
    description: str
    start_at: datetime
    end_at: datetime
    status: str
    results_published: bool
    candidate_count: int = 0
    has_voted: bool | None = None  # only set for voter views
    candidates: list[CandidateOut] | None = None


# --------------------------------------------------------------------- votes
class VoteIn(BaseModel):
    election_id: str
    candidate_id: str
    request_id: str = Field(min_length=16, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class VoteOut(BaseModel):
    election_id: str
    receipt_code: str
    voted_at: datetime
    replayed: bool = False
    message: str


class ReceiptOut(BaseModel):
    election_id: str
    election_title: str
    receipt_code: str
    voted_at: datetime


# --------------------------------------------------------------------- admin
class VoterAdminOut(BaseModel):
    id: str
    full_name: str
    cnic_masked: str | None
    email: str
    phone: str | None
    voter_id: str | None
    verification_status: str
    is_active: bool
    biometric_enrolled: bool
    created_at: datetime


class Page(BaseModel):
    items: list
    total: int
    page: int
    page_size: int


class AuditOut(ORM):
    id: int
    created_at: datetime
    actor_id: str | None
    actor_role: str | None
    action: str
    target_type: str | None
    target_id: str | None
    ip: str | None
    detail: str
