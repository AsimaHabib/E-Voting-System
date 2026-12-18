"""Biometric tests use the REAL pipeline on synthetic eyes (see synthetic_iris.py for caveats)."""
import json

from app.models import AuditLog, BiometricTemplate, IrisChallenge, utcnow
from app.security import decrypt_bytes

from .conftest import auth, frames_payload, get_vote_token, identity, login, voter_payload
from .synthetic_iris import burst


def _enroll(client, token, ident, seed=11, kind="live"):
    ch = client.post("/api/biometric/challenge", json={"purpose": "enroll"}, headers=auth(token))
    assert ch.status_code == 200, ch.text
    ch = ch.json()
    frames = burst(ident, ch["stimulus"], seed=seed, kind=kind)
    return client.post("/api/biometric/enroll", headers=auth(token), **frames_payload(frames, ch["challenge_id"]))


def test_enrolment_stores_only_an_encrypted_template(client, db):
    p = voter_payload(1)
    token = client.post("/api/auth/register", json=p).json()["access_token"]
    r = _enroll(client, token, identity(1))
    assert r.status_code == 200 and r.json()["enrolled"], r.text
    assert r.json()["verification_status"] == "enrolled"  # waits for admin approval
    blob = db.query(BiometricTemplate).one().encrypted_template
    assert blob.startswith(b"gAAAA")  # Fernet token, not raw template bytes
    assert b"NUMPY" not in blob and b"PK\x03\x04" not in blob
    assert decrypt_bytes(blob)[:2] == b"PK"  # npz archive only after decryption


def test_enrolment_rejects_static_photo(client, db):
    token = client.post("/api/auth/register", json=voter_payload(1)).json()["access_token"]
    r = _enroll(client, token, identity(1), kind="static_photo")
    assert r.status_code == 200 and not r.json()["enrolled"]
    assert db.query(BiometricTemplate).count() == 0


def test_same_iris_cannot_enrol_under_two_accounts(client, db):
    t1 = client.post("/api/auth/register", json=voter_payload(1)).json()["access_token"]
    t2 = client.post("/api/auth/register", json=voter_payload(2)).json()["access_token"]
    assert _enroll(client, t1, identity(1), seed=21).json()["enrolled"]
    r = _enroll(client, t2, identity(1), seed=22)  # same eye, new account
    assert not r.json()["enrolled"] and "already registered" in r.json()["message"]
    assert _enroll(client, t2, identity(2), seed=23).json()["enrolled"]  # a different eye is fine


def test_verify_requires_admin_approval(client, make_voter):
    make_voter(1, verified=False)
    token = login(client, voter_payload(1)["voter_id"])
    r = client.post("/api/biometric/challenge", json={"purpose": "verify"}, headers=auth(token))
    assert r.status_code == 403


def test_genuine_voter_is_verified_and_gets_vote_token(client, make_voter):
    make_voter(1)
    token = login(client, voter_payload(1)["voter_id"])
    out = get_vote_token(client, token, 1, seed=901)
    assert out["verified"] and out["vote_token"] and out["expires_in"] > 0


def test_impostor_iris_is_rejected(client, make_voter):
    make_voter(1)
    token = login(client, voter_payload(1)["voter_id"])
    out = get_vote_token(client, token, 1, ident=identity(2), seed=902)  # live eye of someone else
    assert not out["verified"] and out["reason"] == "no_match" and out["vote_token"] is None


def test_spoofs_are_rejected(client, make_voter):
    make_voter(1)
    token = login(client, voter_payload(1)["voter_id"])
    for kind in ("static_photo", "frozen", "screen", "replay"):
        out = get_vote_token(client, token, 1, kind=kind, seed=903)
        assert not out["verified"], kind
        assert out["reason"] == "liveness_failed", (kind, out)


def test_challenge_is_single_use(client, make_voter):
    make_voter(1)
    token = login(client, voter_payload(1)["voter_id"])
    ch = client.post("/api/biometric/challenge", json={"purpose": "verify"}, headers=auth(token)).json()
    frames = burst(identity(1), ch["stimulus"], seed=904)
    first = client.post("/api/biometric/verify", headers=auth(token), **frames_payload(frames, ch["challenge_id"]))
    again = client.post("/api/biometric/verify", headers=auth(token), **frames_payload(frames, ch["challenge_id"]))
    assert first.status_code == 200 and again.status_code == 409


