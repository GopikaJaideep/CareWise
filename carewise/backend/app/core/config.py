"""Application configuration loaded from environment variables."""
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    app_name: str = "CareWise"
    app_version: str = "0.1.0"
    debug: bool = False

    # LLM
    # "auto" prefers Gemini (free tier) if GEMINI_API_KEY is set, then Anthropic,
    # then falls back to demo mode. Set to "gemini" or "anthropic" to force one.
    llm_provider: str = "auto"
    anthropic_api_key: str = ""
    llm_model: str = "claude-sonnet-4-5-20250929"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.6-flash"
    # Optional, for cost estimates in traces: USD per million tokens for the chat model.
    # Left unset, traces report tokens but no cost (prices change; none are assumed).
    llm_price_input_per_mtok: float | None = None
    llm_price_output_per_mtok: float | None = None
    # Used for semantic search over the knowledge base when GEMINI_API_KEY is set.
    embedding_model: str = "gemini-embedding-001"
    llm_max_tokens: int = 1024
    llm_temperature: float = 0.7

    # Database
    database_url: str = "sqlite+aiosqlite:///./carewise.db"

    # Auth
    secret_key: str = "dev-only-change-in-production"
    access_token_expire_minutes: int = 60 * 24 * 7  # 7 days
    algorithm: str = "HS256"

    # CORS
    # Plain comma-separated string, not list[str]: pydantic-settings tries to
    # JSON-parse env values for list-typed fields, and a malformed array
    # pasted into a dashboard's env-var field (missing/mismatched quotes or
    # brackets) crashes the app on startup. A plain string is far more
    # forgiving to hand-edit.
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # Password reset email (Resend)
    resend_api_key: str = ""
    resend_from_email: str = "CareWise <onboarding@resend.dev>"
    frontend_url: str = "http://localhost:5173"
    # Sign-up checks the email's domain exists and accepts mail (a DNS lookup). Tests turn it off.
    email_check_deliverability: bool = True
    verify_email_expire_hours: int = 48
    reset_token_expire_minutes: int = 30

    # Push notifications (Web Push / VAPID)
    vapid_private_key: str = ""
    vapid_public_key: str = ""
    vapid_claim_email: str = "mailto:admin@example.com"
    morning_reminder_hour_utc: int = 8

    # Usage stats page: comma-separated emails of who may see it. Their own use isn't counted, nor is
    # that of STATS_EXCLUDE_EMAILS (test accounts).
    stats_owner_emails: str = ""
    stats_exclude_emails: str = ""

    # Safety
    crisis_keywords: str = (
        "suicide,kill myself,end my life,want to die,"
        "hurt myself,self-harm,no reason to live"
    )

    @property
    def cors_origins_list(self) -> list[str]:
        # Browsers send the origin with no trailing slash, and CORS needs an exact match, so a URL
        # pasted from the address bar ("https://site.vercel.app/") would silently block every request.
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip().rstrip("/")]

    @property
    def stats_owner_emails_list(self) -> list[str]:
        return [e.strip().lower() for e in self.stats_owner_emails.split(",") if e.strip()]

    @property
    def stats_exclude_emails_list(self) -> list[str]:
        return [e.strip().lower() for e in self.stats_exclude_emails.split(",") if e.strip()]

    @property
    def crisis_keywords_list(self) -> list[str]:
        return [kw.strip() for kw in self.crisis_keywords.split(",") if kw.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
