import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["retriever"] == "sparse" and body["llm"] is None


def test_answer_when_profile_is_complete(client):
    body = client.post("/ask", json={"question": "मला ठिबक सिंचनासाठी अनुदान मिळेल का?",
                                     "profile": {"land_ha": 1.2, "has_water_source": True}}).json()
    assert body["outcome"] == "answer"
    assert body["schemes"][0]["scheme_id"] == "pdmc_micro_irrigation"
    assert body["schemes"][0]["eligibility"]["status"] == "eligible"
    assert body["generated_by"] == "template"


def test_follow_up_when_a_deciding_fact_is_missing(client):
    body = client.post("/ask", json={"question": "आदिवासी शेतकऱ्यांना विहिरीसाठी अनुदान"}).json()
    assert body["outcome"] == "follow_up"
    assert body["follow_up_field"] == "land_ha"
    assert body["profile_used"]["category"] == "st"  # picked up from the question


def test_no_match_for_off_topic(client):
    body = client.post("/ask", json={"question": "क्रिकेट सामना कधी आहे?"}).json()
    assert body["outcome"] == "no_match"


def test_none_eligible_explains_why(client):
    body = client.post("/ask", json={"question": "अनुसूचित जातीच्या शेतकऱ्याला नवीन विहिरीसाठी किती पैसे मिळतात?",
                                     "profile": {"land_ha": 1, "category": "general"}}).json()
    ruled_out = {s["scheme_id"] for s in body["not_eligible"]}
    assert "ambedkar_krushi_swavalamban" in ruled_out
    # Whatever else is suggested, the reply starts by saying why.
    assert body["message_mr"].startswith("टीप:")
    assert "आंबेडकर" in body["message_mr"]


def test_eligibility_endpoint_covers_every_scheme(client):
    body = client.post("/eligibility", json={"profile": {"land_ha": 1, "category": "sc", "age": 30}}).json()
    assert len(body) == len(client.get("/schemes").json())


def test_bad_input_is_rejected(client):
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "पीक विमा", "profile": {"land_ha": -1}}).status_code == 422
