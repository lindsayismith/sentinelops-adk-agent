"""Strategic multi-tier model routing for SentinelOps agents and pipelines."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from sentinelops.config.settings import SentinelOpsSettings, get_settings


class ModelTier(StrEnum):
    """Logical capability tiers used for strategic model routing."""

    PLANNER = "planner"
    FAST = "fast"
    LITE = "lite"


ROLE_TIER_MAP: dict[str, ModelTier] = {
    # Heavy reasoning, root-cause synthesis, and adversarial self-evaluation
    "remediation_planner": ModelTier.PLANNER,
    "policy_and_safety_critic": ModelTier.PLANNER,
    # Low-latency routing, tool orchestration, and execution
    "sentinelops_coordinator": ModelTier.FAST,
    "telemetry_investigator": ModelTier.FAST,
    "remediation_executor": ModelTier.FAST,
    # Ultra-low-cost background compaction, memory extraction, and semantic screening
    "events_compaction_summarizer": ModelTier.LITE,
    "async_memory_extractor": ModelTier.LITE,
    "semantic_policy_evaluator": ModelTier.LITE,
}


@dataclass(frozen=True)
class ModelRouteDecision:
    """Auditable record describing why a model was chosen for a component."""

    role: str
    tier: ModelTier
    model_id: str
    rationale: str


TIER_RATIONALES: dict[ModelTier, str] = {
    ModelTier.PLANNER: (
        "Frontier reasoning tier for multi-signal root-cause correlation, "
        "blast-radius estimation, and self-eval critique."
    ),
    ModelTier.FAST: (
        "Low-latency execution tier for coordinator routing, telemetry tool "
        "orchestration, and remediation execution."
    ),
    ModelTier.LITE: (
        "Ultra-low-cost tier for background history compaction, async memory "
        "extraction/consolidation, and semantic policy checks."
    ),
}


class ModelRouter:
    """Routes SentinelOps agents and subsystems to the right Gemini model tier."""

    def __init__(self, settings: SentinelOpsSettings | None = None) -> None:
        self._settings = settings or get_settings()

    def model_for_tier(self, tier: ModelTier) -> str:
        """Return the pinned model identifier configured for a given tier."""
        if tier == ModelTier.PLANNER:
            return self._settings.planner_model
        if tier == ModelTier.FAST:
            return self._settings.fast_model
        return self._settings.lite_model

    def route(self, role: str) -> ModelRouteDecision:
        """Select the optimal model tier for a named agent or background worker."""
        tier = ROLE_TIER_MAP.get(role, ModelTier.FAST)
        return ModelRouteDecision(
            role=role,
            tier=tier,
            model_id=self.model_for_tier(tier),
            rationale=TIER_RATIONALES[tier],
        )

    def model_for_role(self, role: str) -> str:
        """Return just the resolved model identifier for a component role."""
        return self.route(role).model_id

    def summary(self) -> dict[str, str]:
        """Return a mapping of every known SentinelOps role to its routed model ID."""
        return {role: self.model_for_role(role) for role in ROLE_TIER_MAP}
