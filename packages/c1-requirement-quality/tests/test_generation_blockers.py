"""Generation diagnostics explain existing gates without changing decisions."""
import copy
import socket

import pytest

from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.rewrite_generator import (
    _workflow_blocker_details, generate_candidate_suggestions,
)
from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
from c1_requirement_quality.tui import generation_text
from test_candidate_validation import context
from test_grounded_review_intents import review
from test_rewrite_generator import _minimal_artifact, _req, TIER_2, TIER_3

_SYSTEM_CONNECT = socket.socket.connect
_QUESTION = "Which stakeholder-defined criterion should clarify this requirement?"
_REASON = "Synthetic stakeholder decision is required about conflicting retention policies."


def block(session, rid, kind):
    if kind in {"unanswered", "both"}:
        session.review_action({"requirement_id": rid, "clarification_questions": [_QUESTION]},
                             "synthetic-reviewer", True)
    if kind == "requested":
        session.review_action({"requirement_id": rid, "workflow_action": "request_clarification"},
                             "synthetic-reviewer", True)
    if kind in {"escalation", "both"}:
        session.review_action({"requirement_id": rid, "workflow_action": "escalate", "reason": _REASON},
                             "synthetic-reviewer", True)


@pytest.mark.parametrize("kind,reason,action", [
    ("unanswered", "workflow_unanswered_clarification", "Answer clarification"),
    ("requested", "workflow_clarification_requested", "Add clarification question manually"),
    ("escalation", "workflow_escalation", "Escalate / resolve escalation"),
    ("both", "workflow_escalation", "Escalate / resolve escalation"),
])
def test_saved_workflow_blockers_report_actual_reason_without_generation(review, kind, reason, action):
    session, rid, _, control, factory = review
    block(session, rid, kind)
    session = DemoSession(session.workspace, analyser_factory=factory)
    state, events = copy.deepcopy(session.review_read()[3]), copy.deepcopy(session.events)
    original, source = session.current.read_bytes(), session.source.read_bytes()
    analyses = control.get("analyses", 0)
    class NeverGenerate:
        def generate(self, *args, **kwargs):
            pytest.fail("Blocked requirements must not call the proposal backend")
    result = session.generate_review_candidates([rid], backend=NeverGenerate())
    row = result["requirements"][0]
    assert row["blocked"] and row["blocked_reason"] == reason
    assert reason not in row["zero_candidates_reason"]
    assert row["recommended_action"] == action
    assert result["metrics"]["blocked_requirements"] == 1
    assert not row["ranked_candidates"] and not row["diagnostic_suggestions"] and not row["rejected_candidates"]
    rendered = generation_text(result)
    assert rid in rendered and "Candidate generation paused" in rendered
    assert "Recommended action: " + action in rendered and reason not in rendered
    if kind in {"unanswered", "both"}:
        assert row["open_questions"] == [_QUESTION] and _QUESTION in rendered
    if kind in {"escalation", "both"}:
        assert _REASON in rendered
    else:
        assert "escalation" not in rendered.lower()
    assert "0 viable" not in rendered
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert reopened.review_read()[3] == state and reopened.events == events
    assert reopened.current.read_bytes() == original and reopened.source.read_bytes() == source
    assert control.get("analyses", 0) == analyses and not reopened.approval_intents()


@pytest.mark.parametrize("blocked,metadata", [(True, False), (True, True), (False, True)])
def test_diagnostic_metadata_cannot_change_blocked_set(review, blocked, metadata):
    session, rid, _, control, _ = review
    data, text, _, _ = session.read()
    calls = []
    class EmptyBackend:
        def generate(self, *args, **kwargs):
            calls.append(True)
            return []
    details = _workflow_blocker_details(data["requirements"][0])
    result = generate_candidate_suggestions(data, text, backend=EmptyBackend(), requirement_ids=[rid],
        workflow_context=VerifiedWorkflowContext(session.current, session.source),
        grounding_context=session.review_grounding_context(),
        workflow_blocked_ids={rid} if blocked else set(),
        workflow_blocker_details={rid: details} if metadata else None)
    row = result["requirements"][0]
    assert row["blocked"] is blocked and bool(calls) is not blocked
    if blocked:
        assert row["blocked_reason"] == "workflow_blocked"
        rendered = generation_text(result)
        assert "View evidence and diagnostics" in rendered and "workflow_blocked" not in rendered


