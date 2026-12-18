"""Batch 4 integration tests: multi-agent ADK App, model routing, persistent sessions, compaction & CLI."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.flows.llm_flows.functions import REQUEST_CONFIRMATION_FUNCTION_CALL_NAME
from google.genai import types

from sentinelops.agent import build_sentinelops_app, create_persistent_runner
from sentinelops.cli import build_confirmation_content, extract_confirmation_requests
from sentinelops.config.settings import SentinelOpsSettings
from sentinelops.schemas.agents import CritiqueVerdict, IncidentRootCausePlan
from sentinelops.tools.context import reset_tool_runtime


@pytest.fixture(autouse=True)
def _clean_runtime() -> None:
    reset_tool_runtime()
    yield
    reset_tool_runtime()


def test_multi_agent_adk_topology_routing_compaction_and_resumability(tmp_path: Path) -> None:
    settings = SentinelOpsSettings(
        SENTINELOPS_DATA_DIR=tmp_path,
        SENTINELOPS_PLANNER_MODEL="gemini-4-carbon",
        SENTINELOPS_FAST_MODEL="gemini-3.8-flash",
        SENTINELOPS_LITE_MODEL="gemini-3.5-flash-lite",
        SENTINELOPS_COMPACTION_INTERVAL=4,
        SENTINELOPS_COMPACTION_OVERLAP=1,
    )
    adk_app, coordinator = build_sentinelops_app(settings)

    assert adk_app.name == "sentinelops"
    assert adk_app.root_agent is coordinator
    assert isinstance(coordinator, LlmAgent)
    assert coordinator.name == "sentinelops_coordinator"
    assert coordinator.model.model == "gemini-3.8-flash"

    # Multi-agent SequentialAgent pipeline with 4 specialized sub-agents
    assert len(coordinator.sub_agents) == 1
    pipeline = coordinator.sub_agents[0]
    assert isinstance(pipeline, SequentialAgent)
    assert pipeline.name == "incident_triage_pipeline"
    sub_names = [a.name for a in pipeline.sub_agents]
    assert sub_names == [
        "telemetry_investigator",
        "remediation_planner",
        "policy_and_safety_critic",
        "remediation_executor",
    ]

    # Verify strategic model routing across Planner / Fast / Lite tiers
    investigator, planner, critic, executor = pipeline.sub_agents
    assert investigator.model.model == "gemini-3.8-flash"
    assert planner.model.model == "gemini-4-carbon"
    assert critic.model.model == "gemini-4-carbon"
    assert executor.model.model == "gemini-3.8-flash"

    # Verify strict structured output schemas on Planner and Self-Eval Critic
    assert planner.output_schema is IncidentRootCausePlan
    assert critic.output_schema is CritiqueVerdict

    # Verify History Compaction (ADK EventsCompactionConfig using Lite tier summarizer)
    assert adk_app.events_compaction_config is not None
    assert adk_app.events_compaction_config.compaction_interval == 4
    assert adk_app.events_compaction_config.overlap_size == 1
    assert adk_app.events_compaction_config.summarizer._llm.model == "gemini-3.5-flash-lite"

    # Verify Resumability (for HITL pause/resume) & Guardrails Plugin
    assert adk_app.resumability_config is not None
    assert adk_app.resumability_config.is_resumable is True
    assert len(adk_app.plugins) == 1
    assert adk_app.plugins[0].name == "sentinel_guardrails_plugin"


@pytest.mark.asyncio
async def test_persistent_database_session_service_roundtrip(tmp_path: Path) -> None:
    db_path = tmp_path / "sessions.db"
    settings = SentinelOpsSettings(
        SENTINELOPS_DATA_DIR=tmp_path,
        SENTINELOPS_SESSION_DB_URL=f"sqlite+aiosqlite:///{db_path.as_posix()}",
    )
    runner, session_service, _adk_app = create_persistent_runner(settings)
    assert runner.app_name == "sentinelops"

    created = await session_service.create_session(
        app_name="sentinelops",
        user_id="operator-1",
        session_id="sess-persist-1",
        state={"active_incident": "ALT-2041"},
    )
    assert created.id == "sess-persist-1"
    assert db_path.exists()

    # Re-fetch from persistent SQLite backend
    fetched = await session_service.get_session(
        app_name="sentinelops",
        user_id="operator-1",
        session_id="sess-persist-1",
    )
    assert fetched is not None
    assert fetched.state["active_incident"] == "ALT-2041"


def test_cli_hitl_confirmation_event_extraction_and_response_payload() -> None:
    fake_event = SimpleNamespace(
        invocation_id="inv-42",
        content=types.Content(
            role="model",
            parts=[
                types.Part(
                    function_call=types.FunctionCall(
                        id="call-99",
                        name=REQUEST_CONFIRMATION_FUNCTION_CALL_NAME,
                        args={
                            "originalFunctionCall": {
                                "name": "execute_service_release_rollback",
                                "args": {"service_name": "checkout-api", "target_version": "v2.13.4"},
                            },
                            "toolConfirmation": {
                                "hint": "HIGH-STAKES ACTION (Vibe Diff): Roll back checkout-api?"
                            },
                        },
                    )
                )
            ],
        ),
    )

    reqs = extract_confirmation_requests(fake_event)
    assert len(reqs) == 1
    assert reqs[0]["id"] == "call-99"
    assert reqs[0]["invocation_id"] == "inv-42"

    reply = build_confirmation_content(
        confirmation_call_id="call-99",
        confirmed=True,
        approver="oncall-alice",
        ticket_id="INC-1234",
    )
    fr = reply.parts[0].function_response
    assert fr.name == REQUEST_CONFIRMATION_FUNCTION_CALL_NAME
    assert fr.id == "call-99"
    assert fr.response["confirmed"] is True
    assert fr.response["payload"]["approver"] == "oncall-alice"
