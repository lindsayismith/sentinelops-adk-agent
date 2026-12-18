"""Batch 1 unit tests: config, strategic model routing, secrets, PII scrubber, JSON logs, OTel."""

from __future__ import annotations

import io
import json
import logging
from types import SimpleNamespace

import pytest
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from sentinelops.config.models import ModelRouter, ModelTier
from sentinelops.config.secrets import SecretManagerProvider, SecretNotFoundError
from sentinelops.config.settings import SentinelOpsSettings
from sentinelops.observability.logging import (
    StructuredJsonFormatter,
    log_structured_event,
)
from sentinelops.observability.tracing import (
    configure_tracing,
    get_current_trace_context,
    start_agent_span,
)
from sentinelops.security.pii import PIIScrubber


def test_strategic_model_routing_defaults_and_overrides() -> None:
    settings = SentinelOpsSettings()
    router = ModelRouter(settings)

    assert router.route("remediation_planner").tier == ModelTier.PLANNER
    assert router.model_for_role("remediation_planner") == "gemini-4-carbon"
    assert router.route("policy_and_safety_critic").tier == ModelTier.PLANNER
    assert router.route("sentinelops_coordinator").tier == ModelTier.FAST
    assert router.model_for_role("telemetry_investigator") == "gemini-3.8-flash"
    assert router.route("async_memory_extractor").tier == ModelTier.LITE
    assert router.model_for_role("events_compaction_summarizer") == "gemini-3.5-flash-lite"

    custom = SentinelOpsSettings(
        SENTINELOPS_PLANNER_MODEL="custom-pro-model",
        SENTINELOPS_FAST_MODEL="custom-flash-model",
    )
    custom_router = ModelRouter(custom)
    assert custom_router.model_for_role("remediation_planner") == "custom-pro-model"
    assert custom_router.model_for_role("sentinelops_coordinator") == "custom-flash-model"


def test_secret_manager_provider_env_fallback_and_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SENTINELOPS_TICKETING_TOKEN", "synthetic-env-token")
    settings = SentinelOpsSettings(SENTINELOPS_USE_SECRET_MANAGER=False)
    provider = SecretManagerProvider(settings=settings)

    assert provider.get_secret("sentinelops-ticketing-token") == "synthetic-env-token"
    assert provider.get_secret("missing-optional", default="fallback") == "fallback"

    with pytest.raises(SecretNotFoundError):
        provider.get_secret("definitely-missing-secret", required=True)


def test_secret_manager_provider_gcp_client_integration() -> None:
    calls: list[dict[str, str]] = []

    class FakeSecretManagerClient:
        def access_secret_version(self, request: dict[str, str]) -> SimpleNamespace:
            calls.append(request)
            return SimpleNamespace(
                payload=SimpleNamespace(data=b"gcp-secret-value-123\n")
            )

    settings = SentinelOpsSettings(
        SENTINELOPS_USE_SECRET_MANAGER=True,
        GCP_PROJECT_ID="synthetic-demo-project",
    )
    provider = SecretManagerProvider(settings=settings, client=FakeSecretManagerClient())

    first = provider.get_secret("gemini-api-key")
    second = provider.get_secret("gemini-api-key")

    assert first == "gcp-secret-value-123"
    assert second == "gcp-secret-value-123"
    assert len(calls) == 1
    assert calls[0]["name"] == "projects/synthetic-demo-project/secrets/gemini-api-key/versions/latest"


def test_pii_scrubber_redacts_nested_payloads_and_supports_cloud_dlp() -> None:
    scrubber = PIIScrubber(enable_cloud_dlp=False)
    payload = {
        "user": "Notify jane.doe@example.com from 198.51.100.42",
        "headers": ["Authorization: Bearer tok_synthetic_9981abc"],
        "meta": {"phone": "415-555-0199", "ssn": "123-45-6789"},
    }
    scrubbed, count = scrubber.scrub_value(payload)

    serialized = json.dumps(scrubbed)
    assert "jane.doe@example.com" not in serialized
    assert "198.51.100.42" not in serialized
    assert "tok_synthetic_9981abc" not in serialized
    assert "415-555-0199" not in serialized
    assert "123-45-6789" not in serialized
    assert "[REDACTED_EMAIL]" in serialized
    assert "[REDACTED_IP]" in serialized
    assert "[REDACTED_TOKEN]" in serialized
    assert "[REDACTED_PHONE]" in serialized
    assert "[REDACTED_SSN]" in serialized
    assert count >= 5

    class FakeDlpClient:
        def deidentify_content(self, request: dict) -> SimpleNamespace:
            val = request["item"]["value"].replace("SecretName", "[PERSON_NAME]")
            return SimpleNamespace(item=SimpleNamespace(value=val))

    dlp_scrubber = PIIScrubber(
        enable_cloud_dlp=True,
        gcp_project_id="synthetic-demo-project",
        dlp_client=FakeDlpClient(),
    )
    res = dlp_scrubber.scrub_text("Customer SecretName logged in")
    assert res.text == "Customer [PERSON_NAME] logged in"
    assert res.redactions == 1


def test_structured_json_logging_correlates_otel_traces_and_scrubs_pii() -> None:
    exporter = InMemorySpanExporter()
    configure_tracing(exporter=exporter, force_reconfigure=True)

    stream = io.StringIO()
    logger = logging.getLogger("sentinelops.test.batch1")
    logger.handlers.clear()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(StructuredJsonFormatter(scrubber=PIIScrubber()))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    with start_agent_span("agent.session", attributes={"session.id": "sess-1"}):
        session_trace_id, _ = get_current_trace_context()
        with start_agent_span("agent.tool", attributes={"tool.name": "query_service_error_logs"}):
            log_structured_event(
                logger,
                event_type="tool_intent",
                message="Calling query_service_error_logs for jane.doe@example.com",
                session_id="sess-1",
                agent_name="telemetry_investigator",
                tool_name="query_service_error_logs",
                details={"ip": "198.51.100.42"},
            )

    spans = exporter.get_finished_spans()
    assert [s.name for s in spans] == ["agent.tool", "agent.session"]
    assert spans[0].context.trace_id == spans[1].context.trace_id
    assert spans[0].parent.span_id == spans[1].context.span_id

    record = json.loads(stream.getvalue().strip())
    assert record["event_type"] == "tool_intent"
    assert record["trace_id"] == session_trace_id
    assert record["span_id"] is not None
    assert record["pii_redactions"] == 2
    assert "jane.doe@example.com" not in record["message"]
    assert "198.51.100.42" not in json.dumps(record["details"])
