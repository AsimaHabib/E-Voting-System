"""Test configuration. Environment is set BEFORE the app is imported."""
import os
import tempfile

from cryptography.fernet import Fernet

_tmp = tempfile.mkdtemp(prefix="evoting-test-")
os.environ.update(
    APP_ENV="test",
    SECRET_KEY="test-secret-key-test-secret-key-0123456789",
    BIOMETRIC_ENCRYPTION_KEYS=Fernet.generate_key().decode(),
    DATABASE_URL=f"sqlite:///{_tmp}/test.db",
    RATE_LIMIT_ENABLED="false",
    UPLOAD_DIR=f"{_tmp}/uploads",
    AUTO_VERIFY_ON_ENROLLMENT="false",
    CHALLENGE_MIN_ELAPSED_FACTOR="0",
)

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import ratelimit  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.iris import service as iris  # noqa: E402
from app.iris.encoding import codes_to_bytes  # noqa: E402
from app.main import app  # noqa: E402
from app.models import STATUS_VERIFIED, BiometricTemplate, Election, Candidate, User, utcnow  # noqa: E402
from app.security import encrypt_bytes, hash_password  # noqa: E402

from .synthetic_iris import IrisIdentity, burst, to_jpeg  # noqa: E402

PASSWORD = "Str0ngPassw0rd!"
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "Adm1nPassw0rd!!"


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    ratelimit.reset()
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def settings():
    return get_settings()


# --------------------------------------------------------------- identities
_IDENTITIES: dict[int, IrisIdentity] = {}
_TEMPLATES: dict[int, list] = {}


def identity(n: int) -> IrisIdentity:
    if n not in _IDENTITIES:
        _IDENTITIES[n] = IrisIdentity(1000 + n, ["brown", "blue", "green"][n % 3])
    return _IDENTITIES[n]


def _decoded(frames):
    return [cv2.imdecode(np.frombuffer(to_jpeg(f), np.uint8), cv2.IMREAD_COLOR) for f in frames]


def enrolled_codes(n: int):
    """Real enrolment pipeline run once per identity (cached to keep the suite fast)."""
    if n not in _TEMPLATES:
        s = get_settings()
        stim = iris.new_stimulus(s)
        decision = iris.enroll(_decoded(burst(identity(n), stim, seed=n)), stim, s)
        assert decision.ok, decision.reason
        _TEMPLATES[n] = decision.codes
    return _TEMPLATES[n]


def voter_payload(n: int) -> dict:
    return dict(
        full_name=f"Test Voter {chr(65 + n)}",
        cnic=f"3520112345{n:03d}",
        email=f"voter{n}@example.com",
        phone="03001234567",
        voter_id=f"VID{n:05d}",
        password=PASSWORD,
    )


def frames_payload(frames, challenge_id):
    return dict(
        data={"challenge_id": challenge_id},
        files=[("frames", (f"f{i}.jpg", to_jpeg(f), "image/jpeg")) for i, f in enumerate(frames)],
    )


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def make_voter(db):
    """Create a verified voter with an enrolled iris template directly in the DB (fast)."""

    def _make(n: int, verified: bool = True) -> User:
        p = voter_payload(n)
        u = User(
            role="voter", full_name=p["full_name"], cnic=p["cnic"], email=p["email"], phone=p["phone"],
            voter_id=p["voter_id"], password_hash=hash_password(PASSWORD),
            verification_status=STATUS_VERIFIED if verified else "enrolled",
        )
        db.add(u)
        db.flush()
        db.add(BiometricTemplate(user_id=u.id, encrypted_template=encrypt_bytes(codes_to_bytes(u.id, enrolled_codes(n)))))
        db.commit()
        return u

    return _make


@pytest.fixture
def admin_user(db):
    u = User(role="admin", full_name="Election Admin", email=ADMIN_EMAIL, password_hash=hash_password(ADMIN_PASSWORD),
             verification_status=STATUS_VERIFIED)
    db.add(u)
    db.commit()
    return u


def login(client, identifier, password=PASSWORD) -> str:
    r = client.post("/api/auth/login", json={"identifier": identifier, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture
def admin_token(client, admin_user):
    r = client.post("/api/auth/admin/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


@pytest.fixture
def make_election(db):
    from datetime import timedelta

    def _make(status: str = "active", candidates=("Alice Khan", "Bilal Ahmed")) -> Election:
        now = utcnow()
        times = {
            "active": (now - timedelta(hours=1), now + timedelta(hours=5)),
            "upcoming": (now + timedelta(hours=2), now + timedelta(hours=9)),
            "closed": (now - timedelta(hours=9), now - timedelta(hours=1)),
        }[status]
        e = Election(title=f"{status.title()} Election", description="test", start_at=times[0], end_at=times[1])
        db.add(e)
        db.flush()
        for i, name in enumerate(candidates):
            db.add(Candidate(election_id=e.id, name=name, party="Party", display_order=i))
        db.commit()
        db.refresh(e)
        return e

    return _make


def get_vote_token(client, token, n, kind="live", ident=None, seed=500):
    """Run the real challenge -> capture -> verify flow and return (response_json)."""
    s = get_settings()
    ch = client.post("/api/biometric/challenge", json={"purpose": "verify"}, headers=auth(token))
    assert ch.status_code == 200, ch.text
    ch = ch.json()
    frames = burst(ident or identity(n), ch["stimulus"], seed=seed, kind=kind)
    r = client.post("/api/biometric/verify", headers=auth(token), **frames_payload(frames, ch["challenge_id"]))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def vote_token_for(client):
    def _vt(n: int) -> tuple[str, str]:
        token = login(client, voter_payload(n)["voter_id"])
        out = get_vote_token(client, token, n)
        assert out["verified"], out
        return token, out["vote_token"]

    return _vt
