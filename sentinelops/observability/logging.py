"""Structured JSON logging with pre-persistence PII redaction and OTel trace correlation."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from sentinelops.config.settings import get_settings
from sentinelops.observability.tracing import get_current_trace_context
from sentinelops.security.pii import PIIScrubber, get_pii_scrubber


class StructuredJsonFormatter(logging.Formatter):
    """Formats every log record as single-line JSON with PII scrubbed before emission."""

    def __init__(self, scrubber: PIIScrubber | None = None) -> None:
        super().__init__()
        self._scrubber = scrubber or get_pii_scrubber()

    def format(self, record: logging.LogRecord) -> str:
        trace_id, span_id = get_current_trace_context()
        raw_message = record.getMessage()
        scrubbed_message, msg_redactions = self._scrubber.scrub_value(raw_message)

        details = getattr(record, "details", None)
        scrubbed_details, detail_redactions = (
            self._scrubber.scrub_value(details) if details is not None else (None, 0)
        )

        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "severity": record.levelname,
            "logger": record.name,
            "event_type": getattr(record, "event_type", "application_log"),
            "message": scrubbed_message,
            "trace_id": getattr(record, "trace_id", None) or trace_id,
            "span_id": getattr(record, "span_id", None) or span_id,
            "session_id": getattr(record, "session_id", None),
            "agent_name": getattr(record, "agent_name", None),
            "tool_name": getattr(record, "tool_name", None),
            "model": getattr(record, "model", None),
            "latency_ms": getattr(record, "latency_ms", None),
            "pii_redactions": msg_redactions + detail_redactions,
        }
        if scrubbed_details is not None:
            payload["details"] = scrubbed_details

        # Drop unset optional fields for compact JSON logs while keeping core schema stable
        compact = {
            k: v
            for k, v in payload.items()
            if v is not None or k in {"trace_id", "span_id", "event_type", "pii_redactions"}
        }
        return json.dumps(compact, default=str, ensure_ascii=False)


def get_logger(
    name: str = "sentinelops",
    *,
    scrubber: PIIScrubber | None = None,
) -> logging.Logger:
    """Return a structured JSON logger configured once per logger hierarchy."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(StructuredJsonFormatter(scrubber=scrubber))
        logger.addHandler(handler)
        logger.propagate = False
        level_name = get_settings().log_level
        logger.setLevel(getattr(logging, level_name, logging.INFO))
    return logger


def log_structured_event(
    logger: logging.Logger,
    *,
    event_type: str,
    message: str,
    level: int = logging.INFO,
    session_id: str | None = None,
    agent_name: str | None = None,
    tool_name: str | None = None,
    model: str | None = None,
    latency_ms: float | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Emit a structured JSON log entry with explicit event semantics and trace context."""
    logger.log(
        level,
        message,
        extra={
            "event_type": event_type,
            "session_id": session_id,
            "agent_name": agent_name,
            "tool_name": tool_name,
            "model": model,
            "latency_ms": round(latency_ms, 2) if latency_ms is not None else None,
            "details": details,
        },
    )
