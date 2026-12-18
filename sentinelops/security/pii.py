"""Active pre-persistence PII scrubbing for logs, tool outputs, and memory pipelines."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from sentinelops.config.settings import SentinelOpsSettings, get_settings

# Ordered from most specific (tokens/cards/SSNs) to general (emails/IPs/phones)
_PII_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "bearer_token",
        re.compile(
            r"\b(?:Bearer\s+)?(?:sk_test_|sk_live_|tok_synthetic_|tok_|ghp_|AIza)[A-Za-z0-9_\-]{6,}\b"
        ),
        "[REDACTED_TOKEN]",
    ),
    (
        "auth_header_token",
        re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[A-Za-z0-9._\-]+"),
        r"\1[REDACTED_TOKEN]",
    ),
    (
        "ssn",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
        "[REDACTED_SSN]",
    ),
    (
        "credit_card",
        re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
        "[REDACTED_CARD]",
    ),
    (
        "email",
        re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    (
        "ipv4",
        re.compile(
            r"\b(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)\b"
        ),
        "[REDACTED_IP]",
    ),
    (
        "phone",
        re.compile(r"(?<!\w)(?:\+1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}\b"),
        "[REDACTED_PHONE]",
    ),
]


@dataclass
class RedactionResult:
    """Result returned by PII redaction with redacted text and finding counts."""

    text: str
    redactions: int = 0
    categories: dict[str, int] = field(default_factory=dict)


class PIIScrubber:
    """Redacts sensitive PII prior to logging, tool return, or memory persistence.

    Uses deterministic regex patterns as a zero-latency baseline and optionally
    layers Google Cloud Sensitive Data Protection (Cloud DLP) when enabled.
    """

    def __init__(
        self,
        *,
        enable_cloud_dlp: bool = False,
        gcp_project_id: str | None = None,
        dlp_client: Any | None = None,
    ) -> None:
        self._enable_cloud_dlp = enable_cloud_dlp and bool(gcp_project_id)
        self._gcp_project_id = gcp_project_id
        self._dlp_client = dlp_client

    def _get_dlp_client(self) -> Any:
        if self._dlp_client is None:
            from google.cloud import dlp_v2  # Lazy import for GCP environments

            self._dlp_client = dlp_v2.DlpServiceClient()
        return self._dlp_client

    def _scrub_with_cloud_dlp(self, text: str) -> str:
        """Optionally run Google Cloud Sensitive Data Protection de-identification."""
        if not self._enable_cloud_dlp or not text:
            return text
        client = self._get_dlp_client()
        parent = f"projects/{self._gcp_project_id}/locations/global"
        inspect_config = {
            "info_types": [
                {"name": "EMAIL_ADDRESS"},
                {"name": "IP_ADDRESS"},
                {"name": "PHONE_NUMBER"},
                {"name": "US_SOCIAL_SECURITY_NUMBER"},
                {"name": "CREDIT_CARD_NUMBER"},
                {"name": "AUTH_TOKEN"},
            ]
        }
        deidentify_config = {
            "info_type_transformations": {
                "transformations": [
                    {
                        "primitive_transformation": {
                            "replace_with_info_type_config": {}
                        }
                    }
                ]
            }
        }
        response = client.deidentify_content(
            request={
                "parent": parent,
                "inspect_config": inspect_config,
                "deidentify_config": deidentify_config,
                "item": {"value": text},
            }
        )
        return str(response.item.value)

    def scrub_text(self, text: str) -> RedactionResult:
        """Scrub PII from a single string and return redacted text + counts."""
        if not text:
            return RedactionResult(text=text, redactions=0)

        working = self._scrub_with_cloud_dlp(text)
        total = 0
        categories: dict[str, int] = {}

        for category, pattern, replacement in _PII_PATTERNS:
            working, count = pattern.subn(replacement, working)
            if count > 0:
                total += count
                categories[category] = categories.get(category, 0) + count

        if working != text and total == 0:
            # Cloud DLP performed redactions before regex pass
            total = 1
            categories["cloud_dlp"] = 1

        return RedactionResult(text=working, redactions=total, categories=categories)

    def scrub_value(self, value: Any) -> tuple[Any, int]:
        """Recursively scrub PII from strings, dicts, lists, and tuples."""
        if isinstance(value, str):
            res = self.scrub_text(value)
            return res.text, res.redactions
        if isinstance(value, dict):
            scrubbed: dict[Any, Any] = {}
            total = 0
            for k, v in value.items():
                new_v, count = self.scrub_value(v)
                scrubbed[k] = new_v
                total += count
            return scrubbed, total
        if isinstance(value, list):
            items: list[Any] = []
            total = 0
            for item in value:
                new_item, count = self.scrub_value(item)
                items.append(new_item)
                total += count
            return items, total
        if isinstance(value, tuple):
            items_t: list[Any] = []
            total = 0
            for item in value:
                new_item, count = self.scrub_value(item)
                items_t.append(new_item)
                total += count
            return tuple(items_t), total
        return value, 0


_DEFAULT_SCRUBBER: PIIScrubber | None = None


def get_pii_scrubber(settings: SentinelOpsSettings | None = None) -> PIIScrubber:
    """Return a configured PIIScrubber (cached singleton for default settings)."""
    global _DEFAULT_SCRUBBER
    if settings is not None:
        return PIIScrubber(
            enable_cloud_dlp=settings.enable_cloud_dlp,
            gcp_project_id=settings.gcp_project_id,
        )
    if _DEFAULT_SCRUBBER is None:
        cfg = get_settings()
        _DEFAULT_SCRUBBER = PIIScrubber(
            enable_cloud_dlp=cfg.enable_cloud_dlp,
            gcp_project_id=cfg.gcp_project_id,
        )
    return _DEFAULT_SCRUBBER
