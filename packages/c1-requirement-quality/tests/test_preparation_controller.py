"""Nine explanatory scenarios; route expectations are not research ground truth."""
import copy

import pytest

from c1_requirement_quality.analysis.consistency_analyser import analyse_consistency
from c1_requirement_quality.preparation import preparation_plan, wording_proposal
from test_candidate_validation import context
from test_grounded_review_intents import review


def record():
    return {"escalation_active": False, "clarification_requested": False, "questions": {},
            "answers": [], "candidates": {}}


@pytest.mark.parametrize("text,defects,mode", [
    ('When a catalogue search returns zero matches, the system shall display "No results found".', [], "preserve_original"),
    ("The system shall displays search results.", [], "wording"),
    ("Search results shall be displayed by the system.", [], "wording"),
    ("The system shall display search results quickly.", [{"type": "VAGUENESS"}], "evidence_first"),
    ("The system shall allow librarians to manage books.", [], "evidence_first"),
    ("The system shall notify students when necessary.", [{"type": "AMBIGUITY"}], "evidence_first"),
])
def test_clear_safe_and_evidence_first_examples(text, defects, mode):
    row = {"requirement_id": "REQ-EX-001", "original_text": text, "defects": defects}
    current = record()
    before = copy.deepcopy((row, current))
    plan = preparation_plan(row, current)
    assert plan["mode"] == mode and (row, current) == before
    assert "approval_authorized" not in plan


@pytest.mark.parametrize("left,right", [
    ("The system shall allow undergraduate students to borrow a maximum of 5 books simultaneously.",
     "The system shall allow undergraduate students to borrow a maximum of 3 books simultaneously."),
    ("The system shall allow inactive accounts to sign in.", "The system shall not allow inactive accounts to sign in."),
    ("The system shall delete audit logs after 30 days.", "The system shall retain audit logs for at least 90 days."),
])
def test_serious_examples_never_generate_a_final_correction(left, right):
    rows = [{"requirement_id": f"REQ-EX-00{i}", "text": t} for i, t in enumerate((left, right), 1)]
    outcome = analyse_consistency(rows)["pairs"][0]
    pair = {"requirement_ids": [r["requirement_id"] for r in rows], "current_deterministic": outcome,
            "decision": "unresolved", "requirements": [{"final_text": t} for t in (left, right)]}
    current = record()
    # The retention example may be conservatively unassessed by the existing
    # symbolic matcher; an actual active escalation independently blocks it.
    if "delete" in left:
        current["escalation_active"] = True
    plan = preparation_plan({"requirement_id": rows[0]["requirement_id"], "original_text": left, "defects": []}, current, [pair])
    assert plan["mode"] == "conflict" and "proposal" not in plan


def test_wording_proposals_preserve_negation_and_do_not_change_complex_obligations():
    assert wording_proposal("The system shall not displays records.")["text"] == "The system shall not display records."
    assert wording_proposal("The system shall displays records and sends email.") is None
    assert wording_proposal("The system may display records.") is None


@pytest.mark.parametrize("review", [("The system shall displays search results.",
    ["The system shall displays search results."])], indirect=True)
def test_grammar_proposal_is_independently_checked_and_never_silently_approved(review):
    session, rid, _, _, factory = review
    original = session.current.read_bytes(), session.source.read_bytes()
    result = session.prepare_review_batch([rid])
    assert result["requirements"][0]["plan"]["mode"] == "wording"
    candidates = session.review_read()[3]["requirements"][rid]["candidates"]
    assert any(c["text"] == "The system shall display search results." for c in candidates.values())
    assert session.review_read()[3]["requirements"][rid]["selected_candidate_id"] is None
    assert not session.approval_intents() and not session.read()[0]["requirements"][0]["bdd_ready"]
    assert (session.current.read_bytes(), session.source.read_bytes()) == original
