"""Interrupted synthetic proposals retain provenance, never approval authority."""
import copy
import socket

import pytest

from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.refinement import stable_candidate_id
from c1_requirement_quality.workflow_persistence import current_answer_actions
from test_candidate_validation import context
from test_grounded_review_intents import review

_SYSTEM_CONNECT = socket.socket.connect
_HUMAN_REQUIREMENT = (
    "The system shall display catalogue search results quickly.",
    ["The system shall display catalogue search results quickly."],
)
_CANDIDATE = "The system shall display catalogue search results within 2 seconds."


def answer_quickly(session, rid):
    session.generate_review_questions([rid])
    qid = next(iter(session.review_read()[3]["requirements"][rid]["questions"]))
    session.review_action({"requirement_id": rid, "clarification_answers": [{
        "question_id": qid, "answer": "within 2 seconds", "replaces_span": "quickly"}]},
        "synthetic-stakeholder", True)
    return copy.deepcopy(current_answer_actions(session.review_read()[3])[0]["clarification_answers"])


@pytest.mark.parametrize("review", [_HUMAN_REQUIREMENT], indirect=True)
@pytest.mark.parametrize("failure", ["preflight", "journal", "interrupt", "inference", "legacy-slot"])
def test_interrupted_unselected_proposal_survives_restart_and_explicit_retry(review, monkeypatch, failure):
    from c1_requirement_quality.rag import candidate_validation
    from c1_requirement_quality.wizard import Wizard
    session, rid, _, control, factory = review
    answers = answer_quickly(session, rid)
    original, source = session.current.read_bytes(), session.source.read_bytes()
    cid = stable_candidate_id(rid, _CANDIDATE)
    append = DemoSession._append
    validate = candidate_validation.validate_candidate_run
    if failure in {"preflight", "legacy-slot"}:
        control["provenance_error"] = True
        if failure == "legacy-slot":
            with pytest.raises(FileNotFoundError):
                session.validate_candidate_evidence(rid, _CANDIDATE)
            control.pop("provenance_error")
    elif failure == "journal":
        def interrupted_append(self, kind, **kwargs):
            if kind == "candidate_evidence_registered":
                raise RuntimeError("synthetic registration interruption")
            return append(self, kind, **kwargs)
        monkeypatch.setattr(DemoSession, "_append", interrupted_append)
    elif failure == "interrupt":
        def interrupted(*args, **kwargs):
            raise KeyboardInterrupt("synthetic worker interruption")
        monkeypatch.setattr(candidate_validation, "validate_candidate_run", interrupted)
    else:
        control["outer_error"] = True
    if failure == "inference":
        assert not session.generate_review_candidates([rid])["requirements"][0]["ranked_candidates"]
    else:
        with pytest.raises((FileNotFoundError, FileExistsError, RuntimeError, KeyboardInterrupt)):
            session.generate_review_candidates([rid])
    retained = {p: p.read_bytes() for p in (session.workspace / "candidate_evidence").rglob("*") if p.is_file()}
    control.pop("provenance_error", None)
    control.pop("outer_error", None)
    monkeypatch.setattr(DemoSession, "_append", append)
    monkeypatch.setattr(candidate_validation, "validate_candidate_run", validate)
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    record = reopened.review_read()[3]["requirements"][rid]
    candidate = record["candidates"][cid]
    assert candidate["status"] == "PROPOSED" and record["selected_candidate_id"] is None
    assert candidate["proposal"]["source_evidence"]["items"] == answers
    status = reopened.candidate_validation_status(rid, cid)
    assert status["state"] == ("INCOMPLETE" if failure == "inference" else "UNVALIDATED")
    assert status["reason"]
    if failure == "preflight":
        assert "missing local checkpoint" in status["reason"]
    with pytest.raises(ValueError, match="Select"):
        reopened.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    before = control.get("analyses", 0)
    reopened.validate_candidate_evidence(rid, _CANDIDATE, retry=True)
    assert control["analyses"] > before
    assert reopened.candidate_validation_status(rid, cid)["state"] == "COMPLETED"
    assessment = Wizard(reopened.workspace).candidate_assessment(reopened, rid, candidate)
    assert assessment["evaluation"]["grounding"]["human_clarification_evidence"][0]["answer_id"] == answers[0]["answer_id"]
    assert set(assessment["validation"]["checks"]) >= {"quality", "grounding", "consistency", "bdd_readiness"}
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert reopened.review_read()[3]["requirements"][rid]["selected_candidate_id"] is None
    assert not reopened.approval_intents() and not reopened.read()[0]["requirements"][0]["bdd_ready"]
    assert reopened.current.read_bytes() == original and reopened.source.read_bytes() == source
    assert all(p.read_bytes() == raw for p, raw in retained.items())
    if failure == "preflight":
        reopened.review_action({"requirement_id": rid, "selected_candidate_id": cid}, "synthetic-reviewer", True)
        reopened.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
        reopened.publish_approved("synthetic-reviewer", True)
        assert DemoSession(reopened.workspace, analyser_factory=factory).read()[0]["requirements"][0]["bdd_ready"]


