"""Dense vector retrieval engine for SRS evidence chunks."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Sequence

from c1_requirement_quality.rag.embedding_validation import (
    EmbeddingValidationError, validate_embeddings, validate_vector,
)
from c1_requirement_quality.rag.indexer import SRSChunk, SRSIndexer
from c1_requirement_quality.rag.model_loading import RAGModelLoadError
from c1_requirement_quality.model_paths import get_minilm_cache_dir

DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


@dataclass(frozen=True)
class RetrievalResult:
    """Candidate evidence chunk retrieved by dense semantic similarity search.

    Note: Similarity scores identify candidate evidence for downstream verification.
    High similarity indicates topical relevance only and does NOT establish factual support.
    """

    chunk_id: str
    text: str
    section: str | None
    similarity: float
    start_line: int
    end_line: int

    def to_dict(self) -> dict[str, object]:
        """Export retrieval result to a contract-compatible evidence item dictionary."""
        res: dict[str, object] = {
            "chunk_id": self.chunk_id,
            "text": self.text,
            "similarity": self.similarity,
        }
        if self.section is not None:
            res["section"] = self.section
        return res


def validate_top_k(top_k: object) -> None:
    """Require a concrete positive integer without coercion or bool-as-int."""
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k <= 0:
        raise ValueError("top_k must be a positive integer")


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute the existing [0, 1] cosine score without overflow/underflow.

    Scale each valid vector by its largest magnitude before taking products.
    This preserves direction even for subnormal or near-float-limit inputs.
    Check arithmetic before clamping: a NaN must never become a score of 1.
    """
    a = validate_vector(vec_a, context="Cosine first vector")
    b = validate_vector(vec_b, context="Cosine second vector", dimensions=len(a))
    scale_a, scale_b = max(map(abs, a)), max(map(abs, b))
    a = tuple(value / scale_a for value in a)
    b = tuple(value / scale_b for value in b)
    dot = math.fsum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(math.fsum(x * x for x in a))
    norm_b = math.sqrt(math.fsum(y * y for y in b))
    if not all(math.isfinite(value) for value in (dot, norm_a, norm_b)):
        raise EmbeddingValidationError("Cosine calculation produced a non-finite dot product or norm")
    similarity = (dot / norm_a) / norm_b
    if not math.isfinite(similarity):
        raise EmbeddingValidationError("Cosine calculation produced a non-finite similarity")
    return max(0.0, min(1.0, similarity))


# Backward-compatibility alias
_cosine_similarity = cosine_similarity


class SentenceTransformersEmbedder:
    """Lazy-loaded wrapper for local sentence-transformers embedding models."""

    def __init__(self, model_name: str = DEFAULT_MODEL_NAME) -> None:
        self.model_name = model_name
        self._model: Any | None = None

    @property
    def loaded_model_name(self) -> str | None:
        """Return the model ID only after local model weights were loaded."""
        return self.model_name if self._model is not None else None

    def _load_model(self) -> Any:
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as err:
                raise RAGModelLoadError("embedding", self.model_name, err) from err
            # RAG is local-only: never fetch weights during a run.
            try:
                self._model = SentenceTransformer(
                    str(get_minilm_cache_dir()) if self.model_name == DEFAULT_MODEL_NAME else self.model_name,
                    local_files_only=True, device="cpu"
                )
            except Exception as err:
                raise RAGModelLoadError("embedding", self.model_name, err) from err
        return self._model

    def encode(self, texts: list[str], *, batch_size: int = 8) -> list[list[float]]:
        """Encode a list of text strings into dense vector embeddings."""
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size <= 0:
            raise ValueError("batch_size must be a positive integer")
        if not texts:
            return []
        model = self._load_model()
        embeddings = model.encode(texts, convert_to_numpy=True, batch_size=batch_size)
        # The built-in model returns a NumPy array; preserve raw coordinate
        # types until validation so bool/string output cannot be laundered.
        if callable(getattr(embeddings, "tolist", None)):
            embeddings = embeddings.tolist()
        try:
            return [list(vector) for vector in validate_embeddings(
                embeddings, count=len(texts), context="Model output")]
        except EmbeddingValidationError:
            self._model = None
            raise

    def encode_with_diagnostics(self, texts: list[str], *, batch_size: int = 8) -> dict[str, Any]:
        """Encode bounded batches and report tokenizer truncation when measurable.

        Counts include special tokens. Unknown metadata is explicit, never a
        claim that the complete text was embedded. No alternative model is loaded.
        """
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size <= 0:
            raise ValueError("batch_size must be a positive integer")
        if any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("texts must contain non-empty strings")
        vectors, diagnostics = [], []
        for offset in range(0, len(texts), batch_size):
            batch = texts[offset:offset + batch_size]
            vectors.extend(self.encode(batch, batch_size=batch_size))
            model = self._model
            limit = getattr(model, "max_seq_length", None)
            limit = limit if isinstance(limit, int) and not isinstance(limit, bool) and limit > 0 else None
            tokenizer = getattr(model, "tokenizer", None)
            for text in batch:
                count = None
                encode = getattr(tokenizer, "encode", None)
                if callable(encode):
                    try:
                        ids = encode(text, add_special_tokens=True, truncation=False)
                    except (NotImplementedError, TypeError):
                        ids = None
                    if isinstance(ids, list) and all(isinstance(i, int) for i in ids):
                        count = len(ids)
                diagnostics.append({"input_tokens": count, "token_limit": limit,
                                    "truncated": count > limit if count is not None and limit is not None else None})
        return {"embeddings": vectors, "diagnostics": diagnostics}


