"""Reactive long-term operational memory retrieval tool (Memory-as-a-Tool)."""

from __future__ import annotations

from typing import Any

from google.adk.tools.tool_context import ToolContext
from pydantic import ValidationError

from sentinelops.observability.tracing import start_agent_span
from sentinelops.schemas.tools import (
    MemoryItemSchema,
    MemoryRecallResponse,
    RecallPreferencesInput,
    ToolErrorResponse,
)
from sentinelops.tools.context import get_tool_runtime


def recall_team_ops_preferences(
    query: str,
    team_scope: str | None = None,
    top_k: int = 5,
    tool_context: ToolContext | None = None,
) -> dict[str, Any]:
    """Recall durable, PII-redacted team operational preferences and service quirks from memory.

    Available memory categories include team rollback vs. failover preferences, escalation
    conventions, and recurring synthetic service caveats saved asynchronously from prior sessions.

    Args:
        query: Natural-language search query describing the service, team, or policy topic
            (e.g., ``"payments team rollback vs traffic drain preference"``).
        team_scope: Optional team identifier filter (e.g., ``"payments-oncall"``).
        top_k: Maximum number of memories to return (between 1 and 10; default 5).
        tool_context: ADK runtime tool context providing isolated ``user_id`` scoping.

    Returns:
        A validated JSON dictionary matching ``MemoryRecallResponse`` ranked by blended
        relevance, recency, and importance; or a guided ``ToolErrorResponse``.
    """
    with start_agent_span(
        "agent.tool",
        attributes={"tool.name": "recall_team_ops_preferences", "tool.tier": "read"},
    ):
        try:
            params = RecallPreferencesInput(query=query, team_scope=team_scope, top_k=top_k)
        except ValidationError as exc:
            return ToolErrorResponse(
                error_code="INVALID_MEMORY_QUERY",
                message=f"Invalid memory query: {exc.errors()[0]['msg']}.",
                recovery_hint="Provide at least 2 characters in query and keep top_k between 1 and 10.",
            ).model_dump()

        user_id = "default-operator"
        if tool_context is not None:
            session = getattr(tool_context, "session", None)
            user_id = getattr(session, "user_id", None) or user_id

        rt = get_tool_runtime()
        records = rt.memory_manager.recall(
            user_id=user_id,
            query=params.query,
            team_scope=params.team_scope,
            top_k=params.top_k,
        )
        return MemoryRecallResponse(
            count=len(records),
            memories=[
                MemoryItemSchema(
                    memory_id=r.memory_id,
                    team_scope=r.team_scope,
                    content=r.content,
                    source_type=r.source_type,
                    confidence=r.confidence,
                    importance=r.importance,
                    updated_at=r.updated_at,
                    score=r.score,
                )
                for r in records
            ],
        ).model_dump()
