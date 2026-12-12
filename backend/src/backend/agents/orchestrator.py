"""Top-level LangGraph Orchestrator classifying transcripts and dispatching to subgraphs."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from backend.agents.registry import UseCaseRegistry, build_default_registry
from backend.agents.state import (
    BaseAgentState,
    RouteDecision,
    combined_transcript,
    make_agent_event,
)
from backend.core.providers import ProviderRouter
from backend.db.repositories import SessionRepository

ROUTER_SYSTEM_PROMPT = """You are the WhatElse Orchestrator Router.
Read the user's spoken transcript (and any active use case context) and pick the best registered use_case_id.

Rules:
- Only pick a specialized use case (e.g., 'freelancer') with confidence >= 0.75 if the transcript clearly fits that domain.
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
        override = (state.get("override_use_case") or "").strip()
        if override and active_registry.has(override):
            return {
                "route_use_case": override,
                "route_confidence": 1.0,
                "route_reasoning": f"Manually switched to '{override}'.",
                "active_use_case": override,
                "agent_events": [
                    make_agent_event(
                        "orchestrator",
                        f"Routing to {active_registry.get(override).title}",
                        use_case_id=override,
                        confidence=1.0,
                        manual_override=True,
                    )
                ],
            }

        catalog = active_registry.list_metadata()
        full_text = combined_transcript(state)
        prior_use_case = state.get("active_use_case") or "none"

        res = await router.invoke_llm(
            [
                SystemMessage(content=ROUTER_SYSTEM_PROMPT),
                HumanMessage(
                    content=(
                        f"REGISTERED USE CASES:\n{json.dumps(catalog, indent=2)}\n\n"
                        f"PRIOR ACTIVE USE CASE: {prior_use_case}\n\n"
                        f"TRANSCRIPT:\n{full_text}"
                    )
                ),
            ],
            tier="fast",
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
        return {
            "route_use_case": selected,
            "route_confidence": round(float(decision.confidence), 3),
            "route_reasoning": decision.reasoning,
            "active_use_case": selected,
            "agent_events": [
                make_agent_event(
                    "orchestrator",
                    f"Routed to {title}",
                    provider=res.provider,
                    model=res.model,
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

    route_map: dict[str, str] = {}
    for spec in active_registry.list_specs():
        if spec.build_subgraph is None:
            continue
        node_name = f"use_case_{spec.id}"
        subgraph = spec.build_subgraph(router, repo)
        graph.add_node(node_name, subgraph)
        graph.add_edge(node_name, END)
        route_map[node_name] = node_name

    graph.add_edge(START, "orchestrator_router")
    graph.add_conditional_edges("orchestrator_router", select_subgraph_node, route_map)

    return graph.compile(checkpointer=checkpointer)
