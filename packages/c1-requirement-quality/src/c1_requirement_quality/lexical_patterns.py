"""Canonical compiled lexical patterns for requirement quality and refinement."""
from __future__ import annotations

import re

# Keep symbolic comparisons distinct in conservative identity checks. Unknown
# operators remain literal tokens; recognizing one never implies numeric proof.
COMPARISON_TOKEN_PATTERN = re.compile(
    r"[<>!=]=?|[≤≥≠]|\d+(?:\.\d+)?|[a-z]+(?:'[a-z]+)?", re.IGNORECASE
)

# RAG comparison views retain contiguous identifier structure (A-1, A1,
# account.name, service/path). Ordinary commas, brackets and terminal stops
# still act as prose punctuation. Ambiguous internal separators stay literal;
# this is not an identifier-equivalence or prose-paraphrasing rule. Keep the
# existing lexical/consistency tokenizer unchanged, including Stage B policy.
RAG_COMPARISON_TOKEN_PATTERN = re.compile(
    r"[a-z0-9]+(?:[-_./:\\@#+'$\u2010-\u2015\u2212]+[a-z0-9]+)+"
    r"|(?=[a-z0-9]*[a-z])(?=[a-z0-9]*\d)[a-z0-9]+"
    r"|" + COMPARISON_TOKEN_PATTERN.pattern, re.IGNORECASE,
)

# Placeholder markers: bracketed tokens like [PLACEHOLDER] and explicit TBD/TBC markers.
PLACEHOLDER_PATTERN: re.Pattern[str] = re.compile(
    r"\[[^\]]+\]|\bTBD\b|\bTBC\b", re.IGNORECASE
)
