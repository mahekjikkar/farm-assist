from app.answer import check_grounding, write_answer
from app.eligibility import evaluate
from app.llm import LLMError
from app.profile import FarmerProfile


class FakeLLM:
    name = "fake"

    def __init__(self, output=None, error=False):
        self.output, self.error = output, error

    def complete_json(self, system, user):
        if self.error:
            raise LLMError("down")
        return self.output


def _setup(store):
    scheme = store.get("pdmc_micro_irrigation")
    return [scheme], [evaluate(scheme, FarmerProfile(land_ha=1.0, has_water_source=True))]


def test_grounded_answer_is_accepted(store):
    schemes, results = _setup(store)
    llm = FakeLLM({"answer_mr": "तुम्हाला ठिबक सिंचनासाठी ५५% अनुदान मिळू शकते. अर्ज महाडीबीटीवर करा.",
                   "scheme_ids": ["pdmc_micro_irrigation"]})
    answer = write_answer("ठिबक अनुदान?", schemes, results, llm)
    assert answer.generated_by == "llm"


def test_invented_number_is_rejected_and_template_used(store):
    schemes, results = _setup(store)
    llm = FakeLLM({"answer_mr": "तुम्हाला ८०% अनुदान मिळेल.", "scheme_ids": ["pdmc_micro_irrigation"]})
    answer = write_answer("ठिबक अनुदान?", schemes, results, llm)
    assert answer.generated_by == "template"
    assert answer.grounding["unsupported_numbers"] == ["80"]
    assert "प्रति थेंब अधिक पीक" in answer.text_mr


def test_unknown_scheme_is_rejected(store):
    schemes, results = _setup(store)
    llm = FakeLLM({"answer_mr": "ठिबकसाठी अनुदान आहे.", "scheme_ids": ["made_up_scheme"]})
    assert write_answer("ठिबक?", schemes, results, llm).generated_by == "template"


def test_llm_failure_falls_back_to_template(store):
    schemes, results = _setup(store)
    answer = write_answer("ठिबक?", schemes, results, FakeLLM(error=True))
    assert answer.generated_by == "template" and answer.grounding["fallback_reason"] == "llm_error"


def test_list_numbering_is_not_treated_as_a_fact():
    report = check_grounding("1. पहिला मुद्दा\n2. दुसरा मुद्दा", [], [], "काहीही नाही")
    assert report["ok"]


def test_devanagari_and_ascii_digits_match():
    assert check_grounding("७५,००० रुपये", [], [], "75000 रुपये")["ok"]