@pytest.mark.parametrize("reason,tier,text,consistency", [
    ("tier2_open_questions", TIER_2, "The system shall wait for [timeout].", "consistent"),
    ("tier3_conflict", TIER_3, "The system shall retain logs.", "conflict"),
])
def test_existing_tier_eligibility_gates_and_readable_messages_are_preserved(verified_legacy, reason, tier, text, consistency):
    req = _req("REQ-EX-001", text, tier=tier, consistency_status=consistency)
    if tier == TIER_3:
        req["consistency"]["conflicts"] = [{"with_requirement_id": "REQ-EX-002", "explanation": _REASON}]
    artifact = _minimal_artifact([req])
    result = generate_candidate_suggestions(artifact, text, workflow_context=verified_legacy(artifact, text))
    row = result["requirements"][0]
    assert row["blocked"] and row["blocked_reason"] == reason and not row["ranked_candidates"]
    rendered = generation_text(result)
    assert reason not in rendered and req["requirement_id"] in rendered
    if tier == TIER_3:
        assert _REASON in rendered and "Review consistency comparisons" in rendered
    else:
        assert "Answer clarification" in rendered and row["open_questions"][0] in rendered


def test_escalation_diagnostics_use_current_reason_or_verified_conflict_without_guessing():
    row = {"requirement_id": "REQ-EX-001", "original_text": "The system shall retain logs.",
           "consistency": {"conflicts": [{"explanation": _REASON}]}}
    record = {"questions": {}, "answers": [], "escalation_active": True}
    assert _REASON in _workflow_blocker_details(row, record)["blocker_explanation"]
    events = [{"requirement_id": row["requirement_id"], "payload": {
        "workflow_action": "escalate", "reason": "Older synthetic reason"}},
        {"requirement_id": row["requirement_id"], "payload": {"workflow_action": "escalate"}}]
    row["consistency"]["conflicts"] = []
    explanation = _workflow_blocker_details(row, record, events)["blocker_explanation"]
    assert "No detailed escalation reason" in explanation and "Older synthetic reason" not in explanation


@pytest.mark.parametrize("kind", ["unanswered", "requested", "escalation"])
def test_textual_generation_dialog_shows_blocker_and_legitimate_next_action(review, kind):
    from c1_requirement_quality.tui import C1App, Details
    from test_tui import choose, run_journey
    session, rid, _, _, factory = review
    block(session, rid, kind)
    before = copy.deepcopy(session.events)
    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(100, 38)) as pilot:
            owner = app.screen
            await choose(pilot, owner, 3)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, Details)
            text = app.screen.content
            assert rid in text and "Candidate generation paused" in text and "workflow_" not in text
            if kind == "unanswered":
                assert _QUESTION in text and "Recommended action: Answer clarification" in text
            elif kind == "escalation":
                assert _REASON in text and "Escalate / resolve escalation" in text
            else:
                assert "Add clarification question manually" in text
            await pilot.press("escape")
            assert app.screen is owner
    run_journey(journey(), connect=_SYSTEM_CONNECT)
    assert DemoSession(session.workspace, analyser_factory=factory).events == before


def test_historical_blocked_report_does_not_display_internal_reason_as_escalation():
    row = {"requirement_id": "REQ-EX-001", "blocked": True,
           "blocked_reason": "workflow_escalation", "open_questions": [_QUESTION]}
    text = generation_text({"requirements": [row]})
    assert "workflow_escalation" not in text and _QUESTION in text
    assert "View evidence and diagnostics" in text
