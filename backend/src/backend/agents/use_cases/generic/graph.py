"""LangGraph 2-agent subgraph for the Generic Universal Gap Finder."""

from __future__ import annotations

import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph

from backend.agents.memory import index_session_memory, lookup_similar_sessions
from backend.agents.state import (
    BaseAgentState,
    combined_transcript,
    compact_json,
    language_options,
    make_agent_event,
)
from backend.agents.use_cases.generic.prompts import (
    GENERIC_FACTS_PROMPT,
    GENERIC_GAP_FINDER_PROMPT,
)
from backend.agents.use_cases.generic.schemas import GenericFacts, GenericGapOutput
from backend.agents.use_cases.generic.tools import score_generic_clarity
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

    async def fact_extractor_agent(state: GenericState) -> dict[str, Any]:
        t0 = time.monotonic()
        full_text = combined_transcript(state)
        res = await router.invoke_llm(
            [
                SystemMessage(content=GENERIC_FACTS_PROMPT),
                HumanMessage(content=f"Spoken input:\n{full_text}"),
            ],
            tier="fast",
            **language_options(state),
            structured_schema=GenericFacts,
            temperature=0.2,
        )
        facts: GenericFacts = res.output
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return {
            "generic_facts": facts.model_dump(),
            "agent_events": [
                make_agent_event(
                    "generic_fact_extractor",
                    "Extracting Key Facts",
                    role="Intent & Fact Extractor",
                    provider=res.provider,
                    model=res.model,
                    duration_ms=elapsed_ms,
                    input_tokens=res.input_tokens,
                    output_tokens=res.output_tokens,
                    cached_tokens=res.cached_tokens,
                    total_tokens=res.total_tokens,
                    tools_used=["structured_schema:GenericFacts"],
                    summary=f"{facts.detected_category}: {facts.summary}",
                    details={
                        "intent": facts.intent,
                        "key_facts": facts.key_facts,
                        "assumptions_detected": facts.assumptions_detected,
                    },
                    category=facts.detected_category,
                )
            ],
        }

    async def gap_finder_agent(state: GenericState) -> dict[str, Any]:
        t0 = time.monotonic()
        full_text = combined_transcript(state)
        facts_dict = state.get("generic_facts") or {}
        facts = GenericFacts.model_validate(facts_dict)
        det_score, missing_pillars, signal_checks = score_generic_clarity(facts, full_text)

        past_notes = await lookup_similar_sessions(
            router,
            repo,
            use_case_id="generic",
            query_text=full_text,
            session_id=state.get("session_id", ""),
            limit=2,
        )
        past_context = (
            "\n".join(f"- {b.get('content', '')[:180]}" for b in past_notes)
            if past_notes
            else "None"
        )

        res = await router.invoke_llm(
            [
                SystemMessage(content=GENERIC_GAP_FINDER_PROMPT),
                HumanMessage(
                    content=(
                        f"RAW:{full_text}\n"
                        f"FACTS:{compact_json(facts_dict)}\n"
                        f"SCORE:{det_score}/100|MISSING:{compact_json(missing_pillars)}\n"
                        f"PAST:{past_context}"
                    )
                ),
            ],
            tier="reasoning",
            **language_options(state),
            structured_schema=GenericGapOutput,
            temperature=0.2,
        )
        gap_out: GenericGapOutput = res.output
        # Blend deterministic clarity signal with LLM readiness for grounded scoring.
        blended_score = round((det_score * 0.6) + (gap_out.readiness_score * 0.4))
        gaps_dicts = [g.model_dump() for g in gap_out.missing_information]
        questions = [g.question for g in gap_out.missing_information[:4]]
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        structured = {
            "use_case_id": "generic",
            "intent": facts.intent,
            "detected_category": facts.detected_category,
            "summary": facts.summary,
            "key_facts": facts.key_facts,
            "assumptions_detected": facts.assumptions_detected,
            "completeness_score": blended_score,
            "missing_pillars": missing_pillars,
            "signal_checks": signal_checks,
            "past_note_insights": [b.get("content", "")[:220] for b in past_notes],
            "gaps": gaps_dicts,
            "prioritized_questions": questions,
            "suggested_next_steps": gap_out.suggested_next_steps,
            "draft_action_message": gap_out.draft_action_message,
        }

        session_id = state.get("session_id", "")
        if session_id and not state.get("skip_memory_index"):
            await index_session_memory(
                router,
                repo,
                session_id=session_id,
                use_case_id="generic",
                summary_text=f"{facts.detected_category}: {facts.summary}",
            )

        tools = ["score_generic_clarity"]
        if past_notes:
            tools.append("pgvector_past_notes")

        return {
            "completeness_score": blended_score,
            "missing_gaps": gaps_dicts,
            "clarifying_questions": questions,
            "structured_output": structured,
            "agent_events": [
                make_agent_event(
                    "generic_gap_finder",
                    "Identifying Missing Details & Next Steps",
                    role="Universal Gap Strategist",
                    provider=res.provider,
                    model=res.model,
                    duration_ms=elapsed_ms,
                    input_tokens=res.input_tokens,
                    output_tokens=res.output_tokens,
                    cached_tokens=res.cached_tokens,
                    total_tokens=res.total_tokens,
                    tools_used=tools,
                    summary=f"Clarity {blended_score}% · {len(gaps_dicts)} gaps found",
                    details={
                        "deterministic_score": det_score,
                        "blended_score": blended_score,
                        "missing_pillars": missing_pillars,
                        "signal_checks": signal_checks,
                    },
                    completeness_score=blended_score,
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
