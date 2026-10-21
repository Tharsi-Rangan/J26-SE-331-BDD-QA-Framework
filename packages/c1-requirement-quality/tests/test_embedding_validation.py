"""Embedding safety with injected vectors only; never load model weights."""
import math
import sys
import weakref

import pytest

from test_candidate_validation import context
from test_grounded_review_intents import review
from c1_requirement_quality.rag.embedding_validation import EmbeddingValidationError
from c1_requirement_quality.rag.rag_grounding_analyser import RAGGroundingAnalyser, analyse_rag_grounding
from c1_requirement_quality.rag.retriever import DenseRetriever, SentenceTransformersEmbedder, cosine_similarity
from c1_requirement_quality.rag.verifier import FactVerifier, LocalNLI


INVALID_VECTORS = [
    pytest.param([math.nan, 1.0], "finite", id="nan"),
    pytest.param([math.inf, 1.0], "finite", id="positive-infinity"),
    pytest.param([-math.inf, 1.0], "finite", id="negative-infinity"),
    pytest.param([], "empty", id="empty"),
    pytest.param([0.0, -0.0], "nonzero norm", id="zero"),
    pytest.param(["private-invalid-coordinate", 1.0], "real number", id="string"),
    pytest.param([True, 1.0], "real number", id="true"),
    pytest.param([False, 1.0], "real number", id="false"),
    pytest.param([None, 1.0], "real number", id="none-coordinate"),
    pytest.param([1j, 1.0], "real number", id="complex"),
    pytest.param([10**400, 1.0], "finite float range", id="overflow-on-conversion"),
    pytest.param(None, "sequence container", id="none-container"),
    pytest.param("private-vector", "sequence container", id="string-container"),
    pytest.param({0: 1.0, 1: 0.0}, "sequence container", id="mapping"),
    pytest.param({1.0, 2.0}, "sequence container", id="set"),
    pytest.param(b"12", "sequence container", id="bytes"),
]


class Responses:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = 0

    def encode(self, texts):
        self.calls += 1
        return next(self.responses)


@pytest.mark.parametrize("vector,message", INVALID_VECTORS)
@pytest.mark.parametrize("side", ["first", "second"])
def test_cosine_rejects_malformed_vectors(vector, message, side):
    a, b = (vector, [1.0, 0.0]) if side == "first" else ([1.0, 0.0], vector)
    with pytest.raises(EmbeddingValidationError, match=message) as error:
        cosine_similarity(a, b)
    assert "private" not in str(error.value)


@pytest.mark.parametrize("vector,message", INVALID_VECTORS)
@pytest.mark.parametrize("phase", ["Document", "Query"])
def test_retriever_rejects_invalid_vectors_and_cannot_be_reused(vector, message, phase):
    response = [vector]
    embedder = Responses(response) if phase == "Document" else Responses([[1.0, 0.0]], response)
    retriever = DenseRetriever.from_srs_text("private source passage", embedder=embedder)
    original = list(retriever.chunks)
    with pytest.raises(EmbeddingValidationError, match=message) as error:
        retriever.retrieve("private query")
    assert phase in str(error.value)
    assert "private" not in str(error.value)
    assert retriever._indexed_chunks is None and retriever._embedder is None
    assert retriever.chunks == original and original[0].embedding is None
    calls = embedder.calls
    with pytest.raises(EmbeddingValidationError, match=message):
        retriever.retrieve("another query")
    assert embedder.calls == calls


@pytest.mark.parametrize("response,message", [
    ([], "expected 2 vectors, got 0"),
    ([[1.0, 0.0]], "expected 2 vectors, got 1"),
    ([[1.0, 0.0]] * 3, "expected 2 vectors, got 3"),
    ([[1.0, 0.0], [1.0]], "dimensions must match"),
    (None, "sequence container"),
    ({"embeddings": [[1.0, 0.0]]}, "sequence container"),
    ("private response", "sequence container"),
    (iter([[1.0, 0.0]]), "sequence container"),
])
def test_document_batch_validation_is_atomic(response, message):
    embedder = Responses(response)
    retriever = DenseRetriever.from_srs_text("first\n\nsecond", embedder=embedder)
    with pytest.raises(EmbeddingValidationError, match=message):
        retriever.retrieve("query")
    assert retriever._indexed_chunks is None and embedder.calls == 1


