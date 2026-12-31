"""Eligibility engine: plain rules, no model.

Eligibility has an exact answer ("land up to 2 hectares"), so it is decided by
code a person can read and test, never by a language model.

The result has three values, not two:
  eligible      every rule that applies is satisfied
  not_eligible  at least one rule is clearly broken (with the reason)
  unknown       nothing is broken, but a fact needed to decide is missing
"unknown" is what lets the assistant ask one follow-up question instead of
guessing.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from .profile import FarmerProfile
from .schemes import Scheme

Status = Literal["eligible", "not_eligible", "unknown"]

FIELD_QUESTIONS_MR = {
    "land_ha": "तुमच्या नावावर किती जमीन आहे? (एकर किंवा हेक्टरमध्ये सांगा)",
    "category": "तुमचा प्रवर्ग कोणता आहे? (खुला, इतर मागास, अनुसूचित जाती, अनुसूचित जमाती, नवबौद्ध इ.)",
    "age": "तुमचे वय किती आहे?",
    "district": "तुम्ही कोणत्या जिल्ह्यात राहता?",
    "income_tax_payer": "तुम्ही आयकर (Income Tax) भरता का?",
    "govt_employee": "तुम्ही किंवा कुटुंबातील कोणी सरकारी नोकरीत आहे का?",
    "has_water_source": "तुमच्या शेतात विहीर, बोअरवेल किंवा शेततळे असा पाण्याचा स्रोत आहे का?",
    "pump_hp": "तुमचा कृषी पंप किती HP चा आहे?",
}

CATEGORY_NAMES_MR = {
    "sc": "अनुसूचित जाती", "st": "अनुसूचित जमाती", "neo_buddhist": "नवबौद्ध",
    "obc": "इतर मागास वर्ग", "general": "खुला", "vjnt": "विमुक्त जाती व भटक्या जमाती",
    "sbc": "विशेष मागास प्रवर्ग", "other": "इतर",
}


@dataclass
class EligibilityResult:
    scheme_id: str
    status: Status
    reasons_mr: list[str] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    notes_mr: list[str] = field(default_factory=list)  # what to confirm at the office


def _fmt(value: float) -> str:
    return f"{value:g}"


def evaluate(scheme: Scheme, profile: FarmerProfile) -> EligibilityResult:
    rules = scheme.rules
    broken: list[str] = []
    missing: list[str] = []

    # Land limits: Konkan has its own limits for some schemes. If the district
    # is unknown and the limits differ, the district becomes a missing fact.
    land_min, land_max = rules.land_ha_min, rules.land_ha_max
    check_limits = True
    konkan_differs = rules.land_ha_min_konkan is not None or rules.land_ha_max_konkan is not None
    if konkan_differs:
        k_min = rules.land_ha_min_konkan if rules.land_ha_min_konkan is not None else land_min
        k_max = rules.land_ha_max_konkan if rules.land_ha_max_konkan is not None else land_max
        if profile.in_konkan:
            land_min, land_max = k_min, k_max
        elif profile.in_konkan is None and profile.land_ha is not None:
            # District unknown: decide only if both regions give the same answer.
            if _land_ok(profile.land_ha, land_min, land_max) != _land_ok(profile.land_ha, k_min, k_max):
                missing.append("district")
                check_limits = False

    needs_land_value = rules.requires_land or land_min is not None or land_max is not None
    if needs_land_value:
        if profile.land_ha is None:
            missing.append("land_ha")
        else:
            if rules.requires_land and profile.land_ha <= 0:
                broken.append("या योजनेसाठी स्वतःच्या नावावर शेतजमीन आवश्यक आहे")
            if check_limits and land_min is not None and profile.land_ha < land_min:
                broken.append(f"किमान {_fmt(land_min)} हेक्टर जमीन आवश्यक आहे (तुमची {_fmt(profile.land_ha)} हेक्टर)")
            if check_limits and land_max is not None and profile.land_ha > land_max:
                broken.append(f"जास्तीत जास्त {_fmt(land_max)} हेक्टर जमीन मर्यादा आहे (तुमची {_fmt(profile.land_ha)} हेक्टर)")

    if rules.categories:
        if profile.category is None:
            missing.append("category")
        elif profile.category not in rules.categories:
            allowed = ", ".join(CATEGORY_NAMES_MR[c] for c in rules.categories)
            broken.append(f"ही योजना फक्त {allowed} प्रवर्गातील शेतकऱ्यांसाठी आहे")

    if rules.age_min is not None or rules.age_max is not None:
        if profile.age is None:
            missing.append("age")
        else:
            if rules.age_min is not None and profile.age < rules.age_min:
                broken.append(f"किमान वय {rules.age_min} वर्षे आवश्यक आहे")
            if rules.age_max is not None and profile.age > rules.age_max:
                broken.append(f"कमाल वय {rules.age_max} वर्षे आहे")

    if rules.exclude_income_tax_payer:
        if profile.income_tax_payer is True:
            broken.append("आयकर भरणारे या योजनेसाठी अपात्र आहेत")
        elif profile.income_tax_payer is None:
            missing.append("income_tax_payer")

    if rules.exclude_govt_employee:
        if profile.govt_employee is True:
            broken.append("सरकारी कर्मचारी (गट-ड वगळून) या योजनेसाठी अपात्र आहेत")
        elif profile.govt_employee is None:
            missing.append("govt_employee")

    if rules.requires_water_source:
        if profile.has_water_source is False:
            broken.append("पाण्याचा स्रोत (विहीर, बोअरवेल, शेततळे इ.) आवश्यक आहे")
        elif profile.has_water_source is None:
            missing.append("has_water_source")

    if rules.max_pump_hp is not None:
        if profile.pump_hp is None:
            missing.append("pump_hp")
        elif profile.pump_hp > rules.max_pump_hp:
            broken.append(f"फक्त {_fmt(rules.max_pump_hp)} HP पर्यंतच्या पंपांना लाभ मिळतो")

    notes = []
    for item in rules.confirm:
        value = getattr(profile, item.field)
        if value is not None and ((item.below is not None and value < item.below)
                                  or (item.above is not None and value > item.above)):
            notes.append(item.note_mr)

    if broken:
        return EligibilityResult(scheme.id, "not_eligible", reasons_mr=broken, missing_fields=missing)
    if missing or notes:
        return EligibilityResult(scheme.id, "unknown", missing_fields=missing, notes_mr=notes)
    return EligibilityResult(scheme.id, "eligible")


def _land_ok(land: float, low: float | None, high: float | None) -> bool:
    return (low is None or land >= low) and (high is None or land <= high)


# Fields ordered by how often they decide eligibility; used to pick which
# single follow-up question to ask first.
FIELD_PRIORITY = ["land_ha", "category", "district", "age", "has_water_source", "pump_hp",
                  "income_tax_payer", "govt_employee"]


def pick_follow_up(results: list[EligibilityResult], skip: frozenset[str] = frozenset()) -> str | None:
    """Return the one missing field that would settle the most top results,
    leaving out fields the farmer already said they do not know."""
    counts: dict[str, int] = {}
    for result in results:
        if result.status == "unknown":
            for name in result.missing_fields:
                if name not in skip:
                    counts[name] = counts.get(name, 0) + 1
    if not counts:
        return None
    return max(counts, key=lambda name: (counts[name], -FIELD_PRIORITY.index(name)))
