"""Declarative Zero-Trust tool policy engine and context hygiene helper.

Loads rules from ``data/policies.yaml`` to enforce environment allowlists,
block prohibited tools, and require human confirmation for excursion bookings.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

POLICY_FILE = Path(__file__).resolve().parent.parent / "data" / "policies.yaml"
_PLACEHOLDER_RE = re.compile(r"\[\[([A-Z0-9_]+)\]\]")
_ALLOWED_CONTEXT_ENV_KEYS = frozenset(
    {
        "ENVIRONMENT",
        "GOOGLE_CLOUD_LOCATION",
        "GEMINI_FAST_MODEL",
        "GEMINI_SYNTHESIS_MODEL",
    }
)


@dataclass(frozen=True)
class PolicyDecision:
    """Result of evaluating a tool call against ``data/policies.yaml``."""

    allowed: bool
    requires_human_confirmation: bool
    reason: str
    environment: str
    tool_name: str


def load_policy_document(policy_path: Path | None = None) -> dict[str, Any]:
    """Load and return the parsed YAML tool policy document."""
    path = policy_path or POLICY_FILE
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError("Policy YAML root must be a mapping.")
    return data


def evaluate_tool_policy(
    tool_name: str,
    *,
    environment: str | None = None,
    role: str = "traveler",
    human_confirmed: bool = False,
    policy_path: Path | None = None,
) -> PolicyDecision:
    """Evaluate whether a tool call is allowed, denied, or requires confirmation.

    Args:
        tool_name: Exact name of the tool being invoked.
        environment: Target environment (``local`` or ``production``).
        role: Caller role (``traveler`` or ``guest``).
        human_confirmed: Whether the user explicitly confirmed a high-stakes action.
        policy_path: Optional override path to a policy YAML file.

    Returns:
        Structured :class:`PolicyDecision`.
    """
    env_name = (environment or os.getenv("ENVIRONMENT", "local")).strip().lower()
    doc = load_policy_document(policy_path)
    envs = doc.get("environments", {})
    env_rules = envs.get(env_name) or envs.get("local") or {}
    roles = doc.get("roles", {})
    role_rules = roles.get(role) or roles.get("guest") or {}

    denied_tools = set(env_rules.get("denied_tools", []))
    allowed_tools = set(env_rules.get("allowed_tools", []))
    hitl_tools = set(env_rules.get("human_confirmation_required", []))

    if tool_name in denied_tools:
        return PolicyDecision(
            allowed=False,
            requires_human_confirmation=False,
            reason=f"Tool '{tool_name}' is explicitly denied in environment '{env_name}'.",
            environment=env_name,
            tool_name=tool_name,
        )

    if tool_name not in allowed_tools:
        return PolicyDecision(
            allowed=False,
            requires_human_confirmation=False,
            reason=(
                f"Tool '{tool_name}' is not in the allowlist for environment '{env_name}' "
                "(default deny)."
            ),
            environment=env_name,
            tool_name=tool_name,
        )

    if tool_name in hitl_tools:
        if not role_rules.get("can_book_excursions", False):
            return PolicyDecision(
                allowed=False,
                requires_human_confirmation=True,
                reason=f"Role '{role}' is not permitted to execute booking tool '{tool_name}'.",
                environment=env_name,
                tool_name=tool_name,
            )
        if not human_confirmed:
            return PolicyDecision(
                allowed=False,
                requires_human_confirmation=True,
                reason=(
                    f"Human confirmation is required before executing high-stakes tool "
                    f"'{tool_name}'. Present summary details and ask the user to confirm."
                ),
                environment=env_name,
                tool_name=tool_name,
            )

    return PolicyDecision(
        allowed=True,
        requires_human_confirmation=tool_name in hitl_tools,
        reason=f"Tool '{tool_name}' permitted in '{env_name}' for role '{role}'.",
        environment=env_name,
        tool_name=tool_name,
    )


def resolve_context(text: str, override_state: dict[str, str] | None = None) -> str:
    """Resolve ``[[VARIABLE_NAME]]`` placeholders from safe state or allowlisted env vars.

    Unresolved placeholders are left intact, and non-allowlisted environment
    variables are never exposed.
    """
    if not text:
        return ""
    state = override_state or {}

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in state:
            return str(state[key])
        if key in _ALLOWED_CONTEXT_ENV_KEYS and key in os.environ:
            return os.environ[key]
        return match.group(0)

    return _PLACEHOLDER_RE.sub(_replace, text)
