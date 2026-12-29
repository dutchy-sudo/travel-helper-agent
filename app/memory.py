"""Dual Session & Long-Term Memory Bank factory with async ingestion.

Automatically selects:
- Production (Vertex AI Agent Runtime when GOOGLE_CLOUD_AGENT_ENGINE_ID is set):
  ``VertexAiSessionService`` + ``VertexAiMemoryBankService``
- Local / Dev / CI:
  ``InMemorySessionService`` + ``InMemoryMemoryService``

Expensive session-to-memory consolidation runs asynchronously so user
responses are never blocked.
"""

from __future__ import annotations

import asyncio
from typing import Any

from app.config import AgentSettings, load_settings
from app.observability import log_structured_event


def build_session_and_memory_services(
    settings: AgentSettings | None = None,
) -> tuple[Any, Any, str]:
    """Create session and memory services appropriate for the runtime environment.

    Returns:
        Tuple of ``(session_service, memory_service, backend_mode)`` where
        ``backend_mode`` is ``"vertex_ai"`` or ``"in_memory"``.
    """
    cfg = settings or load_settings()

    if cfg.is_agent_runtime and cfg.gcp_project:
        try:
            from google.adk.memory import (  # type: ignore[import-not-found]
                VertexAiMemoryBankService,
            )
            from google.adk.sessions import (  # type: ignore[import-not-found]
                VertexAiSessionService,
            )

            session_service = VertexAiSessionService(
                project=cfg.gcp_project,
                location=cfg.gcp_location,
                agent_engine_id=cfg.agent_engine_id,
            )
            memory_service = VertexAiMemoryBankService(
                project=cfg.gcp_project,
                location=cfg.gcp_location,
                agent_engine_id=cfg.agent_engine_id,
            )
            return session_service, memory_service, "vertex_ai"
        except ImportError:
            log_structured_event(
                "memory_backend_fallback",
                level="WARNING",
                reason="vertex_ai_adk_classes_unavailable",
            )

    try:
        from google.adk.memory import InMemoryMemoryService  # type: ignore[import-not-found]
        from google.adk.sessions import InMemorySessionService  # type: ignore[import-not-found]

        return InMemorySessionService(), InMemoryMemoryService(), "in_memory"
    except ImportError:
        return None, None, "unavailable"


def get_memory_backend_label(settings: AgentSettings | None = None) -> str:
    """Return the configured memory backend mode without importing ADK."""
    cfg = settings or load_settings()
    if cfg.is_agent_runtime and cfg.gcp_project:
        return "vertex_ai"
    return "in_memory"


async def _run_memory_ingestion(memory_service: Any, session: Any) -> None:
    """Background coroutine to persist a completed session into long-term memory."""
    try:
        result = memory_service.add_session_to_memory(session)
        if asyncio.iscoroutine(result):
            await result
        log_structured_event(
            "memory_ingestion_completed",
            stage="after_agent",
            status="ok",
        )
    except Exception as exc:
        log_structured_event(
            "memory_ingestion_failed",
            level="WARNING",
            stage="after_agent",
            error_type=type(exc).__name__,
        )


def schedule_async_memory_ingestion(memory_service: Any, session: Any) -> bool:
    """Schedule session-to-memory consolidation in the background without blocking UI.

    Returns:
        ``True`` if an async task was scheduled, ``False`` if skipped safely.
    """
    if memory_service is None or session is None:
        return False
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        log_structured_event(
            "memory_ingestion_skipped",
            stage="after_agent",
            reason="no_running_event_loop",
        )
        return False

    loop.create_task(_run_memory_ingestion(memory_service, session))
    log_structured_event(
        "memory_ingestion_scheduled",
        stage="after_agent",
        mode="async_background_task",
    )
    return True


async def after_agent_memory_callback(callback_context: Any) -> None:
    """ADK ``after_agent_callback`` scheduling async Memory Bank ingestion."""
    inv_ctx = getattr(callback_context, "_invocation_context", None)
    memory_service = getattr(inv_ctx, "memory_service", None)
    session = getattr(inv_ctx, "session", None)
    schedule_async_memory_ingestion(memory_service, session)
    return None
