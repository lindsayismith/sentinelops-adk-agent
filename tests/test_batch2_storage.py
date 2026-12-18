"""Batch 2 unit tests: persistent SQLite ops state, vector runbooks, and async memory ETL."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from sentinelops.security.pii import PIIScrubber
from sentinelops.storage.memory_manager import AsyncMemoryManager
from sentinelops.storage.ops_db import SyntheticOpsStore
from sentinelops.storage.runbook_store import RunbookVectorStore


def test_ops_store_persists_state_idempotent_tickets_and_mutations(tmp_path: Path) -> None:
    db_file = tmp_path / "ops_state.db"
    store = SyntheticOpsStore(db_path=db_file)

    assert store.list_known_services() == ["auth-gateway", "checkout-api", "inventory-worker"]
    alerts = store.list_open_alerts()
    assert len(alerts) == 3

    # Idempotent ticket creation keyed on alert_id
    t1, dedup1 = store.create_incident_ticket(
        alert_id="ALT-2041",
        service_name="checkout-api",
        severity="SEV1",
        title="Checkout DB pool exhaustion",
        root_cause_summary="v2.14.0 removed pool max_overflow cap",
        recommended_action="Roll back to v2.13.4",
    )
    t2, dedup2 = store.create_incident_ticket(
        alert_id="ALT-2041",
        service_name="checkout-api",
        severity="SEV1",
        title="Duplicate attempt",
        root_cause_summary="Duplicate summary text",
        recommended_action="Roll back to v2.13.4",
    )
    assert dedup1 is False
    assert dedup2 is True
    assert t1["ticket_id"] == t2["ticket_id"]

    # Stateful rollback updates active release and mitigates open alert
    rb = store.apply_release_rollback(
        service_name="checkout-api",
        target_version="v2.13.4",
        reason="DB pool exhaustion after v2.14.0",
        confirmed_by="oncall-alice",
    )
    assert rb["previous_version"] == "v2.14.0"
    assert rb["active_version"] == "v2.13.4"

    # Verify persistence across a brand-new store connection
    reopened = SyntheticOpsStore(db_path=db_file)
    assert reopened.get_service("checkout-api")["active_version"] == "v2.13.4"
    assert reopened.get_alert("ALT-2041")["status"] == "mitigated"

    # Stateful regional drain updates traffic split
    drain = reopened.apply_regional_drain(
        service_name="auth-gateway",
        source_region="us-east1",
        failover_region="us-central1",
        reason="Redis cache stampede in us-east1",
        confirmed_by="oncall-bob",
    )
    assert drain["shifted_traffic_pct"] == 40
    regions = {r["region"]: r for r in reopened.get_service_regions("auth-gateway")}
    assert regions["us-east1"]["status"] == "drained"
    assert regions["us-east1"]["traffic_pct"] == 0
    assert regions["us-central1"]["traffic_pct"] == 80


def test_runbook_vector_store_ranks_relevant_runbooks(tmp_path: Path) -> None:
    store = RunbookVectorStore(db_path=tmp_path / "runbooks.db")

    db_hits = store.search(
        "SQLAlchemy QueuePool limit connection timeout 503",
        service_name="checkout-api",
        top_k=3,
    )
    assert len(db_hits) >= 1
    assert db_hits[0].runbook_id == "RB-DB-POOL-001"

    cache_hits = store.search(
        "Redis token cache stampede connection reset",
        service_name="auth-gateway",
        top_k=3,
    )
    assert len(cache_hits) >= 1
    assert cache_hits[0].runbook_id == "RB-CACHE-002"


@pytest.mark.asyncio
async def test_async_memory_manager_non_blocking_pii_redaction_and_consolidation(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "memory.db"
    manager = AsyncMemoryManager(db_path=db_file, scrubber=PIIScrubber())

    # Fire-and-forget async background scheduling
    task1 = manager.schedule_consolidation(
        user_id="user-1",
        team_scope="payments-oncall",
        event_id="evt-001",
        raw_text=(
            "Remember that Payments team prefers canary rollbacks over traffic drains "
            "when 5xx is under 25%; notify jane.doe@example.com from 198.51.100.42."
        ),
    )
    assert not task1.done()  # Scheduled asynchronously without blocking caller
    await manager.flush()

    # Duplicate event_id must be ignored (idempotent extraction)
    dup = await manager.consolidate_turn(
        user_id="user-1",
        team_scope="payments-oncall",
        event_id="evt-001",
        raw_text="Remember that Payments team prefers canary rollbacks.",
    )
    assert dup == []

    # Corroborating turn consolidates/updates existing memory instead of duplicating
    updated = await manager.consolidate_turn(
        user_id="user-1",
        team_scope="payments-oncall",
        event_id="evt-002",
        raw_text=(
            "Remember Payments team prefers canary rollbacks over traffic drains "
            "when 5xx is under 25%."
        ),
    )
    assert len(updated) == 1
    assert updated[0].confidence > 0.90

    # Strict SQLite verification: zero raw PII persisted anywhere on disk
    conn = sqlite3.connect(db_file)
    all_contents = [row[0] for row in conn.execute("SELECT content FROM memories").fetchall()]
    conn.close()
    assert len(all_contents) == 1
    assert "jane.doe@example.com" not in all_contents[0]
    assert "198.51.100.42" not in all_contents[0]

    # Blended recall is strictly user-isolated
    recalled = manager.recall(user_id="user-1", query="Payments rollback preference")
    assert len(recalled) == 1
    assert "canary rollbacks" in recalled[0].content.lower()
    assert manager.recall(user_id="user-2", query="Payments rollback preference") == []

    # Programmatic deletion works for opt-out/privacy compliance
    deleted = manager.delete_user_memories("user-1")
    assert deleted == 1
    assert manager.recall(user_id="user-1", query="Payments rollback preference") == []
