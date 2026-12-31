"""Settings, read once from environment variables.

Every knob that changes behaviour lives here, so the evaluation script and the
API run with exactly the same configuration.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _float(name: str, default: float) -> float:
    value = os.getenv(name)
    return float(value) if value not in (None, "") else default


def _int(name: str, default: int) -> int:
    value = os.getenv(name)
    return int(value) if value not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    schemes_path: Path = field(default_factory=lambda: Path(os.getenv("SCHEMES_PATH", ROOT / "data" / "schemes.json")))

    # Retrieval: "sparse" needs no model download; "dense" and "hybrid" use BGE-M3.
    retriever: str = field(default_factory=lambda: os.getenv("RETRIEVER", "sparse"))
    dense_model: str = field(default_factory=lambda: os.getenv("DENSE_MODEL", "BAAI/bge-m3"))
    reranker_model: str = field(default_factory=lambda: os.getenv("RERANKER_MODEL", ""))
    top_k_chunks: int = field(default_factory=lambda: _int("TOP_K_CHUNKS", 20))
    top_k_schemes: int = field(default_factory=lambda: _int("TOP_K_SCHEMES", 3))
    # Below this relevance the service answers "no matching scheme". Tuned with
    # scripts/evaluate.py on the off-topic questions; see docs/DESIGN.md.
    match_threshold: float = field(default_factory=lambda: _float("MATCH_THRESHOLD", -1.0))

    # Drop extra schemes much weaker than the best match. At 0.7 the test set
    # shows 1.3 schemes per answer instead of 1.6 and loses no correct one.
    relative_cutoff: float = field(default_factory=lambda: _float("RELATIVE_CUTOFF", 0.7))

    # Answer generation
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "gemini"))
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
    openai_compat_base_url: str = field(default_factory=lambda: os.getenv("OPENAI_COMPAT_BASE_URL", "https://api.groq.com/openai/v1"))
    openai_compat_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_COMPAT_API_KEY", ""))
    openai_compat_model: str = field(default_factory=lambda: os.getenv("OPENAI_COMPAT_MODEL", "llama-3.3-70b-versatile"))
    llm_timeout_s: float = field(default_factory=lambda: _float("LLM_TIMEOUT_S", 20.0))


# Default "no match" thresholds per retriever, applied to cosine similarity.
# sparse: chosen with `python -m scripts.evaluate --retriever sparse --sweep`.
# dense / hybrid (both use the BGE-M3 cosine): a starting value only; it could
# not be measured where this was built (no model download). Run the sweep with
# BGE-M3 and set MATCH_THRESHOLD to the value it reports. MATCH_THRESHOLD
# overrides all of these.
DEFAULT_THRESHOLDS = {"sparse": 0.13, "dense": 0.45, "hybrid": 0.45}


def effective_threshold(settings: Settings, retriever_name: str) -> float:
    """Threshold for the retriever actually in use (which can differ from the
    one requested, if the dense model failed to load and sparse took over)."""
    if settings.match_threshold >= 0:
        return settings.match_threshold
    return DEFAULT_THRESHOLDS.get(retriever_name, 0.0)
