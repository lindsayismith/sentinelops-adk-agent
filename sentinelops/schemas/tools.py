"""Strict Pydantic v2 input and output JSON schemas for every SentinelOps tool."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

SeverityLevel = Literal["SEV1", "SEV2", "SEV3"]


class StrictSchema(BaseModel):
    """Base schema forbidding unknown arguments to constrain LLM tool calls."""

    model_config = ConfigDict(extra="forbid")


class ToolErrorResponse(StrictSchema):
    """Structured error payload giving the LLM actionable recovery guidance instead of crashing."""

    status: Literal["error"] = "error"
    error_code: str = Field(..., description="Machine-readable error classification code.")
    message: str = Field(..., description="Human-readable summary of what failed.")
    recovery_hint: str = Field(
        ...,
        description="Explicit next step the agent should take to recover safely.",
    )
    valid_options: list[str] = Field(
        default_factory=list,
        description="Optional list of valid enum values, service names, versions, or regions.",
    )


# --- Diagnostics Inputs & Outputs ---


class ListOpenAlertsInput(StrictSchema):
    service_name: str | None = Field(
        default=None, description="Optional synthetic service name filter (e.g. 'checkout-api')."
    )
    severity: SeverityLevel | None = Field(
        default=None, description="Optional severity filter ('SEV1', 'SEV2', or 'SEV3')."
    )


class AlertSummary(StrictSchema):
    alert_id: str
    service_name: str
    region: str
    severity: SeverityLevel
    status: str
    title: str
    triggered_at: str
    release_version: str
    metrics: dict[str, Any]


class OpenAlertsListResponse(StrictSchema):
    status: Literal["success"] = "success"
    count: int
    alerts: list[AlertSummary]


class FetchAlertInput(StrictSchema):
    alert_id: str = Field(..., min_length=3, description="Exact alert identifier (e.g. 'ALT-2041').")


class RegionTelemetry(StrictSchema):
    region: str
    status: str
    traffic_pct: int
    error_rate_pct: float
    p99_latency_ms: int


class AlertDetailsResponse(StrictSchema):
    status: Literal["success"] = "success"
    alert: AlertSummary
    active_release: str
    team_owner: str
    regions: list[RegionTelemetry]


class QueryErrorLogsInput(StrictSchema):
    service_name: str = Field(..., min_length=2, description="Target synthetic service name.")
    release_version: str | None = Field(
        default=None, description="Optional release version filter (e.g. 'v2.14.0')."
    )
    limit: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Maximum log rows to return (bounded between 1 and 100).",
    )


class LogEntry(StrictSchema):
    log_id: str
    service_name: str
    release_version: str
    region: str
    timestamp: str
    level: str
    message: str


class ServiceLogsResponse(StrictSchema):
    status: Literal["success"] = "success"
    service_name: str
    count: int
    redacted_pii_count: int
    entries: list[LogEntry]


class CheckReleaseHistoryInput(StrictSchema):
    service_name: str = Field(..., min_length=2, description="Target synthetic service name.")
    limit: int = Field(default=5, ge=1, le=20, description="Max release entries to return (1-20).")


class ReleaseRecord(StrictSchema):
    version: str
    deployed_at: str
    commit_sha: str
    summary: str
    rollback_eligible: bool


class ReleaseHistoryResponse(StrictSchema):
    status: Literal["success"] = "success"
    service_name: str
    active_version: str
    releases: list[ReleaseRecord]


class SearchRunbooksInput(StrictSchema):
    query: str = Field(..., min_length=2, description="Symptom keywords or error message text.")
    service_name: str | None = Field(
        default=None, description="Optional service name to bias runbook ranking."
    )
    top_k: int = Field(default=3, ge=1, le=5, description="Maximum matching runbooks (1-5).")


class RunbookMatchSchema(StrictSchema):
    runbook_id: str
    title: str
    service: str
    score: float
    snippet: str
    recommended_steps: list[str]


class RunbookSearchResponse(StrictSchema):
    status: Literal["success"] = "success"
    count: int
    matches: list[RunbookMatchSchema]


# --- Memory Recall Input & Output ---


class RecallPreferencesInput(StrictSchema):
    query: str = Field(..., min_length=2, description="Topic or service to search in team memory.")
    team_scope: str | None = Field(
        default=None, description="Optional team scope filter (e.g. 'payments-oncall')."
    )
    top_k: int = Field(default=5, ge=1, le=10, description="Maximum memories to retrieve (1-10).")


class MemoryItemSchema(StrictSchema):
    memory_id: str
    team_scope: str
    content: str
    source_type: str
    confidence: float
    importance: float
    updated_at: str
    score: float


class MemoryRecallResponse(StrictSchema):
    status: Literal["success"] = "success"
    count: int
    memories: list[MemoryItemSchema]


# --- Remediation Inputs & Outputs ---


class CreateIncidentTicketInput(StrictSchema):
    alert_id: str = Field(..., min_length=3, description="Alert ID linked to this ticket.")
    service_name: str = Field(..., min_length=2, description="Impacted synthetic service name.")
    severity: SeverityLevel = Field(..., description="Incident severity: SEV1, SEV2, or SEV3.")
    title: str = Field(..., min_length=5, max_length=160, description="Concise incident title.")
    root_cause_summary: str = Field(
        ...,
        min_length=10,
        description="Evidence-backed summary of the diagnosed root cause.",
    )
    recommended_action: str = Field(
        ...,
        min_length=5,
        description="Concrete remediation action proposed to on-call.",
    )


class IncidentTicketResponse(StrictSchema):
    status: Literal["success"] = "success"
    ticket_id: str
    alert_id: str
    service_name: str
    severity: SeverityLevel
    deduplicated: bool
    created_at: str


class ExecuteRollbackInput(StrictSchema):
    service_name: str = Field(..., min_length=2, description="Service to roll back.")
    target_version: str = Field(..., min_length=2, description="Prior stable release tag.")
    reason: str = Field(..., min_length=10, description="Evidence-backed rationale for rollback.")
    blast_radius_summary: str = Field(
        ...,
        min_length=10,
        description="Plain-English impact and recovery summary displayed in the HITL Vibe Diff.",
    )


class RollbackExecutionResponse(StrictSchema):
    status: Literal["success", "pending_human_confirmation", "rejected_by_human"]
    service_name: str
    previous_version: str | None = None
    active_version: str | None = None
    target_version: str | None = None
    audit_id: str | None = None
    confirmed_by: str | None = None
    message: str
    recovery_hint: str | None = None


class DrainRegionalTrafficInput(StrictSchema):
    service_name: str = Field(..., min_length=2, description="Service undergoing regional drain.")
    source_region: str = Field(..., min_length=3, description="Degraded region to drain.")
    failover_region: str = Field(..., min_length=3, description="Healthy region receiving traffic.")
    reason: str = Field(..., min_length=10, description="Evidence-backed rationale for failover.")


class TrafficDrainResponse(StrictSchema):
    status: Literal["success", "pending_human_confirmation", "rejected_by_human"]
    service_name: str
    drained_region: str
    failover_region: str
    shifted_traffic_pct: int | None = None
    audit_id: str | None = None
    confirmed_by: str | None = None
    message: str
    recovery_hint: str | None = None
