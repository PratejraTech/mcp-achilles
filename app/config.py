"""Runtime configuration for the Achilles MCP Gateway service."""

from __future__ import annotations

from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Pydantic-powered environment settings used across the gateway."""

    ACHILLES_BASE_URL: AnyHttpUrl = Field(
        ...,
        description="Base URL of the upstream Achilles Core API without a trailing slash.",
    )
    ACHILLES_API_KEY: str = Field(
        ...,
        description="Bearer token or API key used to authenticate with Achilles Core.",
    )
    HTTP_TIMEOUT_SECONDS: float = Field(
        default=10.0,
        description="Per-request timeout applied by the shared httpx AsyncClient.",
    )
    HTTP_MAX_RETRIES: int = Field(
        default=3,
        description="Number of retry attempts the Achilles client may perform for retryable errors.",
    )
    SERVICE_NAME: str = Field(
        default="achilles-mcp-gateway",
        description="Human-readable identifier surfaced in logs and metrics.",
    )
    SERVICE_VERSION: str = Field(
        default="1.0.0",
        description="Semantic version of the gateway for diagnostics and MCP metadata.",
    )

    class Config:
        """Base settings configuration."""

        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

