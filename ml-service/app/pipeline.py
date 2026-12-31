"""The online path for one question: understand → retrieve → check eligibility
→ decide → answer.

Order of decisions, and why:
  1. Merge profile hints from the question into the form profile.
  2. Retrieve candidate schemes by relevance.
  3. Below the match threshold → "no matching scheme". Better to admit it than
     to show an unrelated scheme.
  4. Run the eligibility rules on each candidate. Schemes the farmer cannot get
     are moved out of the main answer, with the reason kept for transparency.
     Retrieval runs before the filter (not after) so the farmer can also be
     told "this scheme exists, but you don't qualify because ...".
  5. If the top relevant schemes are all undecided for lack of one fact, ask
     that one question instead of answering with guesses.
  6. Write the answer from the chosen schemes only, and check it.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Literal

from .answer import Answer, write_answer
from .chunking import all_chunks
from .config import Settings, effective_threshold
from .eligibility import FIELD_QUESTIONS_MR, EligibilityResult, evaluate, pick_follow_up
from .llm import LLMClient, build_llm
from .profile import FarmerProfile, extract_profile_hints
from .retrieval import CrossEncoderReranker, Retriever, SchemeHit, build_retriever, to_scheme_hits
from .schemes import SchemeStore, load_schemes

log = logging.getLogger(__name__)

Outcome = Literal["answer", "follow_up", "no_match", "none_eligible"]

NO_MATCH_MR = ("माफ करा, तुमच्या प्रश्नाशी जुळणारी योजना आमच्या माहितीत सापडली नाही. "
               "कृपया प्रश्न वेगळ्या शब्दांत विचारा, किंवा तालुका कृषी अधिकारी कार्यालय / "
               "किसान कॉल सेंटर (१८००-१८०-१५५१) येथे संपर्क साधा.")
NONE_ELIGIBLE_MR = "तुमच्या प्रश्नाशी संबंधित योजना सापडल्या, पण दिलेल्या माहितीनुसार तुम्ही त्यासाठी पात्र दिसत नाही:"


@dataclass
class SchemeResult:
    scheme_id: str
    name_mr: str
    relevance: float
    eligibility: EligibilityResult
    matched_section: str


@dataclass
class AskResult:
    outcome: Outcome
    message_mr: str
    profile_used: FarmerProfile
    schemes: list[SchemeResult] = field(default_factory=list)
    not_eligible: list[SchemeResult] = field(default_factory=list)
    follow_up_field: str | None = None
    question_mr: str | None = None  # the follow-up question alone, without the note
    answer: Answer | None = None
    retriever: str = ""


class Assistant:
    def __init__(self, store: SchemeStore, retriever: Retriever, llm: LLMClient | None,
                 settings: Settings, reranker: CrossEncoderReranker | None = None):
        self.store = store
        self.retriever = retriever
        self.llm = llm
        self.settings = settings
        self.reranker = reranker
        self.threshold = effective_threshold(settings, retriever.name)

    @classmethod
    def from_settings(cls, settings: Settings) -> "Assistant":
        store = load_schemes(settings.schemes_path)
        retriever = build_retriever(settings.retriever, all_chunks(store), settings.dense_model)
        reranker = None
        if settings.reranker_model:
            try:
                reranker = CrossEncoderReranker(settings.reranker_model)
            except Exception as exc:  # noqa: BLE001
                log.warning("Re-ranker %s unavailable (%s); continuing without it", settings.reranker_model, exc)
        return cls(store, retriever, build_llm(settings), settings, reranker)

    def retrieve(self, question: str) -> list[SchemeHit]:
        hits = to_scheme_hits(self.retriever.search(question, self.settings.top_k_chunks))
        if self.reranker is not None:
            hits = self.reranker.rerank(question, hits[: self.settings.top_k_schemes * 3])
        return hits

    def ask(self, question: str, profile: FarmerProfile | None = None,
            skip_fields: frozenset[str] = frozenset()) -> AskResult:
        """skip_fields: facts the farmer said they do not know. They are never
        asked again; the affected schemes are shown as undecided instead."""
        profile = (profile or FarmerProfile()).merged_with(extract_profile_hints(question))
        hits = self.retrieve(question)
        name = self.retriever.name

        if not hits or hits[0].confidence < self.threshold:
            return AskResult("no_match", NO_MATCH_MR, profile, retriever=name)

        cutoff = max(self.threshold, self.settings.relative_cutoff * hits[0].confidence)
        relevant = [h for h in hits if h.confidence >= cutoff][: self.settings.top_k_schemes]
        results = [self._result(h, profile) for h in relevant]
        possible = [r for r in results if r.eligibility.status != "not_eligible"]
        ruled_out = [r for r in results if r.eligibility.status == "not_eligible"]

        if not possible:
            reasons = "\n".join(f"• {r.name_mr}: {'; '.join(r.eligibility.reasons_mr)}" for r in ruled_out)
            return AskResult("none_eligible", f"{NONE_ELIGIBLE_MR}\n{reasons}", profile,
                             not_eligible=ruled_out, retriever=name)

        # Never drop a ruled-out scheme silently: the farmer may have asked
        # about exactly that scheme, so the reason leads the reply.
        note = _ruled_out_note(ruled_out)

        # Ask only when the best match itself is undecided. If it is ruled out,
        # the question is answered; a weaker match is no reason to ask more.
        if results[0].eligibility.status == "unknown" and all(r.eligibility.status == "unknown" for r in possible):
            missing = pick_follow_up([r.eligibility for r in possible], skip_fields)
            if missing is not None:
                return AskResult("follow_up", note + FIELD_QUESTIONS_MR[missing], profile, schemes=possible,
                                 not_eligible=ruled_out, follow_up_field=missing,
                                 question_mr=FIELD_QUESTIONS_MR[missing], retriever=name)

        chosen = [self.store.get(r.scheme_id) for r in possible]
        answer = write_answer(question, chosen, [r.eligibility for r in possible], self.llm)
        return AskResult("answer", note + answer.text_mr, profile, schemes=possible, not_eligible=ruled_out,
                         answer=answer, retriever=name)

    def _result(self, hit: SchemeHit, profile: FarmerProfile) -> SchemeResult:
        scheme = self.store.get(hit.scheme_id)
        return SchemeResult(scheme.id, scheme.name_mr, round(hit.confidence, 4), evaluate(scheme, profile),
                            hit.best_chunk.section)


def _ruled_out_note(ruled_out: list[SchemeResult]) -> str:
    if not ruled_out:
        return ""
    lines = [f"• {r.name_mr}: तुम्ही पात्र नाही ({'; '.join(r.eligibility.reasons_mr)})" for r in ruled_out]
    return "टीप:\n" + "\n".join(lines) + "\n\n"
