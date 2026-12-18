# API reference

Base URL `/api`. Interactive Swagger UI: `/api/docs` (disable with `DOCS_ENABLED=false`).
Auth: `Authorization: Bearer <access token>`. Errors: `{"detail": "message"}` (422 validation errors list per field).

## Voting workflow

```
register -> POST /biometric/challenge {enroll} -> POST /biometric/enroll   (admin approves)
login    -> POST /biometric/challenge {verify} -> POST /biometric/verify   => vote_token
         -> POST /votes  (Authorization + X-Vote-Token)                    => receipt
```

* **Access token** (scope `access`, 30 min) identifies the user. **Vote token** (scope `vote`, 10 min) proves a
  fresh biometric verification and is **single use**: it is consumed in the same transaction that records the vote.
* Every liveness challenge is single-use, bound to the user and purpose, and expires after 90 s.

## Auth

| Method | Path | Notes |
|---|---|---|
| POST | `/auth/register` | name, cnic (13 digits), email, phone, voter_id, password (>=10 chars, letter+digit). 409 on any duplicate without saying which field. Rate limit 5/min/IP |
| POST | `/auth/login` | `identifier` (Voter ID, CNIC or e-mail) + password. 10/min/IP. Locks 15 min after 5 failures (423) |
| POST | `/auth/admin/login` | e-mail + password, admin accounts only. 5/min/IP |
| GET | `/auth/me` | current user (CNIC masked) |

## Biometrics (voter)

| Method | Path | Notes |
|---|---|---|
| GET | `/biometric/status` | enrolment / approval / lock state |
| POST | `/biometric/challenge` | body `{purpose: "enroll"|"verify"}` -> `{challenge_id, stimulus[], fps, n_frames, expires_in}`. `stimulus[i]=1` means show a bright screen for frame i |
| POST | `/biometric/enroll` | multipart: `challenge_id`, `frames` x n_frames (JPEG/PNG, <=1.5 MB each). Runs quality, liveness, consistency and duplicate-iris checks, stores an encrypted template. Status becomes `enrolled` (awaiting approval) |
| POST | `/biometric/verify` | same upload. Returns `{verified, vote_token, expires_in}` or `{verified:false, reason, message, attempts_remaining}`. 5 counted failures (no_match / liveness_failed) lock for 15 min. Camera/lighting failures are not counted |
| POST | `/biometric/fallback/request` | `{reason}`: ask for manual verification |
| GET | `/biometric/fallback/mine` | own requests |
| POST | `/biometric/fallback/redeem` | `{code (8 digits), password}` -> vote token. Code is single use, expires in 30 min, burns after 3 wrong tries |

Failure `reason` values: `no_eye_detected, eye_too_far, eye_not_centered, too_dark, overexposed, poor_quality,
iris_boundary_unclear, implausible_geometry, liveness_failed, no_match, inconsistent_capture, duplicate_iris`.

## Elections and voting (voter)

| Method | Path | Notes |
|---|---|---|
| GET | `/elections` | list with `status` (upcoming/active/closed) and `has_voted` |
| GET | `/elections/{id}` | with candidates |
| POST | `/votes` | headers `Authorization`, `X-Vote-Token`; body `{election_id, candidate_id, request_id}`. 201 + receipt. Same `request_id` retried returns the same receipt (`replayed: true`); a different request after voting is 409 |
| GET | `/votes/mine` | own receipts (no choices) |
| GET | `/elections/{id}/results` | only after the admin publishes |

## Administrator (`/admin/...`, role `admin` only)

| Method | Path | Notes |
|---|---|---|
| GET | `/stats` | totals, participation %, votes per day (computed live) |
| GET/POST | `/elections` | list / create |
| GET/PUT/DELETE | `/elections/{id}` | edit/delete only while `upcoming` |
| POST | `/elections/{id}/cancel`, `/publish-results` | publish only after close |
| GET | `/elections/{id}/results` | 409 until closed; aggregate only, includes `integrity_ok` (ballots == participants) |
| GET | `/elections/{id}/participation` | counts only |
| GET/POST | `/elections/{id}/candidates` | add only while upcoming |
| PUT/DELETE | `/candidates/{id}` | |
| POST | `/uploads/candidate-photo` | JPEG/PNG, re-encoded to bounded JPEG |
| GET | `/voters?status=&q=&page=` | masked CNIC |
| POST | `/voters/{id}/approve|reject|deactivate|reactivate|reset-biometric` | |
| GET | `/fallback-requests` ; POST `/fallback-requests/{id}/approve|deny` | approve returns the one-time code once |
| GET | `/audit-logs` | security events; never ballot data |

## Security controls

Argon2id passwords; HS256 JWT with explicit algorithm allow-list, role read from the database; account and
biometric lockouts; per-IP rate limits; Fernet (rotatable keys) encryption of templates; parameterised SQL via
SQLAlchemy; strict input validation; upload type/size/dimension checks before decoding; security headers and CORS
allow-list; database unique constraints for one vote per voter per election and idempotency; audit log that
rejects ballot-related keys.
