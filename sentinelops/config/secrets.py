"""Secure secret resolution via Google Cloud Secret Manager with local env/ADC fallback."""

from __future__ import annotations

import os
from typing import Any

from sentinelops.config.settings import SentinelOpsSettings, get_settings


class SecretNotFoundError(RuntimeError):
    """Raised when a required secret cannot be resolved from Secret Manager or env."""


class SecretManagerProvider:
    """Resolves runtime secrets without hardcoding credentials in source code.

    Resolution order:
    1. Google Cloud Secret Manager (when `use_secret_manager=True` and `gcp_project_id` is set).
    2. Environment variable fallback (for local development and CI tests).
    """

    def __init__(
        self,
        settings: SentinelOpsSettings | None = None,
        client: Any | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._client = client
        self._cache: dict[str, str] = {}

    def _get_gcp_client(self) -> Any:
        if self._client is None:
            from google.cloud import secretmanager  # Lazy import keeps local dev fast

            self._client = secretmanager.SecretManagerServiceClient()
        return self._client

    def get_secret(
        self,
        secret_name: str,
        *,
        env_var: str | None = None,
        version: str = "latest",
        required: bool = False,
        default: str | None = None,
    ) -> str | None:
        """Fetch a secret from GCP Secret Manager or fallback environment variable.

        Args:
            secret_name: Secret ID inside Google Cloud Secret Manager.
            env_var: Local environment variable name (defaults to upper-cased secret_name).
            version: Secret Manager version label (default: ``"latest"``).
            required: If True, raises ``SecretNotFoundError`` when unresolved.
            default: Non-sensitive fallback value when not required and unresolved.

        Returns:
            The resolved secret string, or ``default`` if optional and unset.
        """
        cache_key = f"{secret_name}:{version}"
        if cache_key in self._cache:
            return self._cache[cache_key]

        if self._settings.use_secret_manager and self._settings.gcp_project_id:
            resource_name = (
                f"projects/{self._settings.gcp_project_id}"
                f"/secrets/{secret_name}/versions/{version}"
            )
            client = self._get_gcp_client()
            response = client.access_secret_version(request={"name": resource_name})
            value = response.payload.data.decode("utf-8").strip()
            if value:
                self._cache[cache_key] = value
                return value

        env_key = env_var or secret_name.upper().replace("-", "_")
        env_value = os.environ.get(env_key, "").strip()
        if env_value:
            self._cache[cache_key] = env_value
            return env_value

        if required:
            raise SecretNotFoundError(
                f"Required secret '{secret_name}' not found in Secret Manager "
                f"(enabled={self._settings.use_secret_manager}) or env var '{env_key}'."
            )
        return default

    def clear_cache(self) -> None:
        """Evict cached secret values (useful for key rotation and unit tests)."""
        self._cache.clear()
