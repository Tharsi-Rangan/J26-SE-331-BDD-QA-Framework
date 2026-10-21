"""Full-precision ranking and retrieval boundaries; all inference is injected."""
import math

import pytest

from test_candidate_validation import context, publish
from test_initial_rag import app
from c1_requirement_quality import cli
from c1_requirement_quality.rag import candidate_validation as service
from c1_requirement_quality.rag.indexer import SRSChunk
from c1_requirement_quality.rag.rag_grounding_analyser import RAGGroundingAnalyser, analyse_rag_grounding
from c1_requirement_quality.rag.retriever import DenseRetriever, SentenceTransformersEmbedder, cosine_similarity
from c1_requirement_quality.rag.verifier import FactVerifier, LocalNLI


INVALID_TOP_K = [True, False, 0, -1, -10, 1.0, 2.5, math.nan, math.inf, "2", None]


def vector(score):
    return [score, math.sqrt(1 - score**2)]


class Embedder:
    def __init__(self, vectors):
        self.vectors = vectors
        self.calls = []

    def encode(self, texts):
        self.calls.append(list(texts))
        return [self.vectors[text] for text in texts]


@pytest.mark.parametrize("top_k,expected", [
    (1, ["higher"]),
    (2, ["higher", "middle"]),
    (3, ["higher", "middle", "lower"]),
    (99, ["higher", "middle", "lower", "last"]),
])
def test_full_precision_ranking_top_k_cutoff_and_repeatability(top_k, expected):
    vectors = {"lower": vector(0.80001), "higher": vector(0.80004),
               "middle": vector(0.80003), "last": vector(0.2), "query": [1.0, 0.0]}
    raw_scores = [cosine_similarity(vectors["query"], vectors[name])
                  for name in ("lower", "higher", "middle")]
    assert raw_scores[1] > raw_scores[2] > raw_scores[0]
    assert [round(score, 4) for score in raw_scores] == [0.8] * 3
    embedder = Embedder(vectors)
    retriever = DenseRetriever.from_srs_text("lower\n\nhigher\n\nmiddle\n\nlast", embedder=embedder)
    for _ in range(5):
        results = retriever.retrieve("query", top_k=top_k)
        assert [r.text for r in results] == expected
        assert [r.to_dict()["similarity"] for r in results] == [0.2 if name == "last" else 0.8
                                                              for name in expected]
    assert embedder.calls == [["lower", "higher", "middle", "last"]] + [["query"]] * 5


def test_exact_ties_preserve_input_chunk_order_without_sorting_by_id_or_line():
    chunks = [SRSChunk("z", "first", None, 20, 20),
              SRSChunk("a", "second", None, 5, 5),
              SRSChunk("b", "third", None, 5, 5)]
    embedder = Embedder({"first": [3.0, 4.0], "second": [3.0, 4.0],
                         "third": [3.0, 4.0], "query": [1.0, 0.0]})
    retriever = DenseRetriever(chunks, embedder=embedder)
    for _ in range(3):
        assert [r.chunk_id for r in retriever.retrieve("query", top_k=2)] == ["z", "a"]
        assert [r.chunk_id for r in retriever.retrieve("query", top_k=99)] == ["z", "a", "b"]
    assert retriever.chunks == chunks and all(c.embedding is None for c in chunks)


def test_negative_and_zero_scores_keep_clipping_and_stable_source_order():
    embedder = Embedder({"negative": [-1.0, 0.0], "zero": [0.0, 1.0],
                         "positive": [1.0, 0.0], "another negative": [-1.0, -1.0],
                         "query": [1.0, 0.0]})
    retriever = DenseRetriever.from_srs_text("negative\n\nzero\n\npositive\n\nanother negative",
                                           embedder=embedder)
    results = retriever.retrieve("query", top_k=99)
    assert [(r.text, r.similarity) for r in results] == [
        ("positive", 1.0), ("negative", 0.0), ("zero", 0.0), ("another negative", 0.0)]
    assert len(retriever.retrieve("query")) == 3  # existing retriever default


