"""Read-only diagnostic and knowledge retrieval tools for SentinelOps."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from sentinelops.observability.tracing import start_agent_span
from sentinelops.schemas.tools import (
    AlertDetailsResponse,
    AlertSummary,
    CheckReleaseHistoryInput,
    FetchAlertInput,
    ListOpenAlertsInput,
    LogEntry,
    OpenAlertsListResponse,
    QueryErrorLogsInput,
    RegionTelemetry,
    ReleaseHistoryResponse,
    ReleaseRecord,
    RunbookMatchSchema,
    RunbookSearchResponse,
    SearchRunbooksInput,
    ServiceLogsResponse,
    ToolErrorResponse,
)
from sentinelops.tools.context import get_tool_runtime


def list_open_service_alerts(
    service_name: str | None = None,
    severity: str | None = None,
) -> dict[str, Any]:
    """List currently firing synthetic service alerts with optional service and severity filters.

    Use this read-only discovery tool when you do not yet know the exact alert ID,
    or to recover after receiving an ``ALERT_NOT_FOUND`` error.

    Args:
        service_name: Optional synthetic service name to filter by (e.g., ``"checkout-api"``).
            Pass ``None`` to list alerts across all services.
        severity: Optional incident severity filter. Valid values are ``"SEV1"``,
            ``"SEV2"``, or ``"SEV3"``.

    Returns:
        A validated JSON dictionary matching ``OpenAlertsListResponse`` containing
        ``status``, ``count``, and ``alerts``; or a guided ``ToolErrorResponse`` on invalid input.
    """
    with start_agent_span(
        "agent.tool",
        attributes={"tool.name": "list_open_service_alerts", "tool.tier": "read"},
    ):
        try:
            params = ListOpenAlertsInput(service_name=service_name, severity=severity)  # type: ignore[arg-type]
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_ALERT_FILTER",
                message=f"Invalid filter argument: {exc.errors()[0]['msg']}.",
                recovery_hint="Retry with severity set to 'SEV1', 'SEV2', 'SEV3', or None.",
                valid_options=["SEV1", "SEV2", "SEV3"],
            ).model_dump()

        rt = get_tool_runtime()
        if params.service_name and params.service_name not in rt.ops_store.list_known_services():
            known = rt.ops_store.list_known_services()
            return ToolErrorResponse(
                error_code="INVALID_SERVICE",
                message=f"Unknown service '{params.service_name}'.",
                recovery_hint="Retry with one of the registered synthetic services or pass service_name=None.",
                valid_options=known,
            ).model_dump()

        rows = rt.ops_store.list_open_alerts(
            service_name=params.service_name,
            severity=params.severity,
        )
        return OpenAlertsListResponse(
            count=len(rows),
            alerts=[AlertSummary(**row) for row in rows],
        ).model_dump()


def fetch_active_service_alert(alert_id: str) -> dict[str, Any]:
    """Fetch complete telemetry, regional health, and active release metadata for a specific alert.

    Args:
        alert_id: Exact synthetic alert identifier to inspect (e.g., ``"ALT-2041"``).

    Returns:
        A validated JSON dictionary matching ``AlertDetailsResponse`` containing the alert,
        the service's current ``active_release``, ``team_owner``, and per-region health metrics;
        or a guided ``ToolErrorResponse`` instructing the agent to call ``list_open_service_alerts``.
    """
    with start_agent_span(
        "agent.tool",
        attributes={"tool.name": "fetch_active_service_alert", "tool.alert_id": alert_id},
    ):
        try:
            params = FetchAlertInput(alert_id=alert_id)
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_ALERT_ID",
                message=f"Invalid alert_id '{alert_id}': {exc.errors()[0]['msg']}.",
                recovery_hint="Call list_open_service_alerts() first to retrieve valid alert IDs.",
            ).model_dump()

        rt = get_tool_runtime()
        alert = rt.ops_store.get_alert(params.alert_id)
        if alert is None:
            open_ids = [a["alert_id"] for a in rt.ops_store.list_open_alerts()]
            return ToolErrorResponse(
                error_code="ALERT_NOT_FOUND",
                message=f"Alert '{params.alert_id}' does not exist in the telemetry database.",
                recovery_hint=(
                    "Call list_open_service_alerts() to discover active alerts and verify "
                    "the exact alert ID before retrying."
                ),
                valid_options=open_ids,
            ).model_dump()

        svc = rt.ops_store.get_service(alert["service_name"])
        regions = rt.ops_store.get_service_regions(alert["service_name"])
        return AlertDetailsResponse(
            alert=AlertSummary(**alert),
            active_release=svc["active_version"] if svc else alert["release_version"],
            team_owner=svc["team_owner"] if svc else "sre-oncall",
            regions=[
                RegionTelemetry(
                    region=r["region"],
                    status=r["status"],
                    traffic_pct=r["traffic_pct"],
                    error_rate_pct=r["error_rate_pct"],
                    p99_latency_ms=r["p99_latency_ms"],
                )
                for r in regions
            ],
        ).model_dump()


def query_service_error_logs(
    service_name: str,
    release_version: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    """Query recent error logs for a synthetic service with automatic PII scrubbing.

    All returned log lines pass through ``PIIScrubber`` before leaving the tool so customer
    emails, IP addresses, bearer tokens, and phone numbers are redacted before reaching the LLM.

    Args:
        service_name: Target synthetic service name (e.g., ``"checkout-api"``).
        release_version: Optional deployment version filter (e.g., ``"v2.14.0"``).
        limit: Maximum number of log entries to return (must be between 1 and 100; default 20).

    Returns:
        A validated JSON dictionary matching ``ServiceLogsResponse`` containing redacted log
        entries and ``redacted_pii_count``; or a guided ``ToolErrorResponse`` on invalid input.
    """
    with start_agent_span(
        "agent.tool",
        attributes={"tool.name": "query_service_error_logs", "tool.service": service_name},
    ):
        try:
            params = QueryErrorLogsInput(
                service_name=service_name,
                release_version=release_version,
                limit=limit,
            )
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_LOG_QUERY",
                message=f"Invalid log query parameters: {exc.errors()[0]['msg']}.",
                recovery_hint="Pass a valid service_name and keep limit between 1 and 100.",
            ).model_dump()

        rt = get_tool_runtime()
        known = rt.ops_store.list_known_services()
        if params.service_name not in known:
            return ToolErrorResponse(
                error_code="INVALID_SERVICE",
                message=f"Service '{params.service_name}' is not registered in ops_state.db.",
                recovery_hint="Select a valid service name from valid_options and retry.",
                valid_options=known,
            ).model_dump()

        raw_logs = rt.ops_store.query_error_logs(
            params.service_name,
            release_version=params.release_version,
            limit=params.limit,
        )
        scrubbed_entries: list[LogEntry] = []
        total_redactions = 0
        for row in raw_logs:
            scrub_res = rt.scrubber.scrub_text(row["message"])
            total_redactions += scrub_res.redactions
            scrubbed_entries.append(
                LogEntry(
                    log_id=row["log_id"],
                    service_name=row["service_name"],
                    release_version=row["release_version"],
                    region=row["region"],
                    timestamp=row["timestamp"],
                    level=row["level"],
                    message=scrub_res.text,
                )
            )

        return ServiceLogsResponse(
            service_name=params.service_name,
            count=len(scrubbed_entries),
            redacted_pii_count=total_redactions,
            entries=scrubbed_entries,
        ).model_dump()


def check_deployment_release_history(
    service_name: str,
    limit: int = 5,
) -> dict[str, Any]:
    """Retrieve recent deployment versions, commit SHAs, and rollback eligibility for a service.

    Call this tool before recommending or executing any release rollback so you always target
    a verified, rollback-eligible prior version.

    Args:
        service_name: Target synthetic service name (e.g., ``"checkout-api"``).
        limit: Maximum number of release records to return (between 1 and 20; default 5).

    Returns:
        A validated JSON dictionary matching ``ReleaseHistoryResponse`` containing
        ``active_version`` and ``releases``; or a guided ``ToolErrorResponse``.
    """
    with start_agent_span(
        "agent.tool",
        attributes={"tool.name": "check_deployment_release_history", "tool.service": service_name},
    ):
        try:
            params = CheckReleaseHistoryInput(service_name=service_name, limit=limit)
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_RELEASE_QUERY",
                message=f"Invalid parameters: {exc.errors()[0]['msg']}.",
                recovery_hint="Provide a valid service_name and a limit between 1 and 20.",
            ).model_dump()

        rt = get_tool_runtime()
        svc = rt.ops_store.get_service(params.service_name)
        if svc is None:
            return ToolErrorResponse(
                error_code="INVALID_SERVICE",
                message=f"Unknown service '{params.service_name}'.",
                recovery_hint="Retry with one of the known synthetic services listed in valid_options.",
                valid_options=rt.ops_store.list_known_services(),
            ).model_dump()

        rows = rt.ops_store.get_release_history(params.service_name, limit=params.limit)
        return ReleaseHistoryResponse(
            service_name=params.service_name,
            active_version=svc["active_version"],
            releases=[
                ReleaseRecord(
                    version=r["version"],
                    deployed_at=r["deployed_at"],
                    commit_sha=r["commit_sha"],
                    summary=r["summary"],
                    rollback_eligible=r["rollback_eligible"],
                )
                for r in rows
            ],
        ).model_dump()


def search_incident_runbooks(
    query: str,
    service_name: str | None = None,
    top_k: int = 3,
) -> dict[str, Any]:
    """Search the persistent vector runbook knowledge base for matching remediation procedures.

    Args:
        query: Natural-language symptom description or log error terms
            (e.g., ``"QueuePool limit connection timeout 503"``).
        service_name: Optional synthetic service name to bias matching runbooks.
        top_k: Maximum number of ranked runbook matches to return (between 1 and 5; default 3).

    Returns:
        A validated JSON dictionary matching ``RunbookSearchResponse`` containing ranked
        runbook IDs, scores, snippets, and recommended remediation steps; or a guided
        ``ToolErrorResponse`` when the query is empty or returns zero hits.
    """
    with start_agent_span(
        "agent.tool",
        attributes={"tool.name": "search_incident_runbooks", "tool.service": service_name or "all"},
    ):
        try:
            params = SearchRunbooksInput(query=query, service_name=service_name, top_k=top_k)
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_RUNBOOK_QUERY",
                message=f"Invalid runbook query: {exc.errors()[0]['msg']}.",
                recovery_hint="Provide at least 2 symptom characters and keep top_k between 1 and 5.",
            ).model_dump()

        rt = get_tool_runtime()
        matches = rt.runbook_store.search(
            params.query,
            service_name=params.service_name,
            top_k=params.top_k,
        )
        if not matches:
            return ToolErrorResponse(
                error_code="NO_RUNBOOK_MATCH",
                message=f"No runbooks matched query '{params.query}'.",
                recovery_hint=(
                    "Retry with broader technical keywords such as 'pool', 'cache', 'DLQ', "
                    "'rollback', or 'failover', and omit service_name if needed."
                ),
            ).model_dump()

        return RunbookSearchResponse(
            count=len(matches),
            matches=[
                RunbookMatchSchema(
                    runbook_id=m.runbook_id,
                    title=m.title,
                    service=m.service,
                    score=m.score,
                    snippet=m.snippet,
                    recommended_steps=m.recommended_steps,
                )
                for m in matches
            ],
        ).model_dump()
