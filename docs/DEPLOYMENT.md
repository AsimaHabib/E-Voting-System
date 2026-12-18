# Deployment guide

## 1. Secrets and configuration (`backend/.env`)

```bash
python -c "import secrets;print(secrets.token_urlsafe(48))"                 # SECRET_KEY
python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"   # BIOMETRIC_ENCRYPTION_KEYS
python -c "import secrets;print(secrets.token_urlsafe(48))"                 # FALLBACK_CODE_PEPPER
```

Production settings: `APP_ENV=production`, `DOCS_ENABLED=false`, `RATE_LIMIT_ENABLED=true`,
`AUTO_VERIFY_ON_ENROLLMENT=false`, `AUTO_CREATE_TABLES=false`, `CORS_ORIGINS=https://vote.example.com`.
The app refuses to start in production with insecure combinations (SQLite, missing pepper, disabled rate limit).

**Back up the encryption key separately from the database.** Losing it makes every template unreadable
(voters would have to re-enrol). To rotate, prepend a new key: `BIOMETRIC_ENCRYPTION_KEYS=new,old`.

## 2. Database

```bash
createuser evoting --pwprompt && createdb -O evoting evoting
cd backend && alembic upgrade head          # or: psql -f ../docs/schema.sql
python -m scripts.seed_demo --admin-email you@example.org --admin-only
```

Use a dedicated DB role without superuser rights, TLS to the database, encrypted backups, and restrict direct
table access (see the privacy note in the README).

## 3. Backend

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2 --proxy-headers --forwarded-allow-ips 127.0.0.1
```
Run under systemd/supervisor. Iris analysis is CPU-bound (about 0.07 s per frame, 24 frames per attempt), so size
workers to expected concurrent verifications. With more than one worker or host, enforce rate limits at the
proxy or replace `app/ratelimit.py` with a Redis-backed limiter.

## 4. Frontend

```bash
cd frontend && npm ci && npm run build        # outputs dist/
```
If the API is on another origin set `VITE_API_BASE` before building and add that site to `CORS_ORIGINS`.

## 5. Reverse proxy (HTTPS is mandatory: browsers block the camera without it)

```nginx
server {
  listen 443 ssl http2;
  server_name vote.example.com;
  # ssl_certificate / ssl_certificate_key ...
  client_max_body_size 40m;
  root /var/www/irisvote/dist;

  location /api/     { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $host;
                       proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for; proxy_set_header X-Forwarded-Proto https; }
  location /uploads/ { proxy_pass http://127.0.0.1:8000; }
  location /         { try_files $uri /index.html; }
  add_header Permissions-Policy "camera=(self)" always;
}
```

## 6. Go-live checklist

- [ ] Iris thresholds calibrated on real captures from your devices (`scripts/evaluate_iris.py`), FAR/FRR documented
- [ ] `pytest` passes against PostgreSQL (set `DATABASE_URL`)
- [ ] Admin accounts created with strong unique passwords; demo election removed
- [ ] HTTPS, firewall, DB not publicly reachable, backups tested (including key recovery)
- [ ] Manual fallback procedure and election-office staffing defined
- [ ] Privacy notice and data-protection basis for biometric processing reviewed with legal counsel
- [ ] Independent security review / penetration test before a binding election
