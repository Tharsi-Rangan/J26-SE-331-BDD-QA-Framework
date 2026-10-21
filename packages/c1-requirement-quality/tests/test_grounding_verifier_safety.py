"""Grounding safety regressions use literal evidence and no model weights."""
from types import SimpleNamespace
import hashlib

import pytest

from c1_requirement_quality.analysis.consistency_analyser import analyse_consistency
from c1_requirement_quality.rag.fact_extractor import extract_facts
from c1_requirement_quality.rag.verifier import FactVerifier, VerificationOutcome, evidence_applicability


class NLI:
    """Deliberately confident test double; never loads a model."""
    def __init__(self, label):
        self.label = label

    def classify(self, *args):
        return self.label


def verify(claim, source, nli=None):
    fact = extract_facts(claim, use_spacy=False)[0]
    return FactVerifier(nli).verify(fact, [SimpleNamespace(chunk_id="source", text=source)])


def test_account_identifier_punctuation_cannot_supply_false_support():
    result = verify("The system shall use account A-1.", "The system shall use account A1.")
    assert result.outcome is VerificationOutcome.INCONCLUSIVE
    assert not result.evidence_ids


def test_different_numeric_values_under_negation_are_not_a_contradiction():
    result = verify("The user shall be at least 18 years old.",
                    "The user shall not be at least 65 years old.")
    assert result.outcome is VerificationOutcome.INCONCLUSIVE
    assert not result.evidence_ids


@pytest.mark.parametrize("left,right", [
    ("A-1", "A1"), ("A-1", "A/1"), ("A_1", "A-1"), ("A--1", "A-1"),
    ("A.1", "A1"), ("1-A", "1A"), ("group.alpha", "group-alpha"),
    ("group_alpha", "group alpha"), ("service/path", "service path"),
    (r"service\path", "service/path"), ("account:user", "account user"),
    ("name@domain", "name domain"), ("model-1.2", "model-12"),
    ("account#1", "account1"), ("A+1", "A1"),
    ("A\u20131", "A\u20141"), ("X$1", "X/1"), ("X'1", "X1"),
])
@pytest.mark.parametrize("label", ["entailment", "contradiction"])
def test_different_identifier_structures_abstain_even_with_nli(left, right, label):
    claim = f"The system shall notify account {left}."
    source = f"The system shall notify account {right}."
    fact = extract_facts(claim, use_spacy=False)[0]
    assert evidence_applicability(fact, source) == "UNCERTAIN"
    result = verify(claim, source, NLI(label))
    assert result.outcome is VerificationOutcome.INCONCLUSIVE
    assert not result.evidence_ids


@pytest.mark.parametrize("source", [
    "The system shall retain audit logs",
    "The system shall retain (audit) logs.",
    "The system shall retain audit logs,",
    "The system shall retain audit, logs.",
    "The system shall retain audit: logs.",
])
def test_ordinary_prose_punctuation_does_not_prevent_exact_support(source):
    assert verify("The system shall retain audit logs.", source).outcome is VerificationOutcome.SUPPORTED


@pytest.mark.parametrize("prefix", ["LIB-001", "FR-01", "NFR-01", "REQ-01", "REQ-EX-003"])
@pytest.mark.parametrize("table", [False, True])
def test_source_label_views_keep_identifier_quotes_offsets_and_hashes(prefix, table):
    claim = "The system shall notify account A-1."
    quote = prefix + ": " + claim
    source = (f"| ID | Statement |\n| --- | --- |\n| {prefix} | {claim} |" if table else quote)
    before = hashlib.sha256(source.encode()).hexdigest()
    result = verify(claim, source)
    assert result.outcome is VerificationOutcome.SUPPORTED
    assert result.evidence_ids == ("source",)
    for evidence in result.evidence_assessments:
        assert source[evidence["start_offset"]:evidence["end_offset"]] == evidence["source_quote"]
    assert hashlib.sha256(source.encode()).hexdigest() == before


@pytest.mark.parametrize("text", [
    "The system shall use account A-1.",
    "The user shall be at least 18 years old.",
    "The system shall allow at most 3 attempts when the account is active.",
    "The system shall allow between 3 and 5 attempts.",
])
@pytest.mark.parametrize("reverse", [False, True])
def test_exact_modal_negation_remains_a_contradiction(text, reverse):
    pair = [text, text.replace("shall ", "shall not ")]
    result = verify(*(pair[::-1] if reverse else pair), nli=NLI("entailment"))
    assert result.outcome is VerificationOutcome.CONTRADICTED
    assert result.method == "symbolic"


