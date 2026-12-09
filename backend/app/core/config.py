"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration object.

    Values are read from environment variables first, then from a local
    ``.env`` file (backend directory) or the repository root ``.env``.
    """

    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Zeno Control Center"
    app_version: str = "0.1.0"
    app_env: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # HTTP server
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000

    # CORS: comma-separated list of allowed origins.
    cors_origins: str = "http://localhost:3000"

    # Database
    database_url: str = (
        "postgresql+asyncpg://zeno:zeno@localhost:5432/zeno_control_center"
    )
    db_health_timeout_seconds: float = 3.0

    # Authentication / sessions
    session_cookie_name: str = "zeno_session"
    csrf_cookie_name: str = "zeno_csrf"
    session_ttl_hours: int = 12
    session_cookie_secure: bool = False
    auth_max_login_attempts: int = 5
    auth_rate_limit_window_seconds: int = 900

    @field_validator("session_ttl_hours", "auth_max_login_attempts")
    @classmethod
    def _require_positive(cls, value: int) -> int:
        if value < 1:
            raise ValueError("value must be greater than zero")
        return value

    @field_validator("log_level")
    @classmethod
    def _normalise_log_level(cls, value: str) -> str:
        return value.upper()

    @property
    def cors_origin_list(self) -> list[str]:
        """Return CORS origins as a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return a cached settings instance."""
    return Settings()


settings = get_settings()
