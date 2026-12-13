"""Canonical locales and conservative, offline script identification."""

import re
from collections import Counter

from pydantic import BaseModel, Field, field_validator

# Keep provider-specific codes out of persisted sessions.
WORKSPACE_LANGUAGES = ("kn-IN", "en-IN", "hi-IN")
LANGUAGES = {
    "kn-IN": ("Kannada", "ಕನ್ನಡ"),
    "en-IN": ("English", "English"),
    "hi-IN": ("Hindi", "हिन्दी"),
    "ta-IN": ("Tamil", "தமிழ்"),
    "te-IN": ("Telugu", "తెలుగు"),
    "ml-IN": ("Malayalam", "മലയാളം"),
    "mr-IN": ("Marathi", "मराठी"),
    "bn-IN": ("Bengali", "বাংলা"),
    "gu-IN": ("Gujarati", "ગુજરાતી"),
    "pa-IN": ("Punjabi", "ਪੰਜਾਬੀ"),
    "or-IN": ("Odia", "ଓଡ଼ିଆ"),
    "as-IN": ("Assamese", "অসমীয়া"),
    "ur-IN": ("Urdu", "اردو"),
    "ne-IN": ("Nepali", "नेपाली"),
    "kok-IN": ("Konkani", "कोंकणी"),
    "mai-IN": ("Maithili", "मैथिली"),
    "mni-IN": ("Manipuri", "ꯃꯤꯇꯩꯂꯣꯟ"),
    "ks-IN": ("Kashmiri", "کٲشُر"),
    "sa-IN": ("Sanskrit", "संस्कृतम्"),
    "sd-IN": ("Sindhi", "سنڌي"),
    "sat-IN": ("Santali", "ᱥᱟᱱᱛᱟᱲᱤ"),
    "brx-IN": ("Bodo", "बड़ो"),
    "doi-IN": ("Dogri", "डोगरी"),
}
DIRECT = {
    "kn-IN",
    "en-IN",
    "hi-IN",
    "ta-IN",
    "te-IN",
    "ml-IN",
    "mr-IN",
    "bn-IN",
    "gu-IN",
    "pa-IN",
    "or-IN",
}
BLOCKS = {
    0x900: "hi",
    0x980: "bn",
    0xA00: "pa",
    0xA80: "gu",
    0xB00: "or",
    0xB80: "ta",
    0xC00: "te",
    0xC80: "kn",
    0xD00: "ml",
    0x600: "ur",
    0x680: "ur",
    0x1C00: "sat",
    0xAB80: "mni",
}


def canonical(value: str | None) -> str | None:
    token = (value or "").strip().lower().replace("_", "-")
    if token in {"od", "od-in", "oriya"}:
        return "or-IN"
    if token in {"en-gb", "en-us"}:
        return "en-IN"
    for code, (name, _) in LANGUAGES.items():
        if token in {code.lower(), code.split("-")[0], name.lower()}:
            return code
    return None


def sarvam_code(code: str) -> str:
    return "od-IN" if code == "or-IN" else code


def detect(text: str) -> str | None:
    counts = Counter(
        code for c in text if c.isalpha() and (code := BLOCKS.get(ord(c) & ~127))
    )
    if counts:
        lang = counts.most_common(1)[0][0]
        if lang == "hi" and re.search("आहे|मला|पाहिजे|आम्ही", text):
            return "mr-IN"
        if lang == "bn" and re.search("[ৰৱ]", text):
            return "as-IN"
        return lang + "-IN"
    words = set(re.findall("[a-z]+", text.lower()))
    if (
        len(
            words
            & {
                "naale", "mugisi", "ivattu", "bekilla", "beku", "bekagutte", "maadi", "bekide",
                "nanage",
                "nange",
                "bekagide",
                "mane",
                "maadbeku",
                "illa",
                "ide",
                "naanu",
                "eshtu",
                "alli",
                "laksha",
                "matte",
            }
        )
        >= 2
    ):
        return "kn-IN"
    return "en-IN" if words else None


class Preferences(BaseModel):
    requested_language: str = "auto"
    detected_language: str | None = None
    output_language: str = "auto"
    language_confidence: float | None = Field(default=None, ge=0, le=1)

    @field_validator("requested_language", "detected_language", "output_language")
    @classmethod
    def valid_language(cls, value):
        if value is None or value == "auto":
            return value
        code = canonical(value)
        if not code:
            raise ValueError("Unsupported language")
        return code

    def resolve(self, text: str) -> dict:
        audio = canonical(self.detected_language)
        detected = audio or detect(text)
        conversation = (
            self.requested_language
            if self.requested_language != "auto"
            else detected or "en-IN"
        )
        return {
            "requested_language": self.requested_language,
            "detected_language": detected,
            "source": "manual"
            if self.requested_language != "auto"
            else "speech"
            if audio
            else "text",
            "language_confidence": self.language_confidence if audio else None,
            "conversation_language": conversation,
            "output_language": conversation
            if self.output_language == "auto"
            else self.output_language,
            "match_output": self.output_language == "auto",
        }


# A script check can catch unexpected English, but cannot distinguish languages
# sharing the same script. Allow regional alternatives for multi-script locales.
_SCRIPTS = {
    "mr": {"hi"},
    "ne": {"hi"},
    "mai": {"hi"},
    "sa": {"hi"},
    "brx": {"hi"},
    "doi": {"hi"},
    "kok": {"hi", "kn", "ml"},
    "as": {"bn"},
    "mni": {"mni", "bn"},
    "ks": {"ur", "hi"},
    "sd": {"ur", "hi"},
    "sat": {"sat", "bn", "or", "hi"},
}


def mismatched_prose(data: dict, context: dict):
    """Yield editable fields with clearly wrong scripts, excluding quotes and identifiers."""
    source = context["conversation_language"]
    target = context["output_language"]

    def fields():
        yield data, "question", source
        for key in ("gaps", "missing_information"):
            for gap in data.get(key, []):
                yield gap, "question", source
                yield gap, "why_it_matters", source
        for key in ("prioritized_questions", "suggested_next_steps"):
            for i in range(len(data.get(key, []))):
                yield data[key], i, source
        for key in (
            "summary",
            "scope_summary",
            "visit_summary",
            "whatsapp_follow_up",
            "whatsapp_broker_message",
            "email_follow_up",
            "draft_action_message",
            "scorecard_verdict",
            "email_subject",
        ):
            yield data, key, target

    for obj, key, language in fields():
        if isinstance(obj, dict) and key not in obj:
            continue
        value = obj[key]
        if not value:
            continue
        if language == "en-IN":
            matches = bool(re.search("[A-Za-z]", value))
        else:
            code = language.split("-")[0]
            scripts = _SCRIPTS.get(code, {code})
            native = sum(BLOCKS.get(ord(c) & ~127) in scripts and c.isalpha() for c in value)
            other = re.sub(r"\b(?:React|Shopify|Razorpay|WhatsApp|UPI|API|UI|UX|BHK)\b","",value, flags=re.IGNORECASE)
            matches = native > 0 and native * 3 >= len(re.findall("[a-zA-Z]",other))
        if not matches:
            yield obj, key, language
