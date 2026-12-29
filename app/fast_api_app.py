"""FastAPI serving surface exposing health checks and A2A AgentCard endpoints."""

from __future__ import annotations

import os
from typing import Any

from app.a2a import build_agent_card
from app.agent import AGENT_TOPOLOGY
from app.config import load_settings
from app.memory import get_memory_backend_label

try:
    from fastapi import FastAPI  # type: ignore[import-not-found]
except ImportError:
    FastAPI = None


def create_app() -> Any:
    """Create the FastAPI application serving A2A discovery and health endpoints."""
    if FastAPI is None:
        raise RuntimeError(
            "FastAPI is required to serve HTTP endpoints. Install dependencies with `uv sync`."
        )

    service = FastAPI(
        title="Travel Helper Concierge Agent",
        version="1.0.0",
        description="A2A-enabled culturally immersive travel concierge multi-agent service.",
    )

    @service.get("/healthz")
    def healthz() -> dict[str, Any]:
        cfg = load_settings()
        return {
            "status": "ok",
            "agent": "travel_helper_agent",
            "environment": cfg.environment,
            "memory_backend": get_memory_backend_label(cfg),
            "fast_model": cfg.fast_model,
            "synthesis_model": cfg.synthesis_model,
            "topology": AGENT_TOPOLOGY["pattern"],
        }

    @service.get("/.well-known/agent.json")
    @service.get("/.well-known/agent-card.json")
    def agent_card() -> dict[str, Any]:
        base_url = os.getenv("PUBLIC_BASE_URL", "http://localhost:8080")
        return build_agent_card(base_url=base_url)

    return service


app = create_app() if FastAPI is not None else None
