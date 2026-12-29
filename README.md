# Travel Helper Concierge Agent

> **Security Notice:** This is a **strictly synthetic demonstration project** built for the **AI in 5 Days (GEAP L200)** assessment. It contains no real customer data, personal credentials, API keys, or internal URLs. Always verify live visa, entry, and airline baggage requirements with official sources before traveling.

A culturally immersive holiday concierge multi-agent system built with **Google ADK**, **Model Context Protocol (MCP)**, **Vertex AI Memory Bank**, **OpenTelemetry**, **A2A**, **Terraform**, and **GitHub Actions**.

## Problem & Solution

Generic trip planners hand travelers the same top-10 tourist checklists regardless of who is traveling. **Travel Helper** acts as a thoughtful local concierge that:

- Customizes advice across **5 traveler profiles**: `solo_backpacker`, `couple`, `family_small_kids`, `family_young_adults`, and `older_couple`.
- Prioritizes **real local culture, etiquette, greetings, authentic neighborhoods, food customs, and community cooperatives** over tourist traps.
- Provides structured guidance for **visas**, **flights & fare-tier baggage allowances**, **local tips**, and **curated local excursions**.
- Enforces an explicit **Human-in-the-Loop (HITL) booking stop** before reserving any excursion.

## Architecture

```mermaid
flowchart LR
    U[Traveler Request] --> S1["Stage 1: intake_agent<br/>(FAST_MODEL + PII Redaction +<br/>Injection Scan + SafePreloadMemoryTool)"]
    S1 --> S2A["Stage 2A: logistics_agent<br/>(Visa + Flight/Baggage)"]
    S1 --> S2B["Stage 2B: culture_and_tips_agent<br/>(Culture, Etiquette & Tips)"]
    S1 --> S2C["Stage 2C: excursion_planner_agent<br/>(Stdio MCP -> app/mcp_server.py)"]
    S2A --> S3["Stage 3: LoopAgent (max 2)<br/>itinerary_drafter_agent (SYNTHESIS_MODEL)<br/>↔ quality_critic_agent (FAST_MODEL)"]
    S2B --> S3
    S2C --> S3
    S3 --> S4["Stage 4: final_itinerary_publisher<br/>(TravelPlanOutput JSON + Output Scrub +<br/>Async Memory Bank Ingestion)"]
    S4 --> OUT[Structured TravelPlanOutput]
    S4 -.-> OTEL[Structured JSON Logs + OTel Cloud Trace]
    S4 -.-> A2A[FastAPI + A2A AgentCard + /healthz]
```

## 5-Pillar Assessment Matrix (95 / 95 Design)

| Pillar | Max Pts | Implementation Files & Patterns |
| --- | :---: | --- |
| **1. Tool & Interface Design** | 20 | `app/tools.py` (descriptive names, full docstrings, guided error recovery), `app/mcp_server.py` (3-tool stdio MCP excursion server), `app/schemas.py` (`TravelPlanOutput` Pydantic schema) |
| **2. Context & Memory** | 20 | `app/prompts.py` (constitution system prompt), `app/memory.py` (`VertexAiSessionService` + `VertexAiMemoryBankService` / `InMemory*` fallback, async `add_session_to_memory()`), `EventsCompactionConfig`, `truncate_travel_notes`, `MAX_TRIP_HISTORY = 5` |
| **3. Orchestration & Logic** | 20 | `app/agent.py` (4-stage `SequentialAgent` → `ParallelAgent` → `LoopAgent` → `TravelPlanOutput` publisher), `app/config.py` (env-driven `GEMINI_FAST_MODEL` / `GEMINI_SYNTHESIS_MODEL`), `app/policy.py` + `data/policies.yaml`, HITL `CONFIRMATION_REQUIRED` stop |
| **4. Observability & Tracing** | 20 | `app/observability.py` (structured JSON logging, explicit **Intent vs. Outcome** callbacks, OpenTelemetry spans & Cloud Trace export), `app/redaction.py` (regex + optional Cloud DLP PII redaction) |
| **5. Infrastructure & CI/CD** | 15 | `tests/eval/` (7-case golden & adversarial dataset), `tests/unit/test_travel_helper.py`, `deployment/terraform/`, `Dockerfile`, `.github/workflows/ci.yml` & `deploy.yml`, `app/secrets.py` (Secret Manager) |

## Quickstart

### 1. Run unit tests offline (no GCP credentials required)

```bash
python3 -m unittest discover -s tests/unit -v
```

### 2. Full environment setup (with `uv` & Google ADK)

```bash
cp .env.example .env
uv sync --extra dev
uv run pytest tests/unit -v
```

### 3. Run the MCP Excursion Server standalone

```bash
python3 -m app.mcp_server
```

### 4. Serve A2A AgentCard & Health Endpoint

```bash
uv run uvicorn app.fast_api_app:app --port 8080
# Inspect http://localhost:8080/healthz
# Inspect http://localhost:8080/.well-known/agent.json
```

### 5. Deploy with Vertex AI Agent Runtime (optional)

```bash
uvx google-agents-cli deploy --agent-identity --region us-central1 --interactive
```

## License

Synthetic educational sample created for the AI in 5 Days (GEAP L200) assessment.
