"""Finding the schemes a question is about.

Three retrievers share one interface:

  SparseRetriever  TF-IDF over character n-grams. No model download, works on
                   Marathi because character pieces survive inflection
                   ("सिंचन", "सिंचनासाठी", "सिंचनाचे" share most n-grams).
                   It is the baseline, the CI default, and the fallback.
  DenseRetriever   BGE-M3 embeddings (multilingual, normalised, cosine).
                   Matches meaning across wording and across Marathi/English.
  HybridRetriever  Combines both rankings with Reciprocal Rank Fusion, so a
                   scheme found by either method rises, and exact terms
                   ("PMFBY", "७/१२") are not lost to fuzzy meaning.

Chunk hits are rolled up to schemes by taking each scheme's best chunk.
An optional cross-encoder re-ranker re-scores the top schemes.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from .chunking import Chunk
from .text import expand_query, normalize

log = logging.getLogger(__name__)


@dataclass
class Hit:
    """One retrieved chunk.

    score       what the ranking uses
    confidence  an absolute relevance score (cosine similarity) that the
                "no matching scheme" threshold is applied to. For sparse and
                dense it equals the score. For hybrid it is the dense cosine,
                because a fused rank score says where a result sits in the
                list, not how relevant it is.
    """

    chunk: Chunk
    score: float
    confidence: float


@dataclass
class SchemeHit:
    scheme_id: str
    score: float
    confidence: float
    best_chunk: Chunk


class Retriever(Protocol):
    name: str

    def search(self, query: str, k: int) -> list[Hit]: ...


class SparseRetriever:
    name = "sparse"

    def __init__(self, chunks: list[Chunk]):
        from sklearn.feature_extraction.text import TfidfVectorizer

        self.chunks = chunks
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4), sublinear_tf=True, min_df=1)
        self.matrix = self.vectorizer.fit_transform([normalize(c.text) for c in chunks])

    def scores(self, query: str) -> np.ndarray:
        q = self.vectorizer.transform([expand_query(query)])
        return (self.matrix @ q.T).toarray().ravel()  # rows are L2-normalised: this is cosine

    def search(self, query: str, k: int) -> list[Hit]:
        scores = self.scores(query)
        order = np.argsort(-scores)[:k]
        return [Hit(self.chunks[i], float(scores[i]), float(scores[i])) for i in order]


class DenseRetriever:
    name = "dense"

    def __init__(self, chunks: list[Chunk], model_name: str = "BAAI/bge-m3", cache_dir: str | None = None):
        from sentence_transformers import SentenceTransformer  # heavy import, only when used

        self.chunks = chunks
        self.model = SentenceTransformer(model_name, cache_folder=cache_dir)
        # normalize_embeddings=True makes every vector length 1, so the dot
        # product below equals cosine similarity.
        self.matrix = self.model.encode([c.text for c in chunks], normalize_embeddings=True,
                                        convert_to_numpy=True, show_progress_bar=False)

    def scores(self, query: str) -> np.ndarray:
        q = self.model.encode([query], normalize_embeddings=True, convert_to_numpy=True)[0]
        return self.matrix @ q

    def search(self, query: str, k: int) -> list[Hit]:
        scores = self.scores(query)
        order = np.argsort(-scores)[:k]
        return [Hit(self.chunks[i], float(scores[i]), float(scores[i])) for i in order]


class HybridRetriever:
    """Reciprocal Rank Fusion: score = sum over retrievers of 1 / (k + rank).

    RRF uses ranks, not raw scores, so it needs no tuning to make cosine
    scores from two different models comparable. k = 60 is the standard value
    from the original RRF paper.
    """

    name = "hybrid"

    def __init__(self, sparse: SparseRetriever, dense: DenseRetriever, rrf_k: int = 60):
        self.sparse = sparse
        self.dense = dense
        self.rrf_k = rrf_k

    def search(self, query: str, k: int) -> list[Hit]:
        sparse_scores = self.sparse.scores(query)
        dense_scores = self.dense.scores(query)
        fused = np.zeros(len(dense_scores))
        for scores in (sparse_scores, dense_scores):
            ranks = np.empty(len(scores), dtype=int)
            ranks[np.argsort(-scores)] = np.arange(1, len(scores) + 1)
            fused += 1.0 / (self.rrf_k + ranks)
        order = np.argsort(-fused)[:k]
        chunks = self.dense.chunks
        return [Hit(chunks[i], float(fused[i]), float(dense_scores[i])) for i in order]


class CrossEncoderReranker:
    """Optional second stage: reads query and passage together, so it judges
    relevance more precisely than comparing two separate vectors."""

    def __init__(self, model_name: str):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(model_name)

    def rerank(self, query: str, hits: list[SchemeHit]) -> list[SchemeHit]:
        if not hits:
            return hits
        # Re-ranking changes the order only; the no-match decision keeps using
        # the retriever's calibrated confidence.
        scores = self.model.predict([(query, hit.best_chunk.text) for hit in hits])
        order = np.argsort(-np.asarray(scores))
        return [hits[i] for i in order]


def to_scheme_hits(chunk_hits: list[Hit]) -> list[SchemeHit]:
    """Roll chunk hits up to schemes: each scheme keeps its best chunk."""
    best: dict[str, SchemeHit] = {}
    for hit in chunk_hits:
        current = best.get(hit.chunk.scheme_id)
        if current is None or hit.score > current.score:
            best[hit.chunk.scheme_id] = SchemeHit(hit.chunk.scheme_id, hit.score,
                                                  max(hit.confidence, current.confidence if current else 0.0),
                                                  hit.chunk)
        else:
            current.confidence = max(current.confidence, hit.confidence)
    return sorted(best.values(), key=lambda h: -h.score)


def build_retriever(kind: str, chunks: list[Chunk], dense_model: str) -> Retriever:
    """Build the requested retriever, falling back to sparse if the dense
    model cannot be loaded (no internet, no disk), and saying so in the log."""
    sparse = SparseRetriever(chunks)
    if kind == "sparse":
        return sparse
    try:
        dense = DenseRetriever(chunks, dense_model)
    except Exception as exc:  # noqa: BLE001 - any failure here means "no dense model"
        log.warning("Dense model %s unavailable (%s); falling back to sparse retrieval", dense_model, exc)
        return sparse
    if kind == "dense":
        return dense
    return HybridRetriever(sparse, dense)
