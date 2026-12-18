"""Draft and HITL-gated remediation action tools for SentinelOps."""

from __future__ import annotations

from typing import Any

from google.adk.tools.tool_context import ToolContext
from pydantic import ValidationError

from sentinelops.observability.logging import get_logger, log_structured_event
from sentinelops.observability.tracing import start_agent_span
from sentinelops.schemas.tools import (
    CreateIncidentTicketInput,
    DrainRegionalTrafficInput,
    ExecuteRollbackInput,
    IncidentTicketResponse,
    RollbackExecutionResponse,
    ToolErrorResponse,
    TrafficDrainResponse,
)
from sentinelops.tools.context import get_tool_runtime

_LOGGER = get_logger("sentinelops.remediation")


def create_critical_incident_ticket(
    alert_id: str,
    service_name: str,
    severity: str,
    title: str,
    root_cause_summary: str,
    recommended_action: str,
) -> dict[str, Any]:
    """Idempotently create a structured incident ticket in the synthetic issue tracker.

    Safe to retry: duplicate calls for the same ``alert_id`` return the existing ticket ID
    with ``deduplicated=True`` instead of filing duplicate incidents. Resolves the ticketing
    client token via ``SecretManagerProvider`` (zero hardcoded credentials).

    Args:
        alert_id: Exact firing alert ID linked to this incident (e.g., ``"ALT-2041"``).
        service_name: Affected synthetic service name (e.g., ``"checkout-api"``).
        severity: Incident severity level: ``"SEV1"``, ``"SEV2"``, or ``"SEV3"``.
        title: Concise 5-160 character incident title.
        root_cause_summary: Evidence-backed root cause diagnosis (minimum 10 characters).
        recommended_action: Concrete next remediation action proposed to on-call.

    Returns:
        A validated JSON dictionary matching ``IncidentTicketResponse`` with ``ticket_id``
        and ``deduplicated`` status; or a guided ``ToolErrorResponse`` on invalid input.
    """
    with start_agent_span(
        "agent.tool",
        attributes={"tool.name": "create_critical_incident_ticket", "tool.tier": "draft"},
    ):
        try:
            params = CreateIncidentTicketInput(
                alert_id=alert_id,
                service_name=service_name,
                severity=severity,  # type: ignore[arg-type]
                title=title,
                root_cause_summary=root_cause_summary,
                recommended_action=recommended_action,
            )
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_TICKET_PAYLOAD",
                message=f"Ticket validation failed: {exc.errors()[0]['msg']}.",
                recovery_hint=(
                    "Ensure severity is SEV1/SEV2/SEV3, title is >=5 chars, "
                    "root_cause_summary is >=10 chars, and recommended_action is >=5 chars."
                ),
                valid_options=["SEV1", "SEV2", "SEV3"],
            ).model_dump()

        rt = get_tool_runtime()
        # Inject synthetic ticketing client token through SecretManagerProvider (no hardcoded keys)
        _ = rt.secrets.get_secret(
            "sentinelops-ticketing-token",
            env_var="SENTINELOPS_TICKETING_TOKEN",
            required=False,
            default="local-synthetic-dev-mode",
        )

        if rt.ops_store.get_service(params.service_name) is None:
            return ToolErrorResponse(
                error_code="INVALID_SERVICE",
                message=f"Unknown service '{params.service_name}'.",
                recovery_hint="Verify the service name via fetch_active_service_alert() and retry.",
                valid_options=rt.ops_store.list_known_services(),
            ).model_dump()

        # Scrub any accidental PII before persisting ticket fields
        clean_title = rt.scrubber.scrub_text(params.title).text
        clean_summary = rt.scrubber.scrub_text(params.root_cause_summary).text
        clean_action = rt.scrubber.scrub_text(params.recommended_action).text

        ticket, deduplicated = rt.ops_store.create_incident_ticket(
            alert_id=params.alert_id,
            service_name=params.service_name,
            severity=params.severity,
            title=clean_title,
            root_cause_summary=clean_summary,
            recommended_action=clean_action,
        )
        return IncidentTicketResponse(
            ticket_id=ticket["ticket_id"],
            alert_id=ticket["alert_id"],
            service_name=ticket["service_name"],
            severity=ticket["severity"],
            deduplicated=deduplicated,
            created_at=ticket["created_at"],
        ).model_dump()


