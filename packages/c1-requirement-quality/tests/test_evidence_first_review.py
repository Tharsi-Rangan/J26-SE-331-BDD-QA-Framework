"""Synthetic source fixtures and existing injected local test models only."""
import copy

import pytest

from c1_requirement_quality import cli
from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.validation_lifecycle import answer_type_error, clarification_resolution
from test_candidate_validation import context
from test_grounded_review_intents import review


@pytest.mark.parametrize("value,valid", [("within 2 sections", False), ("2 books", False),
    ("within 2 seconds", True), ("250 milliseconds", True),
    ("The system shall respond within 2 sections.", False),
    ("The system shall respond within 2 seconds.", True)])
def test_response_time_answers_require_time_dimensions(value, valid):
    question = {"text": "What stakeholder-defined criterion should clarify 'quickly' in this requirement?"}
    assert (answer_type_error(question, {"answer": value, "replaces_span": "quickly"}, "") is None) is valid


@pytest.mark.parametrize("answers", [None, "2 seconds", ["2 seconds"]])
def test_malformed_answer_collection_is_rejected_before_recording(review, answers):
    session, rid, _, control, _ = review
    before, analyses = copy.deepcopy(session.events), control["analyses"]
    with pytest.raises(ValueError, match="list of answer objects"):
        session.review_action({"requirement_id": rid, "clarification_answers": answers},
                              "synthetic-stakeholder", True)
    assert session.events == before and control["analyses"] == analyses


@pytest.mark.parametrize("review", [("The system shall display results quickly.",
    ["The system shall display results quickly."])], indirect=True)
def test_bad_duration_rejected_before_journal_or_inference_and_good_answer_persists(review):
    session, rid, _, control, factory = review
    session.generate_review_questions([rid])
    qid = next(iter(session.review_read()[3]["requirements"][rid]["questions"]))
    before, analyses = copy.deepcopy(session.events), control["analyses"]
    with pytest.raises(ValueError, match="duration"):
        session.review_action({"requirement_id": rid, "clarification_answers": [{"question_id": qid,
            "answer": "within 2 sections", "replaces_span": "quickly"}]}, "synthetic-stakeholder", True)
    assert session.events == before and control["analyses"] == analyses
    session.review_action({"requirement_id": rid, "clarification_answers": [{"question_id": qid,
        "answer": "within 2 seconds", "replaces_span": "quickly"}]}, "synthetic-stakeholder", True)
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    record = reopened.review_read()[3]["requirements"][rid]
    assert not clarification_resolution(record, record["original_assessment"]["original_text"], [])["unresolved_questions"]
    assert record["answers"][-1]["actor_id"] == "synthetic-stakeholder"
    assert not reopened.approval_intents() and not reopened.read()[0]["requirements"][0]["bdd_ready"]


@pytest.mark.parametrize("supported", [True, False])
def test_verified_source_fact_precedes_human_question_and_never_grants_approval(context, tmp_path, monkeypatch, supported):
    _, _, _, _, control, factory = context
    original = "The system shall display catalogue search results quickly."
    candidate = "The system shall display catalogue search results within 2 seconds."
    source = tmp_path / "source-first.md"
    source.write_text("# Requirements\n1. " + original + "\n\n# Search evidence\n"
                      + (candidate if supported else "Search response-time targets have not been approved.") + "\n", encoding="utf-8")
    control["passages"] = [original, candidate] if supported else [original]
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    cli.run(source, tmp_path / "run", "RUN-20261021-120000-tri1", registry_path=tmp_path / "registry.json",
            grounding_mode="rag", mandatory_rag=True)
    session = DemoSession.create(tmp_path / "s", artifact=tmp_path / "run/c1/validated_requirements.json", source=source)
    session = DemoSession(session.workspace, analyser_factory=factory)
    rid = session.read()[0]["requirements"][0]["requirement_id"]
    original_bytes = source.read_bytes(), session.current.read_bytes()
    result = session.triage_review_questions(rid)
    record = session.review_read()[3]["requirements"][rid]
    assert result["source_fact_verified"] is supported
    assert bool(record["questions"]) is not supported
    assert not record["answers"] and record["selected_candidate_id"] is None
    assert not session.approval_intents()
    assert (source.read_bytes(), session.current.read_bytes()) == original_bytes
