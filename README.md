# IrisVote - Iris-Verified E-Voting Platform

React + Vite + Tailwind frontend, FastAPI + SQLAlchemy backend, PostgreSQL database, and an
iris-recognition module (OpenCV / NumPy / SciPy) with challenge-response liveness detection.

```
evoting/
  backend/    FastAPI app, iris module, Alembic migration, tests, scripts
  frontend/   React SPA (15 pages: voter + admin)
  docs/       API.md, DEPLOYMENT.md, schema.sql (PostgreSQL DDL)
```

## What it does

1. **Register** (name, CNIC, e-mail, phone, Voter ID, password) then **enrol an iris** with the webcam.
2. An administrator **approves** the registration (voters cannot vote before approval).
3. To vote: sign in, **verify with the iris** (live light challenge + template match), choose ONE candidate,
   confirm, and receive a participation receipt.
4. Administrators manage elections, candidates and voters, watch turnout, and **publish results after closure**.

### Iris pipeline (`backend/app/iris/`)
| Stage | File | Method |
|---|---|---|
| Safe decode | `imageio.py` | JPEG/PNG only, dimensions and size checked before decoding |
| Segmentation | `segmentation.py` | pupil blob search + Daugman integro-differential operator for pupil and limbic boundaries |
| Normalisation + encoding | `encoding.py` | rubber-sheet unwrapping, occlusion mask, 2-scale log-Gabor phase quantisation to a binary iris code |
| Matching | `matching.py` | masked fractional Hamming distance with +-12 column rotation compensation |
| Liveness | `liveness.py` | pupillary light reflex against a random single-use light schedule, plus frozen-frame, stability and screen-moire checks |
| Orchestration | `service.py` | enrol (consistency + 1:N duplicate-iris check), verify (median of best frames) |

Raw frames are held in memory only; the database stores a Fernet-encrypted template (`biometric_templates`).

### Privacy design
`vote_records` (who voted) and `ballots` (what was chosen) share **no key, no foreign key and no timestamp**.
Both rows are written in one transaction. No admin endpoint exposes a voter-to-choice mapping, results are
withheld from everyone (admins included) until the election closes, and the audit log refuses ballot data
(`audit.py`). Tests assert these properties.

## Quick start (development)

Requirements: Python 3.11+, Node 18+, PostgreSQL 14+.

```bash
# 1. Database
createuser evoting --pwprompt && createdb -O evoting evoting

# 2. Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then fill SECRET_KEY and BIOMETRIC_ENCRYPTION_KEYS (commands are in the file)
alembic upgrade head            # creates the schema
ADMIN_PASSWORD='ChangeMe12345!' python -m scripts.seed_demo --admin-email admin@example.com   # DEV/DEMO ONLY
uvicorn app.main:app --reload --port 8000     # API docs: http://localhost:8000/api/docs

# 3. Frontend (new terminal)
cd frontend
npm install
npm run dev                     # http://localhost:5173  (proxies /api to :8000)
```

The camera needs a secure context: `http://localhost` works; any other host needs HTTPS.

`seed_demo` creates an administrator and one election titled `[DEMO] ...`. Voters are never seeded:
they register and enrol a real iris. Use `--admin-only` for anything production-like.

## Tests

```bash
cd backend && pytest -q          # 44 tests: auth, biometrics, liveness/spoofing, duplicate voting, privacy, RBAC
```

Tests run on SQLite for speed and use a synthetic eye generator (`tests/synthetic_iris.py`).
Voting concurrency (six simultaneous submissions yield exactly one ballot) is covered.

## Read this before using it for a real election

* **Accuracy is unmeasured on real eyes.** The suite proves the code paths (enrol, match, reject impostor,
  reject spoof) on synthetic irises. It says nothing about real-world FAR/FRR. Visible-light webcam iris
  recognition is far less reliable than near-infrared systems. Collect data from your target devices and run
  `python -m scripts.evaluate_iris DATASET` to measure error rates and calibrate `IRIS_MATCH_THRESHOLD`.
* **Liveness reduces spoofing; it is not certified** (not ISO/IEC 30107-3 tested). It cannot stop injected
  synthetic video on a compromised device. The pupil response depends on lighting and screen brightness, so
  expect some false rejections; the manual fallback exists for them.
* **Remote online voting has inherent risks** (coercion, vote buying, compromised devices). This project suits
  organisational/educational elections and prototypes; national elections need legal, audit and certification work.
* **Voter-to-ballot unlinkability is logical, not absolute.** Someone with raw database/file-system access
  could try to correlate by physical row order or backups. Mitigate with access controls, random ballot IDs
  (already used), periodic table rewrites and encrypted backups.
* PostgreSQL was **not available in the build sandbox**: the migration was executed on SQLite and `docs/schema.sql`
  was generated from it for PostgreSQL. Run `alembic upgrade head` on your server and re-run the tests against it.
* Rate limiting is in-memory (per process); use a shared store or proxy-level limits with several workers.

See `docs/API.md` and `docs/DEPLOYMENT.md`.
