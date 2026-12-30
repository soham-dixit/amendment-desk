from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-6"
    cron_secret: str | None = None

    # Limits that keep a public demo affordable.
    sandbox_hourly_limit: int = 20
    ip_hourly_limit: int = 40
    daily_model_limit: int = 200


@lru_cache
def get_settings() -> Settings:
    return Settings()
