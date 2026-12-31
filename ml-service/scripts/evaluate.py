"""Measure retrieval quality on the labelled test set.

    python -m scripts.evaluate                      # retriever from RETRIEVER (default sparse)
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


def refusal_rates(rows: list[dict], t: float) -> tuple[float, float]:
    off = [r["top_score"] < t for r in rows if not r["relevant"]]
    real = [r["top_score"] < t for r in rows if r["relevant"]]
    return (float(np.mean(off)) if off else 0.0), (float(np.mean(real)) if real else 0.0)


def best_threshold(rows: list[dict]) -> float:
    """Best balance between refusing off-topic questions and keeping real ones.
    False refusals count twice: turning a farmer away is the worse mistake."""
    def value(t: float) -> float:
        refused, false_refused = refusal_rates(rows, t)
        return refused - 2 * false_refused
    return max(sorted({round(r["top_score"], 4) for r in rows}), key=value)


def cross_validated_refusal(rows: list[dict], folds: int = 5) -> tuple[float, float]:
    """Refusal rates on questions the threshold was NOT chosen on. Choosing and
    scoring a threshold on the same questions flatters it."""
    groups = [[r for r in rows if r["relevant"]], [r for r in rows if not r["relevant"]]]
    caught, wrong, n_off, n_real = 0.0, 0.0, 0, 0
    for f in range(folds):
        train = [r for g in groups for i, r in enumerate(g) if i % folds != f]
        test = [r for g in groups for i, r in enumerate(g) if i % folds == f]
        t = best_threshold(train)
        for r in test:
            refused = r["top_score"] < t
            if r["relevant"]:
                wrong += refused
                n_real += 1
            else:
                caught += refused
                n_off += 1
    return round(caught / max(n_off, 1), 3), round(wrong / max(n_real, 1), 3)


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

    refused, false_refused = refusal_rates(rows, threshold)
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
        best = best_threshold(rows)
        best_refused, best_false = refusal_rates(rows, best)
        cv_refused, cv_false = cross_validated_refusal(rows)
        report["sweep"] = {"best_threshold": best, "off_topic_refusal": round(best_refused, 3),
                           "false_refusal": round(best_false, 3), "cv_off_topic_refusal": cv_refused,
                           "cv_false_refusal": cv_false}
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
