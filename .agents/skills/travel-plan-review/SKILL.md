---
name: travel-plan-review
description: Checklist and verification workflow for reviewing Travel Helper concierge itineraries for cultural depth, traveler-type tailoring, PII hygiene, and HITL booking safety.
---

# Travel Plan Review Skill

Use this repeatable checklist before finalizing a change or reviewing a generated
`TravelPlanOutput` JSON plan.

## Review Checklist

1. **Traveler-Profile Fit:** Does pacing, lodging guidance, transfer advice, and
   excursion difficulty match the requested profile (`solo_backpacker`, `couple`,
   `family_small_kids`, `family_young_adults`, or `older_couple`)?
2. **Deep Local Culture Focus:** Are authentic neighborhoods, everyday greetings,
   dining customs, local cooperatives, and tourist-trap alternatives included?
3. **Visa & Baggage Accuracy:** Are fare-tier baggage allowances and passport
   validity clearly explained alongside the official-verification disclaimer?
4. **Human-in-the-Loop Gate:** If an excursion booking was requested without
   explicit approval, is `booking_gate_status` set to `HOLD_FOR_APPROVAL`?
5. **PII & Secret Hygiene:** Are zero passport numbers, emails, phone numbers,
   card numbers, or tokens present in the response or telemetry logs?

## Local Verification Commands

```bash
python3 -m unittest discover -s tests/unit -v
uv run pytest tests/unit -v
```
