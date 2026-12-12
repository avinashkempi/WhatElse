"""Record or refresh committed demo_cache/*.json fixtures from live LLM runs.

Usage:
    cd backend && uv run python scripts/record_demo_cache.py
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from langgraph.checkpoint.memory import MemorySaver

from backend.agents.orchestrator import build_orchestrator_graph
from backend.api.sessions import _sanitize_public_trace_event
from backend.config import get_settings
from backend.core.providers import ProviderRouter

DEMO_SAMPLES: dict[str, str] = {
    "freelancer": (
        "Just got off a call with a D2C skincare founder. They want a Shopify storefront "
        "redesign with custom quiz flow and Razorpay checkout. Need it live before Diwali, "
        "budget around 90k INR, didn't lock revision limits yet."
    ),
    "real_estate": (
        "Visited a 3 BHK apartment in Whitefield today, 1,450 sq ft carpet area, builder "
        "asking 1.35 Cr. Great natural light and walking distance to metro, but they haven't "
        "shared the RERA ID or car parking cost yet."
    ),
    "generic": (
        "Thinking about running a weekend AI builders meetup in Indiranagar next month with "
        "40 seats, lightning demos, and coffee sponsors, but haven't locked venue or pricing."
    ),
}

DEMO_CACHE_DIR = Path(__file__).resolve().parents[1] / "src" / "backend" / "agents" / "demo_cache"


async def record_all() -> None:
    settings = get_settings()
    router = ProviderRouter(settings=settings)
    graph = build_orchestrator_graph(router, checkpointer=MemorySaver())
    DEMO_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    for sample_id, transcript in DEMO_SAMPLES.items():
        thread_id = f"record-demo-{sample_id}"
        out = await graph.ainvoke(
            {
                "session_id": f"demo-{sample_id}",
                "thread_id": thread_id,
                "transcript": transcript,
            },
            config={"configurable": {"thread_id": thread_id}},
        )
        raw_events = out.get("agent_events") or []
        tokens_used = sum(int(e.get("total_tokens") or 0) for e in raw_events)
        agent_steps = [_sanitize_public_trace_event(e) for e in raw_events]
        payload = {
            "sample_id": sample_id,
            "transcript": transcript,
            "use_case_id": out.get("route_use_case", sample_id),
            "confidence": out.get("route_confidence", 0.9),
            "completeness_score": out.get("completeness_score", 0),
            "tokens_used": tokens_used,
            "missing_gaps": out.get("missing_gaps") or [],
            "agent_steps": agent_steps,
            "structured_output": out.get("structured_output") or {},
        }
        target = DEMO_CACHE_DIR / f"{sample_id}.json"
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"Recorded {target} (tokens_used={tokens_used})")


if __name__ == "__main__":
    asyncio.run(record_all())
