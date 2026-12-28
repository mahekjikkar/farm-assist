import pytest

from app.profile import FarmerProfile, extract_profile_hints


@pytest.mark.parametrize("question,field,expected", [
    ("माझ्याकडे ३ एकर जमीन आहे", "land_ha", round(3 / 2.471, 3)),
    ("मला 2 हेक्टर शेती आहे", "land_ha", 2.0),
    ("२० गुंठे जमीन", "land_ha", round(20 / 40 / 2.471, 3)),
    ("मी ३५ वर्षांचा आहे", "age", 35),
    ("वय: 28", "age", 28),
    ("माझा पंप १० एचपीचा आहे", "pump_hp", 10.0),
    ("मी अनुसूचित जातीचा शेतकरी आहे", "category", "sc"),
    ("आदिवासी शेतकऱ्यांना योजना", "category", "st"),
    ("नवबौद्ध शेतकऱ्यांसाठी", "category", "neo_buddhist"),
    ("ST farmer new well", "category", "st"),
    ("माझी विहीर आहे पण वीज नाही", "has_water_source", True),
    ("I live in Ratnagiri", "district", "Ratnagiri"),
])
def test_hints(question, field, expected):
    assert getattr(extract_profile_hints(question), field) == expected


def test_nothing_invented_from_a_plain_question():
    hints = extract_profile_hints("पीक विमा कसा काढायचा?")
    assert all(v is None for v in hints.model_dump().values())


def test_form_values_win_over_hints():
    form = FarmerProfile(land_ha=1.0)
    merged = form.merged_with(extract_profile_hints("माझ्याकडे १० एकर आहे, वय ३० वर्षे वय"))
    assert merged.land_ha == 1.0
    assert merged.age == 30


def test_konkan_detection():
    assert FarmerProfile(district="Raigad").in_konkan is True
    assert FarmerProfile(district="Latur").in_konkan is False
    assert FarmerProfile().in_konkan is None
