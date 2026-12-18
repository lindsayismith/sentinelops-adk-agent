"""SentinelOps tool registry organized by Read, Draft, and HITL-gated Action tiers."""

from sentinelops.tools.context import (
    ToolRuntime,
    configure_tool_runtime,
    get_tool_runtime,
    reset_tool_runtime,
)
from sentinelops.tools.diagnostics import (
    check_deployment_release_history,
    fetch_active_service_alert,
    list_open_service_alerts,
    query_service_error_logs,
    search_incident_runbooks,
)
from sentinelops.tools.memory import recall_team_ops_preferences
from sentinelops.tools.remediation import (
    create_critical_incident_ticket,
    drain_regional_service_traffic,
    execute_service_release_rollback,
)

ALL_READ_TOOLS = [
    list_open_service_alerts,
    fetch_active_service_alert,
    query_service_error_logs,
    check_deployment_release_history,
    search_incident_runbooks,
    recall_team_ops_preferences,
]

ALL_REMEDIATION_TOOLS = [
    create_critical_incident_ticket,
    execute_service_release_rollback,
    drain_regional_service_traffic,
    check_deployment_release_history,
    fetch_active_service_alert,
]

ALL_TOOLS = [
    list_open_service_alerts,
    fetch_active_service_alert,
    query_service_error_logs,
    check_deployment_release_history,
    search_incident_runbooks,
    recall_team_ops_preferences,
    create_critical_incident_ticket,
    execute_service_release_rollback,
    drain_regional_service_traffic,
]

__all__ = [
    "ALL_READ_TOOLS",
    "ALL_REMEDIATION_TOOLS",
    "ALL_TOOLS",
    "ToolRuntime",
    "check_deployment_release_history",
    "configure_tool_runtime",
    "create_critical_incident_ticket",
    "drain_regional_service_traffic",
    "execute_service_release_rollback",
    "fetch_active_service_alert",
    "get_tool_runtime",
    "list_open_service_alerts",
    "query_service_error_logs",
    "recall_team_ops_preferences",
    "reset_tool_runtime",
    "search_incident_runbooks",
]
