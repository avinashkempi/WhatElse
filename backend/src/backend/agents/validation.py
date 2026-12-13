"""Shared checks on candidate answers before scoring and gap resolution."""
import re

_UNSET = re.compile(
    r"\b(?:tbd|tbc|unknown|undecided|uncertain|pending|unconfirmed|unsure|not (?:yet )?"
    r"(?:decided|sure|confirmed|specified|provided|fixed|finali[sz]ed|known)|"
    r"to be (?:decided|confirmed)|asap|as soon as possible|soon|later|unlimited)\b"
    r"|तय नहीं|पता नहीं|निश्चित नहीं|बाद में|ನಿರ್ಧರಿಸಿಲ್ಲ|ಗೊತ್ತಿಲ್ಲ|ಆದಷ್ಟು ಬೇಗ|ಖಚಿತವಾಗಿಲ್ಲ|ನಂತರ ಹೇಳ|ಮಿತಿಯಿಲ್ಲ|ತಿಳಿದಿಲ್ಲ|ನಿಗದಿಯಾಗಿಲ್ಲ",
    re.IGNORECASE,
)


def confirmed(value: str | None) -> bool:
    return bool(value and value.strip() and not _UNSET.search(value))