@pytest.mark.parametrize("response,message", [
    ([], "expected 1 vectors, got 0"),
    ([[1.0, 0.0]] * 2, "expected 1 vectors, got 2"),
    ([[1.0]], "dimensions must match"),
    ([1.0, 0.0], "expected 1 vectors, got 2"),
    (None, "sequence container"),
    ({0: [1.0, 0.0]}, "sequence container"),
])
def test_query_batch_validation_discards_existing_index(response, message):
    embedder = Responses([[1.0, 0.0]], response)
    retriever = DenseRetriever.from_srs_text("source", embedder=embedder)
    with pytest.raises(EmbeddingValidationError, match=message):
        retriever.retrieve("query")
    assert retriever._indexed_chunks is None and embedder.calls == 2


@pytest.mark.parametrize("magnitude", [sys.float_info.max, 1e200, 1.0, 1e-200, 5e-324])
def test_safe_cosine_for_large_small_and_subnormal_finite_vectors(magnitude):
    # The unscaled dot/norm arithmetic overflows or underflows at these extremes.
    assert cosine_similarity([magnitude, magnitude], [magnitude, -magnitude]) == 0.0
    assert cosine_similarity([magnitude, 0.0], [-magnitude, 0.0]) == 0.0
    assert cosine_similarity([magnitude, magnitude], [magnitude, magnitude]) == pytest.approx(1.0)
    assert cosine_similarity([magnitude, 0.0], [magnitude, magnitude]) == pytest.approx(2**-0.5)
    retriever = DenseRetriever.from_srs_text("first\n\nsecond", embedder=Responses(
        [[magnitude, magnitude], [magnitude, -magnitude]], [[magnitude, magnitude]]))
    results = retriever.retrieve("query", top_k=2)
    assert [r.text for r in results] == ["first", "second"]
    assert [r.similarity for r in results] == [1.0, 0.0]


def test_ordinary_cosine_and_rounded_presentation_preserve_full_precision_order():
    assert cosine_similarity([3, 4], [1, 0]) == pytest.approx(0.6)
    retriever = DenseRetriever.from_srs_text("first\n\nsecond\n\nthird", embedder=Responses(
        ((1.0, 0.00002), (1.0, 0.00001), (0.0, 1.0)), ((1.0, 0.0),), ((0.0, 1.0),)))
    first = retriever.retrieve("query", top_k=2)
    assert [(r.text, r.similarity) for r in first] == [("second", 1.0), ("first", 1.0)]
    assert retriever.retrieve("next query", top_k=1)[0].text == "third"
    assert retriever._embedder.calls == 3  # documents encoded once


@pytest.mark.parametrize("stage,computed", [
    ("dot", math.nan), ("dot", math.inf), ("dot", -math.inf),
    ("norm", math.nan), ("norm", math.inf),
])
def test_nonfinite_arithmetic_is_rejected_before_clamping(monkeypatch, computed, stage):
    original = math.fsum
    calls = 0
    def arithmetic(values):
        nonlocal calls
        calls += 1
        return computed if calls == (1 if stage == "dot" else 2) else original(values)
    monkeypatch.setattr(math, "fsum", arithmetic)
    with pytest.raises(EmbeddingValidationError, match="non-finite"):
        cosine_similarity([1.0, 0.0], [1.0, 0.0])


@pytest.mark.parametrize("response", [[[True, 1.0]], [["1", 0]], [[math.nan, 1.0]], []])
def test_builtin_adapter_validates_before_float_coercion_and_releases(response):
    class Array:
        def tolist(self):
            return response
    class Model:
        def encode(self, *args, **kwargs):
            return Array()
    embedder = SentenceTransformersEmbedder()
    embedder._model = Model()
    with pytest.raises(EmbeddingValidationError):
        embedder.encode(["private input"])
    assert embedder._model is None


