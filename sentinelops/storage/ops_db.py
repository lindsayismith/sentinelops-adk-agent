"""Persistent SQLite store for synthetic alerts, logs, release history, regions, and tickets."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sentinelops.config.settings import get_settings

_FIXTURES_PATH = Path(__file__).parent / "fixtures" / "synthetic_ops.json"


class SyntheticOpsStore:
    """SQLite-backed synthetic operational state store seeded deterministically from fixtures."""

    def __init__(self, db_path: Path | None = None, fixtures_path: Path | None = None) -> None:
        self.db_path = db_path or get_settings().ops_db_path
        self.fixtures_path = fixtures_path or _FIXTURES_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._seed_if_empty()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS services (
                    service_name TEXT PRIMARY KEY,
                    team_owner TEXT NOT NULL,
                    active_version TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS service_regions (
                    service_name TEXT NOT NULL,
                    region TEXT NOT NULL,
                    status TEXT NOT NULL,
                    traffic_pct INTEGER NOT NULL,
                    error_rate_pct REAL NOT NULL,
                    p99_latency_ms INTEGER NOT NULL,
                    PRIMARY KEY (service_name, region)
                );
                CREATE TABLE IF NOT EXISTS releases (
                    service_name TEXT NOT NULL,
                    version TEXT NOT NULL,
                    deployed_at TEXT NOT NULL,
                    commit_sha TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    rollback_eligible INTEGER NOT NULL,
                    PRIMARY KEY (service_name, version)
                );
                CREATE TABLE IF NOT EXISTS alerts (
                    alert_id TEXT PRIMARY KEY,
                    service_name TEXT NOT NULL,
                    region TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    status TEXT NOT NULL,
                    title TEXT NOT NULL,
                    triggered_at TEXT NOT NULL,
                    release_version TEXT NOT NULL,
                    metrics_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS error_logs (
                    log_id TEXT PRIMARY KEY,
                    service_name TEXT NOT NULL,
                    release_version TEXT NOT NULL,
                    region TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS incident_tickets (
                    ticket_id TEXT PRIMARY KEY,
                    alert_id TEXT UNIQUE NOT NULL,
                    service_name TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    title TEXT NOT NULL,
                    root_cause_summary TEXT NOT NULL,
                    recommended_action TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS remediation_audit (
                    audit_id TEXT PRIMARY KEY,
                    action_type TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    confirmed_by TEXT NOT NULL,
                    executed_at TEXT NOT NULL
                );
                """
            )

    def _seed_if_empty(self) -> None:
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM services").fetchone()[0]
            if count > 0:
                return
            data = json.loads(self.fixtures_path.read_text(encoding="utf-8"))
            for svc in data["services"]:
                conn.execute(
                    "INSERT INTO services (service_name, team_owner, active_version) VALUES (?, ?, ?)",
                    (svc["service_name"], svc["team_owner"], svc["active_version"]),
                )
                for reg in svc["regions"]:
                    conn.execute(
                        """
                        INSERT INTO service_regions
                        (service_name, region, status, traffic_pct, error_rate_pct, p99_latency_ms)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            svc["service_name"],
                            reg["region"],
                            reg["status"],
                            reg["traffic_pct"],
                            reg["error_rate_pct"],
                            reg["p99_latency_ms"],
                        ),
                    )
                for rel in svc["releases"]:
                    conn.execute(
                        """
                        INSERT INTO releases
                        (service_name, version, deployed_at, commit_sha, summary, rollback_eligible)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            svc["service_name"],
                            rel["version"],
                            rel["deployed_at"],
                            rel["commit_sha"],
                            rel["summary"],
                            1 if rel["rollback_eligible"] else 0,
                        ),
                    )
            for alert in data["alerts"]:
                conn.execute(
                    """
                    INSERT INTO alerts
                    (alert_id, service_name, region, severity, status, title, triggered_at, release_version, metrics_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        alert["alert_id"],
                        alert["service_name"],
                        alert["region"],
                        alert["severity"],
                        alert["status"],
                        alert["title"],
                        alert["triggered_at"],
                        alert["release_version"],
                        json.dumps(alert["metrics"]),
                    ),
                )
            for entry in data["error_logs"]:
                conn.execute(
                    """
                    INSERT INTO error_logs
                    (log_id, service_name, release_version, region, timestamp, level, message)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry["log_id"],
                        entry["service_name"],
                        entry["release_version"],
                        entry["region"],
                        entry["timestamp"],
                        entry["level"],
                        entry["message"],
                    ),
                )

    def list_known_services(self) -> list[str]:
        """Return sorted list of synthetic services registered in the DB."""
        with self._connect() as conn:
            rows = conn.execute("SELECT service_name FROM services ORDER BY service_name").fetchall()
            return [row["service_name"] for row in rows]

    def get_service(self, service_name: str) -> dict[str, Any] | None:
        """Return current service state record or None if unknown."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT service_name, team_owner, active_version FROM services WHERE service_name = ?",
                (service_name,),
            ).fetchone()
            return dict(row) if row else None

    def list_open_alerts(
        self,
        *,
        service_name: str | None = None,
        severity: str | None = None,
    ) -> list[dict[str, Any]]:
        """List currently open alerts with optional service and severity filters."""
        clauses = ["status = 'open'"]
        params: list[Any] = []
        if service_name:
            clauses.append("service_name = ?")
            params.append(service_name)
        if severity:
            clauses.append("severity = ?")
            params.append(severity)
        query = f"SELECT * FROM alerts WHERE {' AND '.join(clauses)} ORDER BY triggered_at DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._hydrate_alert(row) for row in rows]

    def get_alert(self, alert_id: str) -> dict[str, Any] | None:
        """Fetch a single alert by exact alert_id."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM alerts WHERE alert_id = ?", (alert_id,)).fetchone()
            return self._hydrate_alert(row) if row else None

    @staticmethod
    def _hydrate_alert(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["metrics"] = json.loads(item.pop("metrics_json"))
        return item

    def query_error_logs(
        self,
        service_name: str,
        *,
        release_version: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Query error logs for a service (raw synthetic rows; callers must scrub PII)."""
        clauses = ["service_name = ?"]
        params: list[Any] = [service_name]
        if release_version:
            clauses.append("release_version = ?")
            params.append(release_version)
        params.append(limit)
        query = (
            f"SELECT * FROM error_logs WHERE {' AND '.join(clauses)} "
            "ORDER BY timestamp DESC LIMIT ?"
        )
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]

    def get_release_history(self, service_name: str, *, limit: int = 5) -> list[dict[str, Any]]:
        """Fetch recent deployment releases ordered newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT service_name, version, deployed_at, commit_sha, summary, rollback_eligible
                FROM releases
                WHERE service_name = ?
                ORDER BY deployed_at DESC
                LIMIT ?
                """,
                (service_name, limit),
            ).fetchall()
            result = []
            for row in rows:
                d = dict(row)
                d["rollback_eligible"] = bool(d["rollback_eligible"])
                result.append(d)
            return result

    def get_service_regions(self, service_name: str) -> list[dict[str, Any]]:
        """Return regional traffic and health telemetry for a service."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM service_regions WHERE service_name = ? ORDER BY region",
                (service_name,),
            ).fetchall()
            return [dict(row) for row in rows]

    def create_incident_ticket(
        self,
        *,
        alert_id: str,
        service_name: str,
        severity: str,
        title: str,
        root_cause_summary: str,
        recommended_action: str,
    ) -> tuple[dict[str, Any], bool]:
        """Idempotently create an incident ticket keyed by ``alert_id``.

        Returns ``(ticket_dict, deduplicated_bool)``.
        """
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM incident_tickets WHERE alert_id = ?",
                (alert_id,),
            ).fetchone()
            if existing:
                return dict(existing), True

            ticket_id = f"INC-{uuid.uuid4().hex[:8].upper()}"
            created_at = datetime.now(UTC).isoformat()
            conn.execute(
                """
                INSERT INTO incident_tickets
                (ticket_id, alert_id, service_name, severity, title, root_cause_summary, recommended_action, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ticket_id,
                    alert_id,
                    service_name,
                    severity,
                    title,
                    root_cause_summary,
                    recommended_action,
                    created_at,
                ),
            )
            row = conn.execute(
                "SELECT * FROM incident_tickets WHERE ticket_id = ?", (ticket_id,)
            ).fetchone()
            return dict(row), False

    def apply_release_rollback(
        self,
        *,
        service_name: str,
        target_version: str,
        reason: str,
        confirmed_by: str,
    ) -> dict[str, Any]:
        """Mutate active release to ``target_version``, record audit trail, and mitigate open alerts."""
        with self._connect() as conn:
            svc = conn.execute(
                "SELECT active_version FROM services WHERE service_name = ?",
                (service_name,),
            ).fetchone()
            if svc is None:
                raise ValueError(f"Unknown service: {service_name}")
            previous_version = svc["active_version"]

            conn.execute(
                "UPDATE services SET active_version = ? WHERE service_name = ?",
                (target_version, service_name),
            )
            conn.execute(
                "UPDATE releases SET rollback_eligible = 1 WHERE service_name = ? AND version = ?",
                (service_name, previous_version),
            )
            conn.execute(
                "UPDATE releases SET rollback_eligible = 0 WHERE service_name = ? AND version = ?",
                (service_name, target_version),
            )
            conn.execute(
                "UPDATE alerts SET status = 'mitigated' WHERE service_name = ? AND status = 'open'",
                (service_name,),
            )
            executed_at = datetime.now(UTC).isoformat()
            audit_id = f"AUD-{uuid.uuid4().hex[:8].upper()}"
            conn.execute(
                """
                INSERT INTO remediation_audit
                (audit_id, action_type, service_name, details_json, confirmed_by, executed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    "release_rollback",
                    service_name,
                    json.dumps(
                        {
                            "previous_version": previous_version,
                            "target_version": target_version,
                            "reason": reason,
                        }
                    ),
                    confirmed_by,
                    executed_at,
                ),
            )
            return {
                "audit_id": audit_id,
                "service_name": service_name,
                "previous_version": previous_version,
                "active_version": target_version,
                "confirmed_by": confirmed_by,
                "executed_at": executed_at,
            }

    def apply_regional_drain(
        self,
        *,
        service_name: str,
        source_region: str,
        failover_region: str,
        reason: str,
        confirmed_by: str,
    ) -> dict[str, Any]:
        """Shift traffic out of ``source_region`` to ``failover_region`` and record audit trail."""
        with self._connect() as conn:
            src = conn.execute(
                "SELECT traffic_pct FROM service_regions WHERE service_name = ? AND region = ?",
                (service_name, source_region),
            ).fetchone()
            dst = conn.execute(
                "SELECT traffic_pct FROM service_regions WHERE service_name = ? AND region = ?",
                (service_name, failover_region),
            ).fetchone()
            if src is None or dst is None:
                raise ValueError("Invalid source or failover region")

            shifted_pct = int(src["traffic_pct"])
            new_dst_pct = int(dst["traffic_pct"]) + shifted_pct
            conn.execute(
                """
                UPDATE service_regions
                SET status = 'drained', traffic_pct = 0
                WHERE service_name = ? AND region = ?
                """,
                (service_name, source_region),
            )
            conn.execute(
                """
                UPDATE service_regions
                SET traffic_pct = ?
                WHERE service_name = ? AND region = ?
                """,
                (new_dst_pct, service_name, failover_region),
            )
            conn.execute(
                """
                UPDATE alerts SET status = 'mitigated'
                WHERE service_name = ? AND region = ? AND status = 'open'
                """,
                (service_name, source_region),
            )
            executed_at = datetime.now(UTC).isoformat()
            audit_id = f"AUD-{uuid.uuid4().hex[:8].upper()}"
            conn.execute(
                """
                INSERT INTO remediation_audit
                (audit_id, action_type, service_name, details_json, confirmed_by, executed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    audit_id,
                    "regional_traffic_drain",
                    service_name,
                    json.dumps(
                        {
                            "source_region": source_region,
                            "failover_region": failover_region,
                            "shifted_traffic_pct": shifted_pct,
                            "reason": reason,
                        }
                    ),
                    confirmed_by,
                    executed_at,
                ),
            )
            return {
                "audit_id": audit_id,
                "service_name": service_name,
                "drained_region": source_region,
                "failover_region": failover_region,
                "shifted_traffic_pct": shifted_pct,
                "confirmed_by": confirmed_by,
                "executed_at": executed_at,
            }
