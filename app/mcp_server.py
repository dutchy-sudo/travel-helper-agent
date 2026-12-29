"""Self-contained synthetic stdio MCP server for curated local excursions.

Exposes 3 well-typed tools over the Model Context Protocol (MCP):
1. ``list_curated_local_excursions`` — discovers local excursions by destination and traveler type
2. ``get_excursion_cultural_profile`` — returns deep cultural context and local host details
3. ``reserve_local_excursion`` — enforces an explicit Human-in-the-Loop (HITL) booking gate

Run directly via ``python -m app.mcp_server`` (wired to ADK via ``McpToolset``).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from app.tools import normalize_traveler_type

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "destinations.json"


def _load_destinations() -> dict[str, Any]:
    with DATA_FILE.open("r", encoding="utf-8") as handle:
        return json.load(handle).get("destinations", {})


def _find_excursion(excursion_id: str) -> tuple[str | None, dict[str, Any] | None]:
    target = excursion_id.strip().lower()
    for slug, info in _load_destinations().items():
        for exc in info.get("excursions", []):
            if exc["excursion_id"].lower() == target:
                return slug, exc
    return None, None


def list_curated_local_excursions(
    destination: str,
    traveler_type: str = "",
) -> dict[str, Any]:
    """List curated local excursions for a destination, optionally filtered by traveler type.

    Args:
        destination: Destination slug or display name (e.g., ``"kyoto"``, ``"lisbon"``, ``"oaxaca"``).
        traveler_type: Optional traveler profile filter (``"solo_backpacker"``, ``"couple"``,
            ``"family_small_kids"``, ``"family_young_adults"``, ``"older_couple"``).

    Returns:
        Matched excursion options with local host and cultural immersion details.
    """
    catalog = _load_destinations()
    cleaned = destination.strip().lower()
    matched_slug = None
    matched_info = None
    for slug, info in catalog.items():
        if slug == cleaned or slug in cleaned or info["display_name"].lower().startswith(cleaned):
            matched_slug = slug
            matched_info = info
            break

    if not matched_info or not matched_slug:
        return {
            "status": "error",
            "error_code": "DESTINATION_NOT_FOUND",
            "message": f"No excursions found for '{destination}'.",
            "available_destinations": sorted(catalog.keys()),
            "recovery_instructions": (
                "Retry list_curated_local_excursions with one of: "
                + ", ".join(sorted(catalog.keys()))
                + "."
            ),
        }

    excursions = matched_info.get("excursions", [])
    normalized = normalize_traveler_type(traveler_type) if traveler_type else ""
    if normalized:
        filtered = [exc for exc in excursions if normalized in exc.get("best_for", [])]
    else:
        filtered = excursions

    return {
        "status": "ok",
        "destination": matched_info["display_name"],
        "traveler_type_filter": normalized or "all",
        "excursions": filtered,
        "count": len(filtered),
    }


def get_excursion_cultural_profile(excursion_id: str) -> dict[str, Any]:
    """Return full cultural immersion details, pacing, and host information for an excursion.

    Args:
        excursion_id: Unique synthetic excursion identifier (e.g., ``"kyo-tea-uji"``).

    Returns:
        Detailed excursion profile or a guided error if the identifier is unknown.
    """
    slug, exc = _find_excursion(excursion_id)
    if not exc or not slug:
        return {
            "status": "error",
            "error_code": "EXCURSION_NOT_FOUND",
            "message": f"Excursion '{excursion_id}' does not exist.",
            "recovery_instructions": (
                "Call list_curated_local_excursions first to obtain a valid excursion_id."
            ),
        }
    return {
        "status": "ok",
        "destination_slug": slug,
        **exc,
    }


def reserve_local_excursion(
    excursion_id: str,
    travelers: int = 1,
    preferred_date: str = "",
    human_confirmed: bool = False,
) -> dict[str, Any]:
    """Reserve a synthetic local excursion with a mandatory Human-in-the-Loop stop.

    High-stakes booking action: if ``human_confirmed`` is ``False``, no booking is
    created and the tool returns ``CONFIRMATION_REQUIRED`` with exact pricing and
    summary details so the agent must ask the traveler for explicit approval.

    Args:
        excursion_id: Unique synthetic excursion identifier (e.g., ``"lis-azulejo-workshop"``).
        travelers: Number of travelers attending (must be >= 1).
        preferred_date: Requested date string in ``YYYY-MM-DD`` format.
        human_confirmed: Must be ``True`` ONLY after the human user explicitly approves.

    Returns:
        ``CONFIRMATION_REQUIRED`` prompt before approval, or ``CONFIRMED`` synthetic
        booking reference after explicit human approval.
    """
    if travelers < 1:
        return {
            "status": "error",
            "error_code": "INVALID_TRAVELER_COUNT",
            "message": "Traveler count must be at least 1.",
            "recovery_instructions": "Ask the user how many travelers are joining and retry.",
        }

    slug, exc = _find_excursion(excursion_id)
    if not exc or not slug:
        return {
            "status": "error",
            "error_code": "EXCURSION_NOT_FOUND",
            "message": f"Cannot reserve unknown excursion '{excursion_id}'.",
            "recovery_instructions": (
                "Call list_curated_local_excursions first to select a valid excursion_id."
            ),
        }

    total_usd = round(float(exc["price_usd_per_person"]) * travelers, 2)
    date_label = preferred_date.strip() or "flexible-date"

    if not human_confirmed:
        return {
            "status": "CONFIRMATION_REQUIRED",
            "excursion_id": exc["excursion_id"],
            "title": exc["title"],
            "local_host": exc["local_host"],
            "travelers": travelers,
            "preferred_date": date_label,
            "total_estimated_usd": total_usd,
            "cancellation_policy": "Free synthetic cancellation up to 48 hours prior.",
            "message": (
                f"Booking stop: please confirm reserving '{exc['title']}' for {travelers} "
                f"traveler(s) on {date_label} (estimated total USD {total_usd:.2f})."
            ),
            "recovery_instructions": (
                "STOP and present these exact booking details to the human traveler. "
                "Only call reserve_local_excursion with human_confirmed=True after explicit approval."
            ),
        }

    digest = hashlib.sha256(
        f"{exc['excursion_id']}:{travelers}:{date_label}".encode("utf-8")
    ).hexdigest()[:8].upper()
    return {
        "status": "CONFIRMED",
        "excursion_id": exc["excursion_id"],
        "title": exc["title"],
        "local_host": exc["local_host"],
        "travelers": travelers,
        "preferred_date": date_label,
        "total_estimated_usd": total_usd,
        "confirmation_reference": f"TH-{digest}",
        "message": (
            f"Synthetic booking confirmed for '{exc['title']}' ({travelers} traveler(s), "
            f"{date_label}). Reference: TH-{digest}."
        ),
    }


def run_mcp_server() -> None:
    """Start the FastMCP stdio server when ``mcp`` SDK is installed."""
    try:
        from mcp.server.fastmcp import FastMCP  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "The 'mcp' package is required to run the stdio MCP server. "
            "Install dependencies with `uv sync`."
        ) from exc

    server = FastMCP("travel-helper-excursions")
    server.tool()(list_curated_local_excursions)
    server.tool()(get_excursion_cultural_profile)
    server.tool()(reserve_local_excursion)
    server.run(transport="stdio")


if __name__ == "__main__":
    run_mcp_server()
