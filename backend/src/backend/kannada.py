"""Normalize isolated Kannada scale expressions in a working copy only."""

import re
from decimal import Decimal

_NUMBERS = {
    "ಒಂದು": 1,
    "ಎರಡು": 2,
    "ಮೂರು": 3,
    "ನಾಲ್ಕು": 4,
    "ಐದು": 5,
    "ಆರು": 6,
    "ಏಳು": 7,
    "ಎಂಟು": 8,
    "ಒಂಬತ್ತು": 9,
    "ಹತ್ತು": 10,
    "ಹದಿನೈದು": 15,
    "ಇಪ್ಪತ್ತು": 20,
    "ಮೂವತ್ತು": 30,
    "ನಲವತ್ತು": 40,
    "ಐವತ್ತು": 50,
    "ಅರವತ್ತು": 60,
    "ಎಪ್ಪತ್ತು": 70,
    "ಎಂಬತ್ತು": 80,
    "ಎಂಭತ್ತು": 80,
    "ತೊಂಬತ್ತು": 90,
    "ನೂರು": 100,
    "ಒಂದೂವರೆ": 1.5,
    "ಎರಡೂವರೆ": 2.5,
    "ಮೂರೂವರೆ": 3.5,
}
_SCALES = {"ಸಾವಿರ": 1000, "ಲಕ್ಷ": 100000, "ಕೋಟಿ": 10000000}
_SCALED = re.compile(
    r"(?<![\wಀ-೿.,])("
    + "|".join(_NUMBERS)
    + r"|\d{1,10}(?:\.\d{1,5})?)\s*(ಸಾವಿರ|ಲಕ್ಷ|ಕೋಟಿ)(?![ಀ-೿])"
)
_CORRECTION = re.compile(
    r"(?<![\w.,])₹?\d[\d,]*(?:\.\d+)?(?:\s+ರೂಪಾಯಿ)?\s+ಅಲ್ಲ[ ,]+"
    r"(?=₹?\d[\d,]*(?:\.\d+)?(?:\s+ರೂಪಾಯಿ|[.?!,]|$))"
)


def normalize_amounts(text: str) -> str:
    def scale(match: re.Match) -> str:
        value, unit = match.groups()
        number = Decimal(str(_NUMBERS.get(value, value)))
        return format(number * _SCALES[unit], "f").removesuffix(".0")

    return _CORRECTION.sub("", _SCALED.sub(scale, text))
