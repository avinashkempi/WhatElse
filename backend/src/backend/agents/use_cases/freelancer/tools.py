"""Deterministic tools and pgvector memory helpers for the Freelancer subgraph."""

from __future__ import annotations

import re
from typing import Any

from backend.agents.memory import index_session_memory, lookup_similar_sessions
from backend.agents.use_cases.freelancer.schemas import ExtractedScope
from backend.agents.validation import confirmed
from backend.core.providers import ProviderRouter
from backend.db.repositories import SessionRepository


def score_scope_completeness(extracted: ExtractedScope) -> tuple[int, list[str]]:
    """Deterministically score scope readiness (0-100) across 5 mandatory pillars."""
    score = 0
    missing: list[str] = []

    if any(map(confirmed, extracted.deliverables)):
        score += 25
    else:
        missing.append("Deliverables")

    if confirmed(extracted.timeline):
        score += 20
    else:
        missing.append("Timeline")

    if confirmed(extracted.budget):
        score += 25
    else:
        missing.append("Budget & Payment Terms")

    if any(map(confirmed, extracted.acceptance_criteria)):
        score += 15
    else:
        missing.append("Acceptance Criteria")

    has_boundaries = bool(
        any(map(confirmed, extracted.exclusions))
        or confirmed(extracted.revision_terms)
    )
    if has_boundaries:
        score += 15
    else:
        missing.append("Exclusions / Revision Limits")

    return score, missing


def compute_freelancer_risk_metrics(extracted: ExtractedScope) -> dict[str, Any]:
    """Compute deterministic commercial & scope-creep risk indicators."""
    unbounded_revisions = not (confirmed(extracted.revision_terms))
    unpriced = not (confirmed(extracted.budget))
    undated = not (confirmed(extracted.timeline))
    no_exclusions = len(extracted.exclusions) == 0

    risk_points = (
        (30 if unpriced else 0)
        + (25 if unbounded_revisions else 0)
        + (20 if undated else 0)
        + (15 if no_exclusions else 0)
    )
    if risk_points >= 55:
        level = "high"
    elif risk_points >= 25:
        level = "medium"
    else:
        level = "low"

    return {
        "scope_creep_risk": level,
        "risk_score": risk_points,
        "deliverable_count": len(extracted.deliverables),
        "has_revision_cap": not unbounded_revisions,
        "has_payment_anchor": not unpriced,
    }


async def lookup_similar_briefs(
    router: ProviderRouter,
    repo: SessionRepository | None,
    transcript: str,
    session_id: str,
    limit: int = 2,
) -> list[dict[str, Any]]:
    """Retrieve similar past freelancer briefs from pgvector memory."""
    return await lookup_similar_sessions(
        router,
        repo,
        use_case_id="freelancer",
        query_text=transcript,
        session_id=session_id,
        limit=limit,
    )


async def index_completed_brief(
    router: ProviderRouter,
    repo: SessionRepository | None,
    *,
    session_id: str,
    summary_text: str,
) -> None:
    """Persist a completed freelancer brief summary into pgvector memory."""
    await index_session_memory(
        router,
        repo,
        session_id=session_id,
        use_case_id="freelancer",
        summary_text=summary_text,
    )

# Field ID -> coverage pillar, English question, Kannada question. Optional facts have no pillar.
BRIEF_FIELDS = {
    "deliverables": ("Deliverables", "What should be delivered?", "ಏನೇನು ತಯಾರಿಸಿ ಕೊಡಬೇಕು?", "क्या तैयार करके देना है?"),
    "timeline": ("Timeline", "When is delivery due?", "ಕೆಲಸ ಯಾವಾಗ ಮುಗಿಯಬೇಕು?", "काम कब तक पूरा करना है?"),
    "budget": ("Budget", "What is the agreed budget?", "ಒಪ್ಪಿದ ಬಜೆಟ್ ಎಷ್ಟು?", "सहमत बजट कितना है?"),
    "payment": ("Budget & Payment Terms", "How and when will payments be made?", "ಹಣವನ್ನು ಹೇಗೆ ಮತ್ತು ಯಾವಾಗ ಪಾವತಿಸುತ್ತಾರೆ?", "भुगतान कब और कैसे किया जाएगा?"),
    "acceptance": ("Acceptance Criteria", "How will the client approve the work?", "ಗ್ರಾಹಕರು ಕೆಲಸವನ್ನು ಹೇಗೆ ಅನುಮೋದಿಸುತ್ತಾರೆ?", "ग्राहक काम की मंज़ूरी कैसे देंगे?"),
    "revisions": ("Exclusions / Revision Limits", "How many revisions are included?", "ಎಷ್ಟು ತಿದ್ದುಪಡಿಗಳಿಗೆ ಅವಕಾಶವಿದೆ?", "कितने संशोधन शामिल हैं?"),
    "exclusions": ("Exclusions", "What is outside the scope?", "ಕೆಲಸದ ವ್ಯಾಪ್ತಿಯಲ್ಲಿ ಏನು ಸೇರಿಲ್ಲ?", "कौन से काम शामिल नहीं हैं?"),
    "support": ("", "How long is support included?", "ಎಷ್ಟು ಸಮಯ ಬೆಂಬಲ ಸಿಗುತ್ತದೆ?", "कितने समय तक सहायता दी जाएगी?"),
    "client_inputs": ("", "What will the client supply?", "ಗ್ರಾಹಕರು ಏನು ಒದಗಿಸುತ್ತಾರೆ?", "ग्राहक क्या उपलब्ध कराएंगे?"),
    "technology": ("", "Which integrations are required?", "ಯಾವ ತಂತ್ರಜ್ಞಾನಗಳು ಬೇಕು?", "किन सेवाओं को जोड़ना है?"),
}