@pytest.mark.parametrize("claim,source", [
    ("The user shall be at least 18 years old.", "The user shall not be at least 65 years old."),
    ("The user shall be at most 18 years old.", "The user shall not be at least 18 years old."),
    ("The user shall not be at most 18 years old.", "The user shall not be at most 65 years old."),
    ("The system shall allow at most 3 attempts.", "The system shall not allow at least 5 attempts."),
    ("The system shall allow at most 3 attempts.", "The system shall not allow at most 3 seconds."),
    ("The system shall retain logs when the account is active.", "The system shall retain logs when the account is not active."),
    ("The system shall retain logs when no user is active.", "The system shall retain logs when a user is active."),
])
@pytest.mark.parametrize("reverse", [False, True])
def test_unmatched_negated_propositions_abstain_in_both_orders(claim, source, reverse):
    pair = [claim, source]
    result = verify(*(pair[::-1] if reverse else pair), nli=NLI("contradiction"))
    assert result.outcome is VerificationOutcome.INCONCLUSIVE
    assert not result.evidence_ids


@pytest.mark.parametrize("left,right,expected", [
    ("at most 5", "at most 3", VerificationOutcome.SUPPORTED),
    ("at most 3", "at most 5", VerificationOutcome.INCONCLUSIVE),
    ("at most 3", "at least 5", VerificationOutcome.CONTRADICTED),
    ("at most 3", "less than 3", VerificationOutcome.SUPPORTED),
    ("at most 3", "greater than 3", VerificationOutcome.CONTRADICTED),
])
def test_single_positive_bounds_retain_existing_interval_reasoning(left, right, expected):
    result = verify(f"The system shall allow {left} attempts.", f"The system shall allow {right} attempts.")
    assert result.outcome is expected


@pytest.mark.parametrize("left,right", [
    ("at most 5 attempts and at least 2 seconds", "at most 3 attempts and at least 2 seconds"),
    ("at most 5 attempts or 8 attempts", "at most 3 attempts or 8 attempts"),
    ("at most 5 attempts when account 1 is active", "at most 3 attempts when account 2 is active"),
    ("at most 5 attempts when the counter is 2 or 3", "at most 3 attempts when the counter is 2 or 3"),
    ("at most 5-8 attempts", "at most 3-8 attempts"),
    ("at most 5/8 attempts", "at most 3/8 attempts"),
    ("at most 5e2 attempts", "at most 3e2 attempts"),
    ("at most 5.2.8 attempts", "at most 3.2.8 attempts"),
    ("between 5 and 3 attempts", "between 5 and 2 attempts"),
    ("at most 5 attempts for account 1-A", "at most 3 attempts for account 1A"),
    ("at most 5 failed attempts", "at most 3 unsuccessful attempts"),
    ("at most 5 failed attempts", "at most 3 attempts"),
])
def test_unsupported_numeric_compounds_and_scopes_cannot_supply_partial_proof(left, right):
    result = verify(f"The system shall allow {left}.", f"The system shall allow {right}.", NLI("entailment"))
    assert result.outcome is VerificationOutcome.INCONCLUSIVE
    assert not result.evidence_ids


@pytest.mark.parametrize("reverse", [False, True])
def test_numeric_fallback_does_not_expand_to_select_one_part_of_a_passage(reverse):
    rows = ["The system shall allow at most 3 attempts.", "The system shall allow at least 8 attempts."]
    source = " ".join(rows[::-1] if reverse else rows)
    assert verify("The system shall allow at most 5 attempts.", source).outcome is VerificationOutcome.INCONCLUSIVE


def test_matching_numeric_qualifiers_and_ranges_keep_supported_reasoning():
    assert verify("The system shall allow at most 5 failed attempts.",
                  "The system shall allow at most 3 failed attempts.").outcome is VerificationOutcome.SUPPORTED
    assert verify("The system shall allow between 1 and 5 attempts.",
                  "The system shall allow between 2 and 4 attempts.").outcome is VerificationOutcome.SUPPORTED
    assert verify("The system shall allow at most 5 attempts.",
                  "The system shall allow BETWEEN 2 AND 4 attempts.").outcome is VerificationOutcome.SUPPORTED


def test_stage_b_policy_definitions_and_overlapping_bounds_are_unchanged():
    def pair(left, right):
        return analyse_consistency([{"requirement_id": "LIB-007", "text": left},
                                    {"requirement_id": "LIB-008", "text": right}])["pairs"][0]
    loan = "A student shall be allowed to borrow a maximum of {} books at a time."
    assert pair(loan.format("three"), loan.format("five"))["conflict_kind"] == "policy_definition_disagreement"
    assert pair("The system shall allow at most three attempts.",
                "The system shall allow at most 5 attempts.")["classification"] == "consistent"
