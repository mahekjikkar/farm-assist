"""The farmer profile, and pulling profile hints out of a free-text question.

Eligibility depends on a handful of facts (land, category, age, district...).
They come from the profile form first. If the farmer also mentions one in the
question ("मला ३ एकर जमीन आहे"), the hint fills a gap but never overrides
what the form says: the form is what the farmer entered deliberately.

Extraction is deliberately rule-based (regular expressions), not an LLM:
it is free, instant, testable, and it cannot invent a land size.
"""
from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field

from .schemes import Category
from .text import normalize

ACRES_PER_HECTARE = 2.471

# Konkan division: some schemes use lower land limits here.
KONKAN_DISTRICTS = {
    "mumbai city", "mumbai suburban", "thane", "palghar", "raigad", "ratnagiri", "sindhudurg",
    "मुंबई शहर", "मुंबई उपनगर", "ठाणे", "पालघर", "रायगड", "रत्नागिरी", "सिंधुदुर्ग",
}

MAHARASHTRA_DISTRICTS = [
    "Ahilyanagar", "Akola", "Amravati", "Beed", "Bhandara", "Buldhana", "Chandrapur",
    "Chhatrapati Sambhajinagar", "Dharashiv", "Dhule", "Gadchiroli", "Gondia", "Hingoli",
    "Jalgaon", "Jalna", "Kolhapur", "Latur", "Mumbai City", "Mumbai Suburban", "Nagpur",
    "Nanded", "Nandurbar", "Nashik", "Palghar", "Parbhani", "Pune", "Raigad", "Ratnagiri",
    "Sangli", "Satara", "Sindhudurg", "Solapur", "Thane", "Wardha", "Washim", "Yavatmal",
]


class FarmerProfile(BaseModel):
    district: Optional[str] = None
    land_ha: Optional[float] = Field(default=None, ge=0, le=1000)
    category: Optional[Category] = None
    age: Optional[int] = Field(default=None, ge=0, le=120)
    gender: Optional[str] = None
    income_tax_payer: Optional[bool] = None
    govt_employee: Optional[bool] = None
    has_water_source: Optional[bool] = None
    pump_hp: Optional[float] = Field(default=None, ge=0, le=100)

    @property
    def in_konkan(self) -> Optional[bool]:
        if not self.district:
            return None
        return normalize(self.district) in KONKAN_DISTRICTS

    def merged_with(self, hints: "FarmerProfile") -> "FarmerProfile":
        """Fill only the fields this profile leaves empty."""
        data = self.model_dump()
        for key, value in hints.model_dump().items():
            if data.get(key) is None and value is not None:
                data[key] = value
        return FarmerProfile(**data)


_NUM = r"(\d+(?:\.\d+)?)"
_LAND_ACRE = re.compile(_NUM + r"\s*(?:एकर|acre|acres|ekar)")
_LAND_HA = re.compile(_NUM + r"\s*(?:हेक्टर|हेक्टेअर|hectare|hectares|ha\b)")
_LAND_GUNTHA = re.compile(_NUM + r"\s*(?:गुंठे|गुंठा|guntha|gunthe)")
_AGE = re.compile(_NUM + r"\s*(?:वर्षांचा|वर्षांची|वर्षे वय|वर्ष वय|वर्षांचे|years old|yrs)")
_AGE_PREFIX = re.compile(r"(?:वय|age)\s*:?\s*" + _NUM)
_PUMP = re.compile(_NUM + r"\s*(?:hp|एचपी|एच\.पी\.|अश्वशक्ती)")

_CATEGORY_WORDS: list[tuple[str, Category]] = [
    ("नवबौद्ध", "neo_buddhist"), ("neo buddhist", "neo_buddhist"), ("neo-buddhist", "neo_buddhist"),
    ("अनुसूचित जमाती", "st"), ("आदिवासी", "st"), ("scheduled tribe", "st"),
    ("अनुसूचित जाती", "sc"), ("scheduled caste", "sc"),
    ("इतर मागास", "obc"), ("ओबीसी", "obc"), (" obc", "obc"),
    ("भटक्या", "vjnt"), ("vjnt", "vjnt"),
]
_CATEGORY_CODES = re.compile(r"\b(sc|st)\b")

_WATER_YES = ("विहीर आहे", "बोअरवेल आहे", "बोअर आहे", "शेततळे आहे", "माझी विहीर", "विहिरीला पाणी", "have a well", "have a borewell")


def extract_profile_hints(question: str) -> FarmerProfile:
    text = normalize(question)
    hints: dict = {}

    if m := _LAND_HA.search(text):
        hints["land_ha"] = round(float(m.group(1)), 3)
    elif m := _LAND_ACRE.search(text):
        hints["land_ha"] = round(float(m.group(1)) / ACRES_PER_HECTARE, 3)
    elif m := _LAND_GUNTHA.search(text):
        # 40 guntha = 1 acre
        hints["land_ha"] = round(float(m.group(1)) / 40 / ACRES_PER_HECTARE, 3)

    if m := _AGE.search(text) or _AGE_PREFIX.search(text):
        age = int(float(m.group(1)))
        if 0 < age < 120:
            hints["age"] = age

    if m := _PUMP.search(text):
        hints["pump_hp"] = float(m.group(1))

    for word, category in _CATEGORY_WORDS:
        if word in text:
            hints["category"] = category
            break
    else:
        if m := _CATEGORY_CODES.search(text):
            hints["category"] = m.group(1)

    if any(phrase in text for phrase in _WATER_YES):
        hints["has_water_source"] = True

    for district in MAHARASHTRA_DISTRICTS:
        if district.lower() in text:
            hints["district"] = district
            break

    return FarmerProfile(**hints)
