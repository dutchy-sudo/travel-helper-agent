"""Secure secret retrieval helper.

Uses Google Cloud Secret Manager when USE_SECRET_MANAGER=true and falls back
cleanly to environment variables for local development and CI. Never hardcodes
credentials or API keys.
"""

from __future__ import annotations

import os


def get_secret(
    secret_name: str,
    *,
    env_fallback: str | None = None,
    project_id: str | None = None,
    version: str = "latest",
) -> str | None:
    """Retrieve a secret value from Secret Manager or environment fallback.

    Args:
        secret_name: Secret Manager secret ID (e.g. ``travel-helper-api-key``).
        env_fallback: Environment variable name to check locally or if disabled.
        project_id: Optional GCP project ID override.
        version: Secret version label, defaults to ``latest``.

    Returns:
        Secret string if configured, otherwise ``None``.
    """
    use_sm = os.getenv("USE_SECRET_MANAGER", "").strip().lower() in {"1", "true", "yes"}
    resolved_project = (project_id or os.getenv("GOOGLE_CLOUD_PROJECT", "")).strip()

    if use_sm and resolved_project:
        try:
            from google.cloud import secretmanager  # type: ignore[import-not-found]

            client = secretmanager.SecretManagerServiceClient()
            resource_name = (
                f"projects/{resolved_project}/secrets/{secret_name}/versions/{version}"
            )
            response = client.access_secret_version(request={"name": resource_name})
            return response.payload.data.decode("UTF-8")
        except Exception:
            # Fall back cleanly to env var only when explicitly available.
            pass

    if env_fallback:
        value = os.getenv(env_fallback, "").strip()
        return value or None
    return None
