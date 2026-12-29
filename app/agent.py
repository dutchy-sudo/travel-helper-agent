"""Multi-agent ADK orchestration for Travel Helper Concierge Agent.

Architecture (4-Stage Workflow):
- Stage 1: ``intake_agent`` (FAST_MODEL) — PII scrubbing, prompt-injection scan,
  traveler preference state, SafePreloadMemoryTool recall
- Stage 2: ``parallel_research_stage`` (ParallelAgent)
    - ``logistics_agent`` (FAST_MODEL) — visa + flight/baggage guidance
    - ``culture_and_tips_agent`` (FAST_MODEL) — deep local culture & tips
    - ``excursion_planner_agent`` (FAST_MODEL + stdio McpToolset -> app.mcp_server)
- Stage 3: ``itinerary_refinement_loop`` (LoopAgent, max_iterations=2)
    - ``itinerary_drafter_agent`` (SYNTHESIS_MODEL) — tailored narrative synthesis
    - ``quality_critic_agent`` (FAST_MODEL) — self-eval critic + approve tool
- Stage 4: ``final_itinerary_publisher`` (FAST_MODEL, output_schema=TravelPlanOutput)

Wired with:
- Strategic env-driven model routing (GEMINI_FAST_MODEL / GEMINI_SYNTHESIS_MODEL)
- EventsCompactionConfig for context bloat management
- Async Memory Bank ingestion via ``after_agent_memory_callback``
- Zero-Trust policy enforcement & Intent-vs-Outcome structured logging callbacks
- OpenTelemetry Cloud Trace export when enabled
"""

from __future__ import annotations

import sys
from typing import Any

from app.config import AgentSettings, build_client_kwargs, load_settings
from app.memory import after_agent_memory_callback
from app.observability import (
    after_model_scrub_callback,
    after_tool_observability_callback,
    before_tool_observability_callback,
    configure_cloud_trace_if_enabled,
    configure_structured_logger,
    on_tool_error_callback,
)
from app.prompts import (
    CRITIC_INSTRUCTION,
    CULTURE_AND_TIPS_INSTRUCTION,
    DRAFTER_INSTRUCTION,
    EXCURSION_PLANNER_INSTRUCTION,
    INTAKE_INSTRUCTION,
    LOGISTICS_INSTRUCTION,
    PUBLISHER_INSTRUCTION,
)
from app.tools import (
    approve_itinerary_draft,
    get_destination_local_tips,
    get_trip_history_context,
    lookup_flight_and_baggage_info,
    lookup_visa_requirements,
    recommend_local_culture_and_customs,
    sanitize_and_redact_traveler_input,
    save_traveler_preferences,
)

# Public architecture descriptor used by unit tests, docs, and health endpoints.
AGENT_TOPOLOGY: dict[str, Any] = {
    "root_agent": "travel_helper_orchestrator",
    "pattern": "SequentialAgent -> ParallelAgent -> LoopAgent -> StructuredPublisher",
    "stages": [
        {"stage": "1", "name": "intake_agent", "role": "fast"},
        {
            "stage": "2",
            "name": "parallel_research_stage",
            "type": "ParallelAgent",
            "branches": [
                {"name": "logistics_agent", "role": "fast"},
                {"name": "culture_and_tips_agent", "role": "fast"},
                {"name": "excursion_planner_agent", "role": "fast", "mcp": "app.mcp_server"},
            ],
        },
        {
            "stage": "3",
            "name": "itinerary_refinement_loop",
            "type": "LoopAgent",
            "max_iterations": 2,
            "agents": [
                {"name": "itinerary_drafter_agent", "role": "synthesis"},
                {"name": "quality_critic_agent", "role": "fast"},
            ],
        },
        {
            "stage": "4",
            "name": "final_itinerary_publisher",
            "role": "fast",
            "output_schema": "TravelPlanOutput",
        },
    ],
}


def build_safe_preload_memory_tool() -> Any | None:
    """Wrap ADK's ``PreloadMemoryTool`` so runs without a memory service never fail."""
    try:
        from google.adk.tools.preload_memory_tool import (  # type: ignore[import-not-found]
            PreloadMemoryTool,
        )

        class SafePreloadMemoryTool(PreloadMemoryTool):
            async def process_llm_request(self, *, tool_context: Any, llm_request: Any) -> None:
                inv_ctx = getattr(tool_context, "_invocation_context", None)
                if getattr(inv_ctx, "memory_service", None) is None:
                    return None
                return await super().process_llm_request(
                    tool_context=tool_context,
                    llm_request=llm_request,
                )

        return SafePreloadMemoryTool()
    except ImportError:
        return None


