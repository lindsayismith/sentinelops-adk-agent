"""Typed application settings for SentinelOps."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SentinelOpsSettings(BaseSettings):
    """Runtime settings loaded from environment variables or a local `.env` file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    # Environment & GCP coordinates
    env: Literal["development", "staging", "production"] = Field(
        default="development",
        alias="SENTINELOPS_ENV",
    )
    gcp_project_id: str | None = Field(default=None, alias="GCP_PROJECT_ID")
    gcp_location: str = Field(default="us-central1", alias="GCP_LOCATION")
    use_vertex_ai: bool = Field(default=False, alias="GOOGLE_GENAI_USE_VERTEXAI")

    # Strategic 3-tier model routing defaults (explicit stable model IDs)
    planner_model: str = Field(
        default="gemini-4-carbon",
        alias="SENTINELOPS_PLANNER_MODEL",
    )
    fast_model: str = Field(
        default="gemini-3.8-flash",
        alias="SENTINELOPS_FAST_MODEL",
    )
    lite_model: str = Field(
        default="gemini-3.5-flash-lite",
        alias="SENTINELOPS_LITE_MODEL",
    )

    # Persistence & history compaction
    data_dir: Path = Field(default=Path("./data"), alias="SENTINELOPS_DATA_DIR")
    session_db_url: str | None = Field(default=None, alias="SENTINELOPS_SESSION_DB_URL")
    compaction_interval: int = Field(
        default=4,
        ge=2,
        le=50,
        alias="SENTINELOPS_COMPACTION_INTERVAL",
    )
    compaction_overlap: int = Field(
        default=1,
        ge=0,
        le=10,
        alias="SENTINELOPS_COMPACTION_OVERLAP",
    )
    vertex_search_datastore_id: str | None = Field(
        default=None,
        alias="VERTEX_SEARCH_DATASTORE_ID",
    )

    # Security, secrets & privacy controls
    use_secret_manager: bool = Field(
        default=False,
        alias="SENTINELOPS_USE_SECRET_MANAGER",
    )
    enable_cloud_dlp: bool = Field(
        default=False,
        alias="SENTINELOPS_ENABLE_CLOUD_DLP",
    )
    enable_semantic_policy: bool = Field(
        default=False,
        alias="SENTINELOPS_ENABLE_SEMANTIC_POLICY",
    )

    # Observability
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        alias="SENTINELOPS_LOG_LEVEL",
    )
    otel_exporter: Literal["console", "otlp", "cloud_trace", "memory", "none"] = Field(
        default="none",
        alias="SENTINELOPS_OTEL_EXPORTER",
    )
    otlp_endpoint: str | None = Field(default=None, alias="OTEL_EXPORTER_OTLP_ENDPOINT")

    @property
    def resolved_session_db_url(self) -> str:
        """Return configured persistent session DB URL, defaulting to local SQLite."""
        if self.session_db_url:
            return self.session_db_url
        db_path = self.data_dir / "sessions.db"
        return f"sqlite+aiosqlite:///{db_path.as_posix()}"

    @property
    def ops_db_path(self) -> Path:
        """Path to persistent SQLite synthetic telemetry and service state store."""
        return self.data_dir / "ops_state.db"

    @property
    def runbook_db_path(self) -> Path:
        """Path to persistent SQLite vector runbook knowledge base."""
        return self.data_dir / "runbooks.db"

    @property
    def memory_db_path(self) -> Path:
        """Path to persistent SQLite long-term operational memory store."""
        return self.data_dir / "memory.db"


@lru_cache(maxsize=1)
def get_settings() -> SentinelOpsSettings:
    """Return cached singleton application settings."""
    return SentinelOpsSettings()
