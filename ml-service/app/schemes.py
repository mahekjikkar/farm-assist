"""Scheme records: the single source of truth for what the assistant may say.

Each scheme carries human-readable text (Marathi and English) for retrieval and
answers, and machine-readable `rules` for the eligibility engine. Loading
validates the file, so a typo in the data fails at startup instead of giving a
farmer a wrong answer later.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

Category = Literal["general", "obc", "sc", "st", "neo_buddhist", "vjnt", "sbc", "other"]


class Confirm(BaseModel):
    """A range where the published rules leave doubt (sources disagree, or an
    exemption may apply). Inside it the answer is "confirm this at the office",
    never a flat yes or no."""

    field: Literal["land_ha", "age"]
    below: Optional[float] = None
    above: Optional[float] = None
    note_mr: str


class Rules(BaseModel):
    requires_land: bool = False
    land_ha_min: Optional[float] = None
    land_ha_max: Optional[float] = None
    land_ha_min_konkan: Optional[float] = None
    land_ha_max_konkan: Optional[float] = None
    categories: Optional[list[Category]] = None
    age_min: Optional[int] = None
    age_max: Optional[int] = None
    exclude_income_tax_payer: bool = False
    exclude_govt_employee: bool = False
    requires_water_source: bool = False
    max_pump_hp: Optional[float] = None
    confirm: list[Confirm] = Field(default_factory=list)


class Source(BaseModel):
    title: str
    url: str


class Scheme(BaseModel):
    id: str
    level: Literal["central", "state"]
    name_en: str
    name_mr: str
    department: str
    keywords_mr: list[str] = Field(default_factory=list)
    summary_en: str
    summary_mr: str
    benefits_en: str
    benefits_mr: str
    eligibility_en: str
    eligibility_mr: str
    documents_mr: list[str] = Field(default_factory=list)
    how_to_apply_mr: str
    apply_url: str
    rules: Rules
    sources: list[Source]
    verified_on: str
    review_status: str = ""

    @field_validator("sources")
    @classmethod
    def at_least_one_source(cls, value: list[Source]) -> list[Source]:
        if not value:
            raise ValueError("every scheme needs at least one source")
        return value


class SchemeStore:
    def __init__(self, schemes: list[Scheme], version: str = ""):
        ids = [s.id for s in schemes]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate scheme ids in data file")
        self.schemes = schemes
        self.version = version
        self._by_id = {s.id: s for s in schemes}

    def get(self, scheme_id: str) -> Scheme:
        return self._by_id[scheme_id]

    def __contains__(self, scheme_id: str) -> bool:
        return scheme_id in self._by_id

    def __len__(self) -> int:
        return len(self.schemes)


def load_schemes(path: Path | str) -> SchemeStore:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    schemes = [Scheme.model_validate(item) for item in raw["schemes"]]
    return SchemeStore(schemes, version=raw.get("version", ""))
