"""Application settings, loaded from environment variables / .env file."""
from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDERS = {"change-me", "changeme", "secret", "replace-me"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- general ---
    app_env: str = "development"  # development | test | production
    docs_enabled: bool = True
    cors_origins: str = "http://localhost:5173"
    upload_dir: str = "uploads"
    auto_create_tables: bool = False  # dev convenience only; production uses Alembic

    # --- database ---
    database_url: str = "postgresql+psycopg2://evoting:evoting@localhost:5432/evoting"

    # --- secrets (no defaults on purpose: the app must not start with guessable keys) ---
    secret_key: str = Field(min_length=32)
    # Comma-separated Fernet keys. The FIRST key encrypts, all keys can decrypt (key rotation).
    biometric_encryption_keys: str
    # Separate secret used to HMAC fallback verification codes.
    fallback_code_pepper: str = Field(default="", min_length=0)

    # --- auth ---
    access_token_minutes: int = 30
    vote_session_minutes: int = 10
    vote_session_single_use: bool = True  # one biometric verification authorises ONE ballot
    max_login_attempts: int = 5
    lockout_minutes: int = 15
    max_biometric_attempts: int = 5
    biometric_lockout_minutes: int = 15
    auto_verify_on_enrollment: bool = False  # DEV ONLY: skip admin approval of voters

    # --- rate limiting (in-memory; use Redis-backed limiting with multiple workers) ---
    rate_limit_enabled: bool = True

    # --- iris recognition ---
    iris_match_threshold: float = 0.36  # fractional Hamming distance; lower = stricter
    iris_enroll_consistency: float = 0.38  # enrolment captures must agree with each other
    iris_dedup_enabled: bool = True  # reject an iris already enrolled under another account
    iris_dedup_threshold: float = 0.32
    iris_max_shift: int = 12  # +/- columns of rotation compensation
    iris_min_valid_frames: int = 4
    iris_template_codes: int = 5  # codes kept per enrolment

    # --- liveness (pupillary light response challenge) ---
    liveness_require_plr: bool = True
    liveness_min_constriction: float = 0.06  # relative drop in pupil/iris radius ratio
    liveness_min_fit: float = 0.85  # correlation of pupil curve with the issued light schedule
    challenge_ttl_seconds: int = 90
    challenge_min_elapsed_factor: float = 0.7  # footage cannot arrive faster than the schedule plays
    challenge_frames: int = 24
    challenge_fps: int = 8
    max_frames_per_request: int = 32
    max_frame_bytes: int = 1_500_000

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def fernet_keys(self) -> list[str]:
        return [k.strip() for k in self.biometric_encryption_keys.split(",") if k.strip()]

    @model_validator(mode="after")
    def _validate(self) -> "Settings":
        if self.secret_key.lower() in _PLACEHOLDERS:
            raise ValueError("SECRET_KEY must not be a placeholder value")
        if not self.fernet_keys:
            raise ValueError("BIOMETRIC_ENCRYPTION_KEYS must contain at least one Fernet key")
        if self.is_production:
            if self.auto_verify_on_enrollment:
                raise ValueError("AUTO_VERIFY_ON_ENROLLMENT must be false in production")
            if not self.rate_limit_enabled:
                raise ValueError("RATE_LIMIT_ENABLED must be true in production")
            if len(self.fallback_code_pepper) < 32:
                raise ValueError("FALLBACK_CODE_PEPPER (>=32 chars) is required in production")
            if self.database_url.startswith("sqlite"):
                raise ValueError("SQLite is not supported in production; use PostgreSQL")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
