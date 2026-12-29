"""Structured JSON logging, OpenTelemetry tracing, and Intent-vs-Outcome callbacks.

Captures rich telemetry metadata without ever logging raw PII, passports, card
numbers, or secret tokens. Supports Google Cloud Trace export on GCP/Agent
Runtime and local/test InMemorySpanExporter inspection.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from app.redaction import redact_pii_and_secrets, sanitize_dict_for_logging

LOGGER_NAME = "travel_helper_agent"


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line structured JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        event_data = getattr(record, "event_data", None)
        if isinstance(event_data, dict):
            payload.update(event_data)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_structured_logger(level: str = "INFO") -> logging.Logger:
    """Configure and return the structured JSON logger for the agent."""
    logger = logging.getLogger(LOGGER_NAME)
    if not any(isinstance(h.formatter, StructuredJsonFormatter) for h in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(StructuredJsonFormatter())
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    return logger


def log_structured_event(
    event_name: str,
    *,
    level: str = "INFO",
    **fields: Any,
) -> dict[str, Any]:
    """Emit a single structured JSON log event after sanitizing all values."""
    logger = configure_structured_logger()
    safe_fields = sanitize_dict_for_logging(fields)
    record_payload = {"event": event_name, **safe_fields}
    log_method = getattr(logger, level.lower(), logger.info)
    log_method(event_name, extra={"event_data": record_payload})
    return record_payload


class _NoOpSpan:
    """Lightweight fallback span when OpenTelemetry is unavailable."""

    def set_attribute(self, key: str, value: Any) -> None:
        return None

    def set_status(self, status: Any) -> None:
        return None

    def record_exception(self, exc: BaseException) -> None:
        return None

    def __enter__(self) -> "_NoOpSpan":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None


def get_tracer():
    """Return an OpenTelemetry tracer if installed, otherwise ``None``."""
    try:
        from opentelemetry import trace  # type: ignore[import-not-found]

        return trace.get_tracer(LOGGER_NAME)
    except ImportError:
        return None


def configure_cloud_trace_if_enabled(enable_cloud_trace: bool) -> bool:
    """Configure Google Cloud Trace exporter when enabled and installed."""
    if not enable_cloud_trace:
        return False
    try:
        from opentelemetry import trace  # type: ignore[import-not-found]
        from opentelemetry.exporter.cloud_trace import (  # type: ignore[import-not-found]
            CloudTraceSpanExporter,
        )
        from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import-not-found]
        from opentelemetry.sdk.trace.export import (  # type: ignore[import-not-found]
            BatchSpanProcessor,
        )

        provider = TracerProvider()
        provider.add_span_processor(BatchSpanProcessor(CloudTraceSpanExporter()))
        trace.set_tracer_provider(provider)
        log_structured_event("otel_cloud_trace_enabled", status="ok")
        return True
    except Exception as exc:
        log_structured_event(
            "otel_cloud_trace_fallback",
            level="WARNING",
            error_type=type(exc).__name__,
        )
        return False


@contextmanager
def trace_span(name: str, **attributes: Any) -> Iterator[Any]:
    """Open an OpenTelemetry span populated strictly with sanitized attributes."""
    tracer = get_tracer()
    safe_attrs = sanitize_dict_for_logging(attributes)
    if tracer is None:
        yield _NoOpSpan()
        return
    with tracer.start_as_current_span(name) as span:
        for key, value in safe_attrs.items():
            if isinstance(value, (str, int, float, bool)):
                span.set_attribute(key, value)
        yield span


def record_intent_event(
    *,
    stage: str,
    action_type: str,
    target_name: str,
    intended_args: dict[str, Any] | None = None,
    traveler_type: str | None = None,
) -> dict[str, Any]:
    """Explicitly record the agent's *intended* action before execution."""
    safe_args = sanitize_dict_for_logging(intended_args)
    payload = log_structured_event(
        f"{action_type}_intent",
        stage=stage,
        action_type=action_type,
        target_name=target_name,
        traveler_type=traveler_type or "unspecified",
        intended_arg_names=",".join(sorted((intended_args or {}).keys())),
    )
    payload["sanitized_args"] = safe_args
    return payload


