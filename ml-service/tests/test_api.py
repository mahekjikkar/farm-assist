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
    assert sum(len(group) for group in body.values()) == len(client.get("/schemes").json())
    assert "ambedkar_krushi_swavalamban" in {s["scheme_id"] for s in body["eligible"]}


def test_answering_dont_know_never_loops(client):
    """A farmer who skips every question still gets an answer."""
    skipped = []
    for _ in range(9):
        body = client.post("/ask", json={"question": "शेतकऱ्यांना म्हातारपणी पेन्शन मिळते का?",
                                         "skip_fields": skipped}).json()
        if body["outcome"] != "follow_up":
            break
        assert body["question_mr"] and body["follow_up_field"] not in skipped
        skipped.append(body["follow_up_field"])
    assert body["outcome"] == "answer"
    assert body["schemes"][0]["scheme_id"] == "pm_kmy"


def test_bad_input_is_rejected(client):
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "पीक विमा", "profile": {"land_ha": -1}}).status_code == 422


def test_ruled_out_top_match_is_answered_not_followed_up(client):
    """Asking about an SC scheme as an open-category farmer once led to a
    question about solar pumps, a weaker match."""
    body = client.post("/ask", json={"question": "अनुसूचित जातीच्या शेतकऱ्याला नवीन विहिरीसाठी किती पैसे मिळतात?",
                                     "profile": {"land_ha": 1, "category": "general"}}).json()
    assert body["outcome"] in ("answer", "none_eligible") and body["follow_up_field"] is None
    assert body["top_scheme_id"] in {s["scheme_id"] for s in body["not_eligible"]}


def test_loanwords_reach_the_right_scheme(client):
    for question, scheme in [("ड्रिपला सबसिडी आहे का?", "pdmc_micro_irrigation"), ("सोलर मोटर हवी", "magel_tyala_saur_pump")]:
        assert client.post("/ask", json={"question": question}).json()["schemes"][0]["scheme_id"] == scheme