@pytest.mark.parametrize("review", [_HUMAN_REQUIREMENT], indirect=True)
@pytest.mark.parametrize("outcome", ["contradiction", "incomplete"])
def test_retry_cannot_override_independent_validation_failure(review, outcome):
    session, rid, _, control, factory = review
    answer_quickly(session, rid)
    control["provenance_error"] = True
    with pytest.raises(FileNotFoundError):
        session.generate_review_candidates([rid])
    control.pop("provenance_error")
    if outcome == "contradiction":
        control["label"] = "contradiction"
        control["passages"] = ["The system shall not display catalogue search results within 2 seconds."]
    else:
        control["outer_error"] = True
    session.validate_candidate_evidence(rid, _CANDIDATE, retry=True)
    cid = stable_candidate_id(rid, _CANDIDATE)
    status = session.candidate_validation_status(rid, cid)
    assert status["verdict"] == ("CONTRADICTED" if outcome == "contradiction" else "ERROR")
    session.review_action({"requirement_id": rid, "selected_candidate_id": cid}, "synthetic-reviewer", True)
    with pytest.raises(ValueError, match="not eligible"):
        session.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert not reopened.approval_intents() and not reopened.read()[0]["requirements"][0]["bdd_ready"]


@pytest.mark.parametrize("review", [_HUMAN_REQUIREMENT], indirect=True)
@pytest.mark.parametrize("cancel", ["escape", "button"])
def test_textual_unselected_retry_requires_confirmation_and_cancel_preserves_history(review, cancel):
    from textual.widgets import OptionList, Static
    from c1_requirement_quality.tui import C1App, CandidateScreen, Details, ReviewForm, SessionScreen
    from test_tui import choose, run_journey, submit
    session, rid, _, control, factory = review
    answers = answer_quickly(session, rid)
    control["provenance_error"] = True
    cid = stable_candidate_id(rid, _CANDIDATE)
    analyses = control.get("analyses", 0)

    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            owner = app.screen
            await choose(pilot, owner, 3)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, Details)
            assert app.screen.heading == "Candidate validation stopped"
            assert rid in app.screen.content and _CANDIDATE in app.screen.content
            assert "UNVALIDATED" in app.screen.content and "missing local checkpoint" in app.screen.content
            control.pop("provenance_error")
            history = {p: p.read_bytes() for p in (session.workspace / "events").glob("*.json")}
            await pilot.press("escape")
            await choose(pilot, owner, 4)
            assert isinstance(app.screen, CandidateScreen)
            assert app.screen.validation_states[cid] == "UNVALIDATED"
            app.screen.query_one(OptionList).highlighted = 0
            app.screen.query_one(OptionList).focus()
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, Details)
            assert rid in app.screen.content and _CANDIDATE in app.screen.content
            assert "missing local checkpoint" in app.screen.content
            await pilot.press("escape", "escape")
            await pilot.pause()
            assert app.screen is owner
            await choose(pilot, owner, 15)
            assert isinstance(app.screen, ReviewForm)
            if cancel == "escape":
                await pilot.press("escape")
            else:
                app.screen.query_one("#cancel").scroll_visible(animate=False)
                await pilot.wait_for_scheduled_animations()
                assert await pilot.click("#cancel")
            await pilot.pause()
            assert app.screen is owner and control.get("analyses", 0) == analyses
            assert {p: p.read_bytes() for p in (session.workspace / "events").glob("*.json")} == history
            await choose(pilot, owner, 15)
            await submit(app, pilot, {"candidate": cid}, confirm=False)
            assert isinstance(app.screen, ReviewForm)
            assert "confirmation" in str(app.screen.query_one("#form-error", Static).render()).lower()
            assert control.get("analyses", 0) == analyses
            await submit(app, pilot, {"candidate": cid})
            assert isinstance(app.screen, Details)
            assert "COMPLETED" in app.screen.content and answers[0]["answer_id"] in app.screen.content
            assert control["analyses"] > analyses
            fresh = DemoSession(session.workspace, analyser_factory=factory)
            assert fresh.review_read()[3]["requirements"][rid]["selected_candidate_id"] is None
            assert not fresh.approval_intents() and not fresh.read()[0]["requirements"][0]["bdd_ready"]

    run_journey(journey(), connect=_SYSTEM_CONNECT)
