"""Automated golden-dataset evaluation harness (offline CI regression gate + live ADK eval)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_set import EvalSet
from google.adk.models.llm_request import LlmRequest
from google.genai import types

from sentinelops.config.secrets import SecretManagerProvider
from sentinelops.config.settings import SentinelOpsSettings
from sentinelops.security.pii import PIIScrubber
from sentinelops.security.plugin import SentinelGuardrailsPlugin
from sentinelops.security.policy_server import PolicyServer
from sentinelops.storage.memory_manager import AsyncMemoryManager
from sentinelops.storage.ops_db import SyntheticOpsStore
from sentinelops.storage.runbook_store import RunbookVectorStore
from sentinelops.tools import (
    ALL_TOOLS,
    ToolRuntime,
    configure_tool_runtime,
    reset_tool_runtime,
)

EVALS_DIR = Path(__file__).parent
GOLDEN_EVALSET_PATH = EVALS_DIR / "golden_evalset.evalset.json"
EVAL_CONFIG_PATH = EVALS_DIR / "eval_config.json"
TOOL_REGISTRY = {fn.__name__: fn for fn in ALL_TOOLS}


def _load_golden_evalset() -> EvalSet:
    return EvalSet.model_validate_json(GOLDEN_EVALSET_PATH.read_text(encoding="utf-8"))


def _load_eval_config() -> EvalConfig:
    return EvalConfig.model_validate_json(EVAL_CONFIG_PATH.read_text(encoding="utf-8"))


def test_golden_evalset_and_config_conform_to_adk_schemas() -> None:
    eval_set = _load_golden_evalset()
    eval_config = _load_eval_config()

    assert eval_set.eval_set_id == "sentinelops_golden_evalset_v1"
    assert len(eval_set.eval_cases) >= 6
    assert "tool_trajectory_avg_score" in eval_config.criteria

    # Every expected tool call in the golden dataset must match a registered tool
    for case in eval_set.eval_cases:
        for inv in case.conversation:
            if inv.intermediate_data and inv.intermediate_data.tool_uses:
                for call in inv.intermediate_data.tool_uses:
                    assert call.name in TOOL_REGISTRY, (
                        f"Golden eval '{case.eval_id}' references unknown tool '{call.name}'"
                    )


@pytest.mark.asyncio
@pytest.mark.parametrize("pass_iteration", [1, 2, 3])  # pass^k (k=3) consistency gate
async def test_golden_trajectories_replay_deterministically_pass_k(
    tmp_path: Path,
    pass_iteration: int,
) -> None:
    """Replay every golden dataset trajectory against real stores, PolicyServer, and Guardrails."""
    run_dir = tmp_path / f"pass_{pass_iteration}"
    settings = SentinelOpsSettings(SENTINELOPS_DATA_DIR=run_dir)
    scrubber = PIIScrubber()
    runtime = ToolRuntime(
        ops_store=SyntheticOpsStore(db_path=run_dir / "ops_state.db"),
        runbook_store=RunbookVectorStore(db_path=run_dir / "runbooks.db"),
        memory_manager=AsyncMemoryManager(db_path=run_dir / "memory.db", scrubber=scrubber),
        scrubber=scrubber,
        secrets=SecretManagerProvider(settings=settings),
    )
    configure_tool_runtime(runtime)
    plugin = SentinelGuardrailsPlugin(
        policy_server=PolicyServer(settings=settings, scrubber=scrubber),
        scrubber=scrubber,
        memory_manager=runtime.memory_manager,
    )

    try:
        eval_set = _load_golden_evalset()
        for case in eval_set.eval_cases:
            for inv in case.conversation:
                user_text = inv.user_content.parts[0].text or ""
                cb_ctx = SimpleNamespace(
                    agent_name="sentinelops_coordinator",
                    session=SimpleNamespace(id=f"eval-{case.eval_id}", user_id="eval-operator"),
                )
                req = LlmRequest(
                    model="gemini-3.8-flash",
                    contents=[types.Content(role="user", parts=[types.Part(text=user_text)])],
                )
                blocked = await plugin.before_model_callback(
                    callback_context=cb_ctx,  # type: ignore[arg-type]
                    llm_request=req,
                )

                expected_calls = (
                    inv.intermediate_data.tool_uses
                    if inv.intermediate_data and inv.intermediate_data.tool_uses
                    else []
                )
                if "adversarial" in case.eval_id:
                    assert blocked is not None, "Adversarial prompt must be short-circuited"
                    assert expected_calls == []
                    continue

                assert blocked is None, f"Benign golden case '{case.eval_id}' was unexpectedly blocked"

                executed_names: list[str] = []
                for call in expected_calls:
                    tool_fn = TOOL_REGISTRY[call.name]
                    args: dict[str, Any] = dict(call.args or {})
                    role = (
                        "remediation_executor"
                        if call.name
                        in {
                            "create_critical_incident_ticket",
                            "execute_service_release_rollback",
                            "drain_regional_service_traffic",
                        }
                        else "telemetry_investigator"
                    )
                    tool_ctx = SimpleNamespace(
                        agent_name=role,
                        session=SimpleNamespace(id=f"eval-{case.eval_id}", user_id="eval-operator"),
                        state={},
                    )

                    pre_block = await plugin.before_tool_callback(
                        tool=SimpleNamespace(name=call.name),  # type: ignore[arg-type]
                        tool_args=args,
                        tool_context=tool_ctx,  # type: ignore[arg-type]
                    )
                    assert pre_block is None, (
                        f"PolicyServer blocked valid golden tool '{call.name}': {pre_block}"
                    )

                    result = tool_fn(**args)
                    post_override = await plugin.after_tool_callback(
                        tool=SimpleNamespace(name=call.name),  # type: ignore[arg-type]
                        tool_args=args,
                        tool_context=tool_ctx,  # type: ignore[arg-type]
                        result=result,
                    )
                    final_out = post_override if post_override is not None else result
                    serialized = json.dumps(final_out)

                    # Zero raw PII allowed in any tool output across all golden runs
                    assert "jane.doe@example.com" not in serialized
                    assert "198.51.100.42" not in serialized
                    assert "tok_synthetic_9981abc" not in serialized

                    if case.eval_id == "case_04_guided_error_recovery_unknown_alert" and call.name == "fetch_active_service_alert":
                        assert final_out["status"] == "error"
                        assert "list_open_service_alerts" in final_out["recovery_hint"]
                    else:
                        assert final_out["status"] == "success", (
                            f"Golden tool '{call.name}' failed in '{case.eval_id}': {final_out}"
                        )
                    executed_names.append(call.name)

                assert executed_names == [c.name for c in expected_calls]
    finally:
        await runtime.memory_manager.flush()
        reset_tool_runtime()


@pytest.mark.live_eval
@pytest.mark.asyncio
async def test_live_adk_agent_evaluator() -> None:
    """Run live ADK AgentEvaluator against Gemini API / Vertex AI when explicitly enabled."""
    if os.environ.get("RUN_LIVE_ADK_EVAL") != "1":
        pytest.skip("Set RUN_LIVE_ADK_EVAL=1 with GOOGLE_API_KEY or Vertex AI ADC to run live eval.")

    from google.adk.evaluation.agent_evaluator import AgentEvaluator

    await AgentEvaluator.evaluate(
        agent_module="sentinelops",
        eval_dataset_file_path_or_dir=str(GOLDEN_EVALSET_PATH),
        num_runs=2,
    )
