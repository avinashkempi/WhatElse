"""Deterministic real-estate scoring and price-per-sqft calculation tools."""

from __future__ import annotations

import re
from typing import Any

from backend.agents.use_cases.real_estate.schemas import PropertyExtract
from backend.kannada import normalize_amounts


def _parse_indian_currency_inr(text: str | None) -> float | None:
    """Parse common price notations like '1.35 Cr', '85 Lakhs', '45k' into INR."""
    if not text:
        return None
    cleaned = normalize_amounts(text).replace(",", "").lower()
    match = re.search(r"(\d+(?:\.\d+)?)\s*(cr|crore|crores|l|lac|lakh|lakhs|k)?", cleaned)
    if not match:
        return None
    num = float(match.group(1))
    unit = match.group(2) or ""
    if unit.startswith("cr"):
        return num * 10_000_000
    if unit.startswith("l"):
        return num * 100_000
    if unit == "k":
        return num * 1_000
    return num if num >= 1000 else None


def _parse_area_sqft(text: str | None) -> float | None:
    """Parse square footage from strings like '1,450 sq ft' or '1200 sqft'."""
    if not text:
        return None
    cleaned = text.replace(",", "").lower()
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:sq\.?\s*ft|sqft|sft)?", cleaned)
    if not match:
        return None
    val = float(match.group(1))
    return val if val >= 50 else None


def calculate_price_metrics(extracted: PropertyExtract) -> dict[str, Any]:
    """Deterministically compute price/rent per sq.ft when price and area are present."""
    price_inr = _parse_indian_currency_inr(extracted.asking_or_budget)
    sqft = _parse_area_sqft(extracted.area_sqft or extracted.configuration)
    per_sqft = round(price_inr / sqft, 2) if (price_inr and sqft) else None
    return {
        "parsed_amount_inr": price_inr,
        "parsed_area_sqft": sqft,
        "price_per_sqft_inr": per_sqft,
    }


def score_property_readiness(extracted: PropertyExtract) -> tuple[int, list[str], dict[str, Any]]:
    """Deterministically score site-visit completeness (0-100) across 5 property pillars."""
    score = 0
    missing: list[str] = []

    if extracted.property_type or extracted.configuration:
        score += 20
    else:
        missing.append("Property Type / Config")

    if extracted.location and extracted.location.strip():
        score += 20
    else:
        missing.append("Location / Micro-market")

    if extracted.asking_or_budget and extracted.asking_or_budget.strip():
        score += 25
    else:
        missing.append("Asking Price / Budget")

    if extracted.legal_or_rera_status and extracted.legal_or_rera_status.strip():
        score += 20
    else:
        missing.append("RERA / Title / OC Status")

    if extracted.extra_costs_mentioned or (
        extracted.possession_or_availability and extracted.possession_or_availability.strip()
    ):
        score += 15
    else:
        missing.append("Possession & Hidden Charges")

    metrics = calculate_price_metrics(extracted)
    return score, missing, metrics