@pytest.mark.parametrize("phase", ["document", "query"])
def test_analyser_failure_never_reaches_verifier_and_releases_models(phase):
    class Model:
        calls = 0
        def encode(self, texts, **kwargs):
            self.calls += 1
            return [[math.nan, 1.0]] if phase == "document" or self.calls > 1 else [[1.0, 0.0]]
    class Pipeline:
        def __call__(self, *args, **kwargs):
            pytest.fail("Invalid embeddings must not reach NLI")
    embedder, nli = SentenceTransformersEmbedder(), LocalNLI()
    model, pipeline = Model(), Pipeline()
    model.cycle, pipeline.cycle = model, pipeline
    model_ref, pipeline_ref = weakref.ref(model), weakref.ref(pipeline)
    embedder._model, nli._pipeline = model, pipeline
    del model, pipeline
    analyser = RAGGroundingAnalyser("The system shall retain logs.", embedder=embedder,
        verifier=FactVerifier(nli), use_spacy=False)
    result = analyser.analyse("The system shall retain logs. The user shall view reports.")
    assert result["status"] == "unsupported" and result["evidence"] == []
    assert [d["outcome"] for d in result["diagnostics"]] == ["ERROR", "ERROR"]
    assert all(d["component"] == "embedding" and d["retrieved_evidence"] == []
               for d in result["diagnostics"])
    assert embedder._model is None and nli._pipeline is None
    assert model_ref() is None and pipeline_ref() is None
    assert analyser.analyse("The system shall retain logs.")["status"] == "unsupported"


def test_unrelated_programming_error_propagates():
    class Broken:
        def encode(self, texts):
            raise AssertionError("implementation defect")
    analyser = RAGGroundingAnalyser("Source", embedder=Broken(), use_spacy=False)
    with pytest.raises(AssertionError, match="implementation defect"):
        analyser.analyse("The system shall retain logs.")


def test_one_shot_api_always_releases(monkeypatch):
    releases = []
    original = RAGGroundingAnalyser.release
    def release(self):
        releases.append(self)
        return original(self)
    monkeypatch.setattr(RAGGroundingAnalyser, "release", release)
    result = analyse_rag_grounding("The system shall retain logs.", "The system shall retain logs.",
        embedder=Responses([[1.0, 0.0]], [[1.0, 0.0]]), use_spacy=False)
    assert result["status"] == "supported"
    assert len(releases) == 1 and releases[0].retriever._embedder is None


@pytest.mark.parametrize("review", [("The system shall wait for [timeout].",
    ["The system shall wait for [timeout]."])], indirect=True)
@pytest.mark.parametrize("phase,response", [
    ("document", [[math.nan, 1.0]]),
    ("query", []),
    ("query", [[math.inf, 1.0]]),
])
def test_human_answer_and_approval_cannot_override_invalid_mandatory_embeddings(review, phase, response):
    session, rid, _, control, factory = review
    before = {p: p.read_bytes() for p in session.current.parent.rglob("*") if p.is_file()}
    question = next(iter(session.review_read()[3]["requirements"][rid]["questions"].values()))
    session.review_action({"requirement_id": rid, "clarification_answers": [
        {"question_id": question["question_id"], "answer": "2 seconds"}]}, "Reviewer", True)
    candidate = "The system shall wait for 2 seconds."
    session.review_action({"requirement_id": rid, "selected_candidate_text": candidate}, "Reviewer", True)
    control.update(dense=True, **{phase + "_embeddings": response})
    session.validate_candidate_evidence(rid, candidate, analyser_factory=factory)
    with pytest.raises(ValueError, match="not eligible"):
        session.review_action({"requirement_id": rid, "human_decision": "approved"}, "Reviewer", True)
    assert not session.approval_intents()
    with pytest.raises(ValueError, match="No current approved intents"):
        session.publish_approved("Reviewer", True)
    assert not session.read()[0]["requirements"][0]["bdd_ready"]
    assert {p: p.read_bytes() for p in before} == before
