"""Persistent SQLite vector knowledge base for synthetic SRE runbooks (Vertex AI Search swappable)."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from sentinelops.config.settings import get_settings

_RUNBOOKS_DIR = Path(__file__).parent / "fixtures" / "runbooks"
_VECTOR_DIM = 256
_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def compute_deterministic_embedding(text: str, dim: int = _VECTOR_DIM) -> list[float]:
    """Compute a normalized dense embedding vector using hashed unigrams & bigrams.

    Provides zero-network, deterministic semantic/lexical vector search locally
    while preserving a clean vector-storage contract identical to cloud embeddings.
    """
    tokens = _TOKEN_RE.findall(text.lower())
    vec = np.zeros(dim, dtype=np.float32)
    features = list(tokens) + [f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)]
    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign
    norm = float(np.linalg.norm(vec))
    if norm > 0.0:
        vec = vec / norm
    return vec.tolist()


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity in ``[0.0, 1.0]`` for two normalized vectors."""
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom == 0.0:
        return 0.0
    raw = float(np.dot(va, vb) / denom)
    return max(0.0, min(1.0, raw))


@dataclass(frozen=True)
class RunbookMatch:
    """Single runbook search hit returned from the persistent vector KB."""

    runbook_id: str
    title: str
    service: str
    score: float
    snippet: str
    recommended_steps: list[str]


class RunbookVectorStore:
    """Persistent SQLite vector store for incident runbooks and past postmortems."""

    def __init__(
        self,
        db_path: Path | None = None,
        runbooks_dir: Path | None = None,
    ) -> None:
        self.db_path = db_path or get_settings().runbook_db_path
        self.runbooks_dir = runbooks_dir or _RUNBOOKS_DIR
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
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runbooks (
                    runbook_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    service TEXT NOT NULL,
                    content TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    embedding_json TEXT NOT NULL
                )
                """
            )

    def _parse_runbook_md(self, path: Path) -> dict[str, object]:
        raw = path.read_text(encoding="utf-8")
        lines = raw.splitlines()
        title = next((line.lstrip("# ").strip() for line in lines if line.startswith("# ")), path.stem)
        rb_id_match = re.search(r"\*\*Runbook ID:\*\*\s*([A-Z0-9\-]+)", raw)
        svc_match = re.search(r"\*\*Service:\*\*\s*([a-z0-9\-]+)", raw)
        runbook_id = rb_id_match.group(1) if rb_id_match else path.stem.upper()
        service = svc_match.group(1) if svc_match else "all"
        steps = [
            re.sub(r"^\d+\.\s*", "", line.strip())
            for line in lines
            if re.match(r"^\d+\.\s+", line.strip())
        ]
        embedding = compute_deterministic_embedding(f"{title}\n{service}\n{raw}")
        return {
            "runbook_id": runbook_id,
            "title": title,
            "service": service,
            "content": raw,
            "steps_json": json.dumps(steps),
            "embedding_json": json.dumps(embedding),
        }

    def _seed_if_empty(self) -> None:
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM runbooks").fetchone()[0]
            if count > 0:
                return
            for md_file in sorted(self.runbooks_dir.glob("*.md")):
                parsed = self._parse_runbook_md(md_file)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO runbooks
                    (runbook_id, title, service, content, steps_json, embedding_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        parsed["runbook_id"],
                        parsed["title"],
                        parsed["service"],
                        parsed["content"],
                        parsed["steps_json"],
                        parsed["embedding_json"],
                    ),
                )

    def search(
        self,
        query: str,
        *,
        service_name: str | None = None,
        top_k: int = 3,
    ) -> list[RunbookMatch]:
        """Search runbooks by vector cosine similarity + lexical token overlap boost."""
        query_vec = compute_deterministic_embedding(f"{service_name or ''} {query}")
        query_tokens = set(_TOKEN_RE.findall(query.lower()))

        with self._connect() as conn:
            if service_name:
                rows = conn.execute(
                    "SELECT * FROM runbooks WHERE service = ? OR service = 'all'",
                    (service_name,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM runbooks").fetchall()

        scored: list[RunbookMatch] = []
        for row in rows:
            doc_vec = json.loads(row["embedding_json"])
            vec_score = cosine_similarity(query_vec, doc_vec)
            doc_tokens = set(_TOKEN_RE.findall(row["content"].lower()))
            overlap = (
                len(query_tokens & doc_tokens) / max(len(query_tokens), 1)
                if query_tokens
                else 0.0
            )
            service_bonus = 0.15 if (service_name and row["service"] == service_name) else 0.0
            combined = min(1.0, round(0.55 * vec_score + 0.35 * overlap + service_bonus, 4))
            if combined <= 0.05:
                continue
            snippet = row["content"].strip().splitlines()[0:6]
            scored.append(
                RunbookMatch(
                    runbook_id=row["runbook_id"],
                    title=row["title"],
                    service=row["service"],
                    score=combined,
                    snippet=" ".join(line.strip() for line in snippet if line.strip())[:320],
                    recommended_steps=json.loads(row["steps_json"]),
                )
            )

        scored.sort(key=lambda m: m.score, reverse=True)
        return scored[:top_k]
