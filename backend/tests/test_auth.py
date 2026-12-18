from .conftest import ADMIN_EMAIL, ADMIN_PASSWORD, PASSWORD, auth, login, voter_payload


def test_register_and_login_by_voter_id_cnic_email(client):
    p = voter_payload(1)
    r = client.post("/api/auth/register", json=p)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["user"]["verification_status"] == "pending"
    assert "password" not in str(body).lower().replace("password_hash", "")
    assert body["user"]["cnic_masked"].endswith("-" + p["cnic"][-1])
    for ident in (p["voter_id"], p["cnic"], "35201-1234500-1", p["email"].upper()):
        assert login(client, ident)


def test_cnic_uniqueness_and_no_field_enumeration(client):
    p = voter_payload(1)
    assert client.post("/api/auth/register", json=p).status_code == 201
    q = voter_payload(2) | {"cnic": p["cnic"]}
    r = client.post("/api/auth/register", json=q)
    assert r.status_code == 409
    assert "cnic" not in r.text.lower()  # does not reveal which field collided


def test_registration_validation(client):
    base = voter_payload(1)
    for bad in (
        {"cnic": "123"}, {"password": "short1"}, {"password": "allletterspassword"},
        {"email": "not-an-email"}, {"phone": "abc"}, {"full_name": "<script>"}, {"voter_id": "x"},
    ):
        assert client.post("/api/auth/register", json=base | bad).status_code == 422, bad


def test_wrong_password_and_generic_error(client):
    p = voter_payload(1)
    client.post("/api/auth/register", json=p)
    r1 = client.post("/api/auth/login", json={"identifier": p["voter_id"], "password": "WrongPass123"})
    r2 = client.post("/api/auth/login", json={"identifier": "NOSUCHID", "password": "WrongPass123"})
    assert r1.status_code == r2.status_code == 401
    assert r1.json() == r2.json()


def test_account_lockout_after_repeated_failures(client, settings):
    p = voter_payload(1)
    client.post("/api/auth/register", json=p)
    for _ in range(settings.max_login_attempts):
        client.post("/api/auth/login", json={"identifier": p["voter_id"], "password": "WrongPass123"})
    r = client.post("/api/auth/login", json={"identifier": p["voter_id"], "password": PASSWORD})
    assert r.status_code == 423  # locked even with the right password


def test_protected_endpoints_need_token(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/elections").status_code == 401
    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/api/auth/me", headers=auth("garbage")).status_code == 401


def test_voter_cannot_use_admin_api_and_admin_cannot_vote(client, make_voter, admin_token):
    make_voter(1)
    vt = login(client, voter_payload(1)["voter_id"])
    assert client.get("/api/admin/stats", headers=auth(vt)).status_code == 403
    assert client.get("/api/elections", headers=auth(admin_token)).status_code == 403
    assert client.get("/api/admin/stats", headers=auth(admin_token)).status_code == 200


def test_admin_login_rejects_voter_credentials(client, make_voter):
    make_voter(1)
    r = client.post("/api/auth/admin/login", json={"email": "voter1@example.com", "password": PASSWORD})
    assert r.status_code == 401


def test_vote_scoped_token_is_not_an_access_token(client, make_voter, vote_token_for):
    make_voter(1)
    _, vote_token = vote_token_for(1)
    assert client.get("/api/auth/me", headers=auth(vote_token)).status_code == 401


def test_tampered_and_alg_none_tokens_rejected(client, make_voter):
    import base64, json
    make_voter(1)
    tok = login(client, voter_payload(1)["voter_id"])
    h, p, s = tok.split(".")
    assert client.get("/api/auth/me", headers=auth(f"{h}.{p}.{s[:-2]}xx")).status_code == 401
    pad = lambda x: x + "=" * (-len(x) % 4)
    payload = json.loads(base64.urlsafe_b64decode(pad(p)))
    payload["role"] = "admin"
    forged_p = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    assert client.get("/api/admin/stats", headers=auth(f"{h}.{forged_p}.{s}")).status_code == 401
    none_h = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode()
    assert client.get("/api/auth/me", headers=auth(f"{none_h}.{p}.")).status_code == 401


def test_passwords_are_hashed(db, make_voter):
    u = make_voter(1)
    assert u.password_hash.startswith("$argon2id$") and PASSWORD not in u.password_hash


def test_rate_limit_applies(client, monkeypatch, settings):
    from app import ratelimit
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    ratelimit.reset()
    codes = [client.post("/api/auth/login", json={"identifier": "nobody123", "password": "x"}).status_code for _ in range(12)]
    assert 429 in codes
