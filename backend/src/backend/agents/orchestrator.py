"""Top-level LangGraph Orchestrator classifying transcripts and dispatching to subgraphs."""

from __future__ import annotations

import json
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from backend.agents.brief import add_brief_nodes, construction_mode
from backend.agents.registry import UseCaseRegistry, build_default_registry
from backend.agents.state import (
    BaseAgentState,
    RouteDecision,
    combined_transcript,
    language_options,
    make_agent_event,
)
from backend.core.providers import ProviderRouter
from backend.db.repositories import SessionRepository

ROUTER_SYSTEM_PROMPT = """You are the WhatElse Orchestrator Router.
Read the user's spoken transcript (and any active use case context) and pick the best registered use_case_id.

Rules:
- Only pick a specialized use case (e.g., 'freelancer', 'real_estate') with confidence >= threshold if the transcript clearly fits that domain.
- If the transcript is ambiguous or belongs to another topic, choose 'generic'.
- Return strictly structured JSON with use_case_id, confidence (0.0-1.0), and reasoning.
"""


def build_orchestrator_graph(
    router: ProviderRouter,
    *,
    registry: UseCaseRegistry | None = None,
    repo: SessionRepository | None = None,
    checkpointer: Any = None,
):
    """Build and compile the parent WhatElse LangGraph orchestrator."""
    active_registry = registry or build_default_registry()

    async def orchestrator_router(state: BaseAgentState) -> dict[str, Any]:
        t0 = time.monotonic()
        override = (state.get("override_use_case") or "").strip()
        if override and active_registry.has(override):
            spec = active_registry.get(override)
            title = spec.title if spec else override
            return {
                "route_use_case": override,
                "route_confidence": 1.0,
                "route_reasoning": f"Manually switched to '{override}'.",
                "active_use_case": override,
                "agent_events": [
                    make_agent_event(
                        "orchestrator",
                        f"Routing to {title}",
                        role="Orchestrator Router",
                        duration_ms=0,
                        tools_used=["manual_override"],
                        summary=f"Manual override selected {title}.",
                        use_case_id=override,
                        confidence=1.0,
                        manual_override=True,
                    )
                ],
            }

        prior_use_case = (state.get("active_use_case") or "").strip()
        if state.get("is_refine") and prior_use_case and active_registry.has(prior_use_case):
            spec = active_registry.get(prior_use_case)
            title = spec.title if spec else prior_use_case
            return {
                "route_use_case": prior_use_case,
                "route_confidence": 1.0,
                "route_reasoning": f"Continuing active '{prior_use_case}' multi-turn session.",
                "active_use_case": prior_use_case,
                "agent_events": [
                    make_agent_event(
                        "orchestrator",
                        f"Continuing {title}",
                        role="Orchestrator Router",
                        duration_ms=0,
                        tools_used=["session_memory_lock"],
                        summary=f"Re-running {title} with new follow-up context.",
                        use_case_id=prior_use_case,
                        confidence=1.0,
                    )
                ],
            }

        catalog = active_registry.list_compact_metadata()
        full_text = combined_transcript(state)

        res = await router.invoke_llm(
            [
                SystemMessage(content=ROUTER_SYSTEM_PROMPT),
                HumanMessage(
                    content=(
                        f"USE CASES:{json.dumps(catalog, separators=(',', ':'))}\n"
                        f"PRIOR:{prior_use_case or 'none'}\n"
                        f"TRANSCRIPT:{full_text}"
                    )
                ),
            ],
            tier="fast",
            **language_options(state),
            structured_schema=RouteDecision,
            temperature=0.0,
        )
        decision: RouteDecision = res.output
        spec = active_registry.get(decision.use_case_id)

        if (
            spec is not None
            and spec.id != "generic"
            and decision.confidence >= spec.confidence_threshold
        ):
            selected = spec.id
        else:
            selected = "generic"

        selected_spec = active_registry.get(selected)
        title = selected_spec.title if selected_spec else selected
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        return {
            "route_use_case": selected,
            "route_confidence": round(float(decision.confidence), 3),
            "route_reasoning": decision.reasoning,
            "active_use_case": selected,
            "agent_events": [
                make_agent_event(
                    "orchestrator",
                    f"Routed to {title}",
                    role="Orchestrator Router",
                    provider=res.provider,
                    model=res.model,
                    duration_ms=elapsed_ms,
                    input_tokens=res.input_tokens,
                    output_tokens=res.output_tokens,
                    cached_tokens=res.cached_tokens,
                    total_tokens=res.total_tokens,
                    tools_used=["structured_schema:RouteDecision"],
                    summary=decision.reasoning,
                    details={
                        "candidate": decision.use_case_id,
                        "selected": selected,
                        "confidence": round(float(decision.confidence), 3),
                    },
                    use_case_id=selected,
                    confidence=round(float(decision.confidence), 3),
                )
            ],
        }

    def select_subgraph_node(state: BaseAgentState) -> str:
        chosen = state.get("route_use_case", "generic")
        if not active_registry.has(chosen):
            chosen = "generic"
        return f"use_case_{chosen}"

    graph = StateGraph(BaseAgentState)
    graph.add_node("orchestrator_router", orchestrator_router)

    route_map: list[str] = []
    for spec in active_registry.list_specs():
        if spec.build_subgraph is None:
            continue
        node_name = f"use_case_{spec.id}"
        subgraph = spec.build_subgraph(router, repo)
        graph.add_node(node_name, subgraph)
        graph.add_edge(node_name, END)
        route_map.append(node_name)

    add_brief_nodes(graph, router, active_registry)
    graph.add_conditional_edges(START, lambda state: (
        "brief_input" if state.get("language_context", {}).get("compact") or construction_mode(state) else "orchestrator_router"
    ), ["brief_input", "orchestrator_router"])
    graph.add_conditional_edges("orchestrator_router", select_subgraph_node, route_map)

    return graph.compile(checkpointer=checkpointer)