def _build_mcp_excursion_toolset() -> Any:
    """Attach the self-contained stdio MCP server (``app.mcp_server``) via ADK."""
    from google.adk.tools.mcp_tool.mcp_toolset import (  # type: ignore[import-not-found]
        McpToolset,
        StdioConnectionParams,
    )
    from mcp import StdioServerParameters  # type: ignore[import-not-found]

    return McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command=sys.executable,
                args=["-m", "app.mcp_server"],
            )
        )
    )


def build_travel_helper_app(settings: AgentSettings | None = None) -> tuple[Any, Any]:
    """Construct and return ``(root_agent, adk_app)`` using installed Google ADK."""
    cfg = settings or load_settings()
    configure_structured_logger(cfg.log_level)
    configure_cloud_trace_if_enabled(cfg.enable_cloud_trace)
    _ = build_client_kwargs(cfg)

    from google.adk.agents import (  # type: ignore[import-not-found]
        LlmAgent,
        LoopAgent,
        ParallelAgent,
        SequentialAgent,
    )
    from google.adk.apps import App  # type: ignore[import-not-found]
    from app.schemas import TravelPlanOutput

    intake_tools: list[Any] = [
        sanitize_and_redact_traveler_input,
        save_traveler_preferences,
        get_trip_history_context,
    ]
    memory_tool = build_safe_preload_memory_tool()
    if memory_tool is not None:
        intake_tools.append(memory_tool)

    common_callbacks = {
        "before_tool_callback": before_tool_observability_callback,
        "after_tool_callback": after_tool_observability_callback,
        "on_tool_error_callback": on_tool_error_callback,
        "after_model_callback": after_model_scrub_callback,
    }

    intake_agent = LlmAgent(
        name="intake_agent",
        model=cfg.fast_model,
        instruction=INTAKE_INSTRUCTION,
        tools=intake_tools,
        output_key="intake_summary",
        **common_callbacks,
    )

    logistics_agent = LlmAgent(
        name="logistics_agent",
        model=cfg.fast_model,
        instruction=LOGISTICS_INSTRUCTION,
        tools=[lookup_visa_requirements, lookup_flight_and_baggage_info],
        output_key="logistics_analysis",
        **common_callbacks,
    )

    culture_and_tips_agent = LlmAgent(
        name="culture_and_tips_agent",
        model=cfg.fast_model,
        instruction=CULTURE_AND_TIPS_INSTRUCTION,
        tools=[recommend_local_culture_and_customs, get_destination_local_tips],
        output_key="culture_analysis",
        **common_callbacks,
    )

    excursion_planner_agent = LlmAgent(
        name="excursion_planner_agent",
        model=cfg.fast_model,
        instruction=EXCURSION_PLANNER_INSTRUCTION,
        tools=[_build_mcp_excursion_toolset()],
        output_key="excursion_options",
        **common_callbacks,
    )

    parallel_research_stage = ParallelAgent(
        name="parallel_research_stage",
        sub_agents=[logistics_agent, culture_and_tips_agent, excursion_planner_agent],
    )

    itinerary_drafter_agent = LlmAgent(
        name="itinerary_drafter_agent",
        model=cfg.synthesis_model,
        instruction=DRAFTER_INSTRUCTION,
        output_key="draft_itinerary",
        after_model_callback=after_model_scrub_callback,
    )

    quality_critic_agent = LlmAgent(
        name="quality_critic_agent",
        model=cfg.fast_model,
        instruction=CRITIC_INSTRUCTION,
        tools=[approve_itinerary_draft],
        **common_callbacks,
    )

    itinerary_refinement_loop = LoopAgent(
        name="itinerary_refinement_loop",
        max_iterations=2,
        sub_agents=[itinerary_drafter_agent, quality_critic_agent],
    )

    final_itinerary_publisher = LlmAgent(
        name="final_itinerary_publisher",
        model=cfg.fast_model,
        instruction=PUBLISHER_INSTRUCTION,
        output_schema=TravelPlanOutput,
        after_model_callback=after_model_scrub_callback,
        after_agent_callback=after_agent_memory_callback,
    )

    orchestrator = SequentialAgent(
        name="travel_helper_orchestrator",
        sub_agents=[
            intake_agent,
            parallel_research_stage,
            itinerary_refinement_loop,
            final_itinerary_publisher,
        ],
    )

    app_kwargs: dict[str, Any] = {
        "name": "travel_helper_agent",
        "root_agent": orchestrator,
    }
    try:
        from google.adk.apps.app import EventsCompactionConfig  # type: ignore[import-not-found]

        app_kwargs["events_compaction_config"] = EventsCompactionConfig(
            compaction_interval=4,
            overlap_size=1,
        )
    except ImportError:
        pass

    adk_app = App(**app_kwargs)
    return orchestrator, adk_app


# Lazy initialization so pure-Python unit tests can import topology without ADK installed.
try:
    root_agent, app = build_travel_helper_app()
except ImportError:
    root_agent = None
    app = None
