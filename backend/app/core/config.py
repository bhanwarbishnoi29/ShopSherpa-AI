"""All settings come from environment variables (or a local .env file)."""
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEV_SECRET = "dev-only-secret-change-me-before-deploying-anywhere"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", extra="ignore")

    environment: Literal["local", "test", "production"] = "local"  # any other word stops the start
    database_url: str = "postgresql+psycopg://shopsherpa:shopsherpa@localhost:5432/shopsherpa"
    secret_key: str = DEV_SECRET
    cors_origins: str = "http://localhost:5173"
    business_timezone: str = "Asia/Kolkata"

    # Encrypts addresses, GST numbers and partner secrets in the database. Empty = derived from SECRET_KEY.
    field_encryption_key: str = ""

    session_hours: int = 10
    login_max_failures: int = 5        # within login_lock_minutes, per e-mail address
    login_lock_minutes: int = 15
    requests_per_minute: int = 120     # per signed-in user or visitor address
    ai_requests_per_minute: int = 10

    quote_minutes: int = 15
    stock_fresh_hours: int = 4         # "fresh"
    stock_aging_hours: int = 24        # "getting old"; after that "old"
    stock_max_age_hours: int = 72      # "too old": hidden, and no quote is allowed

    agent_token_minutes: int = 30
    agent_calls_per_minute: int = 60
    agent_max_open_quotes: int = 5
    agent_approval_requests_per_hour: int = 3

    accept_working_hours: int = 4      # a merchant must accept an order within this time
    work_day_start: int = 9
    work_day_end: int = 18
    holidays: str = "2027-01-26,2027-08-15,2027-10-02"  # no delivery on these days or on Sundays

    # Signs the simulated payment and delivery messages. Real partners give you their own secret.
    partner_webhook_secret: str = "local-partner-secret-change-me"

    upload_dir: str = str(PROJECT_ROOT / "backend" / "var" / "uploads")
    max_upload_mb: int = 10
    max_feed_rows: int = 200_000
    feed_rows_in_request: int = 2_000  # larger files run in the background job

    # Optional. Without a key the assistant uses the built-in rule parser.
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = ""
    llm_timeout_seconds: float = 3.0
    llm_paise_per_1k_tokens: float = 5.0   # used only to keep the daily limit
    ai_daily_limit_paise: int = 5_000      # per organization; at 100% the AI pauses, the rules continue

    allow_demo_data: bool = False  # no longer supported in production: demo accounts have a public password

    # true = background jobs run inside the web server (simple). false = start them separately with
    # "python -m app.jobs.housekeeping", so that a large import never slows down the website.
    run_jobs_in_web: bool = True

    static_dir: str = ""  # set to the built frontend to serve it from this container

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @model_validator(mode="after")
    def refuse_unsafe_production(self):
        if not self.is_production:
            return self
        if self.secret_key == DEV_SECRET or len(self.secret_key.strip()) < 32:
            raise ValueError("Set a private SECRET_KEY of 32+ characters in production")
        if self.partner_webhook_secret.startswith("local-") or len(self.partner_webhook_secret.strip()) < 32:
            raise ValueError("Set a private PARTNER_WEBHOOK_SECRET of 32+ characters in production")
        if self.allow_demo_data:
            raise ValueError("ALLOW_DEMO_DATA is not possible in production: the demo password is public")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
