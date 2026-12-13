"""LangGraph subgraph for the 3-agent Freelancer workflow with smart interrupt/resume."""

from __future__ import annotations

import time
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from backend.agents.state import (
    BaseAgentState,
    combined_transcript,
    compact_json,
    language_options,
    make_agent_event,
    prune_resolved_gaps,
)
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
    compute_freelancer_risk_metrics,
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
    risk_metrics: dict[str, Any]
    skip_clarification: bool


def build_freelancer_subgraph(
    router: ProviderRouter,
    repo: SessionRepository | None = None,
):
    """Compile the 3-agent Freelancer subgraph (Extractor -> Auditor -> Gate -> Strategist)."""

    async def extractor_agent(state: FreelancerState) -> dict[str, Any]:
        t0 = time.monotonic()
        full_text = combined_transcript(state)
        res = await router.invoke_llm(
            [
                SystemMessage(content=EXTRACTOR_PROMPT),
                HumanMessage(content=f"Spoken brief transcript:\n{full_text}"),
            ],
            tier="fast",
            **language_options(state),
            structured_schema=ExtractedScope,
            temperature=0.1,
        )
        extracted: ExtractedScope = res.output
        elapsed_ms = int((time.monotonic() - t0) * 1000)
        return {
            "extracted_scope": extracted.model_dump(),
            "agent_events": [
                make_agent_event(
                    "freelancer_extractor",
                    "Extracting Requirements",
                    role="Requirement Extractor",
                    provider=res.provider,
                    model=res.model,
                    duration_ms=elapsed_ms,
                    input_tokens=res.input_tokens,
                    output_tokens=res.output_tokens,
                    cached_tokens=res.cached_tokens,
                    total_tokens=res.total_tokens,
                    tools_used=["structured_schema:ExtractedScope"],
                    summary=extracted.client_summary,
                    details={
                        "deliverables": extracted.deliverables,
                        "timeline": extracted.timeline,
                        "budget": extracted.budget,
                        "explicit_quotes": extracted.explicit_quotes[:4],
                    },
                    deliverables_count=len(extracted.deliverables),
                )
            ],
        }

    def route_after_extract(state: FreelancerState) -> str:
        """Skip full LLM re-audit on clarify-resume or focused /refine turns."""
        has_updates = bool(state.get("follow_up_answers"))
        has_prior_audit = bool(state.get("audit_report")) or (
            bool(state.get("is_refine")) and bool(state.get("prior_output"))
        )
        if has_updates and has_prior_audit:
            return "refresh_metrics"
        return "gap_auditor_agent"

    async def refresh_metrics(state: FreelancerState) -> dict[str, Any]:
        """Deterministically recompute completeness & prune resolved gaps (0 LLM tokens)."""
        extracted = ExtractedScope.model_validate(state.get("extracted_scope") or {})
        score, missing_pillars = score_scope_completeness(extracted)
        risk_metrics = compute_freelancer_risk_metrics(extracted)
        prior_audit = dict(state.get("audit_report") or {})
        prior_output = dict(state.get("prior_output") or {})
        raw_gaps = list(prior_audit.get("gaps") or prior_output.get("gaps") or [])
        remaining_gaps = prune_resolved_gaps(
            raw_gaps,
            completeness_score=score,
            missing_pillars=missing_pillars,
            follow_up_answers=list(state.get("follow_up_answers") or []),
        )
        updated_audit = {
            "verified_deliverables": extracted.deliverables
            or prior_audit.get("verified_deliverables")
            or [],
            "hallucinations_removed": prior_audit.get("hallucinations_removed") or [],
            "missed_constraints": prior_audit.get("missed_constraints") or [],
            "gaps": remaining_gaps,
            "risk_flags": prior_audit.get("risk_flags") or prior_output.get("risk_flags") or [],
        }
        return {
            "audit_report": updated_audit,
            "missing_pillars": missing_pillars,
            "risk_metrics": risk_metrics,
            "completeness_score": score,
            "missing_gaps": remaining_gaps,
            "clarifying_questions": [g.get("question", "") for g in remaining_gaps[:4]],
            "agent_events": [
                make_agent_event(
                    "freelancer_gap_auditor",
                    "Auditing Gaps & Risks",
                    role="Gap & Risk Critic",
                    duration_ms=0,
                    tools_used=["score_scope_completeness", "delta_gap_prune"],
                    summary=(
                        f"Readiness {score}% · {len(remaining_gaps)} gaps · "
                        f"Scope-creep risk: {risk_metrics['scope_creep_risk']}"
                    ),
                    completeness_score=score,
                    gaps_found=len(remaining_gaps),
                )
            ],
        }

    async def gap_auditor_agent(state: FreelancerState) -> dict[str, Any]:
        t0 = time.monotonic()
        full_text = combined_transcript(state)
        extracted = ExtractedScope.model_validate(state.get("extracted_scope") or {})
        score, missing_pillars = score_scope_completeness(extracted)
        risk_metrics = compute_freelancer_risk_metrics(extracted)

        past_briefs = await lookup_similar_briefs(
            router,
            repo,
            full_text,
            session_id=state.get("session_id", ""),
            limit=2,
        )
        past_context = (
            "\n".join(f"- {b.get('content', '')[:180]}" for b in past_briefs)
            if past_briefs
            else "None"
        )

        compact_ext = extracted.model_dump(exclude={"explicit_quotes"})
        audit_input = (
            f"RAW:{full_text}\n"
            f"EXTRACTION:{compact_json(compact_ext)}\n"
            f"SCORE:{score}/100|MISSING:{compact_json(missing_pillars)}|"
            f"RISK:{compact_json(risk_metrics)}\n"
            f"PAST:{past_context}"
        )
        res = await router.invoke_llm(
            [
                SystemMessage(content=GAP_AUDITOR_PROMPT),
                HumanMessage(content=audit_input),
            ],
            tier="reasoning",
            **language_options(state),
            structured_schema=AuditReport,
            temperature=0.1,
        )
        audit: AuditReport = res.output
        gaps_dicts = [g.model_dump() for g in audit.gaps]
        questions = [g.question for g in audit.gaps[:4]]
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        tools = ["score_scope_completeness", "compute_freelancer_risk_metrics"]
        if past_briefs:
            tools.append("pgvector_past_briefs")

        return {
            "audit_report": audit.model_dump(),
            "past_briefs": past_briefs,
            "missing_pillars": missing_pillars,
            "risk_metrics": risk_metrics,
            "completeness_score": score,
            "missing_gaps": gaps_dicts,
            "clarifying_questions": questions,
            "agent_events": [
                make_agent_event(
                    "freelancer_gap_auditor",
                    "Auditing Gaps & Risks",
                    role="Gap & Risk Critic",
                    provider=res.provider,
                    model=res.model,
                    duration_ms=elapsed_ms,
                    input_tokens=res.input_tokens,
                    output_tokens=res.output_tokens,
                    cached_tokens=res.cached_tokens,
                    total_tokens=res.total_tokens,
                    tools_used=tools,
                    summary=(
                        f"Readiness {score}% · {len(gaps_dicts)} gaps · "
                        f"Scope-creep risk: {risk_metrics['scope_creep_risk']}"
                    ),
                    details={
                        "completeness_score": score,
                        "missing_pillars": missing_pillars,
                        "risk_metrics": risk_metrics,
                        "hallucinations_removed": audit.hallucinations_removed,
                        "missed_constraints": audit.missed_constraints,
                        "past_matches": len(past_briefs),
                    },
                    completeness_score=score,
                    gaps_found=len(gaps_dicts),
                    past_matches=len(past_briefs),
                )
            ],
        }

    async def clarify_gate(state: FreelancerState) -> dict[str, Any]:
        score = state.get("completeness_score", 0)
        missing_pillars = state.get("missing_pillars") or []
        questions = state.get("clarifying_questions") or []
        existing_answers = list(state.get("follow_up_answers") or [])
        already_skipped = bool(state.get("skip_clarification"))
        is_refine = bool(state.get("is_refine"))

        # Smart interrupt: pause once only when critically underspecified (< 55 and 2+ pillars missing)
        # and never interrupt during multi-turn refine updates.
        should_interrupt = (
            score < 55
            and len(missing_pillars) >= 2
            and bool(questions)
            and not existing_answers
            and not already_skipped
            and not is_refine
        )
        if should_interrupt:
            resume_payload = interrupt(
                {
                    "type": "clarification_needed",
                    "use_case_id": "freelancer",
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
                        "Received Follow-Up Clarification",
                        role="Human-in-the-Loop Gate",
                        summary=answer_text[:140],
                    )
                ],
            }

        return {}

    def route_after_gate(state: FreelancerState) -> str:
        if (
            state.get("follow_up_answers")
            and not state.get("skip_clarification")
            and state.get("agent_events")
            and state["agent_events"][-1].get("label") == "Received Follow-Up Clarification"
        ):
            return "extractor_agent"
        return "strategist_agent"

    async def strategist_agent(state: FreelancerState) -> dict[str, Any]:
        t0 = time.monotonic()
        extracted = state.get("extracted_scope") or {}
        audit = state.get("audit_report") or {}
        score = state.get("completeness_score", 0)
        missing_pillars = state.get("missing_pillars") or []
        past_briefs = state.get("past_briefs") or []
        risk_metrics = state.get("risk_metrics") or {}

        merged_context = {
            "summary": extracted.get("client_summary"),
            "deliverables": audit.get("verified_deliverables") or extracted.get("deliverables") or [],
            "tech_constraints": extracted.get("tech_constraints") or [],
            "timeline": extracted.get("timeline"),
            "budget": extracted.get("budget"),
            "revision_terms": extracted.get("revision_terms"),
            "exclusions": extracted.get("exclusions") or [],
            "acceptance_criteria": extracted.get("acceptance_criteria") or [],
            "missed_constraints": audit.get("missed_constraints") or [],
            "gaps": audit.get("gaps") or [],
            "risk_flags": audit.get("risk_flags") or [],
        }
        strategist_input = (
            f"VERIFIED:{compact_json(merged_context)}\n"
            f"SCORE:{score}/100|MISSING:{compact_json(missing_pillars)}|"
            f"RISK:{compact_json(risk_metrics)}"
        )
        res = await router.invoke_llm(
            [
                SystemMessage(content=STRATEGIST_PROMPT),
                HumanMessage(content=strategist_input),
            ],
            tier="reasoning",
            **language_options(state),
            structured_schema=StrategistOutput,
            temperature=0.2,
        )
        strategy: StrategistOutput = res.output
        elapsed_ms = int((time.monotonic() - t0) * 1000)

        final_output = {
            "use_case_id": "freelancer",
            "summary": strategy.scope_summary,
            "completeness_score": score,
            "missing_pillars": missing_pillars,
            "risk_metrics": risk_metrics,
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
        if session_id and not state.get("skip_memory_index"):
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
                    role="Follow-Up Strategist",
                    provider=res.provider,
                    model=res.model,
                    duration_ms=elapsed_ms,
                    input_tokens=res.input_tokens,
                    output_tokens=res.output_tokens,
                    cached_tokens=res.cached_tokens,
                    total_tokens=res.total_tokens,
                    tools_used=["structured_schema:StrategistOutput", "pgvector_index"],
                    summary=strategy.scope_summary[:180],
                    details={
                        "questions_count": len(strategy.prioritized_questions),
                        "email_subject": strategy.email_subject,
                    },
                )
            ],
        }

    graph = StateGraph(FreelancerState)
    graph.add_node("extractor_agent", extractor_agent)
    graph.add_node("refresh_metrics", refresh_metrics)
    graph.add_node("gap_auditor_agent", gap_auditor_agent)
    graph.add_node("clarify_gate", clarify_gate)
    graph.add_node("strategist_agent", strategist_agent)

    graph.add_edge(START, "extractor_agent")
    graph.add_conditional_edges(
        "extractor_agent",
        route_after_extract,
        {"refresh_metrics": "refresh_metrics", "gap_auditor_agent": "gap_auditor_agent"},
    )
    graph.add_edge("refresh_metrics", "strategist_agent")
    graph.add_edge("gap_auditor_agent", "clarify_gate")
    graph.add_conditional_edges(
        "clarify_gate",
        route_after_gate,
        {"extractor_agent": "extractor_agent", "strategist_agent": "strategist_agent"},
    )
    graph.add_edge("strategist_agent", END)

    return graph.compile()
