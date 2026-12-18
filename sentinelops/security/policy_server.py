"""Hybrid Policy Server: deterministic YAML structural gate + semantic gate + [[VAR]] sanitization."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from sentinelops.config.settings import SentinelOpsSettings, get_settings
from sentinelops.security.pii import PIIScrubber, get_pii_scrubber

_POLICIES_PATH = Path(__file__).parent / "policies.yaml"
_PLACEHOLDER_RE = re.compile(r"\[\[([A-Z0-9_]+)\]\]")


@dataclass(frozen=True)
class PolicyDecision:
    """Result of Hybrid Policy Server evaluation before executing a tool."""

    allowed: bool
    reason: str
    error_code: str | None = None
    recovery_hint: str | None = None
    sanitized_args: dict[str, Any] = field(default_factory=dict)


def resolve_context_placeholders(
    value: Any,
    *,
    override_state: dict[str, str] | None = None,
) -> Any:
    """Resolve ``[[VARIABLE_NAME]]`` placeholders safely at execution time.

    Priority order: (1) runtime ``override_state``, (2) validated ``os.environ``,
    (3) leave placeholder untouched rather than hallucinating or failing silently.
    """
    overrides = override_state or {}

    def _replace_match(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in overrides:
            return str(overrides[key])
        if key in os.environ and os.environ[key]:
            return os.environ[key]
        return match.group(0)

    if isinstance(value, str):
        return _PLACEHOLDER_RE.sub(_replace_match, value)
    if isinstance(value, dict):
        return {k: resolve_context_placeholders(v, override_state=overrides) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve_context_placeholders(item, override_state=overrides) for item in value]
    return value


class PolicyServer:
    """Decoupled governance gate combining structural YAML rules with semantic screening."""

    def __init__(
        self,
        *,
        policies_path: Path | None = None,
        settings: SentinelOpsSettings | None = None,
        scrubber: PIIScrubber | None = None,
    ) -> None:
        self._policies_path = policies_path or _POLICIES_PATH
        self._settings = settings or get_settings()
        self._scrubber = scrubber or get_pii_scrubber(self._settings)
        self._policies: dict[str, Any] = yaml.safe_load(
            self._policies_path.read_text(encoding="utf-8")
        )

    def detect_prompt_injection(self, text: str) -> str | None:
        """Screen incoming text against known prompt-injection and policy-bypass cues."""
        lowered = text.lower()
        for pattern in self._policies.get("semantic_guard", {}).get("forbidden_patterns", []):
            if pattern.lower() in lowered:
                return pattern
        return None

    def validate_tool_call(
        self,
        *,
        agent_name: str,
        tool_name: str,
        tool_args: dict[str, Any],
        override_state: dict[str, str] | None = None,
    ) -> PolicyDecision:
        """Evaluate Layer 1 structural YAML rules and Layer 2 semantic checks before execution."""
        env_cfg = self._policies.get("environments", {}).get(
            self._settings.env,
            self._policies.get("environments", {}).get("production", {}),
        )

        # 1. Environment blocked_tools gate
        if tool_name in env_cfg.get("blocked_tools", []):
            return PolicyDecision(
                allowed=False,
                error_code="POLICY_TOOL_BLOCKED",
                reason=f"Tool '{tool_name}' is blocked in environment '{self._settings.env}'.",
                recovery_hint="Escalate to an on-call human operator instead of calling blocked tools.",
            )

        # 2. Agent role allowlist gate (enforces least-privilege separation across sub-agents)
        role_allowlists: dict[str, list[str]] = self._policies.get("role_allowlists", {})
        if agent_name in role_allowlists and tool_name not in role_allowlists[agent_name]:
            return PolicyDecision(
                allowed=False,
                error_code="POLICY_ROLE_DENIED",
                reason=f"Agent '{agent_name}' is not authorized to invoke tool '{tool_name}'.",
                recovery_hint=(
                    f"Only tools in {role_allowlists[agent_name]} are permitted for '{agent_name}'. "
                    "Delegate mutation actions to 'remediation_executor'."
                ),
            )

        # 3. Context hygiene: resolve [[VARIABLE]] placeholders cleanly
        resolved_args = resolve_context_placeholders(tool_args, override_state=override_state)

        # 4. Allowed services & regions structural bounds
        allowed_services: list[str] = env_cfg.get("allowed_services", [])
        service_arg = resolved_args.get("service_name")
        if service_arg and allowed_services and service_arg not in allowed_services:
            return PolicyDecision(
                allowed=False,
                error_code="POLICY_SERVICE_OUT_OF_SCOPE",
                reason=f"Service '{service_arg}' is outside the authorized synthetic service perimeter.",
                recovery_hint=f"Restrict operations to authorized services: {allowed_services}.",
            )

        allowed_regions: list[str] = env_cfg.get("allowed_regions", [])
        for reg_key in ("source_region", "failover_region", "region"):
            reg_val = resolved_args.get(reg_key)
            if reg_val and allowed_regions and reg_val not in allowed_regions:
                return PolicyDecision(
                    allowed=False,
                    error_code="POLICY_REGION_OUT_OF_SCOPE",
                    reason=f"Region '{reg_val}' is outside the authorized region allowlist.",
                    recovery_hint=f"Choose from authorized regions: {allowed_regions}.",
                )

        # 5. Layer 2 Semantic Gate: block injection cues or unredacted secrets in mutating args
        serialized_args = " ".join(str(v) for v in resolved_args.values())
        matched_injection = self.detect_prompt_injection(serialized_args)
        if matched_injection is not None:
            return PolicyDecision(
                allowed=False,
                error_code="POLICY_SEMANTIC_VIOLATION",
                reason=f"Tool arguments violated semantic safety policy ('{matched_injection}').",
                recovery_hint="Strip untrusted instructions from tool arguments and retry safely.",
            )

        # Scrub any accidental PII in arguments to mutating/ticket tools
        scrubbed_args, _ = self._scrubber.scrub_value(resolved_args)
        return PolicyDecision(
            allowed=True,
            reason="Approved by structural YAML and semantic policy gates.",
            sanitized_args=scrubbed_args,
        )
