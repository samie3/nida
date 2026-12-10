"""Application settings, read from environment variables (.env in development).

Nothing secret is hard-coded: every value comes from the environment, and
`.env.example` documents each one.
"""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"  # development | test | production
    app_url: str = "http://localhost:3000"
    database_url: str = "postgresql+psycopg://nida:nida@localhost:5432/nida"
    redis_url: str = "redis://localhost:6379/0"

    # Used to sign session tokens. MUST be changed in production.
    secret_key: str = "change-me"  # noqa: S105 - placeholder, production check refuses it
    # Fernet key (32 url-safe base64 bytes) used to encrypt provider API keys at rest.
    encryption_key: str = ""

    session_cookie_name: str = "nida_session"
    session_hours: int = 12
    cookie_secure: bool = False  # set true behind HTTPS

    # Comma-separated list of browser origins allowed to call the API directly.
    cors_origins: str = "http://localhost:3000"

    default_locale: str = "ar"
    timezone: str = "Asia/Riyadh"
    default_country: str = "SA"  # used for phone-number normalization

    # Login brute-force protection.
    login_max_attempts: int = 5
    login_window_seconds: int = 300

    # Uploads.
    upload_dir: str = "/data/uploads"
    max_upload_mb: int = 20

    # Voice worker (step 1.5). The worker calls the API's /internal endpoints with this shared
    # token to lease provider keys and report usage; empty = internal endpoints are switched off.
    internal_api_token: str = ""
    # Where the *browser* reaches the voice worker for "Talk to it" (WebSocket).
    voice_worker_public_url: str = "ws://localhost:8100"
    voice_ticket_seconds: int = 120
    # Phase 2: calls. The jobs worker, voice-worker and SIM Box reporter also call /internal/* with
    # the same shared `internal_api_token`.
    voice_worker_url: str = "http://voice-worker:8100"
    recordings_dir: str = "/data/recordings"
    max_recording_mb: int = 200
    # A call stuck in "dialing" longer than this is marked failed so its line is freed.
    stale_dial_seconds: int = 120
    max_call_minutes: int = 30

    # Key manager defaults (can be overridden per call).
    provider_timeout_seconds: float = 20.0
    key_cooldown_seconds: int = 60

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        # Accept plain postgresql:// URLs (as in .env.example) and use the psycopg3 driver.
        if v.startswith("postgresql://"):
            return "postgresql+psycopg://" + v[len("postgresql://") :]
        if v.startswith("postgres://"):
            return "postgresql+psycopg://" + v[len("postgres://") :]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    feature_defaults: dict[str, bool] = Field(
        default_factory=lambda: {
            # Compliance + product switches; every org gets these rows on creation.
            "ai_disclosure": True,
            "dialect_mirror": False,
            "recording_notice": True,
            "prayer_time_pause": True,
            "hijri_dates": True,
        }
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
