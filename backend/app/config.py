"""Runtime configuration, read from environment variables (see .env.example)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SEVA_", env_file=".env", extra="ignore")

    # demo | development | test | production
    env: str = "demo"
    # Runtime connection: a NON-owner role so PostgreSQL row-level security applies.
    database_url: str = "postgresql+psycopg://seva_app:seva_app@localhost:5432/seva"
    # Migration connection: the table owner.
    migration_database_url: str = "postgresql+psycopg://seva_owner:seva_owner@localhost:5432/seva"
    # Used to sign session cookies and to derive the credential-encryption key.
    secret_key: str = "dev-only-change-me-0123456789abcdef"
    session_cookie: str = "seva_session"
    session_hours: int = 12
    # Admin actions need two-step sign-in turned on (REQ-IDN-004). Unset: required in production only.
    admin_mfa_required: bool | None = None
    static_dir: str = ""  # built frontend, served by the API when set
    # Absolute address used in link previews of shared pages; empty means the address the request came in on.
    public_base_url: str = ""
    worker_poll_seconds: float = 1.0
    lease_seconds: int = 30
    # Hosts a custom AI provider may point at (exact host or any subdomain). The platform reviewer adds to it;
    # an NGO admin can't reach any other host. Comma-separated in the env var SEVA_AI_ENDPOINT_ALLOWLIST.
    ai_endpoint_allowlist: str = ("openrouter.ai,api.sarvam.ai,cloud.olakrutrim.com,api.openai.com,"
                                  "api.anthropic.com,generativelanguage.googleapis.com")

    @property
    def ai_allowlist(self) -> tuple[str, ...]:
        return tuple(h.strip().lower() for h in self.ai_endpoint_allowlist.split(",") if h.strip())

    def check(self) -> None:
        """Refuse to start production with development defaults."""
        if self.env == "production" and (self.secret_key.startswith("dev-only") or len(self.secret_key) < 32):
            raise RuntimeError("Set SEVA_SECRET_KEY to a random value of at least 32 characters for production.")

    @property
    def demo_enabled(self) -> bool:
        """Demo login, seed and simulation controls exist only outside production."""
        return self.env in {"demo", "development", "test"}


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.check()
    return s
