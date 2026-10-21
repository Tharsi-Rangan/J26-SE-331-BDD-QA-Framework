"""Synthetic human answers propose candidates; existing validation remains authoritative."""
import copy

import pytest

from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.rewrite_generator import DeterministicSubstitutionBackend
from c1_requirement_quality.workflow_persistence import current_answer_actions
from test_candidate_validation import context
from test_grounded_review_intents import review


def saved_answer(span="quickly", value="within 2 seconds", **updates):
    return {"question": "Which criterion should this requirement use?", "answer": value,
            "replaces_span": span, "answer_id": "ANSWER-synthetic", "question_id": "QUESTION-synthetic",
            "requirement_id": "REQ-EX-001", "actor_id": "synthetic-reviewer", "event_id": "EVENT-synthetic",
            "snapshot_id": "SNAPSHOT-synthetic",
            "provenance": {"kind": "human_provided", "source": "initial_rag_review_journal"}, **updates}


@pytest.mark.parametrize("text,span,value,expected", [
    ("The system shall display catalogue search results quickly.", "quickly", "within 2 seconds",
     "The system shall display catalogue search results within 2 seconds."),
    ("The service shall archive audit events periodically.", "periodically", "every 7 days",
     "The service shall archive audit events every 7 days."),
])
def test_generic_persisted_human_span_proposes_exact_candidate(text, span, value, expected):
    answers = [saved_answer(span, value)]
    before = copy.deepcopy(answers)
    candidates = DeterministicSubstitutionBackend().generate(text, [], [], answers)
    assert len(candidates) == 1 and candidates[0]["text"] == expected
    assert candidates[0]["strategy"] == "human_span_substitution"
    evidence = candidates[0]["source_evidence"]
    assert evidence["source"] == "user_supplied" and evidence["human_review_required"]
    assert evidence["items"] == answers == before
    assert "approved" not in candidates[0] and "bdd_ready" not in candidates[0]


@pytest.mark.parametrize("updates", [
    {"answer_id": ""}, {"actor_id": "unknown"},
    {"provenance": {"kind": "untrusted_cloud_proposal"}},
    {"provenance": {"kind": "human_provided", "source": "generation_only_action_json"}},
    {"replaces_span": ""}, {"answer": ""}, {"answer": "within [timeout]"}, {"answer": "quickly"},
])
def test_unpersisted_unresolved_or_unchanged_replacements_abstain(updates):
    text = "The system shall display results quickly."
    assert not DeterministicSubstitutionBackend().generate(text, [], [], [saved_answer(**updates)])
    assert not DeterministicSubstitutionBackend().generate(text, [], [], [
        {"question": "How soon?", "answer": "within 2 seconds", "replaces_span": "quickly", "confirmed": True}])


@pytest.mark.parametrize("text,answers,reason", [
    ("The system shall respond quickly and log quickly.", [saved_answer()], "exactly once"),
    ("The system shall display results.", [saved_answer()], "exactly once"),
    ("The system shall display a catalogue.", [saved_answer("log", "record")], "unambiguously"),
    ("The system shall respond quickly.", [saved_answer(), saved_answer(value="within 9 seconds")], "Conflicting"),
    ("The system shall store large records.",
     [saved_answer("large", "small"), saved_answer("large records", "audit records")], "Overlapping"),
])
def test_ambiguous_or_conflicting_spans_fail_without_guessing(text, answers, reason):
    with pytest.raises(ValueError, match=reason):
        DeterministicSubstitutionBackend().generate(text, [], [], answers)