@pytest.mark.parametrize("top_k", [1, 3, 99])
def test_valid_top_k_with_empty_corpus_does_not_encode(top_k):
    embedder = Embedder({})
    assert DenseRetriever([], embedder=embedder).retrieve("query", top_k=top_k) == []
    assert embedder.calls == []
    analyser = RAGGroundingAnalyser("", embedder=embedder, top_k=top_k, use_spacy=False)
    try:
        assert analyser.analyse("The system shall retain logs.")["status"] == "unsupported"
        assert embedder.calls == []
    finally:
        analyser.release()


@pytest.mark.parametrize("top_k", INVALID_TOP_K)
@pytest.mark.parametrize("srs_text", ["", "source"])
@pytest.mark.parametrize("query", ["", "query"])
def test_invalid_top_k_is_rejected_before_indexing_even_for_empty_inputs(top_k, srs_text, query):
    embedder = Embedder({})
    retriever = DenseRetriever.from_srs_text(srs_text, embedder=embedder)
    with pytest.raises(ValueError, match="top_k must be a positive integer"):
        retriever.retrieve(query, top_k=top_k)
    assert embedder.calls == [] and retriever._indexed_chunks is None


@pytest.mark.parametrize("top_k", INVALID_TOP_K)
def test_analyser_and_one_shot_reject_invalid_top_k_before_construction(monkeypatch, top_k):
    monkeypatch.setattr(DenseRetriever, "from_srs_text", lambda *a, **k: pytest.fail("No retriever allocation"))
    with pytest.raises(ValueError, match="top_k must be a positive integer"):
        RAGGroundingAnalyser("", top_k=top_k, use_spacy=False)
    with pytest.raises(ValueError, match="top_k must be a positive integer"):
        analyse_rag_grounding("", "", top_k=top_k, use_spacy=False)


@pytest.mark.parametrize("top_k", INVALID_TOP_K)
def test_analyse_rechecks_changed_top_k_and_releases_existing_resources(top_k):
    embedder, nli = SentenceTransformersEmbedder(), LocalNLI()
    embedder._model, nli._pipeline = object(), object()
    analyser = RAGGroundingAnalyser("source", embedder=embedder, verifier=FactVerifier(nli), use_spacy=False)
    analyser.retriever._indexed_chunks = [SRSChunk("one", "source", None, 1, 1, (1.0, 0.0))]
    analyser.top_k = top_k
    with pytest.raises(ValueError, match="top_k must be a positive integer"):
        analyser.analyse("")  # parameter errors cannot disappear on the no-fact path
    assert embedder._model is None and nli._pipeline is None
    assert analyser.retriever._embedder is None and analyser.retriever._indexed_chunks is None


def protected_bytes(context):
    artifact, source, _, receipt, _, _ = context
    paths = [source, receipt, artifact.parent.parent.parent / "registry.json"]
    paths += [p for p in artifact.parent.rglob("*") if p.is_file()]
    return {p: p.read_bytes() for p in paths}


@pytest.mark.parametrize("top_k", INVALID_TOP_K)
def test_invalid_candidate_top_k_cannot_create_or_load_supported_receipts(context, monkeypatch, top_k):
    artifact, source, rid, out, control, factory = context
    digest = publish(context)
    before = protected_bytes(context)
    count = len(control["instances"])
    monkeypatch.setattr(service, "_require_memory", lambda: pytest.fail("Invalid top_k must fail preflight"))
    invalid_out = out.with_name("invalid-top-k.json")
    with pytest.raises(ValueError, match="top_k must be a positive integer"):
        service.validate_candidate_run(artifact, source, rid, "The system shall retain logs.", invalid_out,
                                       top_k=top_k, analyser_factory=factory)
    assert not invalid_out.exists()
    with pytest.raises(ValueError, match="top_k must be a positive integer"):
        service.load_candidate_validation(out, artifact, source, rid, "The system shall retain logs.",
            expected_sha256=digest, top_k=top_k, analyser_factory=factory)
    gc = service.CandidateGroundingContext(artifact, source,
        {service.stable_candidate_id(rid, "The system shall retain logs."): (out, digest)},
        top_k=top_k, analyser_factory=factory)
    result = gc.assess(rid, "The system shall retain logs.", source.read_text(),
                       "The system shall retain logs.", None)
    assert result["verdict"] == "ERROR" and result["completion_status"] == "incomplete"
    assert not result["eligible_for_acceptance"]
    assert len(control["instances"]) == count
    assert protected_bytes(context) == before


