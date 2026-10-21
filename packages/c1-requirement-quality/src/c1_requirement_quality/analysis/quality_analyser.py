"""Deterministic lexical quality checks for requirement text.

These rules report observable wording signals only. An empty result means that
no implemented rule matched; it does not establish that the requirement is
defect-free.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    """One independent lexical detector."""

    defect_type: str
    patterns: tuple[re.Pattern[str], ...]
    explanation: str


def _patterns(*expressions: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(expression, re.IGNORECASE) for expression in expressions)


def _structural_text(text: str) -> str:
    # Quoted UI messages are data, rather than additional obligations.
    return re.sub(r'"[^"\n]*"|(?<!\w)\'[^\'\n]*\'(?!\w)',
                  lambda m: " " * len(m.group()), text)


def has_responsible_subject(text: str) -> bool:
    """Require a stated subject before the modal, including passive subjects.

    This is a narrow wording check, not grammatical parsing or actor inference.
    A modal-free fragment is left to the existing obligation/readiness check.
    """
    text = _structural_text(text)
    modal = re.search(r"\b(?:shall|must|should|may|might|could|can|will)\b", text, re.I)
    if modal is None:
        return True
    prefix = re.split(r"[,;:.!?]\s*", text[:modal.start()])[-1].strip()
    if re.fullmatch(r"(?:within|after|before|in|at)\s+\d+\s+(?:seconds?|minutes?|hours?|days?)", prefix, re.I):
        return False
    # A preceding condition alone does not supply the subject of the obligation.
    if re.match(r"^(?:if|when|unless|while|after|before|once|until)\b", prefix, re.I):
        return bool(re.search(r"\b(?:the|a|an)\s+[\w-]+\s*$", prefix, re.I))
    return bool(re.fullmatch(r"[^\W\d_][\w'’ ()/-]*", prefix)) and prefix.lower() not in {"then", "there", "and", "but", "or"}


def has_independent_obligations(text: str) -> bool:
    """Flag repeated explicit obligations separated by a clause boundary.

    Coordinated actions/objects under one modal and subordinate conditions are
    deliberately left intact. No requirements or source mappings are invented.
    """
    text = _structural_text(text)
    first = re.search(r"\b(?:shall|must)\b", text, re.I)
    return bool(first and re.search(
        r"(?:[.;]\s*|\b(?:and|but)\s+)(?:[A-Za-z][\w'-]*\s+){1,8}(?:shall|must)\b",
        text[first.end():], re.I))


RULES: tuple[Rule, ...] = (
    Rule(
        "vague",
        _patterns(
            r"\bsuitable\s+\w+(?:\s+\w+)?",
            r"\bappropriate\b",
            r"\breasonable\b",
            r"\beasy\b",
            r"\buser[- ]friendly\b",
            r"\bquickly\b",
        ),
        "The wording uses a subjective or underspecified qualifier.",
    ),
    Rule(
        "ambiguous",
        _patterns(
            r"\band/or\b",
            r"\beither\b[^.;,]*?\bor\b",
            r"\b(?:may|might|could)\b",
            r"\bas needed\b",
        ),
        "The wording permits multiple interpretations or leaves the choice open.",
    ),
    Rule(
        "incomplete",
        _patterns(
            r"\b(?:TBD|TBC)\b",
            r"\bto be (?:determined|defined|decided)\b",
            r"\[(?:[^\]])+\]",
        ),
        "The wording contains an explicit placeholder or unresolved decision.",
    ),
    Rule(
        "non_measurable",
        _patterns(
            r"\bquickly\b",
            r"\bpromptly\b",
            r"\befficiently\b",
            r"\bhigh[- ]performance\b",
            r"\bwithin a reasonable time\b",
        ),
        "The wording states a qualitative target without a measurable threshold.",
    ),
    Rule(
        "non_verifiable",
        _patterns(
            r"\bsecure\b",
            r"\breliable\b",
            r"\brobust\b",
            r"\bscalable\b",
            r"\bintuitive\b",
            r"\buser[- ]friendly\b",
        ),
        "The wording states a quality attribute without an objective verification criterion.",
    ),
)

QUANTITATIVE_RELIABILITY_PATTERN = re.compile(
    r"\b(?:\d+(?:\.\d+)?\s*%\s+(?:monthly\s+)?availability|"
    r"(?:availability|reliability)\s+(?:of\s+at least|of|at least|>=)\s*"
    r"\d+(?:\.\d+)?\s*%)",
    re.IGNORECASE,
)


def _findings_for_rule(text: str, rule: Rule) -> Iterable[dict[str, str]]:
    for pattern in rule.patterns:
        for match in pattern.finditer(text):
            yield {
                "type": rule.defect_type,
                "detector": "rule",
                "evidence_span": match.group(0),
                "explanation": rule.explanation,
            }


def _is_contextually_supported(text: str, finding: dict[str, str]) -> bool:
    return (
        finding["type"] == "non_verifiable"
        and finding["evidence_span"].lower() == "reliable"
        and QUANTITATIVE_RELIABILITY_PATTERN.search(text) is not None
    )


def analyse_requirement(text: str) -> list[dict[str, str]]:
    """Return deterministic, contract-shaped findings for one requirement."""
    if not text.strip():
        raise ValueError("Requirement text must not be empty")

    findings: list[dict[str, str]] = []
    if not has_responsible_subject(text):
        findings.append({"type": "incomplete", "detector": "rule", "evidence_span": text,
                         "explanation": "Missing responsible subject before the obligation. Confirm who or what is required to act; do not infer an actor."})
    if has_independent_obligations(text):
        findings.append({"type": "incomplete", "detector": "rule", "evidence_span": text,
                         "explanation": "Clearly independent obligations need atomicity review. Clarify a single obligation or re-import separately numbered source requirements; the existing ID and source remain unchanged."})
    for rule in RULES:
        findings.extend(
            finding
            for finding in _findings_for_rule(text, rule)
            if not _is_contextually_supported(text, finding)
        )
    return findings


def analyse_requirements(
    texts: Iterable[str],
) -> list[list[dict[str, str]]]:
    """Analyse each requirement independently, preserving input order."""
    return [analyse_requirement(text) for text in texts]
