"""LangGraph 3-agent subgraph for Real Estate / Site Visit Notes."""

from __future__ import annotations

import json
import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from backend.agents.memory import index_session_memory, lookup_similar_sessions
from backend.agents.state import BaseAgentState, combined_transcript, make_agent_event
from backend.agents.use_cases.real_estate.prompts import (
    PROPERTY_EXTRACTOR_PROMPT,
    PROPERTY_STRATEGIST_PROMPT,
    SITE_AUDITOR_PROMPT,
)
from backend.agents.use_cases.real_estate.schemas import (
    PropertyAudit,
    PropertyExtract,
    PropertyStrategistOutput,
)
from backend.agents.use_cases.real_estate.tools import score_property_readiness
from backend.core.providers import ProviderRouter
from backend.db.repositories import SessionRepository


class RealEstateState(BaseAgentState, total=False):
    """Extended state internal to the Real Estate subgraph."""

    property_extract: dict[str, Any]
    property_audit: dict[str, Any]
    past_visits: list[dict[str, Any]]
    missing_pillars: list[str]
    price_metrics: dict[str, Any]
    skip_clarification: bool


def build_real_estate_subgraph(
    router: ProviderRouter,
    repo: SessionRepository | None = None,
):
    """Compile the 3-agent Real Estate site-visit subgraph."""

    async def property_extractor_agent(state: RealEstateState) -> dict[str, Any]:
        t0 = time.monotonic()
        full_text = combined_transcript(state)
        res = await router.invoke_llm(
            [
                SystemMessage(content=PROPERTY_EXTRACTOR_PROMPT),
                HumanMessage(content=f"Spoken site-visit notes:\n{full_text}"),
            ],
            tier="reasoning",
            structured_schema=PropertyExtract,
            temperature=0.1,
        )
        extracted: PropertyExtract = res.output
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return {
            "property_extract": extracted.model_dump(),
            "agent_events": [
                make_agent_event(
                    "real_estate_extractor",
                    "Extracting Site Visit Facts",
                    role="Property Fact Extractor",
                    provider=res.provider,
                    model=res.model,
                    duration_ms=elapsed_ms,
                    tools_used=["structured_schema:PropertyExtract"],
                    summary=(
                        f"{extracted.visit_intent.title()} · "
                        f"{extracted.configuration or extracted.property_type or 'Property'} · "
                        f"{extracted.location or 'Location TBD'}"
                    ),
                    details={
                        "intent": extracted.visit_intent,
                        "location": extracted.location,
                        "asking_or_budget": extracted.asking_or_budget,
                        "area_sqft": extracted.area_sqft,
                        "highlights": extracted.highlights,
                    },
                )
            ],
        }

    async def site_audit_agent(state: RealEstateState) -> dict[str, Any]:
        t0 = time.monotonic()
        full_text = combined_transcript(state)
        extracted = PropertyExtract.model_validate(state.get("property_extract") or {})
        score, missing_pillars, price_metrics = score_property_readiness(extracted)

        past_visits = await lookup_similar_sessions(
            router,
            repo,
            use_case_id="real_estate",
            query_text=full_text,
            session_id=state.get("session_id", ""),
        )
        past_context = (
            "\n".join(f"- {b.get('content', '')[:300]}" for b in past_visits)
            if past_visits
            else "None found."
        )

        audit_input = (
            f"RAW TRANSCRIPT:\n{full_text}\n\n"
            f"AGENT 1 EXTRACTION:\n{json.dumps(extracted.model_dump(), indent=2)}\n\n"
            f"READINESS SCORE: {score}/100\n"
            f"MISSING PILLARS: {missing_pillars}\n"
            f"PRICE METRICS: {json.dumps(price_metrics)}\n\n"
            f"SIMILAR PAST SITE VISITS:\n{past_context}"
        )
        res = await router.invoke_llm(
            [
                SystemMessage(content=SITE_AUDITOR_PROMPT),
                HumanMessage(content=audit_input),
            ],
            tier="reasoning",
            structured_schema=PropertyAudit,
            temperature=0.1,
        )
        audit: PropertyAudit = res.output
        gaps_dicts = [g.model_dump() for g in audit.gaps]
        questions = [g.question for g in audit.gaps[:4]]
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        tools = ["score_property_readiness", "calculate_price_metrics"]
        if past_visits:
            tools.append("pgvector_past_visits")

        return {
            "property_audit": audit.model_dump(),
            "past_visits": past_visits,
            "missing_pillars": missing_pillars,
            "price_metrics": price_metrics,
            "completeness_score": score,
            "missing_gaps": gaps_dicts,
            "clarifying_questions": questions,
            "agent_events": [
                make_agent_event(
                    "real_estate_auditor",
                    "Auditing Legal, Cost & Site Risks",
                    role="Due-Diligence Critic",
                    provider=res.provider,
                    model=res.model,
                    duration_ms=elapsed_ms,
                    tools_used=tools,
                    summary=(
                        f"Readiness {score}% · {len(gaps_dicts)} checks missing"
                        + (
                            f" · ₹{price_metrics['price_per_sqft_inr']:,.0f}/sq.ft"
                            if price_metrics.get("price_per_sqft_inr")
                            else ""
                        )
                    ),
                    details={
                        "completeness_score": score,
                        "missing_pillars": missing_pillars,
                        "price_metrics": price_metrics,
                        "hallucinations_removed": audit.hallucinations_removed,
                        "missed_details": audit.missed_details,
                        "past_matches": len(past_visits),
                    },
                    completeness_score=score,
                    gaps_found=len(gaps_dicts),
                )
            ],
        }

    async def real_estate_clarify_gate(state: RealEstateState) -> dict[str, Any]:
        score = state.get("completeness_score", 0)
        missing_pillars = state.get("missing_pillars") or []
        questions = state.get("clarifying_questions") or []
        existing_answers = list(state.get("follow_up_answers") or [])
        already_skipped = bool(state.get("skip_clarification"))
        is_refine = bool(state.get("is_refine"))

        if (
            score < 50
            and len(missing_pillars) >= 2
            and bool(questions)
            and not existing_answers
            and not already_skipped
            and not is_refine
        ):
            resume_payload = interrupt(
                {
                    "type": "clarification_needed",
                    "use_case_id": "real_estate",
                    "completeness_score": score,
                    "missing_pillars": missing_pillars,
                    "questions": questions,
                    "gaps": state.get("missing_gaps") or [],
                }
            )
            answer_text = (
                resume_payload.get("answer", "")
                if isinstance(resume_payload, dict)
                else str(resume_payload or "")
            ).strip()

            if not answer_text or answer_text.lower() == "skip":
                return {
                    "skip_clarification": True,
                    "agent_events": [
                        make_agent_event(
                            "clarify_gate",
                            "Proceeding Without Extra Clarifications",
                            role="Human-in-the-Loop Gate",
                        )
                    ],
                }

            return {
                "follow_up_answers": [*existing_answers, answer_text],
                "agent_events": [
                    make_agent_event(
                        "clarify_gate",
                        "Received Site Visit Clarification",
                        role="Human-in-the-Loop Gate",
                        summary=answer_text[:140],
                    )
                ],
            }

        return {}

    def route_after_gate(state: RealEstateState) -> str:
        if (
            state.get("follow_up_answers")
            and not state.get("skip_clarification")
            and state.get("agent_events")
            and state["agent_events"][-1].get("label") == "Received Site Visit Clarification"
        ):
            return "property_extractor_agent"
        return "advisor_strategist_agent"

    async def advisor_strategist_agent(state: RealEstateState) -> dict[str, Any]:
        t0 = time.monotonic()
        extracted = state.get("property_extract") or {}
        audit = state.get("property_audit") or {}
        score = state.get("completeness_score", 0)
        missing_pillars = state.get("missing_pillars") or []
        price_metrics = state.get("price_metrics") or {}
        past_visits = state.get("past_visits") or []

        strategist_input = (
            f"PROPERTY EXTRACT:\n{json.dumps(extracted, indent=2)}\n\n"
            f"SITE AUDIT:\n{json.dumps(audit, indent=2)}\n\n"
            f"READINESS SCORE: {score}/100\n"
            f"MISSING PILLARS: {missing_pillars}\n"
            f"PRICE METRICS: {json.dumps(price_metrics)}"
        )
        res = await router.invoke_llm(
            [
                SystemMessage(content=PROPERTY_STRATEGIST_PROMPT),
                HumanMessage(content=strategist_input),
            ],
            tier="reasoning",
            structured_schema=PropertyStrategistOutput,
            temperature=0.2,
        )
        strategy: PropertyStrategistOutput = res.output
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        final_output = {
            "use_case_id": "real_estate",
            "summary": strategy.visit_summary,
            "scorecard_verdict": strategy.scorecard_verdict,
            "completeness_score": score,
            "missing_pillars": missing_pillars,
            "visit_intent": extracted.get("visit_intent", "unknown"),
            "property_type": extracted.get("property_type"),
            "configuration": extracted.get("configuration"),
            "location": extracted.get("location"),
            "asking_or_budget": extracted.get("asking_or_budget"),
            "area_sqft": extracted.get("area_sqft"),
            "legal_or_rera_status": extracted.get("legal_or_rera_status"),
            "possession_or_availability": extracted.get("possession_or_availability"),
            "extra_costs_mentioned": extracted.get("extra_costs_mentioned") or [],
            "price_metrics": price_metrics,
            "highlights": audit.get("verified_highlights") or extracted.get("highlights") or [],
            "stated_issues": extracted.get("stated_issues") or [],
            "hallucinations_removed": audit.get("hallucinations_removed") or [],
            "missed_details": audit.get("missed_details") or [],
            "gaps": audit.get("gaps") or [],
            "risk_flags": audit.get("risk_flags") or [],
            "past_visit_insights": [b.get("content", "")[:240] for b in past_visits],
            "prioritized_questions": strategy.prioritized_questions,
            "whatsapp_follow_up": strategy.whatsapp_broker_message,
            "email_subject": strategy.email_subject,
            "email_follow_up": strategy.email_follow_up,
        }

        session_id = state.get("session_id", "")
        if session_id:
            index_text = (
                f"{strategy.visit_summary}\n"
                f"Location: {extracted.get('location') or 'unknown'}\n"
                f"Gaps: {', '.join(g.get('field', '') for g in audit.get('gaps', []))}"
            )
            await index_session_memory(
                router,
                repo,
                session_id=session_id,
                use_case_id="real_estate",
                summary_text=index_text,
            )

        return {
            "structured_output": final_output,
            "clarifying_questions": strategy.prioritized_questions,
            "agent_events": [
                make_agent_event(
                    "real_estate_strategist",
                    "Drafting Deal Verdict & Broker Follow-Up",
                    role="Property Advisor",
                    provider=res.provider,
                    model=res.model,
                    duration_ms=elapsed_ms,
                    tools_used=["structured_schema:PropertyStrategistOutput", "pgvector_index"],
                    summary=strategy.scorecard_verdict[:180],
                    details={
                        "questions_count": len(strategy.prioritized_questions),
                        "email_subject": strategy.email_subject,
                    },
                )
            ],
        }

    graph = StateGraph(RealEstateState)
    graph.add_node("property_extractor_agent", property_extractor_agent)
    graph.add_node("site_audit_agent", site_audit_agent)
    graph.add_node("real_estate_clarify_gate", real_estate_clarify_gate)
    graph.add_node("advisor_strategist_agent", advisor_strategist_agent)

    graph.add_edge(START, "property_extractor_agent")
    graph.add_edge("property_extractor_agent", "site_audit_agent")
    graph.add_edge("site_audit_agent", "real_estate_clarify_gate")
    graph.add_conditional_edges(
        "real_estate_clarify_gate",
        route_after_gate,
        {
            "property_extractor_agent": "property_extractor_agent",
            "advisor_strategist_agent": "advisor_strategist_agent",
        },
    )
    graph.add_edge("advisor_strategist_agent", END)

    return graph.compile()
