from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime configuration. Every field maps to a COMPANION_* environment variable."""

    model_config = SettingsConfigDict(env_prefix="COMPANION_", env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql+psycopg://companion:companion@localhost:5433/companion"
    log_level: str = "INFO"

    # "rules" needs no key and is deterministic; "gemini" calls the hosted model.
    proposer: Literal["rules", "gemini"] = "rules"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = "gemini-3.8-flash"
    model_timeout_seconds: float = Field(default=20, gt=0)

    session_ttl_days: int = Field(default=7, gt=0)
    action_ttl_hours: int = Field(default=24, gt=0)
    max_pending_actions: int = Field(default=10, gt=0)
    messages_per_hour: int = Field(default=40, gt=0)
    # Caps total spend across every visitor of a public demo.
    global_messages_per_day: int = Field(default=2000, gt=0)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def require_key_for_gemini(self) -> Self:
        if self.proposer == "gemini" and not self.gemini_api_key:
            raise ValueError("COMPANION_GEMINI_API_KEY is required when COMPANION_PROPOSER=gemini")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
