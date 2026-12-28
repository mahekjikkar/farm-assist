"""Small text helpers shared by retrieval, profile extraction and grounding."""
from __future__ import annotations

import re
import unicodedata

_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def to_ascii_digits(text: str) -> str:
    return text.translate(_DEVANAGARI_DIGITS)


def normalize(text: str) -> str:
    """NFC-normalise, convert Devanagari digits, lowercase Latin, squeeze spaces.

    Marathi text from phones arrives in mixed digit scripts and Unicode forms;
    normalising both sides keeps "२ हेक्टर" and "2 हेक्टर" identical.
    """
    text = unicodedata.normalize("NFC", text)
    text = to_ascii_digits(text).lower()
    return re.sub(r"\s+", " ", text).strip()


def numbers_in(text: str) -> set[str]:
    """All numbers in a text, as canonical strings ("75,000" -> "75000", "1.50" -> "1.5")."""
    found = set()
    for match in _NUMBER.findall(to_ascii_digits(text)):
        value = match.replace(",", "")
        if "." in value:
            value = value.rstrip("0").rstrip(".") or "0"
        found.add(value)
    return found
