"""SentinelOps ADK Multi-Agent Application: Coordinator + Sequential Pipeline + Compaction + HITL."""

from __future__ import annotations

from google.adk.agents import LlmAgent, SequentialAgent
from google.adk.apps.app import App, EventsCompactionConfig, ResumabilityConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.models.google_llm import Gemini
from google.adk.runners import Runner
from google.adk.sessions import DatabaseSessionService

from sentinelops.config.models import ModelRouter
from sentinelops.config.settings import SentinelOpsSettings, get_settings
from sentinelops.observability.tracing import configure_tracing
from sentinelops.prompts.constitutions import (
    COORDINATOR_CONSTITUTION,
    CRITIC_CONSTITUTION,
    EXECUTOR_CONSTITUTION,
    INVESTIGATOR_CONSTITUTION,
    PLANNER_CONSTITUTION,
)
from sentinelops.schemas.agents import CritiqueVerdict, IncidentRootCausePlan
from sentinelops.security.pii import get_pii_scrubber
from sentinelops.security.plugin import SentinelGuardrailsPlugin
from sentinelops.security.policy_server import PolicyServer
from sentinelops.tools import ALL_READ_TOOLS, ALL_REMEDIATION_TOOLS, get_tool_runtime


def build_sentinelops_app(
    settings: SentinelOpsSettings | None = None,
) -> tuple[App, LlmAgent]:
    """Build the full multi-agent SentinelOps ADK App with strategic routing, compaction, and HITL.

    Topology:
    - ``sentinelops_coordinator`` (Fast tier) routes quick read lookups directly or delegates
      full incident triage to ``incident_triage_pipeline``.
    - ``incident_triage_pipeline`` (``SequentialAgent``):
      1. ``telemetry_investigator`` (Fast tier, read-only tools + memory recall)
      2. ``remediation_planner`` (Planner tier, structured ``IncidentRootCausePlan``)
      3. ``policy_and_safety_critic`` (Planner tier, self-eval ``CritiqueVerdict``)
      4. ``remediation_executor`` (Fast tier, ticket creation + HITL-gated rollback/drain)
    """
    cfg = settings or get_settings()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    configure_tracing(cfg)

    router = ModelRouter(cfg)
    runtime = get_tool_runtime(cfg)
    scrubber = get_pii_scrubber(cfg)

    # Stage 1: Telemetry & Runbook Investigator (Fast tier, strictly read-only tools)
    telemetry_investigator = LlmAgent(
        name="telemetry_investigator",
        model=Gemini(model=router.model_for_role("telemetry_investigator")),
        description=(
            "Gathers alert telemetry, PII-scrubbed error logs, release history, matching "
            "runbooks, and team operational memory preferences."
        ),
        instruction=INVESTIGATOR_CONSTITUTION,
        tools=list(ALL_READ_TOOLS),
        output_key="investigation_findings",
    )

    # Stage 2: Root-Cause & Remediation Planner (Planner reasoning tier, strict output schema)
    remediation_planner = LlmAgent(
        name="remediation_planner",
        model=Gemini(model=router.model_for_role("remediation_planner")),
        description=(
            "Correlates multi-signal telemetry and runbooks into a structured "
            "IncidentRootCausePlan."
        ),
        instruction=PLANNER_CONSTITUTION,
        output_schema=IncidentRootCausePlan,
        output_key="remediation_plan",
    )

    # Stage 3: Adversarial Policy & Safety Self-Eval Critic (Planner reasoning tier)
    policy_and_safety_critic = LlmAgent(
        name="policy_and_safety_critic",
        model=Gemini(model=router.model_for_role("policy_and_safety_critic")),
        description=(
            "Independently self-evaluates the remediation plan for evidence grounding, "
            "policy compliance, and mandatory human confirmation requirements."
        ),
        instruction=CRITIC_CONSTITUTION,
        output_schema=CritiqueVerdict,
        output_key="critique_verdict",
    )

    # Stage 4: Remediation Executor (Fast tier, idempotent ticket + HITL-gated rollback/drain)
    remediation_executor = LlmAgent(
        name="remediation_executor",
        model=Gemini(model=router.model_for_role("remediation_executor")),
        description=(
            "Files incident tickets and executes HITL-confirmed release rollbacks or "
            "regional traffic drains when approved by the critic and operator."
        ),
        instruction=EXECUTOR_CONSTITUTION,
        tools=list(ALL_REMEDIATION_TOOLS),
        output_key="execution_summary",
    )

    # Multi-agent sequential triage pipeline
    incident_triage_pipeline = SequentialAgent(
        name="incident_triage_pipeline",
        description=(
            "End-to-end 4-stage incident triage, root-cause planning, self-evaluation critique, "
            "and HITL-gated remediation pipeline."
        ),
        sub_agents=[
            telemetry_investigator,
            remediation_planner,
            policy_and_safety_critic,
            remediation_executor,
        ],
    )

    # Top-level Coordinator agent (Fast tier)
    coordinator = LlmAgent(
        name="sentinelops_coordinator",
        model=Gemini(model=router.model_for_role("sentinelops_coordinator")),
        description=(
            "Front-line SentinelOps SRE Coordinator handling simple telemetry queries directly "
            "and delegating full incident triage and remediation to incident_triage_pipeline."
        ),
        instruction=COORDINATOR_CONSTITUTION,
        tools=list(ALL_READ_TOOLS),
        sub_agents=[incident_triage_pipeline],
    )

    # Context bloat management via ADK EventsCompactionConfig backed by Lite tier
    compaction_config = EventsCompactionConfig(
        summarizer=LlmEventSummarizer(
            llm=Gemini(model=router.model_for_role("events_compaction_summarizer"))
        ),
        compaction_interval=cfg.compaction_interval,
        overlap_size=cfg.compaction_overlap,
    )

    # Global guardrails, Hybrid Policy Server, intent/outcome logging, PII scrub & async memory
    guardrails_plugin = SentinelGuardrailsPlugin(
        policy_server=PolicyServer(settings=cfg, scrubber=scrubber),
        scrubber=scrubber,
        memory_manager=runtime.memory_manager,
    )

    adk_app = App(
        name="sentinelops",
        root_agent=coordinator,
        plugins=[guardrails_plugin],
        events_compaction_config=compaction_config,
        resumability_config=ResumabilityConfig(is_resumable=True),
    )
    return adk_app, coordinator


def create_persistent_runner(
    settings: SentinelOpsSettings | None = None,
) -> tuple[Runner, DatabaseSessionService, App]:
    """Create an ADK Runner wired to a persistent SQLite/PostgreSQL DatabaseSessionService."""
    cfg = settings or get_settings()
    adk_app, _ = build_sentinelops_app(cfg)
    session_service = DatabaseSessionService(db_url=cfg.resolved_session_db_url)
    runner = Runner(
        app=adk_app,
        session_service=session_service,
        auto_create_session=True,
    )
    return runner, session_service, adk_app


# Standard ADK module-level exports discovered automatically by `adk web` and `adk eval`
app, root_agent = build_sentinelops_app()
