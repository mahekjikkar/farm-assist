"""HTTP API of the ML service (FastAPI).

FastAPI validates every request body against a schema, returns clear 422
errors for bad input, and documents itself at /docs.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .config import Settings
from .eligibility import evaluate
from .pipeline import Assistant
from .profile import FarmerProfile

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

state: dict = {}


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load data and models once at startup, not per request.
    state["assistant"] = Assistant.from_settings(Settings())
    yield
    state.clear()


app = FastAPI(title="Farm Assist ML service", version="2.0.0", lifespan=lifespan)


def assistant() -> Assistant:
    return state["assistant"]


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    profile: FarmerProfile = Field(default_factory=FarmerProfile)
    skip_fields: list[str] = Field(default_factory=list, max_length=20)


class EligibilityRequest(BaseModel):
    profile: FarmerProfile


@app.get("/health")
def health() -> dict:
    a = assistant()
    return {"status": "ok", "schemes": len(a.store), "data_version": a.store.version,
            "retriever": a.retriever.name, "llm": a.llm.name if a.llm else None,
            "match_threshold": a.threshold}


@app.get("/schemes")
def list_schemes() -> list[dict]:
    return [s.model_dump(exclude={"rules"}) | {"rules": s.rules.model_dump(exclude_none=True)}
            for s in assistant().store.schemes]


@app.get("/schemes/{scheme_id}")
def get_scheme(scheme_id: str) -> dict:
    store = assistant().store
    if scheme_id not in store:
        raise HTTPException(status_code=404, detail="scheme not found")
    return store.get(scheme_id).model_dump()


def scheme_card(scheme, result) -> dict:
    """Everything the page shows for one scheme."""
    return {"scheme_id": scheme.id, "level": scheme.level, "name_mr": scheme.name_mr, "name_en": scheme.name_en,
            "eligibility": asdict(result), "summary_mr": scheme.summary_mr, "summary_en": scheme.summary_en,
            "benefits_mr": scheme.benefits_mr, "eligibility_mr": scheme.eligibility_mr,
            "documents_mr": scheme.documents_mr, "how_to_apply_mr": scheme.how_to_apply_mr,
            "apply_url": scheme.apply_url, "sources": [src.model_dump() for src in scheme.sources],
            "verified_on": scheme.verified_on}


@app.post("/eligibility")
def eligibility(body: EligibilityRequest) -> dict:
    """Check one profile against every scheme: a recommendation without a question."""
    groups: dict[str, list] = {"eligible": [], "unknown": [], "not_eligible": []}
    for scheme in assistant().store.schemes:
        result = evaluate(scheme, body.profile)
        groups[result.status].append(scheme_card(scheme, result))
    return groups


@app.post("/ask")
def ask(body: AskRequest) -> dict:
    result = assistant().ask(body.question, body.profile, frozenset(body.skip_fields))
    store = assistant().store

    def card(r):
        return scheme_card(store.get(r.scheme_id), r.eligibility) | {
            "relevance": r.relevance, "matched_section": r.matched_section}

    return {
        "outcome": result.outcome,
        "message_mr": result.message_mr,
        "answer_mr": result.answer.text_mr if result.answer else None,
        "question_mr": result.question_mr,
        "follow_up_field": result.follow_up_field,
        "profile_used": result.profile_used.model_dump(),
        "schemes": [card(r) for r in result.schemes],
        "not_eligible": [card(r) for r in result.not_eligible],
        # The scheme the farmer most likely asked about, whichever group it is in.
        "top_scheme_id": max(result.schemes + result.not_eligible, key=lambda r: r.relevance).scheme_id
        if result.schemes or result.not_eligible else None,
        "generated_by": result.answer.generated_by if result.answer else None,
        "grounding": result.answer.grounding if result.answer else None,
        "retriever": result.retriever,
    }
