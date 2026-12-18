"""DEMO / DEVELOPMENT ONLY - creates an administrator and a sample election.

Refuses to run when APP_ENV=production. Does NOT create voters or fake biometrics:
voters register through the app and enrol a real iris.

Usage:  python -m scripts.seed_demo --admin-email admin@example.com
        (password is read from ADMIN_PASSWORD or prompted; it is never printed)
"""
import argparse
import getpass
import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.models import Candidate, Election, User, utcnow  # noqa: E402
from app.schemas import _check_password  # noqa: E402
from app.security import hash_password  # noqa: E402


def create_admin(db, email: str, password: str, name: str = "Election Administrator") -> User:
    existing = db.scalar(select(User).where(User.email == email.lower()))
    if existing:
        print(f"Admin {email} already exists - skipped")
        return existing
    u = User(role="admin", full_name=name, email=email.lower(), password_hash=hash_password(_check_password(password)),
             verification_status="verified")
    db.add(u)
    db.commit()
    print(f"Created administrator {email}")
    return u


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--admin-email", required=True)
    ap.add_argument("--admin-only", action="store_true", help="create only the admin (use this in production-like setups)")
    a = ap.parse_args()
    s = get_settings()
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    with SessionLocal() as db:
        admin = create_admin(db, a.admin_email, password)
        if a.admin_only:
            return
        if s.is_production:
            sys.exit("Refusing to create DEMO data when APP_ENV=production (use --admin-only).")
        if db.scalar(select(Election).where(Election.title.like("[DEMO]%"))):
            print("Demo election already exists - skipped")
            return
        now = utcnow()
        e = Election(title="[DEMO] Student Council Election", description="Sample election for development only.",
                     start_at=now - timedelta(minutes=5), end_at=now + timedelta(days=2), created_by=admin.id)
        db.add(e)
        db.flush()
        for i, (n, p) in enumerate([("Amina Rahman", "Progress Alliance"), ("Hamza Tariq", "Unity Front"), ("Sara Qureshi", "Independent")]):
            db.add(Candidate(election_id=e.id, name=n, party=p, bio="Demo candidate.", display_order=i))
        db.commit()
        print("Created demo election [DEMO] Student Council Election")


if __name__ == "__main__":
    main()
