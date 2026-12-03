"""Prioritisation adds no consistency proof, waiver, or decision authority."""
import copy

import pytest

from c1_requirement_quality.analysis.consistency_analyser import analyse_consistency
from c1_requirement_quality.consistency_review import review_focus


def pair_for(left, right):
    rows = [{"requirement_id": "REQ-EX-001", "text": left}, {"requirement_id": "REQ-EX-002", "text": right}]
    return {"current_deterministic": analyse_consistency(rows)["pairs"][0], "decision": "unresolved",
            "requirements": [{"final_text": r["text"]} for r in rows]}


def test_borrowing_permission_ceiling_is_a_potential_policy_case_even_with_overlapping_intervals():
    left = "The system shall allow undergraduate students to borrow a maximum of 5 books simultaneously."
    right = left.replace("5", "3")
    pair = pair_for(left, right)
    before = copy.deepcopy(pair)
    priority, label, reason = review_focus(pair)
    assert priority == 1 and label == "Potential policy disagreement"
    assert "authorised policy decision" in reason
    assert pair == before and pair["current_deterministic"]["classification"] == "consistent"


@pytest.mark.parametrize("left,right,priority", [
    ("The system shall retain logs.", "The system shall not retain logs.", 0),
    ("The system shall retain logs.", "The user shall view reports.", 3),
    ("The system shall store at most 5 records.", "The system shall store at most 3 records.", 4),
])
def test_focus_never_clears_or_reclassifies_comparisons(left, right, priority):
    pair = pair_for(left, right)
    before = copy.deepcopy(pair)
    assert review_focus(pair)[0] == priority
    assert pair == before


@pytest.mark.parametrize("left,right,label", [
    ("The system shall allow export when the user is an administrator.",
     "The system shall not allow export when the user is a guest.",
     "Shared obligation, different stated conditions"),
    ("The administrator shall approve account deletion.",
     "The user shall approve account deletion.",
     "Shared obligation, different named actors"),
])
def test_explicit_actor_and_condition_differences_prioritize_review_without_deciding(left, right, label):
    pair = pair_for(left, right)
    before = copy.deepcopy(pair)

    priority, actual_label, reason = review_focus(pair)

    assert priority == 2
    assert actual_label == label
    assert "unverified" in reason
    assert "not a conflict" in reason or "does not classify" in reason
    assert pair == before
    assert pair["current_deterministic"]["classification"] == "unassessed"