def explicit_terms(text: str) -> dict[str, tuple[str, str]]:
    """Anchor clearly labelled amounts and durations before accepting model changes."""
    terms = {}
    for sentence in re.split(r"[!?\n]|\.(?!\d)", text):
        gateway = re.search(r"\b(Razorpay|Stripe|PayPal)\s+(?:ಬಳಸಿ|ಬಳಸಬೇಕು)", sentence, re.IGNORECASE)
        if gateway and not re.search("ಬೇಡ|ಅಲ್ಲ|ಬದಲಿಗೆ|ಬಳಸಬೇಡಿ", sentence):
            terms["technology"] = (f"Use {gateway[1]} for payments", "confirmed")
        if re.search(r"ಬಜೆಟ್|budget", sentence, re.IGNORECASE):
            amounts = re.findall(
                r"(?:ಬಜೆಟ್|budget)\s*(?:is|of|to|=|:)?\s*(?:INR|₹|Rs\.?)?\s*([\d,]+(?:\.\d+)?)\s*(lakh[s]?|k|crore[s]?)?(?![\d%])",
                sentence, re.IGNORECASE,
            )
            if re.search("ನಿರ್ಧರಿಸಿಲ್ಲ|ಗೊತ್ತಿಲ್ಲ|tbd|undecided|not (?:yet )?decided",sentence,re.IGNORECASE):
                terms["budget"] = ("Budget undecided", "unconfirmed")
            elif amounts:
                raw, scale = amounts[-1]
                factor = {"l":100000,"k":1000,"c":10000000}.get(scale[:1].lower(),1)
                amount = float(raw.replace(",", "")) * factor if raw.replace(",","") else 0
                if not (0 < amount <= 1e12) or re.search(r"ಅಲ್ಲ|\bnot\b|\bor\b|ಅಥವಾ|\d\s*[-–]\s*\d",sentence,re.IGNORECASE):
                    terms["budget"] = ("Confirm the budget", "conflicting")
                elif not re.search(r"[$€£]|USD|GBP|EUR",sentence,re.IGNORECASE) and (
                    "ಬಜೆಟ್" in sentence or re.search("INR|₹|rupees|lakh|crore",sentence,re.IGNORECASE)
                ):
                    terms["budget"] = (f"The budget is INR {amount:,.2f}".removesuffix(".00"),"confirmed")
        if re.search(r"ಅಲ್ಲ|ಅಥವಾ|ಬದಲಿಗೆ|\bor\b|\bnot\b",sentence,re.IGNORECASE):
            continue
        durations = re.findall(r"(\d+(?:\.\d+)?)\s*(ವಾರ|ತಿಂಗಳ|ತಿಂಗಳು|ದಿನ|ವರ್ಷ)",sentence)
        if len(durations) == 1 and confirmed(sentence):
            count, unit = durations[0]
            unit = {"ವಾರ":"week","ತಿಂಗಳ":"month","ತಿಂಗಳು":"month","ದಿನ":"day","ವರ್ಷ":"year"}[unit]
            duration = count + " " + unit + ("" if count == "1" else "s")
            if re.search("ಸಪೋರ್ಟ್|ಬೆಂಬಲ|support", sentence,re.IGNORECASE):
                terms["support"] = (f"Support lasts {duration}", "confirmed")
            elif re.search("ಮುಗಿಸ|ಮುಗಿಯ|ಸಮಯ|ಪೂರ್ಣಗೊಳಿಸ|ಗಡುವು|ಡೆಲಿವರಿ", sentence):
                terms["timeline"] = (f"Delivery is due in {duration}", "confirmed")
    return terms


def project_note(text: str) -> bool:
    """Unambiguous build requests can skip the three-way classification prompt."""
    return bool(re.search(r"website|web app|ವೆಬ್[‌ ]?ಸೈಟ್|ಇ-ಕಾಮರ್ಸ್",text,re.IGNORECASE)
                and re.search(r"ಬಜೆಟ್|ಮಾಡಿಸ|ಬೇಕು|build|develop|redesign|budget",text,re.IGNORECASE)
                and not re.search(r"\bBHK|RERA|apartment|ಆಸ್ತಿ",text,re.IGNORECASE))


def brief_metrics(values: dict[str,str]) -> dict:
    scope = ExtractedScope(client_summary="", budget=values.get("budget"), timeline=values.get("timeline"),
        revision_terms=values.get("revisions"), exclusions=[values["exclusions"]] if "exclusions" in values else [])
    return {"risk_metrics":compute_freelancer_risk_metrics(scope)}


def normalize_updates(changes: dict) -> None:
    """A checkout integration is not a client payment schedule."""
    payment = changes.get("payment")
    if not payment or payment["status"] != "confirmed":
        return
    text = payment["value"]
    if re.search(r"Razorpay|Stripe|PayPal|gateway", text, re.IGNORECASE) and not re.search(
        r"%|advance|deposit|upon|instal+l?ment|milestone|after|before|on delivery|net \d", text, re.IGNORECASE
    ):
        changes.setdefault("technology", payment)
        del changes["payment"]
