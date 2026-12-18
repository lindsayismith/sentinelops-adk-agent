"""SentinelOps — Synthetic multi-agent SRE Incident Triage & Safe Remediation Copilot."""

from sentinelops.agent import app, build_sentinelops_app, create_persistent_runner, root_agent

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "app",
    "build_sentinelops_app",
    "create_persistent_runner",
    "root_agent",
]
