"""LangGraph 2-agent subgraph for the Generic Universal Gap Finder."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from backend.agents.state import BaseAgentState, combined_transcript, make_agent_event
from backend.agents.use_cases.generic.prompts import (
    GENERIC_FACTS_PROMPT,
    GENERIC_GAP_FINDER_PROMPT,
)
from backend.agents.use_cases.generic.schemas import GenericFacts, GenericGapOutput
from backend.core.providers import ProviderRouter
from backend.db.repositories import SessionRepository


class GenericState(BaseAgentState, total=False):
    """Internal state for the Generic Universal Gap Finder."""

    generic_facts: dict[str, Any]


def build_generic_subgraph(
    router: ProviderRouter,
    repo: SessionRepository | None = None,
):
    """Compile the 2-agent Generic Universal Gap Finder subgraph."""
    del repo  # Unused in generic fallback; kept for uniform UseCaseSpec builder signature.

    async def fact_extractor_agent(state: GenericState) -> dict[str, Any]:
        full_text = combined_transcript(state)
        res = await router.invoke_llm(
            [
                SystemMessage(content=GENERIC_FACTS_PROMPT),
                HumanMessage(content=f"Spoken input:\n{full_text}"),
            ],
            tier="reasoning",
            structured_schema=GenericFacts,
            temperature=0.2,
        )
        facts: GenericFacts = res.output
        return {
            "generic_facts": facts.model_dump(),
            "agent_events": [
                make_agent_event(
                    "generic_fact_extractor",
                    "Extracting Key Facts",
                    provider=res.provider,
                    model=res.model,
                    category=facts.detected_category,
                )
            ],
        }

    async def gap_finder_agent(state: GenericState) -> dict[str, Any]:
        full_text = combined_transcript(state)
        facts = state.get("generic_facts") or {}
        res = await router.invoke_llm(
            [
                SystemMessage(content=GENERIC_GAP_FINDER_PROMPT),
                HumanMessage(
                    content=(
                        f"RAW INPUT:\n{full_text}\n\n"
                        f"EXTRACTED FACTS:\n{json.dumps(facts, indent=2)}"
                    )
                ),
            ],
            tier="reasoning",
            structured_schema=GenericGapOutput,
            temperature=0.2,
        )
        gap_out: GenericGapOutput = res.output
        gaps_dicts = [g.model_dump() for g in gap_out.missing_information]
        questions = [g.question for g in gap_out.missing_information[:4]]

        structured = {
            "use_case_id": "generic",
            "intent": facts.get("intent", ""),
            "detected_category": facts.get("detected_category", "General"),
            "summary": facts.get("summary", ""),
            "key_facts": facts.get("key_facts", []),
            "assumptions_detected": facts.get("assumptions_detected", []),
            "completeness_score": gap_out.readiness_score,
            "gaps": gaps_dicts,
            "prioritized_questions": questions,
            "suggested_next_steps": gap_out.suggested_next_steps,
            "draft_action_message": gap_out.draft_action_message,
        }
        return {
            "completeness_score": gap_out.readiness_score,
            "missing_gaps": gaps_dicts,
            "clarifying_questions": questions,
            "structured_output": structured,
            "agent_events": [
                make_agent_event(
                    "generic_gap_finder",
                    "Identifying Missing Details & Next Steps",
                    provider=res.provider,
                    model=res.model,
                    completeness_score=gap_out.readiness_score,
                    gaps_found=len(gaps_dicts),
                )
            ],
        }

    graph = StateGraph(GenericState)
    graph.add_node("fact_extractor_agent", fact_extractor_agent)
    graph.add_node("gap_finder_agent", gap_finder_agent)
    graph.add_edge(START, "fact_extractor_agent")
    graph.add_edge("fact_extractor_agent", "gap_finder_agent")
    graph.add_edge("gap_finder_agent", END)
    return graph.compile()
