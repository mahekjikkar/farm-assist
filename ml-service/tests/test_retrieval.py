import numpy as np

from app.chunking import all_chunks, scheme_chunks
from app.retrieval import DenseRetriever, HybridRetriever, SparseRetriever, to_scheme_hits


def test_each_scheme_becomes_named_chunks(store):
    chunks = scheme_chunks(store.get("pmfby"))
    assert [c.section for c in chunks] == ["overview", "benefits", "eligibility", "apply"]
    assert all(c.text.startswith(store.get("pmfby").name_mr) for c in chunks)
    assert all("http" not in c.text for c in chunks)


def test_sparse_finds_scheme_despite_inflection(store):
    retriever = SparseRetriever(all_chunks(store))
    hits = to_scheme_hits(retriever.search("ठिबक सिंचनासाठी अनुदान", 20))
    assert hits[0].scheme_id == "pdmc_micro_irrigation"


def test_scheme_hits_are_one_per_scheme(store):
    retriever = SparseRetriever(all_chunks(store))
    hits = to_scheme_hits(retriever.search("योजना", 40))
    assert len({h.scheme_id for h in hits}) == len(hits)


class FakeEncoder:
    """Stands in for BGE-M3: maps a text to a fixed unit vector by keyword."""

    TOPICS = ["विमा", "सौर", "विहीर", "पेन्शन"]

    def encode(self, texts, **_):
        out = []
        for t in texts:
            v = np.array([1.0 if k in t else 0.0 for k in self.TOPICS] + [0.1])
            out.append(v / np.linalg.norm(v))
        return np.array(out)


def test_hybrid_fuses_ranks_and_reports_dense_confidence(store):
    chunks = all_chunks(store)
    dense = DenseRetriever.__new__(DenseRetriever)
    dense.chunks, dense.model = chunks, FakeEncoder()
    dense.matrix = dense.model.encode([c.text for c in chunks])
    hybrid = HybridRetriever(SparseRetriever(chunks), dense)

    hits = hybrid.search("पीक विमा", 10)
    assert to_scheme_hits(hits)[0].scheme_id == "pmfby"
    # The fused score is small (rank-based); the confidence is a real cosine.
    assert hits[0].score < 0.05
    assert 0.5 < hits[0].confidence <= 1.0 + 1e-9
