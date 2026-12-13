"""Deterministic clarity & 5W1H tools for the Generic Universal Gap Finder."""

from __future__ import annotations

import re

from backend.agents.use_cases.generic.schemas import GenericFacts


def score_generic_clarity(
    facts: GenericFacts, raw_text: str
) -> tuple[int, list[str], dict[str, bool]]:
    """Deterministically score note clarity (0-100) using 5W1H and constraint signals."""
    lower = raw_text.lower()
    checks = {
        "has_clear_goal": bool(facts.intent.strip()),
        "has_concrete_facts": len(facts.key_facts) >= 2,
        "has_timeline_or_date": bool(
            re.search(
                r"ಇಂದು|ನಾಳೆ|ವಾರ|ತಿಂಗಳ|ವರ್ಷ|ದಿನಾಂಕ|ಗಡುವು|\b(today|tomorrow|week|month|year|monday|tuesday|wednesday|thursday|friday|"
                r"saturday|sunday|q[1-4]|deadline|by\s+\w+|\d+\s*(?:days?|weeks?|months?))\b",
                lower,
            )
        ),
        "has_owner_or_people": bool(
            re.search(
                r"ನಾನು|ನಾವು|ತಂಡ|ಗ್ರಾಹಕ|ಮಾಲೀಕ|\b(team|friend|founder|partner|i|we|they|client|vendor|owner|lead)\b",
                lower,
            )
        ),
        "has_numbers_or_budget": bool(
            re.search(
                r"ಲಕ್ಷ|ಕೋಟಿ|ಸಾವಿರ|ರೂಪಾಯಿ|(\$|₹|€|£|\d+k|\d+\s*(?:lakh|cr|seats?|people|users?))",
                lower,
            )
        ),
    }
    weights = {
        "has_clear_goal": 25,
        "has_concrete_facts": 25,
        "has_timeline_or_date": 20,
        "has_owner_or_people": 15,
        "has_numbers_or_budget": 15,
    }
    missing_labels = {
        "has_clear_goal": "Clear Goal",
        "has_concrete_facts": "Concrete Constraints",
        "has_timeline_or_date": "Timeline / Target Date",
        "has_owner_or_people": "Owners / Stakeholders",
        "has_numbers_or_budget": "Budget / Scale Numbers",
    }
    score = sum(weights[k] for k, ok in checks.items() if ok)
    missing = [missing_labels[k] for k, ok in checks.items() if not ok]
    return score, missing, checks

BRIEF_FIELDS = {
    "goal": ("Clear Goal", "What outcome do you want?", "ನಿಮ್ಮ ಉದ್ದೇಶವೇನು?", "आप क्या हासिल करना चाहते हैं?"),
    "details": ("Concrete Constraints", "Which details are confirmed?", "ಯಾವ ವಿವರಗಳು ಖಚಿತವಾಗಿವೆ?", "किन बातों की पुष्टि हो चुकी है?"),
    "timeline": ("Timeline", "When should this happen?", "ಇದು ಯಾವಾಗ ನಡೆಯಬೇಕು?", "यह कब होना चाहिए?"),
    "owners": ("Owners", "Who is responsible?", "ಜವಾಬ್ದಾರಿ ಯಾರದು?", "ज़िम्मेदारी किसकी है?"),
    "budget": ("Budget / Scale", "What is the budget or scale?", "ಬಜೆಟ್ ಅಥವಾ ಪ್ರಮಾಣ ಎಷ್ಟು?", "बजट या पैमाना क्या है?"),
}
