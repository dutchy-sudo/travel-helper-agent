"""Environment-driven configuration and strategic model routing.

Centralizes model selection, GCP runtime settings, and feature flags so
local development, CI, and production Agent Runtime share one config contract.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv

    # Ensure .env values (such as GOOGLE_CLOUD_LOCATION=global) override shell defaults.
    load_dotenv(override=True)
except ImportError:
    pass


SUPPORTED_TRAVELER_TYPES: tuple[str, ...] = (
    "solo_backpacker",
    "couple",
    "family_small_kids",
    "family_young_adults",
    "older_couple",
)

MAX_INPUT_CHARS = 8000
MAX_TRIP_HISTORY = 5


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class AgentSettings:
    """Typed runtime configuration loaded strictly from environment variables."""

    environment: str
    fast_model: str
    synthesis_model: str
    gcp_project: str
    gcp_location: str
    agent_engine_id: str
    enable_cloud_trace: bool
    enable_cloud_dlp: bool
    use_secret_manager: bool
    log_level: str

    @property
    def is_agent_runtime(self) -> bool:
        """Return True when running inside Vertex AI Agent Runtime."""
        return bool(self.agent_engine_id)


def load_settings() -> AgentSettings:
    """Load runtime configuration from environment variables with safe defaults."""
    return AgentSettings(
        environment=os.getenv("ENVIRONMENT", "local").strip().lower(),
        fast_model=os.getenv("GEMINI_FAST_MODEL", "gemini-2.5-flash").strip(),
        synthesis_model=os.getenv("GEMINI_SYNTHESIS_MODEL", "gemini-2.5-pro").strip(),
        gcp_project=os.getenv("GOOGLE_CLOUD_PROJECT", "").strip(),
        gcp_location=os.getenv("GOOGLE_CLOUD_LOCATION", "global").strip(),
        agent_engine_id=os.getenv("GOOGLE_CLOUD_AGENT_ENGINE_ID", "").strip(),
        enable_cloud_trace=(
            _as_bool(os.getenv("ENABLE_CLOUD_TRACE"))
            or _as_bool(os.getenv("GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY"))
        ),
        enable_cloud_dlp=_as_bool(os.getenv("ENABLE_CLOUD_DLP")),
        use_secret_manager=_as_bool(os.getenv("USE_SECRET_MANAGER")),
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
    )


def build_client_kwargs(settings: AgentSettings | None = None) -> dict[str, str]:
    """Return GenAI/Vertex client kwargs honoring .env location overrides."""
    cfg = settings or load_settings()
    kwargs: dict[str, str] = {}
    if cfg.gcp_project:
        kwargs["project"] = cfg.gcp_project
    if cfg.gcp_location:
        kwargs["location"] = cfg.gcp_location
    return kwargs
