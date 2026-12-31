import pytest

from app.eligibility import evaluate, pick_follow_up
from app.profile import FarmerProfile

P = FarmerProfile

# (scheme, profile, expected status) — each row is a rule from the scheme text.
CASES = [
    # PM-KMY: land up to 2 ha, age 18-40
    ("pm_kmy", P(land_ha=1.5, age=30, income_tax_payer=False, govt_employee=False), "eligible"),
    ("pm_kmy", P(land_ha=2.5, age=30, income_tax_payer=False, govt_employee=False), "not_eligible"),
    ("pm_kmy", P(land_ha=1.0, age=45, income_tax_payer=False, govt_employee=False), "not_eligible"),
    ("pm_kmy", P(land_ha=1.0, age=17, income_tax_payer=False, govt_employee=False), "not_eligible"),
    ("pm_kmy", P(land_ha=1.0, income_tax_payer=False, govt_employee=False), "unknown"),
    # PM-KISAN exclusions
    ("pm_kisan", P(land_ha=1.0, income_tax_payer=True, govt_employee=False), "not_eligible"),
    ("pm_kisan", P(land_ha=1.0, income_tax_payer=False, govt_employee=True), "not_eligible"),
    ("pm_kisan", P(land_ha=0, income_tax_payer=False, govt_employee=False), "not_eligible"),
    ("pm_kisan", P(land_ha=3.0, income_tax_payer=False, govt_employee=False), "eligible"),
    # Category-restricted schemes
    ("ambedkar_krushi_swavalamban", P(land_ha=1.0, category="sc"), "eligible"),
    ("ambedkar_krushi_swavalamban", P(land_ha=1.0, category="neo_buddhist"), "eligible"),
    ("ambedkar_krushi_swavalamban", P(land_ha=1.0, category="st"), "not_eligible"),
    ("ambedkar_krushi_swavalamban", P(land_ha=7.0, category="sc"), "unknown"),
    ("ambedkar_krushi_swavalamban", P(land_ha=0.1, category="sc"), "not_eligible"),
    ("birsa_munda_krishi_kranti", P(land_ha=1.0, category="st"), "eligible"),
    ("birsa_munda_krishi_kranti", P(land_ha=1.0, category="general"), "not_eligible"),
    ("birsa_munda_krishi_kranti", P(land_ha=1.0), "unknown"),
    # Konkan land limits: farm pond needs 0.40 ha, or 0.20 ha in Konkan
    ("magel_tyala_shettale", P(land_ha=0.3, district="Ratnagiri"), "eligible"),
    ("magel_tyala_shettale", P(land_ha=0.3, district="Pune"), "not_eligible"),
    ("magel_tyala_shettale", P(land_ha=0.3), "unknown"),          # depends on the district
    ("magel_tyala_shettale", P(land_ha=1.0), "eligible"),         # same answer in both regions
    ("magel_tyala_shettale", P(land_ha=0.1), "not_eligible"),     # too small in both regions
    # Orchard: 0.20-6 ha, or 0.10-10 ha in Konkan
    ("fundkar_falbag", P(land_ha=8.0, district="Sindhudurg"), "eligible"),
    ("fundkar_falbag", P(land_ha=8.0, district="Nashik"), "not_eligible"),
    # Water source and pump size
    ("magel_tyala_saur_pump", P(land_ha=1.0, has_water_source=False), "not_eligible"),
    ("magel_tyala_saur_pump", P(land_ha=1.0, has_water_source=True), "eligible"),
    ("baliraja_free_power", P(pump_hp=5), "eligible"),
    ("baliraja_free_power", P(pump_hp=10), "not_eligible"),
    # Age-limited accident cover, no land needed
    ("gopinath_munde_accident", P(age=30), "eligible"),
    ("gopinath_munde_accident", P(age=80), "not_eligible"),
    # No conditions in the rules
    ("pmfby", P(), "eligible"),
    ("soil_health_card", P(), "eligible"),
]


@pytest.mark.parametrize("scheme_id,profile,expected", CASES)
def test_rules(store, scheme_id, profile, expected):
    result = evaluate(store.get(scheme_id), profile)
    assert result.status == expected, (scheme_id, profile, result)


def test_doubtful_ranges_say_confirm_instead_of_yes(store):
    # Sources disagree about under-18s; a new well needs 0.40 ha, other items 0.20.
    for sid, profile in [("gopinath_munde_accident", P(age=15)),
                         ("ambedkar_krushi_swavalamban", P(land_ha=0.3, category="sc")),
                         ("birsa_munda_krishi_kranti", P(land_ha=0.3, category="st"))]:
        result = evaluate(store.get(sid), profile)
        assert result.status == "unknown" and result.notes_mr, sid


def test_skipped_fields_are_not_asked_again(store):
    results = [evaluate(store.get("pm_kmy"), P())]
    assert pick_follow_up(results) == "land_ha"
    assert pick_follow_up(results, frozenset({"land_ha"})) == "age"
    everything = frozenset(results[0].missing_fields)
    assert pick_follow_up(results, everything) is None


def test_not_eligible_always_has_a_marathi_reason(store):
    result = evaluate(store.get("pm_kmy"), P(land_ha=3, age=30, income_tax_payer=False, govt_employee=False))
    assert result.reasons_mr and "हेक्टर" in result.reasons_mr[0]


def test_follow_up_picks_the_most_useful_missing_field(store):
    results = [evaluate(store.get(sid), P()) for sid in ("magel_tyala_shettale", "fundkar_falbag", "pm_kmy")]
    assert pick_follow_up(results) == "land_ha"
