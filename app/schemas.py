"""Strict Pydantic JSON schemas for Travel Helper Concierge Agent.

Enforces explicit input/output contracts for tool arguments, booking
confirmations, and final structured holiday plans.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TravelerType = Literal[
    "solo_backpacker",
    "couple",
    "family_small_kids",
    "family_young_adults",
    "older_couple",
]

BookingGateStatus = Literal[
    "NO_BOOKING_REQUESTED",
    "HOLD_FOR_APPROVAL",
    "CONFIRMED",
    "ERROR",
]


class VisaSummary(BaseModel):
    """Structured visa and passport validity guidance."""

    passport_country: str = Field(..., description="Traveler passport country or region code.")
    status: str = Field(..., description="Visa status category (e.g. visa_free_short_stay).")
    max_stay_days: int | None = Field(default=None, description="Maximum permitted stay in days.")
    passport_validity: str = Field(..., description="Passport validity guidance.")
    advisory_notes: str = Field(..., description="Important reminders and official-check disclaimer.")


class FlightBaggageSummary(BaseModel):
    """Structured arrival airport, transfer, and baggage allowance summary."""

    nearest_airport: str = Field(..., description="Primary arrival airport name and IATA code.")
    transfer_to_city: str = Field(..., description="Recommended local transfer from airport to city.")
    baggage_guidance: str = Field(..., description="Cabin and checked baggage rules across fare tiers.")
    packing_tip: str = Field(..., description="Destination-specific luggage and packing tip.")


class LocalCulturalGuide(BaseModel):
    """Structured cultural immersion guide emphasizing authentic local life."""

    greetings_and_etiquette: list[str] = Field(
        default_factory=list,
        description="Key greetings, manners, and everyday etiquette rules.",
    )
    authentic_neighborhoods: list[str] = Field(
        default_factory=list,
        description="Local neighborhoods and places to truly experience the area and people.",
    )
    local_food_customs: list[str] = Field(
        default_factory=list,
        description="Dining etiquette, local dishes, and neighborhood market traditions.",
    )
    avoid_tourist_traps: str = Field(
        ...,
        description="Actionable advice for moving beyond tourist checklists into genuine local culture.",
    )


class ExcursionRecommendation(BaseModel):
    """A curated local excursion matched to the traveler's profile."""

    excursion_id: str = Field(..., description="Unique synthetic excursion identifier.")
    title: str = Field(..., description="Display name of the local excursion.")
    duration_hours: float = Field(..., description="Approximate duration in hours.")
    price_usd_per_person: float = Field(..., description="Estimated synthetic cost per traveler in USD.")
    difficulty: str = Field(..., description="Physical pacing/difficulty level.")
    cultural_focus: str = Field(..., description="How this excursion connects travelers with local people and traditions.")
    local_host: str = Field(..., description="Synthetic community or family host organization.")


class ExcursionBookingResult(BaseModel):
    """Result or human-in-the-loop confirmation prompt for an excursion reservation."""

    excursion_id: str = Field(..., description="Identifier of the excursion requested.")
    status: Literal["CONFIRMATION_REQUIRED", "CONFIRMED", "ERROR"] = Field(
        ...,
        description="Current gate status of the booking request.",
    )
    confirmation_reference: str | None = Field(
        default=None,
        description="Synthetic reservation reference issued only after human confirmation.",
    )
    travelers: int = Field(default=1, ge=1, description="Number of travelers included in the reservation.")
    total_estimated_usd: float = Field(default=0.0, ge=0.0, description="Total estimated synthetic price in USD.")
    message: str = Field(..., description="Clear human-readable summary or confirmation prompt.")


class TravelPlanOutput(BaseModel):
    """Top-level structured holiday concierge response enforced via output_schema."""

    destination: str = Field(..., description="Canonical destination name.")
    traveler_type: TravelerType = Field(..., description="Traveler profile used to tailor recommendations.")
    overview: str = Field(..., description="Concise executive overview tailored to the traveler type.")
    visa_summary: VisaSummary = Field(..., description="Visa and entry requirements summary.")
    flight_and_baggage: FlightBaggageSummary = Field(..., description="Arrival, transfer, and baggage allowance guidance.")
    local_culture_guide: LocalCulturalGuide = Field(..., description="Deep local culture, neighborhoods, and customs guide.")
    tailored_local_tips: list[str] = Field(
        default_factory=list,
        description="Practical tips customized specifically for the traveler profile.",
    )
    recommended_excursions: list[ExcursionRecommendation] = Field(
        default_factory=list,
        description="Curated culturally immersive excursions suited to the traveler type.",
    )
    booking_gate_status: BookingGateStatus = Field(
        default="NO_BOOKING_REQUESTED",
        description="Human-in-the-loop booking confirmation status.",
    )
    booking_details: ExcursionBookingResult | None = Field(
        default=None,
        description="Confirmation prompt or booking reference if an excursion booking was requested.",
    )
    disclaimer: str = Field(
        default="Synthetic demonstration plan. Always verify live visa, entry, and airline baggage rules with official sources before booking.",
        description="Safety and accuracy disclaimer.",
    )
