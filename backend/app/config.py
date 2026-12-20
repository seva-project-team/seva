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
    static_dir: str = ""  # built frontend, served by the API when set
    worker_poll_seconds: float = 1.0
    lease_seconds: int = 30

    @property
    def demo_enabled(self) -> bool:
        """Demo login, seed and simulation controls exist only outside production."""
        return self.env in {"demo", "development", "test"}


@lru_cache
def get_settings() -> Settings:
    return Settings()
