"""Measure retrieval quality on the labelled test set.

    python -m scripts.evaluate                      # retriever from RETRIEVER (default hybrid)
    python -m scripts.evaluate --retriever sparse   # the no-download baseline
    python -m scripts.evaluate --sweep              # also choose the no-match threshold
    python -m scripts.evaluate --min-recall3 0.85   # exit 1 if quality drops (used in CI)

Metrics, in plain words:
  Recall@1  share of in-domain questions whose top result is a correct scheme
  Recall@3  share whose top 3 results contain a correct scheme
  MRR       average of 1 / (position of the first correct scheme); 1.0 is perfect
  Refusal   share of off-topic questions correctly answered with "no match"
  False refusal  share of in-domain questions wrongly refused
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.chunking import all_chunks  # noqa: E402
from app.config import Settings, effective_threshold  # noqa: E402
from app.retrieval import build_retriever, to_scheme_hits  # noqa: E402
from app.schemes import load_schemes  # noqa: E402


def load_questions(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(retriever_kind: str, threshold: float | None, sweep: bool, questions_path: Path) -> dict:
    settings = replace(Settings(), retriever=retriever_kind)
    store = load_schemes(settings.schemes_path)
    retriever = build_retriever(settings.retriever, all_chunks(store), settings.dense_model)
    threshold = effective_threshold(settings, retriever.name) if threshold is None else threshold
    questions = load_questions(questions_path)

    unknown = {sid for q in questions for sid in q["relevant"] if sid not in store}
    if unknown:
        raise SystemExit(f"test set refers to unknown scheme ids: {sorted(unknown)}")

    rows = []
    for q in questions:
        hits = to_scheme_hits(retriever.search(q["question"], settings.top_k_chunks))
        ranked = [h.scheme_id for h in hits]
        first = next((i + 1 for i, sid in enumerate(ranked) if sid in q["relevant"]), None)
        rows.append({"id": q["id"], "question": q["question"], "relevant": q["relevant"],
                     "top3": ranked[:3], "top_score": hits[0].confidence if hits else 0.0, "first_rank": first})

    in_domain = [r for r in rows if r["relevant"]]
    off_topic = [r for r in rows if not r["relevant"]]

    def at(k: int) -> float:
        return float(np.mean([r["first_rank"] is not None and r["first_rank"] <= k for r in in_domain]))

    def refusal(t: float) -> tuple[float, float]:
        refused = float(np.mean([r["top_score"] < t for r in off_topic])) if off_topic else 0.0
        false_refused = float(np.mean([r["top_score"] < t for r in in_domain]))
        return refused, false_refused

    refused, false_refused = refusal(threshold)
    report = {
        "retriever": retriever.name,
        "n_in_domain": len(in_domain),
        "n_off_topic": len(off_topic),
        "recall_at_1": round(at(1), 3),
        "recall_at_3": round(at(3), 3),
        "mrr": round(float(np.mean([1 / r["first_rank"] if r["first_rank"] else 0 for r in in_domain])), 3),
        "threshold": threshold,
        "off_topic_refusal": round(refused, 3),
        "false_refusal": round(false_refused, 3),
        "misses_at_3": [{"id": r["id"], "question": r["question"], "relevant": r["relevant"], "top3": r["top3"]}
                        for r in in_domain if not (r["first_rank"] and r["first_rank"] <= 3)],
    }

    if sweep:
        # Candidate thresholds: every observed top score. Pick the one that
        # balances refusing off-topic questions against keeping real ones,
        # weighting false refusals twice (turning a farmer away is worse than
        # showing an unrelated scheme that is then clearly labelled).
        candidates = sorted({round(r["top_score"], 4) for r in rows})
        best = max(candidates, key=lambda t: refusal(t)[0] - 2 * refusal(t)[1])
        best_refused, best_false = refusal(best)
        report["sweep"] = {"best_threshold": best, "off_topic_refusal": round(best_refused, 3),
                           "false_refusal": round(best_false, 3)}
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--retriever", default=Settings().retriever, choices=["sparse", "dense", "hybrid"])
    parser.add_argument("--threshold", type=float, default=None)
    parser.add_argument("--sweep", action="store_true")
    parser.add_argument("--questions", type=Path, default=ROOT / "eval" / "questions.jsonl")
    parser.add_argument("--out", type=Path, default=None, help="write the JSON report here")
    parser.add_argument("--min-recall3", type=float, default=None, help="fail if Recall@3 is below this")
    args = parser.parse_args()

    report = run(args.retriever, args.threshold, args.sweep, args.questions)
    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    if args.min_recall3 is not None and report["recall_at_3"] < args.min_recall3:
        print(f"FAIL: Recall@3 {report['recall_at_3']} < {args.min_recall3}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
