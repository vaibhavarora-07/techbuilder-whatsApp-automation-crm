"""Application configuration, loaded from environment variables / .env file."""

import re
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    # --- Core -----------------------------------------------------------------
    environment: str = "development"  # development | production
    database_url: str = "postgresql+psycopg://techbuilder:techbuilder@localhost:5432/techbuilder_crm"
    frontend_origin: str = "http://localhost:5173"
    serve_frontend_dir: str | None = None  # path to frontend/dist to serve the built CRM from FastAPI

    # --- Auth -----------------------------------------------------------------
    jwt_secret: str = "change-me-in-production-please-32+chars"
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    cookie_secure: bool = False  # set True in production (HTTPS)

    # --- WhatsApp Cloud API ---------------------------------------------------
    whatsapp_phone_number_id: str = ""
    whatsapp_access_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = "techbuilder-verify"
    whatsapp_api_version: str = "v23.0"
    whatsapp_typing_indicator: bool = True

    # Approved template names (leave blank to disable that automation)
    template_reminder_24h: str = ""
    template_reminder_1h: str = ""
    template_language: str = "en"

    # --- AI agent -------------------------------------------------------------
    # LLM_PROVIDER: "gemini" (free tier), "groq" (free tier), "openai" (any OpenAI-compatible API)
    # or "anthropic". Left empty, it picks Anthropic when ANTHROPIC_API_KEY is set.
    llm_provider: str = ""
    llm_api_key: str = ""  # key for gemini / groq / openai-compatible providers
    llm_base_url: str = ""  # only needed for provider "openai"
    llm_reasoning_effort: str = ""  # optional: none | low | medium | high
    anthropic_api_key: str = ""
    agent_model: str = ""  # model ID; empty uses the provider's default
    agent_max_tokens: int = 1024
    agent_debounce_seconds: float = 4.0  # wait for the client to finish typing several messages
    agent_history_messages: int = 40
    humanize_delays: bool = True

    # --- Google Calendar (optional) ------------------------------------------
    google_client_id: str = ""
    google_client_secret: str = ""
    google_refresh_token: str = ""
    google_calendar_id: str = "primary"

    # --- Email alerts to the team (optional) ---------------------------------
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    team_alert_emails: str = ""  # comma-separated

    # --- Background jobs -------------------------------------------------------
    enable_scheduler: bool = True

    # --- Self-setup on startup (used for Vercel / hosted deploys) ---------------
    auto_migrate: bool = True  # create/upgrade database tables when the app starts
    initial_admin_email: str = ""  # first admin, created only while there are no users
    initial_admin_password: str = ""
    initial_admin_name: str = "Admin"

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        """Accept the database URL however it was pasted.

        Handles Neon's `psql 'postgresql://…'` snippet, surrounding quotes, a pasted
        `DATABASE_URL=` prefix, and the plain postgres:// / postgresql:// forms.
        """
        v = (v or "").strip()
        match = re.search(r"postgres(?:ql)?(?:\+\w+)?://[^\s'\"]+", v)
        if match:
            v = match.group(0)
        else:
            v = v.strip("'\" ")
        v = re.sub(r"^postgres(?:ql)?(?:\+\w+)?://", "postgresql+psycopg://", v)
        return v

    @model_validator(mode="before")
    @classmethod
    def _ignore_comment_values(cls, data):
        """`KEY=   # note` in a .env file must mean empty, not the comment text."""
        if isinstance(data, dict):
            return {k: ("" if isinstance(v, str) and v.strip().startswith("#") else v) for k, v in data.items()}
        return data

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def jwt_secret_ok(self) -> bool:
        return len(self.jwt_secret) >= 32 and not (self.is_production and self.jwt_secret.startswith("change-me"))

    def config_problems(self) -> list[str]:
        """Setup mistakes worth showing on /api/health. Never includes secret values."""
        problems: list[str] = []
        if not self.jwt_secret_ok:
            problems.append("JWT_SECRET is missing or shorter than 32 characters")
        if self.is_production and self.database_url.startswith("sqlite"):
            problems.append("DATABASE_URL points to SQLite; hosted deploys need PostgreSQL (e.g. Neon)")
        if self.is_production and "localhost" in self.database_url:
            problems.append("DATABASE_URL is not set (still the localhost default)")
        if not self.ai_configured:
            problems.append("AI agent not configured: set LLM_PROVIDER and LLM_API_KEY")
        return problems

    @property
    def resolved_llm_provider(self) -> str:
        provider = self.llm_provider.strip().lower()
        if provider:
            return provider
        return "anthropic" if self.anthropic_api_key else ""

    @property
    def ai_configured(self) -> bool:
        provider = self.resolved_llm_provider
        if provider == "anthropic":
            return bool(self.anthropic_api_key)
        return bool(provider and self.llm_api_key)

    @property
    def whatsapp_configured(self) -> bool:
        return bool(self.whatsapp_phone_number_id and self.whatsapp_access_token)

    @property
    def google_calendar_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret and self.google_refresh_token)

    @property
    def alert_email_list(self) -> list[str]:
        return [e.strip() for e in self.team_alert_emails.split(",") if e.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
