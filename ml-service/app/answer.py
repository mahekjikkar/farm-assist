"""Writing the farmer's answer from retrieved scheme text, and checking it.

Retrieval-augmented generation (RAG): the model only sees the scheme records
we retrieved and is told to answer from them alone. Then two cheap checks run
on its output before anything reaches the farmer:

  1. Scheme check: it may only mention schemes we gave it.
  2. Number check: every number in the answer (rupees, %, hectares, ages)
     must appear in the source text. Numbers are where a wrong answer costs a
     farmer money, and a number-level check is exact and explainable.

If the model is unavailable or fails either check, the farmer gets a
template answer built directly from the official fields. It is less fluent,
but it cannot be wrong about the facts.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from .eligibility import EligibilityResult
from .llm import LLMClient, LLMError
from .schemes import Scheme
from .text import numbers_in

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """तुम्ही महाराष्ट्रातील शेतकऱ्यांना सरकारी योजनांबद्दल माहिती देणारे सहाय्यक आहात.
You answer ONLY from the scheme records provided in the user message. Rules:
- Write in simple, polite Marathi that a farmer can understand. Short sentences.
- Use only facts present in the records. Never add amounts, dates, percentages or conditions that are not in them.
- Mention only schemes from the records, by their Marathi name.
- If a scheme is marked "not_eligible", say clearly that the farmer does not qualify and why (use the given reason).
- If a scheme is marked "unknown", say what information is still needed.
- End with the next step: how to apply.
- If the records do not answer the question, say so honestly.
Return JSON: {"answer_mr": "<answer>", "scheme_ids": ["<ids you used>"]}"""

STATUS_MR = {"eligible": "पात्र", "not_eligible": "अपात्र", "unknown": "अजून माहिती हवी"}


@dataclass
class Answer:
    text_mr: str
    scheme_ids: list[str]
    generated_by: str  # "llm" or "template"
    grounding: dict = field(default_factory=dict)


def _record(scheme: Scheme, result: EligibilityResult) -> str:
    lines = [
        f"id: {scheme.id}",
        f"नाव: {scheme.name_mr}",
        f"माहिती: {scheme.summary_mr}",
        f"लाभ: {scheme.benefits_mr}",
        f"पात्रता: {scheme.eligibility_mr}",
        f"कागदपत्रे: {', '.join(scheme.documents_mr)}",
        f"अर्ज: {scheme.how_to_apply_mr}",
        f"eligibility_status: {result.status}",
    ]
    if result.reasons_mr:
        lines.append(f"reason: {'; '.join(result.reasons_mr)}")
    if result.notes_mr:
        lines.append(f"confirm_at_office: {'; '.join(result.notes_mr)}")
    if result.missing_fields:
        lines.append(f"missing: {', '.join(result.missing_fields)}")
    return "\n".join(lines)


def _source_text(schemes: list[Scheme], results: list[EligibilityResult], question: str) -> str:
    parts = [question]
    for scheme, result in zip(schemes, results):
        parts.append(_record(scheme, result))
    return "\n".join(parts)


_LIST_MARKER = re.compile(r"^\s*[\d०-९]+[.)]\s+", re.MULTILINE)


def check_grounding(answer_mr: str, used_ids: list[str], allowed_ids: list[str], source_text: str) -> dict:
    unknown_ids = [sid for sid in used_ids if sid not in allowed_ids]
    # List numbering ("1. ...") is formatting, not a fact; drop it before checking.
    answer_numbers = numbers_in(_LIST_MARKER.sub("", answer_mr))
    unsupported = sorted(answer_numbers - numbers_in(source_text))
    return {"ok": not unknown_ids and not unsupported, "unknown_scheme_ids": unknown_ids,
            "unsupported_numbers": unsupported}


def template_answer(schemes: list[Scheme], results: list[EligibilityResult]) -> str:
    """Short summary built only from official fields. The scheme cards that
    come with every answer carry the full benefits, documents and steps, so
    the summary does not repeat them."""
    lines = []
    for scheme, result in zip(schemes, results):
        line = f"• {scheme.name_mr} ({STATUS_MR[result.status]}): {scheme.summary_mr}"
        if result.status == "not_eligible":
            line += f" कारण: {'; '.join(result.reasons_mr)}"
        lines.append(line)
    return ("तुमच्या प्रश्नाशी संबंधित योजना:\n" + "\n".join(lines)
            + "\n\nलाभ, कागदपत्रे आणि अर्ज कसा करायचा याची माहिती प्रत्येक योजनेखाली दिली आहे.")


def write_answer(question: str, schemes: list[Scheme], results: list[EligibilityResult],
                 llm: LLMClient | None) -> Answer:
    allowed = [s.id for s in schemes]
    if llm is not None:
        source = _source_text(schemes, results, question)
        user = f"शेतकऱ्याचा प्रश्न: {question}\n\nयोजना नोंदी:\n\n" + "\n\n".join(
            _record(s, r) for s, r in zip(schemes, results))
        try:
            output = llm.complete_json(SYSTEM_PROMPT, user)
            text = str(output.get("answer_mr", "")).strip()
            used = [str(x) for x in output.get("scheme_ids", [])]
            grounding = check_grounding(text, used, allowed, source)
            if text and grounding["ok"]:
                return Answer(text, [sid for sid in used if sid in allowed] or allowed, "llm", grounding)
            log.warning("LLM answer rejected by grounding check: %s", grounding)
            return Answer(template_answer(schemes, results), allowed, "template",
                          {**grounding, "fallback_reason": "grounding_failed"})
        except LLMError as exc:
            log.warning("LLM unavailable, using template: %s", exc)
            return Answer(template_answer(schemes, results), allowed, "template",
                          {"ok": True, "fallback_reason": "llm_error"})
    return Answer(template_answer(schemes, results), allowed, "template", {"ok": True, "fallback_reason": "no_llm"})
