"""Deterministic real-estate scoring and price-per-sqft calculation tools."""

from __future__ import annotations

import re
from typing import Any

from backend.agents.use_cases.real_estate.schemas import PropertyExtract
from backend.agents.validation import confirmed
from backend.kannada import normalize_amounts


def _parse_indian_currency_inr(text: str | None) -> float | None:
    """Parse common price notations like '1.35 Cr', '85 Lakhs', '45k' into INR."""
    if not text:
        return None
    cleaned = normalize_amounts(text).replace(",", "").lower()
    if "ಅಲ್ಲ" in cleaned or not confirmed(cleaned):
        return None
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

    if confirmed(extracted.property_type) or confirmed(extracted.configuration):
        score += 20
    else:
        missing.append("Property Type / Config")

    if confirmed(extracted.location):
        score += 20
    else:
        missing.append("Location / Micro-market")

    if confirmed(extracted.asking_or_budget):
        score += 25
    else:
        missing.append("Asking Price / Budget")

    if confirmed(extracted.legal_or_rera_status):
        score += 20
    else:
        missing.append("RERA / Title / OC Status")

    if any(map(confirmed, extracted.extra_costs_mentioned)) or (
        confirmed(extracted.possession_or_availability)
    ):
        score += 15
    else:
        missing.append("Possession & Hidden Charges")

    metrics = calculate_price_metrics(extracted)
    return score, missing, metrics

BRIEF_FIELDS = {
    "property": ("Property Type / Config", "What kind of property is it?", "ಇದು ಯಾವ ರೀತಿಯ ಆಸ್ತಿ?", "यह किस प्रकार की संपत्ति है?"),
    "location": ("Location", "Where is the property?", "ಆಸ್ತಿ ಎಲ್ಲಿದೆ?", "संपत्ति कहाँ है?"),
    "price": ("Asking Price", "What is the asking price or rent?", "ಬೆಲೆ ಅಥವಾ ಬಾಡಿಗೆ ಎಷ್ಟು?", "कीमत या किराया कितना है?"),
    "legal": ("RERA / Title", "Which documents were verified?", "ಯಾವ ದಾಖಲೆಗಳನ್ನು ಪರಿಶೀಲಿಸಲಾಗಿದೆ?", "किन दस्तावेज़ों की जाँच हुई है?"),
    "availability": ("Possession", "When is it available?", "ಯಾವಾಗ ಲಭ್ಯವಾಗುತ್ತದೆ?", "यह कब उपलब्ध होगी?"),
    "costs": ("Possession & Hidden Charges", "What other costs apply?", "ಹೆಚ್ಚುವರಿ ವೆಚ್ಚಗಳು ಯಾವುವು?", "अन्य खर्च क्या हैं?"),
    "area": ("", "What is the area in square feet?", "ವಿಸ್ತೀರ್ಣ ಎಷ್ಟು ಚದರ ಅಡಿ?", "क्षेत्रफल कितने वर्ग फुट है?"),
    "observations": ("", "What stood out during the visit?", "ಭೇಟಿಯಲ್ಲಿ ಗಮನಿಸಿದ ವಿಷಯಗಳೇನು?", "दौरे में क्या खास लगा?"),
}


def brief_metrics(values: dict[str,str]) -> dict:
    return {"price_metrics":calculate_price_metrics(PropertyExtract(
        asking_or_budget=values.get("price"), area_sqft=values.get("area")
    ))}
