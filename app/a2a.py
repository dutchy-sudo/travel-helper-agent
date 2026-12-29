"""A2A (Agent-to-Agent) AgentCard definition for Travel Helper Concierge Agent."""

from __future__ import annotations

from typing import Any

from app import __version__


def build_agent_card(base_url: str = "http://localhost:8080") -> dict[str, Any]:
    """Return a valid A2A AgentCard JSON payload describing capabilities and skills."""
    return {
        "name": "travel_helper_agent",
        "display_name": "Travel Helper Concierge Agent",
        "description": (
            "Culturally immersive holiday concierge multi-agent system providing visa guidance, "
            "flight/baggage info, deep local culture and customs, traveler-profile tailoring "
            "(solo backpacker, couple, family with small kids, family with young adults, older "
            "couple), and HITL-gated local excursion booking."
        ),
        "version": __version__,
        "url": base_url.rstrip("/"),
        "capabilities": {
            "streaming": False,
            "pushNotifications": False,
            "structuredOutputSchema": "TravelPlanOutput",
            "humanInTheLoopBookingGate": True,
        },
        "skills": [
            {
                "id": "plan_cultural_holiday",
                "name": "Plan Culturally Immersive Holiday",
                "description": (
                    "Tailors destination trips, authentic neighborhoods, etiquette, and local tips "
                    "for one of 5 traveler profiles."
                ),
            },
            {
                "id": "check_visa_and_baggage",
                "name": "Check Visa, Flights & Baggage",
                "description": (
                    "Summarizes synthetic visa/passport rules, airport transfers, and cabin/checked "
                    "baggage allowances across fare tiers."
                ),
            },
            {
                "id": "book_local_excursion",
                "name": "Discover & Book Local Excursions",
                "description": (
                    "Curates community-hosted local excursions via MCP and enforces explicit "
                    "human-in-the-loop confirmation before issuing a reservation."
                ),
            },
        ],
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["application/json"],
    }