class DenseRetriever:
    """Dense vector retriever over SRSIndexer chunks.

    Retrieval finds candidate evidence chunks based on semantic similarity.
    Fact verification (entailment/contradiction) is handled separately in downstream tasks.
    """

    def __init__(
        self,
        chunks: list[SRSChunk],
        embedder: Any | None = None,
        model_name: str = DEFAULT_MODEL_NAME,
    ) -> None:
        if not isinstance(chunks, list):
            raise TypeError("chunks must be a list of SRSChunk objects")
        self.chunks = chunks
        self.model_name = model_name
        self._embedder = embedder
        self._indexed_chunks: list[SRSChunk] | None = None
        self._embedding_error: str | None = None

    def release(self) -> None:
        """Drop built-in model and vectors, retaining any terminal validation error."""
        if isinstance(self._embedder, SentenceTransformersEmbedder):
            self._embedder._model = None
        self._embedder = None
        self._indexed_chunks = None

    @property
    def loaded_model_name(self) -> str | None:
        """Model ID for a loaded built-in embedder; injected fakes are omitted."""
        if isinstance(self._embedder, SentenceTransformersEmbedder):
            return self._embedder.loaded_model_name
        return None

    @classmethod
    def from_srs_text(
        cls,
        srs_text: str,
        embedder: Any | None = None,
        model_name: str = DEFAULT_MODEL_NAME,
    ) -> DenseRetriever:
        """Construct a retriever directly from raw Markdown SRS text."""
        chunks = SRSIndexer(srs_text).chunk_document()
        return cls(chunks=chunks, embedder=embedder, model_name=model_name)

    def _get_embedder(self) -> Any:
        if self._embedder is None:
            self._embedder = SentenceTransformersEmbedder(self.model_name)
        return self._embedder

    def _ensure_indexed(self) -> None:
        if self._indexed_chunks is not None:
            return
        if not self.chunks:
            self._indexed_chunks = []
            return

        embedder = self._get_embedder()
        texts = [chunk.text for chunk in self.chunks]
        embeddings = validate_embeddings(
            embedder.encode(texts), count=len(texts), context="Document")

        indexed: list[SRSChunk] = []
        for chunk, emb in zip(self.chunks, embeddings, strict=True):
            indexed.append(
                SRSChunk(
                    chunk_id=chunk.chunk_id,
                    text=chunk.text,
                    section=chunk.section,
                    start_line=chunk.start_line,
                    end_line=chunk.end_line,
                    embedding=emb,
                )
            )
        self._indexed_chunks = indexed

    def retrieve(self, query: str, top_k: int = 3) -> list[RetrievalResult]:
        """Retrieve top_k most similar SRS chunks for a query string."""
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        validate_top_k(top_k)
        if self._embedding_error is not None:
            raise EmbeddingValidationError(self._embedding_error)

        cleaned_query = query.strip()
        if not cleaned_query or not self.chunks:
            return []

        try:
            return self._retrieve_validated(cleaned_query, top_k)
        except EmbeddingValidationError as error:
            # Never reuse a partial index or retry a failed embedding session.
            # Keep only the safe message, not a traceback holding model objects.
            self._embedding_error = str(error)
            self.release()
            raise

    def _retrieve_validated(self, cleaned_query: str, top_k: int) -> list[RetrievalResult]:
        self._ensure_indexed()
        assert self._indexed_chunks is not None

        embedder = self._get_embedder()
        query_embedding = validate_embeddings(
            embedder.encode([cleaned_query]), count=1, context="Query",
            dimensions=len(self._indexed_chunks[0].embedding),
        )[0]

        scored_chunks: list[tuple[float, SRSChunk]] = []
        for chunk in self._indexed_chunks:
            if chunk.embedding is None:
                raise EmbeddingValidationError("Document index contains a missing embedding")
            sim = _cosine_similarity(query_embedding, chunk.embedding)
            scored_chunks.append((sim, chunk))

        # Python's stable sort preserves original chunk order for exact ties.
        # Round only after ranking and selection, at the existing public boundary.
        scored_chunks.sort(key=lambda item: -item[0])
        return [RetrievalResult(
            chunk_id=chunk.chunk_id,
            text=chunk.text,
            section=chunk.section,
            similarity=round(sim, 4),
            start_line=chunk.start_line,
            end_line=chunk.end_line,
        ) for sim, chunk in scored_chunks[:top_k]]