@pytest.mark.parametrize("top_k,verdict,passages", [
    (1, "SUPPORTED", ["The system must retain logs."]),
    (2, "CONTRADICTED", ["The system must retain logs.", "The system shall not retain logs."]),
])
def test_full_precision_cutoff_reaches_real_verifier_and_bound_receipt(context, top_k, verdict, passages):
    artifact, source, rid, out, control, factory = context
    publish(context)
    before = protected_bytes(context)
    control.update(dense=True, document_embeddings=[vector(score) for score in (0.80001, 0.80004, 0.80003, 0.2)],
                   query_embeddings=[[1.0, 0.0]])
    target = out.with_name("ranked-receipt.json")
    digest = service.validate_candidate_run(artifact, source, rid, "The system shall retain logs.", target,
                                           top_k=top_k, analyser_factory=factory)
    record = service.load_candidate_validation(target, artifact, source, rid, "The system shall retain logs.",
        expected_sha256=digest, top_k=top_k, analyser_factory=factory)
    assert record["verdict"] == verdict
    assert record["binding"]["retrieval"] == {"top_k": top_k, "use_spacy": False}
    retrieved = record["grounding"]["diagnostics"][0]["retrieved_evidence"]
    assert [p["text"] for p in retrieved] == passages
    assert [p["similarity"] for p in retrieved] == [0.8] * top_k
    assert all(i.released for i in control["instances"])
    assert protected_bytes(context) == before


@pytest.mark.parametrize("top_k", [True, 1.0, None])
def test_invalid_analyser_parameter_cannot_publish_eligible_candidate(context, top_k):
    artifact, source, rid, out, control, factory = context
    def invalid_factory(*args, **kwargs):
        analyser = factory(*args, **kwargs)
        analyser.top_k = top_k
        return analyser
    digest = service.validate_candidate_run(artifact, source, rid, "The system shall retain logs.", out,
                                           analyser_factory=invalid_factory)
    record = service.load_candidate_validation(out, artifact, source, rid, "The system shall retain logs.",
        expected_sha256=digest, analyser_factory=factory)
    assert record["verdict"] == "ERROR" and record["completion_status"] == "incomplete"
    assert "top_k must be a positive integer" in record["grounding"]["errors"][0]
    assert all(i.released and i.retriever._embedder is None for i in control["instances"])


@pytest.mark.parametrize("top_k", [True, 1.0, None])
def test_invalid_top_k_cannot_bypass_mandatory_rag_in_the_wizard(app, monkeypatch, top_k):
    import json
    ui, source, control, messages = app
    original = source.read_bytes()
    factory = cli.RAGGroundingAnalyser
    def invalid_factory(*args, **kwargs):
        analyser = factory(*args, **kwargs)
        analyser.top_k = top_k
        return analyser
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", invalid_factory)
    with pytest.raises(ValueError, match="Mandatory RAG grounding incomplete.*top_k must be a positive integer"):
        ui.create(source)
    workspace = next(ui.root.glob("session-*"))
    assert not (workspace / "initial/c1/validated_requirements.json").exists()
    assert not (workspace / "registry.json").exists()
    assert json.loads((workspace / "rag_failure.json").read_text())["status"] == "incomplete"
    assert not any(m.startswith("[COMPLETED] RAG grounding") for m in messages)
    assert all(i.retriever._embedder is None and i.retriever._indexed_chunks is None
               for i in control["instances"])
    assert source.read_bytes() == original
