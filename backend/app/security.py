"""Password hashing, JWT handling, biometric template encryption, small crypto helpers."""
import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from fastapi import HTTPException, status

from .config import get_settings

_ph = PasswordHasher()  # Argon2id with library defaults
# Used to equalise timing when the account does not exist.
_DUMMY_HASH = _ph.hash("dummy-password-for-timing-equalisation")

JWT_ALG = "HS256"


# ----------------------------------------------------------------- passwords
def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        _ph.verify(password_hash or _DUMMY_HASH, password)
        return password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


# ----------------------------------------------------------------------- JWT
def create_token(sub: str, scope: str, minutes: int, **claims) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "scope": scope,
        "iat": now,
        "exp": now + timedelta(minutes=minutes),
        "jti": uuid.uuid4().hex,
        **claims,
    }
    return jwt.encode(payload, get_settings().secret_key, algorithm=JWT_ALG)


def decode_token(token: str, expected_scope: str) -> dict:
    try:
        data = jwt.decode(
            token,
            get_settings().secret_key,
            algorithms=[JWT_ALG],  # explicit allow-list: no "none" / algorithm confusion
            options={"require": ["exp", "sub", "scope"]},
        )
    except jwt.ExpiredSignatureError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token expired") from None
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from None
    if data.get("scope") != expected_scope:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token scope")
    return data


# -------------------------------------------------- biometric template crypto
@lru_cache
def _fernet() -> MultiFernet:
    return MultiFernet([Fernet(k.encode()) for k in get_settings().fernet_keys])


def encrypt_bytes(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    try:
        return _fernet().decrypt(token)
    except InvalidToken as exc:
        raise ValueError("Biometric template cannot be decrypted (wrong key or corrupted)") from exc


# ------------------------------------------------------------------- helpers
def hmac_code(code: str) -> str:
    """HMAC of a short fallback code. Pepper kept outside the database."""
    pepper = get_settings().fallback_code_pepper or get_settings().secret_key
    return hmac.new(pepper.encode(), code.encode(), hashlib.sha256).hexdigest()


def constant_time_equal(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def new_receipt_code() -> str:
    # 16 chars from an unambiguous alphabet, e.g. "K7QM-X2PD-9RTA-W4HC"
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    raw = "".join(secrets.choice(alphabet) for _ in range(16))
    return "-".join(raw[i : i + 4] for i in range(0, 16, 4))


def new_fallback_code() -> str:
    return f"{secrets.randbelow(10**8):08d}"


_CNIC_RE = re.compile(r"^\d{13}$")


def normalize_cnic(value: str) -> str:
    digits = re.sub(r"[\s-]", "", value or "")
    if not _CNIC_RE.match(digits):
        raise ValueError("CNIC must contain exactly 13 digits (e.g. 35202-1234567-1)")
    return digits