def record_outcome_event(
    *,
    stage: str,
    action_type: str,
    target_name: str,
    status: str,
    duration_ms: float | None = None,
    error_code: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Explicitly record the *actual* outcome after an action completes."""
    fields: dict[str, Any] = {
        "stage": stage,
        "action_type": action_type,
        "target_name": target_name,
        "outcome_status": status,
    }
    if duration_ms is not None:
        fields["duration_ms"] = round(duration_ms, 2)
    if error_code:
        fields["error_code"] = error_code
    if extra:
        fields.update(extra)
    return log_structured_event(f"{action_type}_outcome", **fields)


# ---------------------------------------------------------------------------
# ADK Lifecycle Callbacks (Intent vs. Outcome + Policy + Output Scrubbing)
# ---------------------------------------------------------------------------

def before_tool_observability_callback(tool: Any, args: dict[str, Any], tool_context: Any):
    """ADK ``before_tool_callback``: logs intent, enforces Zero-Trust policy & HITL gate."""
    from app.policy import evaluate_tool_policy

    tool_name = getattr(tool, "name", str(tool))
    state = getattr(tool_context, "state", {}) or {}
    traveler_type = state.get("user:traveler_type", "unspecified")
    human_confirmed = bool(args.get("human_confirmed", False))

    record_intent_event(
        stage="tool_execution",
        action_type="tool",
        target_name=tool_name,
        intended_args=args,
        traveler_type=traveler_type,
    )
    if isinstance(state, dict):
        state["_tool_start_ts"] = time.monotonic()

    decision = evaluate_tool_policy(
        tool_name,
        human_confirmed=human_confirmed,
    )
    if not decision.allowed:
        status = "CONFIRMATION_REQUIRED" if decision.requires_human_confirmation else "POLICY_DENIED"
        record_outcome_event(
            stage="tool_execution",
            action_type="tool",
            target_name=tool_name,
            status=status,
            error_code=status,
        )
        return {
            "status": status,
            "error_code": status,
            "message": decision.reason,
            "recovery_instructions": (
                "Present the excursion title, date, traveler count, and estimated total cost "
                "to the user and ask for explicit confirmation before calling "
                f"'{tool_name}' with human_confirmed=True."
                if decision.requires_human_confirmation
                else f"Do not call '{tool_name}'. Use an allowlisted travel tool instead."
            ),
        }
    return None


def after_tool_observability_callback(
    tool: Any,
    args: dict[str, Any],
    tool_context: Any,
    tool_response: Any,
):
    """ADK ``after_tool_callback``: logs tool outcome and latency without PII."""
    tool_name = getattr(tool, "name", str(tool))
    state = getattr(tool_context, "state", {}) or {}
    start_ts = state.pop("_tool_start_ts", None) if isinstance(state, dict) else None
    duration_ms = (time.monotonic() - start_ts) * 1000 if start_ts else None

    status = "ok"
    error_code = None
    if isinstance(tool_response, dict):
        status = str(tool_response.get("status", "ok"))
        error_code = tool_response.get("error_code")

    record_outcome_event(
        stage="tool_execution",
        action_type="tool",
        target_name=tool_name,
        status=status,
        duration_ms=duration_ms,
        error_code=str(error_code) if error_code else None,
    )
    return None


def on_tool_error_callback(tool: Any, args: dict[str, Any], tool_context: Any, error: Exception):
    """ADK ``on_tool_error_callback``: converts tool exceptions into guided recovery."""
    tool_name = getattr(tool, "name", str(tool))
    record_outcome_event(
        stage="tool_execution",
        action_type="tool",
        target_name=tool_name,
        status="error",
        error_code=type(error).__name__,
    )
    return {
        "status": "error",
        "error_code": type(error).__name__,
        "message": f"Tool '{tool_name}' encountered an unexpected error.",
        "recovery_instructions": (
            "Apologize briefly, verify the destination or traveler_type argument, "
            "and retry once or continue with general culturally accurate guidance."
        ),
    }


def after_model_scrub_callback(callback_context: Any, llm_response: Any):
    """ADK ``after_model_callback``: actively redacts PII/secrets from model outputs."""
    content = getattr(llm_response, "content", None)
    parts = getattr(content, "parts", None)
    if not parts:
        return None
    total_redactions = 0
    for part in parts:
        text = getattr(part, "text", None)
        if isinstance(text, str) and text:
            cleaned, count = redact_pii_and_secrets(text)
            if count > 0:
                part.text = cleaned
                total_redactions += count
    if total_redactions > 0:
        log_structured_event(
            "output_pii_redacted",
            stage="after_model",
            redaction_count=total_redactions,
        )
    return None
