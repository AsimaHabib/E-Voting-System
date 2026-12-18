import concurrent.futures as cf
import uuid

from sqlalchemy import inspect

from app.database import SessionLocal, engine
from app.models import AuditLog, Ballot, Election, VoteRecord

from .conftest import auth, get_vote_token, identity, login, voter_payload


def rid() -> str:
    return uuid.uuid4().hex


def vote(client, token, vtoken, election, cand_idx=0, request_id=None):
    return client.post(
        "/api/votes",
        json={"election_id": election.id, "candidate_id": election.candidates[cand_idx].id, "request_id": request_id or rid()},
        headers={**auth(token), "X-Vote-Token": vtoken},
    )


def test_full_flow_vote_is_recorded(client, make_voter, make_election, vote_token_for, db):
    make_voter(1); e = make_election()
    token, vt = vote_token_for(1)
    r = vote(client, token, vt, e)
    assert r.status_code == 201, r.text
    assert len(r.json()["receipt_code"]) == 19
    assert db.query(Ballot).count() == 1 and db.query(VoteRecord).count() == 1
    mine = client.get("/api/votes/mine", headers=auth(token)).json()
    assert mine[0]["receipt_code"] == r.json()["receipt_code"]
    assert client.get("/api/elections", headers=auth(token)).json()[0]["has_voted"] is True


def test_cannot_vote_without_biometric_token(client, make_voter, make_election):
    make_voter(1); e = make_election()
    token = login(client, voter_payload(1)["voter_id"])
    r = client.post("/api/votes", json={"election_id": e.id, "candidate_id": e.candidates[0].id, "request_id": rid()}, headers=auth(token))
    assert r.status_code == 403
    r = client.post("/api/votes", json={"election_id": e.id, "candidate_id": e.candidates[0].id, "request_id": rid()},
                    headers={**auth(token), "X-Vote-Token": token})  # access token is not a vote token
    assert r.status_code == 401


def test_failed_biometric_never_yields_a_vote_token(client, make_voter, make_election):
    make_voter(1); e = make_election()
    token = login(client, voter_payload(1)["voter_id"])
    out = get_vote_token(client, token, 1, ident=identity(2), seed=700)
    assert out["vote_token"] is None


def test_duplicate_vote_rejected_even_with_fresh_verification(client, make_voter, make_election, vote_token_for, db):
    make_voter(1); e = make_election()
    token, vt = vote_token_for(1)
    assert vote(client, token, vt, e, 0).status_code == 201
    # same verification again (single use) with a different request id and candidate
    assert vote(client, token, vt, e, 1).status_code == 409
    # verify again -> still cannot vote twice in the same election
    out = get_vote_token(client, token, 1, seed=701)
    assert vote(client, token, out["vote_token"], e, 1).status_code == 409
    assert db.query(Ballot).count() == 1 and db.query(VoteRecord).count() == 1


def test_idempotent_retry_with_same_request_id(client, make_voter, make_election, vote_token_for, db):
    make_voter(1); e = make_election()
    token, vt = vote_token_for(1)
    req = rid()
    a = vote(client, token, vt, e, 0, req)
    b = vote(client, token, vt, e, 0, req)
    assert a.status_code == 201 and b.status_code == 201
    assert b.json()["replayed"] is True and a.json()["receipt_code"] == b.json()["receipt_code"]
    assert db.query(Ballot).count() == 1


def test_concurrent_double_submit_counts_once(client, make_voter, make_election, vote_token_for, db):
    make_voter(1); e = make_election()
    token, vt = vote_token_for(1)
    cands = [e.candidates[0].id, e.candidates[1].id] * 3

    def go(c):
        return client.post("/api/votes", json={"election_id": e.id, "candidate_id": c, "request_id": rid()},
                           headers={**auth(token), "X-Vote-Token": vt}).status_code

    with cf.ThreadPoolExecutor(6) as ex:
        codes = list(ex.map(go, cands))
    assert codes.count(201) == 1, codes
    assert db.query(Ballot).count() == 1 and db.query(VoteRecord).count() == 1


def test_vote_token_for_another_user_is_useless(client, make_voter, make_election, vote_token_for):
    make_voter(1); make_voter(2); e = make_election()
    _, vt1 = vote_token_for(1)
    token2 = login(client, voter_payload(2)["voter_id"])
    assert vote(client, token2, vt1, e).status_code == 403


def test_election_windows_enforced(client, make_voter, make_election, vote_token_for):
    make_voter(1)
    up, closed = make_election("upcoming"), make_election("closed")
    token, vt = vote_token_for(1)
    assert vote(client, token, vt, up).status_code == 409
    assert vote(client, token, vt, closed).status_code == 409


def test_candidate_must_belong_to_election(client, make_voter, make_election, vote_token_for):
    make_voter(1); a = make_election(); b = make_election(candidates=("Zed One", "Zed Two"))
    token, vt = vote_token_for(1)
    r = client.post("/api/votes", json={"election_id": a.id, "candidate_id": b.candidates[0].id, "request_id": rid()},
                    headers={**auth(token), "X-Vote-Token": vt})
    assert r.status_code == 422


