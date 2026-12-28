import re

DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def test_data_loads_with_unique_ids(store):
    assert len(store) >= 15
    assert len({s.id for s in store.schemes}) == len(store)


def test_every_scheme_has_marathi_text_and_a_source(store):
    for s in store.schemes:
        for text in (s.name_mr, s.summary_mr, s.benefits_mr, s.eligibility_mr, s.how_to_apply_mr):
            assert DEVANAGARI.search(text), f"{s.id}: Marathi field missing or not in Devanagari"
        assert s.sources and all(src.url.startswith("http") for src in s.sources)
        assert s.apply_url.startswith("http")


def test_land_limits_are_consistent(store):
    for s in store.schemes:
        r = s.rules
        if r.land_ha_min is not None and r.land_ha_max is not None:
            assert r.land_ha_min <= r.land_ha_max, s.id
        if r.land_ha_min_konkan is not None and r.land_ha_max_konkan is not None:
            assert r.land_ha_min_konkan <= r.land_ha_max_konkan, s.id
        if r.age_min is not None and r.age_max is not None:
            assert r.age_min <= r.age_max, s.id
