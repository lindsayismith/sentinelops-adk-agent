"""OpenTelemetry distributed tracing setup and agent span helpers."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
    SpanExporter,
)
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Span, Status, StatusCode, Tracer

from sentinelops.config.settings import SentinelOpsSettings, get_settings

_SERVICE_NAME = "sentinelops"
_CONFIGURED_PROVIDER: TracerProvider | None = None
_MEMORY_EXPORTER: InMemorySpanExporter | None = None


def configure_tracing(
    settings: SentinelOpsSettings | None = None,
    *,
    exporter: SpanExporter | None = None,
    force_reconfigure: bool = False,
) -> tuple[TracerProvider, InMemorySpanExporter | None]:
    """Initialize OpenTelemetry TracerProvider with the configured exporter.

    Supports ``memory`` (deterministic unit tests), ``console``, ``otlp``,
    ``cloud_trace``, or ``none``.
    """
    global _CONFIGURED_PROVIDER, _MEMORY_EXPORTER

    if _CONFIGURED_PROVIDER is not None and not force_reconfigure:
        return _CONFIGURED_PROVIDER, _MEMORY_EXPORTER

    cfg = settings or get_settings()
    resource = Resource.create(
        {
            "service.name": _SERVICE_NAME,
            "deployment.environment": cfg.env,
        }
    )
    provider = TracerProvider(resource=resource)
    memory_exporter: InMemorySpanExporter | None = None

    if exporter is not None:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
    elif cfg.otel_exporter == "memory":
        memory_exporter = InMemorySpanExporter()
        provider.add_span_processor(SimpleSpanProcessor(memory_exporter))
    elif cfg.otel_exporter == "console":
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    elif cfg.otel_exporter == "otlp" and cfg.otlp_endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter,
        )

        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=cfg.otlp_endpoint))
        )
    elif cfg.otel_exporter == "cloud_trace":
        try:
            from opentelemetry.exporter.cloud_trace import CloudTraceSpanExporter

            provider.add_span_processor(
                BatchSpanProcessor(CloudTraceSpanExporter(project_id=cfg.gcp_project_id))
            )
        except ImportError:
            provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    _CONFIGURED_PROVIDER = provider
    _MEMORY_EXPORTER = memory_exporter
    return provider, memory_exporter


def get_tracer(name: str = _SERVICE_NAME) -> Tracer:
    """Return an OpenTelemetry tracer backed by the active TracerProvider."""
    if _CONFIGURED_PROVIDER is None:
        return trace.get_tracer(name)
    return _CONFIGURED_PROVIDER.get_tracer(name)


def get_current_trace_context() -> tuple[str | None, str | None]:
    """Return active OpenTelemetry ``(trace_id_hex, span_id_hex)`` for log correlation."""
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if ctx is None or not ctx.is_valid:
        return None, None
    return format(ctx.trace_id, "032x"), format(ctx.span_id, "016x")


@contextmanager
def start_agent_span(
    span_name: str,
    *,
    attributes: dict[str, Any] | None = None,
) -> Iterator[Span]:
    """Start a named OpenTelemetry span (e.g. ``agent.session``, ``agent.think``, ``agent.tool``)."""
    tracer = get_tracer()
    with tracer.start_as_current_span(span_name) as span:
        if attributes:
            for key, value in attributes.items():
                if value is not None:
                    span.set_attribute(
                        key,
                        value
                        if isinstance(value, (bool, int, float, str))
                        else str(value),
                    )
        try:
            yield span
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            raise
