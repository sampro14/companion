from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEVELOPMENT_SECRET = "development-only-secret"  # noqa: S105


class Settings(BaseSettings):
    """All runtime configuration. Every field maps to a COMPANION_* environment variable."""

    model_config = SettingsConfigDict(env_prefix="COMPANION_", env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://companion:companion@localhost:5433/companion"
    log_level: str = "INFO"

    # "rules" needs no key and is deterministic; "gemini" calls the hosted model.
    proposer: Literal["rules", "gemini"] = "rules"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    model_timeout_seconds: float = Field(default=20, gt=0)
    # Writes down speech. Chosen for speed; gemini_model takes over when it is unavailable.
    gemini_speech_model: str = "gemini-3.1-flash-lite"
    # Per attempt. Someone wearing earbuds will not wait long.
    speech_timeout_seconds: float = Field(default=8, gt=0)

    session_ttl_days: int = Field(default=7, gt=0)
    action_ttl_hours: int = Field(default=24, gt=0)
    max_pending_actions: int = Field(default=10, gt=0)
    messages_per_hour: int = Field(default=40, gt=0)
    # Caps total spend across every visitor of a public demo.
    global_messages_per_day: int = Field(default=2000, gt=0)

    # Limits how fast one address can create sessions, and so spend the global budget.
    sessions_per_hour_per_ip: int = Field(default=20, gt=0)
    # Proxies in front of the API that append to X-Forwarded-For. The web app is one; a
    # platform load balancer in front of it is another. Too high lets callers fake their address.
    trusted_proxies: int = Field(default=1, ge=0)

    # Keys the hash of IP addresses and encrypts stored Google tokens.
    secret_key: SecretStr = SecretStr(DEVELOPMENT_SECRET)
    # Where the browser sees the app. Google sends people back here.
    public_url: str = "http://localhost:3000"

    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    google_sync_minutes: int = Field(default=5, gt=0)

    # Web Push identity. Create a pair with `make push-keys`.
    vapid_private_key: SecretStr | None = None
    vapid_public_key: str | None = None
    vapid_subject: str = "mailto:admin@example.com"

    worker_interval_seconds: float = Field(default=5, gt=0)

    @property
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @property
    def push_enabled(self) -> bool:
        return bool(self.vapid_private_key and self.vapid_public_key)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def require_key_for_gemini(self) -> Self:
        if self.proposer == "gemini" and not self.gemini_api_key:
            raise ValueError("COMPANION_GEMINI_API_KEY is required when COMPANION_PROPOSER=gemini")
        return self

    @model_validator(mode="after")
    def require_a_real_secret_in_production(self) -> Self:
        secret = self.secret_key.get_secret_value()
        if self.is_production and (secret == DEVELOPMENT_SECRET or len(secret) < 32):
            raise ValueError("Set COMPANION_SECRET_KEY to at least 32 random characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
