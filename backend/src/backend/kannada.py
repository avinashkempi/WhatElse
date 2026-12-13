"""Normalize scale expressions on a working copy, keeping the transcript untouched."""
import re
import unicodedata
from decimal import Decimal

_NUMBERS = {
    "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5,
    "ಆರು": 6, "ಏಳು": 7, "ಎಂಟು": 8, "ಒಂಬತ್ತು": 9, "ಹತ್ತು": 10,
    "ಹನ್ನೊಂದು": 11, "ಹನ್ನೆರಡು": 12, "ಹದಿಮೂರು": 13, "ಹದಿನಾಲ್ಕು": 14,
    "ಹದಿನೈದು": 15, "ಹದಿನಾರು": 16, "ಹದಿನೇಳು": 17, "ಹದಿನೆಂಟು": 18, "ಹತ್ತೊಂಬತ್ತು": 19,
    "ಇಪ್ಪತ್ತು": 20, "ಮೂವತ್ತು": 30, "ನಲವತ್ತು": 40, "ಐವತ್ತು": 50, "ಅರವತ್ತು": 60,
    "ಎಪ್ಪತ್ತು": 70, "ಎಂಬತ್ತು": 80, "ಎಂಭತ್ತು": 80, "ತೊಂಬತ್ತು": 90, "ನೂರು": 100,
    "ಒಂದೂವರೆ": 1.5, "ಎರಡೂವರೆ": 2.5, "ಮೂರೂವರೆ": 3.5,
}
for _tens, _base in tuple(_NUMBERS.items()):
    if _base in range(20, 100, 10):
        for _offset, _ending in enumerate(("ೊಂದು","ೆರಡು","ಮೂರು","ನಾಲ್ಕು","ೈದು","ಾರು","ೇಳು","ೆಂಟು","ೊಂಬತ್ತು"),1):
            _NUMBERS[_tens[:-1] + _ending] = _base + _offset
_SCALES = {"ಸಾವಿರ": 1000, "ಲಕ್ಷ": 100000, "ಕೋಟಿ": 10000000}
_SCALED = re.compile(
    r"(?<![\wಀ-೿.,])(" + "|".join(_NUMBERS)
    + r"|\d{1,10}(?:\.\d{1,5})?)\s*(ಸಾವಿರ|ಲಕ್ಷ|ಕೋಟಿ)(?![ಀ-೿])"
)
_CORRECTION = re.compile(
    r"(?<![\w.,])₹?\d[\d,]*(?:\.\d+)?(?:\s+ರೂಪಾಯಿ)?\s+ಅಲ್ಲ[ ,]+"
    r"(?=₹?\d[\d,]*(?:\.\d+)?(?:\s+ರೂಪಾಯಿ|[.?!,]|$))"
)


def normalize_amounts(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    pieces = []
    end = 0
    previous = 0
    total = Decimal(0)
    for match in _SCALED.finditer(text):
        value, unit = match.groups()
        scale = _SCALES[unit]
        part = Decimal(str(_NUMBERS.get(value, value))) * scale
        if previous > scale and text[end:match.start()].isspace() and part < previous:
            total += part
            pieces.pop()
        else:
            pieces.append(text[end:match.start()])
            total = part
        pieces.append(format(total, "f").removesuffix(".0"))
        end, previous = match.end(), scale
    pieces.append(text[end:])
    return _CORRECTION.sub("", "".join(pieces))


def duration_digits(text: str) -> str:
    """Normalize counts only immediately before time and revision units."""
    return re.sub(
        r"(?<![ಀ-೿])(" + "|".join(_NUMBERS) + r")\s+(?=ವಾರ|ತಿಂಗಳ|ತಿಂಗಳು|ದಿನ|ಬಾರಿ|ವರ್ಷ)",
        lambda m: str(_NUMBERS[m[1]]) + " ", text,
    )