@pytest.mark.parametrize("review", [(
    "The system shall display catalogue search results quickly.",
    ["The system shall display catalogue search results quickly."],
)], indirect=True)
@pytest.mark.parametrize("outcome", ["supported", "contradicted", "inference-error", "quality-regression"])
def test_saved_answer_reopens_and_uses_independent_candidate_validation(review, outcome):
    session, rid, _, control, factory = review
    original, source = session.current.read_bytes(), session.source.read_bytes()
    session.generate_review_questions([rid])
    qid = next(iter(session.review_read()[3]["requirements"][rid]["questions"]))
    value = "within 2 seconds as needed" if outcome == "quality-regression" else "within 2 seconds"
    action = {"requirement_id": rid, "clarification_answers": [
        {"question_id": qid, "answer": value, "replaces_span": "quickly"}]}
    with pytest.raises(ValueError, match="confirm"):
        session.review_action(action, "synthetic-stakeholder", False)
    assert not session.review_read()[3]["requirements"][rid]["answers"]
    session.review_action(action, "synthetic-stakeholder", True)
    session = DemoSession(session.workspace, analyser_factory=factory)
    record = session.review_read()[3]["requirements"][rid]
    projected = current_answer_actions(session.review_read()[3])[0]["clarification_answers"]
    assert projected[0]["replaces_span"] == "quickly"
    assert projected[0]["answer_id"] == record["answers"][-1]["answer_id"]
    assert projected[0]["actor_id"] == "synthetic-stakeholder"
    expected = f"The system shall display catalogue search results {value}."
    if outcome == "contradicted":
        control["label"] = "contradiction"
        control["passages"] = ["The system shall not display catalogue search results within 2 seconds."]
    elif outcome == "inference-error":
        control["outer_error"] = True
    before = control["analyses"]
    result = session.generate_review_candidates([rid])["requirements"][0]
    assert control["analyses"] > before
    if outcome == "supported":
        assert len(result["ranked_candidates"]) == 1
        candidate = result["ranked_candidates"][0]
        assert candidate["text"] == expected and candidate["is_human_clarified"]
        evidence = candidate["grounding"]["human_clarification_evidence"]
        assert evidence[0]["answer_id"] == projected[0]["answer_id"]
        assert evidence[0]["actor_id"] == "synthetic-stakeholder"
        assert candidate["source_evidence"]["items"][0]["replaces_span"] == "quickly"
        assert set(candidate["validation"]["checks"]) >= {"quality", "grounding", "consistency", "bdd_readiness"}
    else:
        assert not result["ranked_candidates"]
        reason = "quality_regression" if outcome == "quality-regression" else "rag_or_meaning_ineligible"
        assert any(c["text"] == expected and c["rejected_reason"] == reason
                   for c in result["rejected_candidates"])
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert reopened.review_read()[3]["requirements"][rid]["answers"] == record["answers"]
    assert reopened.current.read_bytes() == original and reopened.source.read_bytes() == source
    assert not reopened.approval_intents()
    assert reopened.review_read()[3]["requirements"][rid]["selected_candidate_id"] is None
    assert all(r["human_decision"] == "pending" and not r["bdd_ready"] for r in reopened.read()[0]["requirements"])


@pytest.mark.parametrize("review", [(
    "The system shall display catalogue search results quickly.",
    ["The system shall display catalogue search results quickly."],
)], indirect=True)
@pytest.mark.parametrize("change", ["conflict", "superseded", "reopened"])
def test_only_current_unambiguous_persisted_answers_are_used(review, change):
    session, rid, _, control, factory = review
    session.generate_review_questions([rid])
    qid = next(iter(session.review_read()[3]["requirements"][rid]["questions"]))
    def answer(question_id, value):
        session.review_action({"requirement_id": rid, "clarification_answers": [
            {"question_id": question_id, "answer": value, "replaces_span": "quickly"}]}, "synthetic-stakeholder", True)
    answer(qid, "within 2 seconds")
    if change == "conflict":
        question = "Which verifiable criterion should this requirement use?"
        session.review_action({"requirement_id": rid, "clarification_questions": [question]}, "synthetic-reviewer", True)
        second = next(q for q in session.review_read()[3]["requirements"][rid]["questions"] if q != qid)
        answer(second, "within 9 seconds")
    elif change == "superseded":
        answer(qid, "within 9 seconds")
    else:
        session.review_action({"requirement_id": rid, "workflow_action": "reopen"}, "synthetic-reviewer", True)
    session = DemoSession(session.workspace, analyser_factory=factory)
    actions = current_answer_actions(session.review_read()[3])[0]["clarification_answers"]
    analyses = control["analyses"]
    events = copy.deepcopy(session.events)
    if change == "conflict":
        assert len(actions) == 2
        with pytest.raises(ValueError, match="Conflicting active human answers"):
            session.generate_review_candidates([rid])
        assert session.events == events and control["analyses"] == analyses
    else:
        result = session.generate_review_candidates([rid])["requirements"][0]
        if change == "superseded":
            assert len(actions) == 1 and actions[0]["answer"] == "within 9 seconds"
            assert result["ranked_candidates"][0]["text"] == "The system shall display catalogue search results within 9 seconds."
        else:
            assert not actions and result["blocked"] and not result["ranked_candidates"]
            assert control["analyses"] == analyses