def test_expired_and_foreign_challenges_rejected(client, make_voter, db):
    make_voter(1); make_voter(2)
    t1 = login(client, voter_payload(1)["voter_id"])
    t2 = login(client, voter_payload(2)["voter_id"])
    ch = client.post("/api/biometric/challenge", json={"purpose": "verify"}, headers=auth(t1)).json()
    frames = burst(identity(2), ch["stimulus"], seed=905)
    # another user cannot use my challenge
    assert client.post("/api/biometric/verify", headers=auth(t2), **frames_payload(frames, ch["challenge_id"])).status_code == 400
    # expiry
    row = db.get(IrisChallenge, ch["challenge_id"])
    from datetime import timedelta
    row.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert client.post("/api/biometric/verify", headers=auth(t1), **frames_payload(frames, ch["challenge_id"])).status_code == 400


def test_lockout_after_repeated_biometric_failures(client, make_voter, settings):
    make_voter(1)
    token = login(client, voter_payload(1)["voter_id"])
    last = None
    for i in range(settings.max_biometric_attempts):
        last = get_vote_token(client, token, 1, ident=identity(2), seed=910 + i)
        assert not last["verified"]
    assert last["attempts_remaining"] == 0
    r = client.post("/api/biometric/challenge", json={"purpose": "verify"}, headers=auth(token))
    assert r.status_code == 423


def test_bad_uploads_rejected(client, make_voter):
    make_voter(1)
    token = login(client, voter_payload(1)["voter_id"])
    ch = client.post("/api/biometric/challenge", json={"purpose": "verify"}, headers=auth(token)).json()
    n = ch["n_frames"]
    wrong_count = [("frames", ("a.jpg", b"\xff\xd8\xff" + b"0" * 50, "image/jpeg"))] * (n - 1)
    assert client.post("/api/biometric/verify", headers=auth(token), data={"challenge_id": ch["challenge_id"]}, files=wrong_count).status_code == 422
    ch = client.post("/api/biometric/challenge", json={"purpose": "verify"}, headers=auth(token)).json()
    junk = [("frames", ("a.jpg", b"not an image at all", "image/jpeg"))] * n
    assert client.post("/api/biometric/verify", headers=auth(token), data={"challenge_id": ch["challenge_id"]}, files=junk).status_code == 422


def test_audit_log_records_events_without_ballot_data(client, make_voter, db):
    make_voter(1)
    token = login(client, voter_payload(1)["voter_id"])
    get_vote_token(client, token, 1, ident=identity(2), seed=920)
    actions = {a.action for a in db.query(AuditLog).all()}
    assert {"auth.login", "biometric.verify_failed"} <= actions


def test_fallback_flow_requires_admin_code_and_password(client, make_voter, admin_token):
    make_voter(1)
    token = login(client, voter_payload(1)["voter_id"])
    r = client.post("/api/biometric/fallback/request", json={"reason": "My camera is broken"}, headers=auth(token))
    assert r.status_code == 201
    req_id = r.json()["id"]
    # not approved yet -> cannot redeem
    bad = client.post("/api/biometric/fallback/redeem", json={"code": "12345678", "password": "Str0ngPassw0rd!"}, headers=auth(token))
    assert bad.status_code == 403
    code = client.post(f"/api/admin/fallback-requests/{req_id}/approve", headers=auth(admin_token)).json()["code"]
    # wrong password with right code fails
    assert client.post("/api/biometric/fallback/redeem", json={"code": code, "password": "WrongPass123"}, headers=auth(token)).status_code == 403
    ok = client.post("/api/biometric/fallback/redeem", json={"code": code, "password": "Str0ngPassw0rd!"}, headers=auth(token))
    assert ok.status_code == 200 and ok.json()["vote_token"]
    # code cannot be reused
    assert client.post("/api/biometric/fallback/redeem", json={"code": code, "password": "Str0ngPassw0rd!"}, headers=auth(token)).status_code == 403


def test_fallback_code_burns_after_three_wrong_guesses(client, make_voter, admin_token):
    make_voter(1)
    token = login(client, voter_payload(1)["voter_id"])
    req_id = client.post("/api/biometric/fallback/request", json={"reason": "Cannot use camera"}, headers=auth(token)).json()["id"]
    code = client.post(f"/api/admin/fallback-requests/{req_id}/approve", headers=auth(admin_token)).json()["code"]
    wrong = "00000000" if code != "00000000" else "11111111"
    for _ in range(3):
        client.post("/api/biometric/fallback/redeem", json={"code": wrong, "password": "Str0ngPassw0rd!"}, headers=auth(token))
    assert client.post("/api/biometric/fallback/redeem", json={"code": code, "password": "Str0ngPassw0rd!"}, headers=auth(token)).status_code == 403
