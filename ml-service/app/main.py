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


@app.post("/eligibility")
def eligibility(body: EligibilityRequest) -> list[dict]:
    """Check one profile against every scheme: a recommendation without a question."""
    return [asdict(evaluate(s, body.profile)) | {"name_mr": s.name_mr} for s in assistant().store.schemes]


@app.post("/ask")
def ask(body: AskRequest) -> dict:
    result = assistant().ask(body.question, body.profile)
    store = assistant().store

    def card(r):
        s = store.get(r.scheme_id)
        return {"scheme_id": s.id, "name_mr": s.name_mr, "name_en": s.name_en, "relevance": r.relevance,
                "matched_section": r.matched_section, "eligibility": asdict(r.eligibility),
                "summary_mr": s.summary_mr, "benefits_mr": s.benefits_mr, "documents_mr": s.documents_mr,
                "how_to_apply_mr": s.how_to_apply_mr, "apply_url": s.apply_url,
                "sources": [src.model_dump() for src in s.sources], "verified_on": s.verified_on}

    return {
        "outcome": result.outcome,
        "message_mr": result.message_mr,
        "follow_up_field": result.follow_up_field,
        "profile_used": result.profile_used.model_dump(),
        "schemes": [card(r) for r in result.schemes],
        "not_eligible": [card(r) for r in result.not_eligible],
        "generated_by": result.answer.generated_by if result.answer else None,
        "grounding": result.answer.grounding if result.answer else None,
        "retriever": result.retriever,
    }