def test_unapproved_voter_cannot_vote(client, make_voter, make_election, vote_token_for, db):
    from app.models import User
    u = make_voter(1); e = make_election()
    token, vt = vote_token_for(1)
    u2 = db.get(User, u.id); u2.verification_status = "rejected"; db.commit()
    assert vote(client, token, vt, e).status_code == 403


# ------------------------------------------------------------- privacy
def test_ballot_table_has_no_voter_link_or_timestamp():
    cols = {c["name"] for c in inspect(engine).get_columns("ballots")}
    assert cols == {"id", "election_id", "candidate_id"}
    fks = {fk["referred_table"] for fk in inspect(engine).get_foreign_keys("ballots")}
    assert "users" not in fks and "vote_records" not in fks


def test_vote_record_holds_no_candidate_info():
    cols = {c["name"] for c in inspect(engine).get_columns("vote_records")}
    assert not any("candidate" in c or "choice" in c for c in cols)


def test_audit_log_never_contains_candidate_ids(client, make_voter, make_election, vote_token_for, db):
    make_voter(1); e = make_election()
    token, vt = vote_token_for(1)
    cid = e.candidates[0].id
    assert vote(client, token, vt, e, 0).status_code == 201
    dump = " ".join(f"{a.action} {a.target_id} {a.detail}" for a in db.query(AuditLog).all())
    assert cid not in dump and "candidate" not in dump.lower()


def test_audit_helper_refuses_ballot_fields(db):
    from app import audit
    import pytest
    with pytest.raises(ValueError):
        audit.log(db, "x", detail={"candidate_id": "abc"})


# ------------------------------------------------------------ admin view
def test_results_hidden_until_closed_then_publish_flow(client, make_voter, make_election, vote_token_for, admin_token, db):
    make_voter(1); e = make_election()
    token, vt = vote_token_for(1)
    vote(client, token, vt, e, 0)
    assert client.get(f"/api/admin/elections/{e.id}/results", headers=auth(admin_token)).status_code == 409
    assert client.post(f"/api/admin/elections/{e.id}/publish-results", headers=auth(admin_token)).status_code == 409
    from datetime import timedelta
    from app.models import utcnow
    row = db.get(Election, e.id); row.end_at = utcnow() - timedelta(seconds=1); db.commit()
    res = client.get(f"/api/admin/elections/{e.id}/results", headers=auth(admin_token))
    assert res.status_code == 200
    body = res.json()
    assert body["total_ballots"] == 1 and body["integrity_ok"] is True
    assert sum(c["votes"] for c in body["candidates"]) == 1
    assert client.get(f"/api/elections/{e.id}/results", headers=auth(token)).status_code == 404  # not published
    assert client.post(f"/api/admin/elections/{e.id}/publish-results", headers=auth(admin_token)).status_code == 200
    assert client.get(f"/api/elections/{e.id}/results", headers=auth(token)).status_code == 200


def test_no_admin_endpoint_exposes_voter_to_choice_mapping(client, make_voter, make_election, vote_token_for, admin_token, db):
    make_voter(1); e = make_election()
    token, vt = vote_token_for(1)
    vote(client, token, vt, e, 0)
    cid = e.candidates[0].id
    from datetime import timedelta
    from app.models import utcnow
    row = db.get(Election, e.id); row.end_at = utcnow() - timedelta(seconds=1); db.commit()
    h = auth(admin_token)
    for path in ("/api/admin/stats", "/api/admin/voters", f"/api/admin/elections/{e.id}/participation",
                 "/api/admin/audit-logs", f"/api/admin/elections/{e.id}/results"):
        text = client.get(path, headers=h).text
        if "/results" in path:
            continue  # tallies legitimately list candidates (aggregate only); no voter fields exist there
        assert cid not in text, path
    r = client.get(f"/api/admin/elections/{e.id}/results", headers=h).text
    assert "user_id" not in r and "voter" not in r.lower().replace("eligible_voters", "")


def test_admin_cannot_edit_started_election(client, make_election, admin_token):
    e = make_election("active")
    r = client.put(f"/api/admin/elections/{e.id}", json={"title": "Changed title"}, headers=auth(admin_token))
    assert r.status_code == 409
    r = client.post(f"/api/admin/elections/{e.id}/candidates", json={"name": "Late Entry"}, headers=auth(admin_token))
    assert r.status_code == 409


def test_admin_stats_are_computed_from_data(client, make_voter, make_election, vote_token_for, admin_token):
    make_voter(1); make_voter(2, verified=False); e = make_election()
    token, vt = vote_token_for(1)
    vote(client, token, vt, e, 0)
    s = client.get("/api/admin/stats", headers=auth(admin_token)).json()
    assert (s["total_voters"], s["verified_voters"], s["unverified_voters"]) == (2, 1, 1)
    assert s["total_votes_cast"] == 1 and s["active_elections"] == 1 and s["participation_percent"] == 100.0
