"""Regression gate: a change that makes retrieval worse fails CI."""
from pathlib import Path

from scripts.evaluate import run

ROOT = Path(__file__).resolve().parent.parent


def test_sparse_baseline_quality():
    report = run("sparse", None, False, ROOT / "eval" / "questions.jsonl")
    assert report["recall_at_3"] >= 0.90
    assert report["mrr"] >= 0.85
    assert report["false_refusal"] <= 0.05
    assert report["off_topic_refusal"] >= 0.70
