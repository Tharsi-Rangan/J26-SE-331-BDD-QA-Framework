"""Strict validation at the local embedding boundary; errors contain no source data."""

from __future__ import annotations

from collections.abc import Sequence
import math
from numbers import Real


class EmbeddingValidationError(ValueError):
    """Embedding output cannot safely be used as retrieval evidence."""


def _sequence(value: object, context: str) -> Sequence:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray, memoryview)):
        raise EmbeddingValidationError(f"{context}: expected a sequence container")
    return value


def validate_vector(value: object, *, context: str,
                    dimensions: int | None = None) -> tuple[float, ...]:
    """Copy real, finite, nonzero vectors without coercing strings or booleans."""
    coordinates = _sequence(value, context)
    if not coordinates:
        raise EmbeddingValidationError(f"{context}: vector must not be empty")
    if dimensions is not None and len(coordinates) != dimensions:
        raise EmbeddingValidationError(
            f"{context}: Vector dimensions must match (expected {dimensions}, got {len(coordinates)})")
    vector = []
    for index, coordinate in enumerate(coordinates):
        if isinstance(coordinate, bool) or not isinstance(coordinate, Real):
            raise EmbeddingValidationError(
                f"{context}: coordinate {index} must be a real number, excluding booleans")
        try:
            number = float(coordinate)
        except OverflowError:
            raise EmbeddingValidationError(
                f"{context}: coordinate {index} exceeds the finite float range") from None
        if not math.isfinite(number):
            raise EmbeddingValidationError(f"{context}: coordinate {index} must be finite")
        vector.append(number)
    if not any(vector):
        raise EmbeddingValidationError(f"{context}: vector must have nonzero norm")
    return tuple(vector)


def validate_embeddings(value: object, *, count: int, context: str,
                        dimensions: int | None = None) -> list[tuple[float, ...]]:
    """Require exactly one vector per input and a common positive dimension."""
    rows = _sequence(value, f"{context} embeddings")
    if len(rows) != count:
        raise EmbeddingValidationError(
            f"{context} embeddings: expected {count} vectors, got {len(rows)}")
    vectors = []
    for index, row in enumerate(rows):
        vector = validate_vector(row, context=f"{context} embedding {index}", dimensions=dimensions)
        if dimensions is None:
            dimensions = len(vector)
        vectors.append(vector)
    return vectors