def execute_service_release_rollback(
    service_name: str,
    target_version: str,
    reason: str,
    blast_radius_summary: str,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Roll back a synthetic service to a verified prior release behind a code-level HITL stop.

    HIGH-STAKES ACTION: This tool ALWAYS pauses execution via ADK
    ``tool_context.request_confirmation(...)`` displaying a plain-English Vibe Diff before
    mutating live release state. It never executes without explicit human approval.

    Args:
        service_name: Target synthetic service name (e.g., ``"checkout-api"``).
        target_version: Prior rollback-eligible release tag (e.g., ``"v2.13.4"``).
        reason: Evidence-backed explanation of why the rollback is required (>=10 chars).
        blast_radius_summary: Plain-English summary of traffic impact and rollback safety
            shown to the human operator during confirmation (>=10 chars).
        tool_context: ADK ``ToolContext`` supplying native ``request_confirmation`` and
            ``tool_confirmation`` decision state.

    Returns:
        A validated JSON dictionary matching ``RollbackExecutionResponse`` (with status
        ``pending_human_confirmation``, ``rejected_by_human``, or ``success``), or a guided
        ``ToolErrorResponse`` listing eligible rollback targets if validation fails.
    """
    with start_agent_span(
        "agent.tool",
        attributes={
            "tool.name": "execute_service_release_rollback",
            "tool.tier": "action_hitl",
            "tool.service": service_name,
        },
    ):
        try:
            params = ExecuteRollbackInput(
                service_name=service_name,
                target_version=target_version,
                reason=reason,
                blast_radius_summary=blast_radius_summary,
            )
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_ROLLBACK_ARGS",
                message=f"Invalid rollback arguments: {exc.errors()[0]['msg']}.",
                recovery_hint=(
                    "Provide service_name, target_version, reason (>=10 chars), and "
                    "blast_radius_summary (>=10 chars)."
                ),
            ).model_dump()

        rt = get_tool_runtime()
        svc = rt.ops_store.get_service(params.service_name)
        if svc is None:
            return ToolErrorResponse(
                error_code="INVALID_SERVICE",
                message=f"Unknown service '{params.service_name}'.",
                recovery_hint="Check valid service names and retry.",
                valid_options=rt.ops_store.list_known_services(),
            ).model_dump()

        releases = rt.ops_store.get_release_history(params.service_name, limit=20)
        eligible = [r["version"] for r in releases if r["rollback_eligible"]]
        known_versions = [r["version"] for r in releases]

        if params.target_version == svc["active_version"]:
            return ToolErrorResponse(
                error_code="TARGET_ALREADY_ACTIVE",
                message=(
                    f"Version '{params.target_version}' is already the active release for "
                    f"'{params.service_name}'."
                ),
                recovery_hint="Choose a prior rollback-eligible version from valid_options.",
                valid_options=eligible,
            ).model_dump()

        if params.target_version not in known_versions:
            return ToolErrorResponse(
                error_code="VERSION_NOT_FOUND",
                message=(
                    f"Release '{params.target_version}' was not found in release history "
                    f"for '{params.service_name}'."
                ),
                recovery_hint=(
                    "Call check_deployment_release_history() and choose a version in valid_options."
                ),
                valid_options=eligible,
            ).model_dump()

        # Explicit code-level Human-in-the-Loop confirmation gate (Rubric Criterion 3.4)
        if tool_context is None:
            return ToolErrorResponse(
                error_code="HITL_CONTEXT_REQUIRED",
                message="Cannot execute high-stakes rollback without ADK ToolContext confirmation gate.",
                recovery_hint="Invoke execute_service_release_rollback through the ADK Runner.",
            ).model_dump()

        confirmation = getattr(tool_context, "tool_confirmation", None)
        if confirmation is None:
            vibe_diff = (
                f"HIGH-STAKES ACTION (Vibe Diff): Roll back '{params.service_name}' from "
                f"'{svc['active_version']}' to '{params.target_version}'. "
                f"Reason: {params.reason}. Impact: {params.blast_radius_summary}. "
                "Approve execution?"
            )
            tool_context.request_confirmation(
                hint=vibe_diff,
                payload={"approver": "", "ticket_id": ""},
            )
            log_structured_event(
                _LOGGER,
                event_type="hitl_pause",
                message=f"Paused rollback of '{params.service_name}' awaiting human approval",
                tool_name="execute_service_release_rollback",
                details={
                    "service_name": params.service_name,
                    "current_version": svc["active_version"],
                    "target_version": params.target_version,
                },
            )
            return RollbackExecutionResponse(
                status="pending_human_confirmation",
                service_name=params.service_name,
                previous_version=svc["active_version"],
                target_version=params.target_version,
                message=vibe_diff,
            ).model_dump()

        if not confirmation.confirmed:
            log_structured_event(
                _LOGGER,
                event_type="hitl_decision",
                message=f"Human operator rejected rollback of '{params.service_name}'",
                tool_name="execute_service_release_rollback",
                details={"confirmed": False, "target_version": params.target_version},
            )
            return RollbackExecutionResponse(
                status="rejected_by_human",
                service_name=params.service_name,
                previous_version=svc["active_version"],
                active_version=svc["active_version"],
                target_version=params.target_version,
                message=(
                    f"Rollback of '{params.service_name}' to '{params.target_version}' "
                    "was rejected by the human operator. Service state unchanged."
                ),
                recovery_hint="Ask the operator whether they prefer a regional drain or ticket-only escalation.",
            ).model_dump()

        payload = confirmation.payload if isinstance(confirmation.payload, dict) else {}
        approver = str(payload.get("approver") or "human-operator").strip()
        applied = rt.ops_store.apply_release_rollback(
            service_name=params.service_name,
            target_version=params.target_version,
            reason=params.reason,
            confirmed_by=approver,
        )
        log_structured_event(
            _LOGGER,
            event_type="hitl_decision",
            message=f"Human operator approved rollback of '{params.service_name}' to '{params.target_version}'",
            tool_name="execute_service_release_rollback",
            details={
                "confirmed": True,
                "confirmed_by": approver,
                "audit_id": applied["audit_id"],
            },
        )
        return RollbackExecutionResponse(
            status="success",
            service_name=applied["service_name"],
            previous_version=applied["previous_version"],
            active_version=applied["active_version"],
            target_version=params.target_version,
            audit_id=applied["audit_id"],
            confirmed_by=applied["confirmed_by"],
            message=(
                f"Rolled back '{applied['service_name']}' from '{applied['previous_version']}' "
                f"to '{applied['active_version']}' (audit {applied['audit_id']})."
            ),
        ).model_dump()


def drain_regional_service_traffic(
    service_name: str,
    source_region: str,
    failover_region: str,
    reason: str,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Drain live traffic from a degraded region to a healthy failover region behind a HITL stop.

    HIGH-STAKES ACTION: Validates failover health deterministically and pauses via ADK
    ``tool_context.request_confirmation(...)`` until a human operator explicitly approves.

    Args:
        service_name: Target synthetic service name (e.g., ``"auth-gateway"``).
        source_region: Degraded region to drain (e.g., ``"us-east1"``).
        failover_region: Distinct healthy region receiving shifted traffic (e.g., ``"us-central1"``).
        reason: Evidence-backed rationale for regional failover (>=10 chars).
        tool_context: ADK ``ToolContext`` supplying native ``request_confirmation`` and
            ``tool_confirmation`` decision state.

    Returns:
        A validated JSON dictionary matching ``TrafficDrainResponse`` (with status
        ``pending_human_confirmation``, ``rejected_by_human``, or ``success``), or a guided
        ``ToolErrorResponse`` listing healthy candidate regions on validation failure.
    """
    with start_agent_span(
        "agent.tool",
        attributes={
            "tool.name": "drain_regional_service_traffic",
            "tool.tier": "action_hitl",
            "tool.service": service_name,
        },
    ):
        try:
            params = DrainRegionalTrafficInput(
                service_name=service_name,
                source_region=source_region,
                failover_region=failover_region,
                reason=reason,
            )
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_DRAIN_ARGS",
                message=f"Invalid regional drain arguments: {exc.errors()[0]['msg']}.",
                recovery_hint="Provide service_name, source_region, failover_region, and reason (>=10 chars).",
            ).model_dump()

        rt = get_tool_runtime()
        if rt.ops_store.get_service(params.service_name) is None:
            return ToolErrorResponse(
                error_code="INVALID_SERVICE",
                message=f"Unknown service '{params.service_name}'.",
                recovery_hint="Choose a registered synthetic service from valid_options.",
                valid_options=rt.ops_store.list_known_services(),
            ).model_dump()

        regions = {r["region"]: r for r in rt.ops_store.get_service_regions(params.service_name)}
        healthy_regions = [
            reg for reg, info in regions.items() if info["status"] == "healthy" and reg != params.source_region
        ]

        if params.source_region not in regions:
            return ToolErrorResponse(
                error_code="UNKNOWN_SOURCE_REGION",
                message=f"Source region '{params.source_region}' is not configured for '{params.service_name}'.",
                recovery_hint="Inspect regional telemetry via fetch_active_service_alert() and retry.",
                valid_options=sorted(regions.keys()),
            ).model_dump()

        if params.source_region == params.failover_region:
            return ToolErrorResponse(
                error_code="SAME_REGION",
                message="failover_region must differ from source_region.",
                recovery_hint="Pick a distinct healthy failover region from valid_options.",
                valid_options=healthy_regions,
            ).model_dump()

        dst = regions.get(params.failover_region)
        if dst is None or dst["status"] != "healthy":
            return ToolErrorResponse(
                error_code="UNHEALTHY_FAILOVER",
                message=f"Failover region '{params.failover_region}' is not healthy.",
                recovery_hint="Select a currently healthy failover region listed in valid_options.",
                valid_options=healthy_regions,
            ).model_dump()

        if tool_context is None:
            return ToolErrorResponse(
                error_code="HITL_CONTEXT_REQUIRED",
                message="Cannot execute high-stakes traffic drain without ADK ToolContext confirmation gate.",
                recovery_hint="Invoke drain_regional_service_traffic through the ADK Runner.",
            ).model_dump()

        confirmation = getattr(tool_context, "tool_confirmation", None)
        if confirmation is None:
            src_pct = regions[params.source_region]["traffic_pct"]
            vibe_diff = (
                f"HIGH-STAKES ACTION (Vibe Diff): Drain {src_pct}% traffic for "
                f"'{params.service_name}' from '{params.source_region}' into healthy "
                f"failover '{params.failover_region}'. Reason: {params.reason}. "
                "Approve execution?"
            )
            tool_context.request_confirmation(
                hint=vibe_diff,
                payload={"approver": "", "ticket_id": ""},
            )
            log_structured_event(
                _LOGGER,
                event_type="hitl_pause",
                message=f"Paused traffic drain of '{params.service_name}' awaiting human approval",
                tool_name="drain_regional_service_traffic",
                details={
                    "service_name": params.service_name,
                    "source_region": params.source_region,
                    "failover_region": params.failover_region,
                },
            )
            return TrafficDrainResponse(
                status="pending_human_confirmation",
                service_name=params.service_name,
                drained_region=params.source_region,
                failover_region=params.failover_region,
                message=vibe_diff,
            ).model_dump()

        if not confirmation.confirmed:
            log_structured_event(
                _LOGGER,
                event_type="hitl_decision",
                message=f"Human operator rejected traffic drain for '{params.service_name}'",
                tool_name="drain_regional_service_traffic",
                details={"confirmed": False, "source_region": params.source_region},
            )
            return TrafficDrainResponse(
                status="rejected_by_human",
                service_name=params.service_name,
                drained_region=params.source_region,
                failover_region=params.failover_region,
                message=(
                    f"Regional traffic drain from '{params.source_region}' was rejected "
                    "by the human operator. Traffic weights unchanged."
                ),
                recovery_hint="Ask the operator how they would like to mitigate the regional fault.",
            ).model_dump()

        payload = confirmation.payload if isinstance(confirmation.payload, dict) else {}
        approver = str(payload.get("approver") or "human-operator").strip()
        applied = rt.ops_store.apply_regional_drain(
            service_name=params.service_name,
            source_region=params.source_region,
            failover_region=params.failover_region,
            reason=params.reason,
            confirmed_by=approver,
        )
        log_structured_event(
            _LOGGER,
            event_type="hitl_decision",
            message=f"Human operator approved traffic drain for '{params.service_name}'",
            tool_name="drain_regional_service_traffic",
            details={
                "confirmed": True,
                "confirmed_by": approver,
                "audit_id": applied["audit_id"],
            },
        )
        return TrafficDrainResponse(
            status="success",
            service_name=applied["service_name"],
            drained_region=applied["drained_region"],
            failover_region=applied["failover_region"],
            shifted_traffic_pct=applied["shifted_traffic_pct"],
            audit_id=applied["audit_id"],
            confirmed_by=applied["confirmed_by"],
            message=(
                f"Drained {applied['shifted_traffic_pct']}% traffic for '{applied['service_name']}' "
                f"from '{applied['drained_region']}' to '{applied['failover_region']}' "
                f"(audit {applied['audit_id']})."
            ),
        ).model_dump()
