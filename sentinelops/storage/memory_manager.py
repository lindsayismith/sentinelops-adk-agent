"""Persistent SQLite long-term memory store with non-blocking async extraction & consolidation."""

from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sentinelops.config.settings import get_settings
from sentinelops.observability.logging import get_logger, log_structured_event
from sentinelops.observability.tracing import start_agent_span
from sentinelops.security.pii import PIIScrubber, get_pii_scrubber
from sentinelops.storage.runbook_store import (
    compute_deterministic_embedding,
    cosine_similarity,
)

_LOGGER = get_logger("sentinelops.memory")

_PREFERENCE_CUES = re.compile(
    r"(?i)\b(remember|prefer|prefers|always|never|policy|escalat|oncall|team|rollback|drain)\b"
)


@dataclass(frozen=True)
class MemoryRecord:
    """Distilled, PII-redacted long-term operational memory record."""

    memory_id: str
    user_id: str
    team_scope: str
    content: str
    source_type: str
    confidence: float
    importance: float
    updated_at: str
    score: float = 0.0


class AsyncMemoryManager:
    """Manages cross-session operational memories via non-blocking background consolidation.

    Design guarantees:
    - Active pre-persistence PII scrubbing before extraction or SQLite storage.
    - Deduplication of processed ``event_id``s so turns are never extracted twice.
    - Consolidation merges near-duplicate memories and boosts confidence on corroboration.
    - Blended 3-dimension retrieval: ``0.60 * relevance + 0.25 * recency + 0.15 * importance``.
    - Non-blocking ``schedule_consolidation()`` runs via ``asyncio.create_task()`` off the hot path.
    """

    def __init__(
        self,
        db_path: Path | None = None,
        scrubber: PIIScrubber | None = None,
    ) -> None:
        self.db_path = db_path or get_settings().memory_db_path
        self._scrubber = scrubber or get_pii_scrubber()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._pending_tasks: set[asyncio.Task[Any]] = set()
        self._init_schema()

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
                CREATE TABLE IF NOT EXISTS memories (
                    memory_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    team_scope TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding_json TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    importance REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS processed_events (
                    event_id TEXT PRIMARY KEY,
                    processed_at TEXT NOT NULL
                );
                """
            )

    def _extract_candidates(self, scrubbed_text: str) -> list[tuple[str, float, float]]:
        """Extract durable operational preferences/quirks from scrubbed dialogue text.

        Returns tuples of ``(fact_content, importance, base_confidence)``.
        """
        sentences = [
            s.strip(" .;\n\t")
            for s in re.split(r"(?<=[.!?])\s+|\n+", scrubbed_text)
            if len(s.strip()) >= 15
        ]
        extracted: list[tuple[str, float, float]] = []
        for sent in sentences:
            if not _PREFERENCE_CUES.search(sent):
                continue
            cleaned = re.sub(r"(?i)^remember\s+(that\s+)?", "", sent).strip()
            if len(cleaned) < 12:
                continue
            is_explicit = bool(re.match(r"(?i)^remember\b", sent))
            importance = 0.85 if is_explicit else 0.70
            confidence = 0.90 if is_explicit else 0.75
            extracted.append((cleaned, importance, confidence))
        return extracted

    async def consolidate_turn(
        self,
        *,
        user_id: str,
        raw_text: str,
        event_id: str,
        team_scope: str = "general-sre",
        source_type: str = "explicit_user_input",
    ) -> list[MemoryRecord]:
        """Run the 4-stage ETL (Ingest -> PII Scrub & Extract -> Consolidate -> Store)."""
        with start_agent_span(
            "memory.consolidate",
            attributes={"memory.user_id": user_id, "memory.event_id": event_id},
        ):
            return await asyncio.to_thread(
                self._consolidate_sync,
                user_id=user_id,
                raw_text=raw_text,
                event_id=event_id,
                team_scope=team_scope,
                source_type=source_type,
            )

    def _consolidate_sync(
        self,
        *,
        user_id: str,
        raw_text: str,
        event_id: str,
        team_scope: str,
        source_type: str,
    ) -> list[MemoryRecord]:
        with self._connect() as conn:
            already = conn.execute(
                "SELECT 1 FROM processed_events WHERE event_id = ?", (event_id,)
            ).fetchone()
            if already:
                return []

            # Mandatory pre-persistence PII redaction before extraction or DB write
            redacted = self._scrubber.scrub_text(raw_text)
            candidates = self._extract_candidates(redacted.text)
            now = datetime.now(UTC).isoformat()
            written: list[MemoryRecord] = []

            existing_rows = conn.execute(
                "SELECT * FROM memories WHERE user_id = ? AND team_scope = ?",
                (user_id, team_scope),
            ).fetchall()

            for fact, importance, base_conf in candidates:
                fact_vec = compute_deterministic_embedding(fact)
                merged_row = None
                best_sim = 0.0
                for row in existing_rows:
                    sim = cosine_similarity(fact_vec, json.loads(row["embedding_json"]))
                    if sim > best_sim:
                        best_sim = sim
                        merged_row = row

                if merged_row is not None and best_sim >= 0.78:
                    # UPDATE / corroborate existing memory rather than duplicating
                    new_conf = min(0.99, round(max(float(merged_row["confidence"]), base_conf) + 0.05, 3))
                    new_imp = max(float(merged_row["importance"]), importance)
                    conn.execute(
                        """
                        UPDATE memories
                        SET content = ?, embedding_json = ?, confidence = ?, importance = ?, updated_at = ?
                        WHERE memory_id = ?
                        """,
                        (fact, json.dumps(fact_vec), new_conf, new_imp, now, merged_row["memory_id"]),
                    )
                    written.append(
                        MemoryRecord(
                            memory_id=merged_row["memory_id"],
                            user_id=user_id,
                            team_scope=team_scope,
                            content=fact,
                            source_type=source_type,
                            confidence=new_conf,
                            importance=new_imp,
                            updated_at=now,
                        )
                    )
                else:
                    mem_id = f"MEM-{uuid.uuid4().hex[:8].upper()}"
                    conn.execute(
                        """
                        INSERT INTO memories
                        (memory_id, user_id, team_scope, content, embedding_json, source_type, confidence, importance, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            mem_id,
                            user_id,
                            team_scope,
                            fact,
                            json.dumps(fact_vec),
                            source_type,
                            base_conf,
                            importance,
                            now,
                            now,
                        ),
                    )
                    written.append(
                        MemoryRecord(
                            memory_id=mem_id,
                            user_id=user_id,
                            team_scope=team_scope,
                            content=fact,
                            source_type=source_type,
                            confidence=base_conf,
                            importance=importance,
                            updated_at=now,
                        )
                    )

            conn.execute(
                "INSERT INTO processed_events (event_id, processed_at) VALUES (?, ?)",
                (event_id, now),
            )

        log_structured_event(
            _LOGGER,
            event_type="memory_consolidate",
            message="Completed async memory extraction and consolidation",
            details={
                "event_id": event_id,
                "memories_written": len(written),
                "pii_redactions": redacted.redactions,
            },
        )
        return written

    def schedule_consolidation(
        self,
        *,
        user_id: str,
        raw_text: str,
        event_id: str,
        team_scope: str = "general-sre",
        source_type: str = "explicit_user_input",
    ) -> asyncio.Task[list[MemoryRecord]]:
        """Fire-and-forget async background memory consolidation (never blocks UI turns)."""
        task = asyncio.create_task(
            self.consolidate_turn(
                user_id=user_id,
                raw_text=raw_text,
                event_id=event_id,
                team_scope=team_scope,
                source_type=source_type,
            )
        )
        self._pending_tasks.add(task)
        task.add_done_callback(self._pending_tasks.discard)
        return task

    async def flush(self) -> None:
        """Await all pending background consolidation tasks (for tests and graceful shutdown)."""
        if self._pending_tasks:
            await asyncio.gather(*list(self._pending_tasks), return_exceptions=True)

    def recall(
        self,
        *,
        user_id: str,
        query: str,
        team_scope: str | None = None,
        top_k: int = 5,
    ) -> list[MemoryRecord]:
        """Retrieve user-isolated memories using blended Relevance + Recency + Importance scoring."""
        query_vec = compute_deterministic_embedding(query)
        now = datetime.now(UTC)

        with self._connect() as conn:
            if team_scope:
                rows = conn.execute(
                    "SELECT * FROM memories WHERE user_id = ? AND team_scope = ?",
                    (user_id, team_scope),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM memories WHERE user_id = ?",
                    (user_id,),
                ).fetchall()

        scored: list[MemoryRecord] = []
        for row in rows:
            relevance = cosine_similarity(query_vec, json.loads(row["embedding_json"]))
            updated_dt = datetime.fromisoformat(row["updated_at"])
            age_days = max(0.0, (now - updated_dt).total_seconds() / 86400.0)
            recency = 1.0 / (1.0 + 0.05 * age_days)
            importance = float(row["importance"])
            blended = round(0.60 * relevance + 0.25 * recency + 0.15 * importance, 4)
            scored.append(
                MemoryRecord(
                    memory_id=row["memory_id"],
                    user_id=row["user_id"],
                    team_scope=row["team_scope"],
                    content=row["content"],
                    source_type=row["source_type"],
                    confidence=float(row["confidence"]),
                    importance=importance,
                    updated_at=row["updated_at"],
                    score=blended,
                )
            )

        scored.sort(key=lambda r: r.score, reverse=True)
        return scored[:top_k]

    def delete_user_memories(self, user_id: str) -> int:
        """Programmatic user-data deletion API for privacy/opt-out compliance."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE user_id = ?", (user_id,))
            return cur.rowcount
