"""Split each scheme into small, focused pieces ("chunks") for retrieval.

One vector per whole scheme blurs details: a question about documents would
have to compete with the scheme's whole description. A chunk per aspect
(overview, benefits, eligibility, how to apply) lets the question match the
part that answers it. Every chunk starts with the scheme name, so a chunk
never loses track of which scheme it belongs to. URLs are left out: they add
noise to the text and nobody searches by URL.
"""
from __future__ import annotations

from dataclasses import dataclass

from .schemes import Scheme, SchemeStore


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    scheme_id: str
    section: str
    text: str


def scheme_chunks(scheme: Scheme) -> list[Chunk]:
    header = f"{scheme.name_mr} ({scheme.name_en})"
    keywords = ", ".join(scheme.keywords_mr)
    sections = {
        "overview": f"{header}. {scheme.summary_mr} {scheme.summary_en} {keywords}",
        "benefits": f"{header}. लाभ: {scheme.benefits_mr} Benefits: {scheme.benefits_en}",
        "eligibility": f"{header}. पात्रता: {scheme.eligibility_mr} Eligibility: {scheme.eligibility_en}",
        "apply": f"{header}. अर्ज कसा करावा: {scheme.how_to_apply_mr} कागदपत्रे: {', '.join(scheme.documents_mr)}",
    }
    return [Chunk(f"{scheme.id}:{name}", scheme.id, name, text) for name, text in sections.items()]


def all_chunks(store: SchemeStore) -> list[Chunk]:
    return [chunk for scheme in store.schemes for chunk in scheme_chunks(scheme)]
