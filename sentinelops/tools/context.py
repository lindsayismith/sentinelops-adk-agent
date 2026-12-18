"""Tool runtime dependency container allowing deterministic test isolation."""

from __future__ import annotations

from dataclasses import dataclass

from sentinelops.config.secrets import SecretManagerProvider
from sentinelops.config.settings import SentinelOpsSettings, get_settings
from sentinelops.security.pii import PIIScrubber, get_pii_scrubber
from sentinelops.storage.memory_manager import AsyncMemoryManager
from sentinelops.storage.ops_db import SyntheticOpsStore
from sentinelops.storage.runbook_store import RunbookVectorStore


@dataclass
class ToolRuntime:
    """Shared stores and providers injected into SentinelOps tool functions."""

    ops_store: SyntheticOpsStore
    runbook_store: RunbookVectorStore
    memory_manager: AsyncMemoryManager
    scrubber: PIIScrubber
    secrets: SecretManagerProvider


_RUNTIME: ToolRuntime | None = None


def configure_tool_runtime(runtime: ToolRuntime) -> None:
    """Bind a custom ToolRuntime (used by app initialization and isolated unit tests)."""
    global _RUNTIME
    _RUNTIME = runtime


def get_tool_runtime(settings: SentinelOpsSettings | None = None) -> ToolRuntime:
    """Return the active ToolRuntime, creating default SQLite-backed stores lazily."""
    global _RUNTIME
    if _RUNTIME is None:
        cfg = settings or get_settings()
        scrubber = get_pii_scrubber(cfg)
        _RUNTIME = ToolRuntime(
            ops_store=SyntheticOpsStore(db_path=cfg.ops_db_path),
            runbook_store=RunbookVectorStore(db_path=cfg.runbook_db_path),
            memory_manager=AsyncMemoryManager(db_path=cfg.memory_db_path, scrubber=scrubber),
            scrubber=scrubber,
            secrets=SecretManagerProvider(settings=cfg),
        )
    return _RUNTIME


def reset_tool_runtime() -> None:
    """Reset the singleton runtime between tests."""
    global _RUNTIME
    _RUNTIME = None
