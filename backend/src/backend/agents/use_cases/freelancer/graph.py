"""LangGraph subgraph for the 3-agent Freelancer workflow with interrupt/resume."""

from __future__ import annotations

import json
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from backend.agents.state import BaseAgentState, combined_transcript, make_agent_event
from backend.agents.use_cases.freelancer.prompts import (
    EXTRACTOR_PROMPT,
    GAP_AUDITOR_PROMPT,
    STRATEGIST_PROMPT,
)
from backend.agents.use_cases.freelancer.schemas import (
    AuditReport,
    ExtractedScope,
    StrategistOutput,
)
from backend.agents.use_cases.freelancer.tools import (
    index_completed_brief,
    lookup_similar_briefs,
    score_scope_completeness,
)
from backend.core.providers import ProviderRouter
from backend.db.repositories import SessionRepository


class FreelancerState(BaseAgentState, total=False):
    """Extended state internal to the Freelancer 3-agent subgraph."""

    extracted_scope: dict[str, Any]
    audit_report: dict[str, Any]
    past_briefs: list[dict[str, Any]]
    missing_pillars: list[str]
    skip_clarification: bool


def build_freelancer_subgraph(
    router: ProviderRouter,
    repo: SessionRepository | None = None,
):
    """Compile the 3-agent Freelancer subgraph (Extractor -> Auditor -> Gate -> Strategist)."""

    async def extractor_agent(state: FreelancerState) -> dict[str, Any]:
        full_text = combined_transcript(state)
        res = await router.invoke_llm(
            [
                SystemMessage(content=EXTRACTOR_PROMPT),
                HumanMessage(content=f"Spoken brief transcript:\n{full_text}"),
            ],
            tier="reasoning",
            structured_schema=ExtractedScope,
            temperature=0.1,
        )
        extracted: ExtractedScope = res.output
        return {
            "extracted_scope": extracted.model_dump(),
            "agent_events": [
                make_agent_event(
                    "freelancer_extractor",
                    "Extracting Requirements",
                    provider=res.provider,
                    model=res.model,
                    deliverables_count=len(extracted.deliverables),
                )
            ],
        }

    async def gap_auditor_agent(state: FreelancerState) -> dict[str, Any]:
        full_text = combined_transcript(state)
        extracted = ExtractedScope.model_validate(state.get("extracted_scope") or {})
        score, missing_pillars = score_scope_completeness(extracted)

        past_briefs = await lookup_similar_briefs(
            router,
            repo,
            full_text,
            session_id=state.get("session_id", ""),
        )
        past_context = (
            "\n".join(f"- {b.get('content', '')[:300]}" for b in past_briefs)
            if past_briefs
            else "None found."
        )

        audit_input = (
            f"RAW TRANSCRIPT:\n{full_text}\n\n"
            f"AGENT 1 EXTRACTION:\n{json.dumps(extracted.model_dump(), indent=2)}\n\n"
            f"COMPLETENESS SCORE: {score}/100\n"
            f"MISSING MANDATORY PILLARS: {missing_pillars}\n\n"
            f"SIMILAR PAST BRIEFS FROM MEMORY:\n{past_context}"
        )
        res = await router.invoke_llm(
            [
                SystemMessage(content=GAP_AUDITOR_PROMPT),
                HumanMessage(content=audit_input),
            ],
            tier="reasoning",
            structured_schema=AuditReport,
            temperature=0.1,
        )
        audit: AuditReport = res.output
        gaps_dicts = [g.model_dump() for g in audit.gaps]
        questions = [g.question for g in audit.gaps[:4]]

        return {
            "audit_report": audit.model_dump(),
            "past_briefs": past_briefs,
            "missing_pillars": missing_pillars,
            "completeness_score": score,
            "missing_gaps": gaps_dicts,
            "clarifying_questions": questions,
            "agent_events": [
                make_agent_event(
                    "freelancer_gap_auditor",
                    "Auditing Gaps & Risks",
                    provider=res.provider,
                    model=res.model,
                    completeness_score=score,
                    gaps_found=len(gaps_dicts),
                    past_matches=len(past_briefs),
                )
            ],
        }

    async def clarify_gate(state: FreelancerState) -> dict[str, Any]:
        score = state.get("completeness_score", 0)
        questions = state.get("clarifying_questions") or []
        existing_answers = list(state.get("follow_up_answers") or [])
        already_skipped = bool(state.get("skip_clarification"))

        # Pause once for user clarification when critical fields are missing.
        if score < 70 and questions and not existing_answers and not already_skipped:
            resume_payload = interrupt(
                {
                    "type": "clarification_needed",
                    "use_case_id": "freelancer",
                    "completeness_score": score,
                    "missing_pillars": state.get("missing_pillars") or [],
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
                        )
                    ],
                }

            return {
                "follow_up_answers": [*existing_answers, answer_text],
                "agent_events": [
                    make_agent_event(
                        "clarify_gate",
                        "Received Follow-Up Clarification",
                    )
                ],
            }

        return {}

    def route_after_gate(state: FreelancerState) -> str:
        # Re-extract only if we just collected a fresh follow-up answer and haven't finalized yet.
        if (
            state.get("follow_up_answers")
            and not state.get("skip_clarification")
            and state.get("agent_events")
            and state["agent_events"][-1].get("label") == "Received Follow-Up Clarification"
        ):
            return "extractor_agent"
        return "strategist_agent"

    async def strategist_agent(state: FreelancerState) -> dict[str, Any]:
        extracted = state.get("extracted_scope") or {}
        audit = state.get("audit_report") or {}
        score = state.get("completeness_score", 0)
        missing_pillars = state.get("missing_pillars") or []
        past_briefs = state.get("past_briefs") or []

        strategist_input = (
            f"VERIFIED EXTRACTION:\n{json.dumps(extracted, indent=2)}\n\n"
            f"AUDIT REPORT:\n{json.dumps(audit, indent=2)}\n\n"
            f"COMPLETENESS SCORE: {score}/100\n"
            f"MISSING PILLARS: {missing_pillars}"
        )
        res = await router.invoke_llm(
            [
                SystemMessage(content=STRATEGIST_PROMPT),
                HumanMessage(content=strategist_input),
            ],
            tier="reasoning",
            structured_schema=StrategistOutput,
            temperature=0.2,
        )
        strategy: StrategistOutput = res.output

        final_output = {
            "use_case_id": "freelancer",
            "summary": strategy.scope_summary,
            "completeness_score": score,
            "missing_pillars": missing_pillars,
            "deliverables": audit.get("verified_deliverables") or extracted.get("deliverables") or [],
            "tech_constraints": extracted.get("tech_constraints") or [],
            "timeline": extracted.get("timeline"),
            "budget": extracted.get("budget"),
            "revision_terms": extracted.get("revision_terms"),
            "exclusions": extracted.get("exclusions") or [],
            "acceptance_criteria": extracted.get("acceptance_criteria") or [],
            "hallucinations_removed": audit.get("hallucinations_removed") or [],
            "missed_constraints": audit.get("missed_constraints") or [],
            "gaps": audit.get("gaps") or [],
            "risk_flags": audit.get("risk_flags") or [],
            "past_brief_insights": [b.get("content", "")[:240] for b in past_briefs],
            "prioritized_questions": strategy.prioritized_questions,
            "whatsapp_follow_up": strategy.whatsapp_follow_up,
            "email_subject": strategy.email_subject,
            "email_follow_up": strategy.email_follow_up,
        }

        session_id = state.get("session_id", "")
        if session_id:
            index_text = (
                f"{strategy.scope_summary}\n"
                f"Gaps: {', '.join(g.get('field', '') for g in audit.get('gaps', []))}"
            )
            await index_completed_brief(
                router, repo, session_id=session_id, summary_text=index_text
            )

        return {
            "structured_output": final_output,
            "clarifying_questions": strategy.prioritized_questions,
            "agent_events": [
                make_agent_event(
                    "freelancer_strategist",
                    "Drafting Scope & Client Follow-Up",
                    provider=res.provider,
                    model=res.model,
                )
            ],
        }

    graph = StateGraph(FreelancerState)
    graph.add_node("extractor_agent", extractor_agent)
    graph.add_node("gap_auditor_agent", gap_auditor_agent)
    graph.add_node("clarify_gate", clarify_gate)
    graph.add_node("strategist_agent", strategist_agent)

    graph.add_edge(START, "extractor_agent")
    graph.add_edge("extractor_agent", "gap_auditor_agent")
    graph.add_edge("gap_auditor_agent", "clarify_gate")
    graph.add_conditional_edges(
        "clarify_gate",
        route_after_gate,
        {"extractor_agent": "extractor_agent", "strategist_agent": "strategist_agent"},
    )
    graph.add_edge("strategist_agent", END)

    return graph.compile()
