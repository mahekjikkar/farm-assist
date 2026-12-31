"""Compare every search design this project has used, on the same questions.

    python -m scripts.benchmark --out ../docs/benchmarks/latest.json

v1 designs are rebuilt from the first version's code:
  v1_regex   its database fallback: new RegExp(question, "i") on four fields
  v1_dense   its notebook: BGE-M3, one vector per whole scheme, URL included
v2 designs: sparse, dense, hybrid (see app/retrieval.py).

v1's own spreadsheet was never in the repository, so both versions search
today's scheme data. This compares search designs, not the old data.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import numpy as np

from app.chunking import Chunk, all_chunks
from app.config import DEFAULT_THRESHOLDS, Settings
from app.retrieval import DenseRetriever, HybridRetriever, SparseRetriever, to_scheme_hits
from app.schemes import load_schemes
from scripts.evaluate import ROOT, best_threshold, cross_validated_refusal, load_questions, refusal_rates


def v1_regex_ranker(store):
    def rank(question: str):
        try:
            pattern = re.compile(question, re.IGNORECASE)
        except re.error:
            return [], 0.0  # v1 crashed here with a server error
        found = [s.id for s in store.schemes
                 if any(pattern.search(t) for t in (
                     f"{s.name_mr} {s.name_en}", f"{s.summary_mr} {s.summary_en}",
                     f"{s.eligibility_mr} {s.eligibility_en}", f"{s.benefits_mr} {s.benefits_en}"))]
        return found, float(bool(found))
    return rank


def whole_scheme_chunks(store) -> list[Chunk]:
    return [Chunk(s.id, s.id, "whole", " ".join([
        s.name_mr, s.name_en, s.apply_url, s.eligibility_mr, s.eligibility_en, s.benefits_mr, s.benefits_en,
        s.summary_mr, s.summary_en, s.how_to_apply_mr, ", ".join(s.documents_mr)])) for s in store.schemes]


def retriever_ranker(retriever, k: int):
    def rank(question: str):
        hits = to_scheme_hits(retriever.search(question, k))
        return [h.scheme_id for h in hits], (hits[0].confidence if hits else 0.0)
    return rank


def measure(rank, questions: list[dict], thresholded: bool, shipped: float | None = None) -> dict:
    rows = []
    for q in questions:
        ids, confidence = rank(q["question"])
        first = next((i + 1 for i, sid in enumerate(ids) if sid in q["relevant"]), None)
        rows.append({"relevant": q["relevant"], "first_rank": first, "top_score": confidence})
    real = [r for r in rows if r["relevant"]]
    out = {
        "recall_at_1": round(float(np.mean([r["first_rank"] == 1 for r in real])), 3),
        "recall_at_3": round(float(np.mean([bool(r["first_rank"]) and r["first_rank"] <= 3 for r in real])), 3),
        "mrr": round(float(np.mean([1 / r["first_rank"] if r["first_rank"] else 0 for r in real])), 3),
    }
    if thresholded:
        refused, false_refused = cross_validated_refusal(rows)
        out |= {"best_threshold": best_threshold(rows), "cv_off_topic_refusal": refused,
                "cv_false_refusal": false_refused}
    if shipped is not None:  # what users get: the threshold in app/config.py
        refused, false_refused = refusal_rates(rows, shipped)
        out |= {"shipped_threshold": shipped, "off_topic_refused": round(refused, 3),
                "real_refused": round(false_refused, 3)}
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--no-dense", action="store_true", help="skip everything that needs BGE-M3")
    parser.add_argument("--questions", type=Path, default=ROOT / "eval" / "questions.jsonl")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    settings = Settings()
    store = load_schemes(settings.schemes_path)
    questions = load_questions(args.questions)
    chunks, k = all_chunks(store), settings.top_k_chunks
    sparse = SparseRetriever(chunks)

    results = {"v1_regex": measure(v1_regex_ranker(store), questions, False),
               "v2_sparse": measure(retriever_ranker(sparse, k), questions, True, DEFAULT_THRESHOLDS["sparse"])}
    if not args.no_dense:
        dense = DenseRetriever(chunks, settings.dense_model)
        whole = DenseRetriever.__new__(DenseRetriever)  # same loaded model, v1-style documents
        whole.chunks, whole.model = whole_scheme_chunks(store), dense.model
        whole.matrix = dense.model.encode([c.text for c in whole.chunks], normalize_embeddings=True,
                                          convert_to_numpy=True, show_progress_bar=False)
        results["v1_dense"] = measure(retriever_ranker(whole, k), questions, True)
        results["v2_dense"] = measure(retriever_ranker(dense, k), questions, True, DEFAULT_THRESHOLDS["dense"])
        results["v2_hybrid"] = measure(retriever_ranker(HybridRetriever(sparse, dense), k), questions, True,
                                       DEFAULT_THRESHOLDS["hybrid"])

    report = {"data_version": store.version, "schemes": len(store),
              "questions": sum(bool(q["relevant"]) for q in questions),
              "off_topic": sum(not q["relevant"] for q in questions), "results": results}
    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
