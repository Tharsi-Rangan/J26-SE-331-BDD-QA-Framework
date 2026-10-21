"""Targeted acceptance of recovery and structural gates; injected offline models."""
import copy
import json
import socket

import pytest

from test_candidate_validation import context
from test_grounded_review_intents import review
from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.analysis.quality_analyser import (
    analyse_requirement, has_responsible_subject, has_independent_obligations,
)
from c1_requirement_quality.analysis.bdd_readiness import evaluate_bdd_readiness
from c1_requirement_quality.rag import candidate_validation as service

_SYSTEM_CONNECT = socket.socket.connect


@pytest.mark.parametrize("text", [
    "Shall encrypt the logs.", "Must notify the administrator.",
    "After 5 seconds, shall inform the user.", "When the user logs in, must display reports.",
    "Within 5 seconds shall encrypt the logs.", "And shall notify the user.",
])
def test_actorless_text_fails_shared_quality_and_readiness(text):
    assert not has_responsible_subject(text)
    assert any(d["type"] == "incomplete" and "subject" in d["explanation"] for d in analyse_requirement(text))
    result = evaluate_bdd_readiness(text, quality_check="pass", grounding_check="pass",
                                   consistency_check="pass", tier="TIER_1_AUTO_REFINE")
    assert "no_identifiable_actor" in [r["criterion"] for r in result["reasons"]]


@pytest.mark.parametrize("text", [
    "Logs shall be encrypted.", "The logs must be retained by the system.",
    "The administrator shall review logs.", "Users must reset passwords.",
    "When requested, the service shall export logs.",
    "The archive service (AS) shall retain logs.", "The user’s device shall receive alerts.",
    "The system shall encrypt and archive logs.",
    'The system shall display "Users shall reset passwords.".',
])
def test_stated_passive_and_active_subjects_are_preserved(text):
    assert has_responsible_subject(text)
    assert not has_independent_obligations(text)


@pytest.mark.parametrize("text", [
    "The system shall save logs and the user shall view reports.",
    "The system shall save logs; the system must send reports.",
    "Logs shall be encrypted. Reports must be archived.",
])
def test_independent_obligations_are_blocked_without_changing_text(text):
    assert has_independent_obligations(text)
    finding = next(d for d in analyse_requirement(text) if "atomicity" in d["explanation"])
    assert finding["evidence_span"] == text
    result = evaluate_bdd_readiness(text, quality_check="pass", grounding_check="pass",
                                   consistency_check="pass", tier="TIER_1_AUTO_REFINE")
    assert "independent_obligations" in [r["criterion"] for r in result["reasons"]]


@pytest.mark.parametrize("text", [
    "The system shall encrypt logs and reports.",
    "The system shall log errors when users must reset passwords.",
    "The system shall encrypt and retain logs.",
])
def test_single_obligations_and_conditions_are_not_split(text):
    assert not has_independent_obligations(text)


def test_incomplete_validation_retries_then_approves_and_publishes(review):
    session, rid, _, control, factory = review
    text = "The system shall retain logs."
    session.review_action({"requirement_id": rid, "selected_candidate_text": text}, "synthetic-reviewer", True)
    control["outer_error"] = True
    session.validate_candidate_evidence(rid, text)
    retained = {p: p.read_bytes() for p in (session.workspace / "candidate_evidence").rglob("*.json")}
    with pytest.raises(ValueError, match="not eligible"):
        session.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    control["outer_error"] = False
    session.validate_candidate_evidence(rid, text)
    assert all(p.read_bytes() == raw for p, raw in retained.items())
    session.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    session.publish_approved("synthetic-reviewer", True)
    assert DemoSession(session.workspace, analyser_factory=factory).read()[0]["requirements"][0]["bdd_ready"]


def test_old_policy_review_reopens_revalidates_and_requires_new_approval(review, monkeypatch):
    session, rid, _, _, factory = review
    current_policy = service.verification_policy
    old = copy.deepcopy(current_policy())
    old["configuration"].pop("quality")
    old["configuration"]["retrieval"] = "dense-srs-chunks-validated-scaled-cosine-v2"
    old["sha256"] = service.sha256(service._canonical(old["configuration"]))
    monkeypatch.setattr(service, "verification_policy", lambda: old)
    text = "The system shall retain logs."
    session.review_action({"requirement_id": rid, "selected_candidate_text": text}, "synthetic-reviewer", True)
    session.validate_candidate_evidence(rid, text)
    session.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    historical = {p: p.read_bytes() for p in session.workspace.rglob("*.json")}
    monkeypatch.setattr(service, "verification_policy", current_policy)
    resumed = DemoSession(session.workspace, analyser_factory=factory)
    assert resumed.historical_review
    assert resumed.review_read()[3]["requirements"][rid]["selected_candidate_id"]
    assert not resumed.approval_intents()[0]["active"]
    assert not resumed.candidate_grounding_context().receipts
    assert all(p.read_bytes() == raw for p, raw in historical.items())


    with pytest.raises(ValueError, match="No current approved intents"):
        resumed.publish_approved("synthetic-reviewer", True)
    with pytest.raises(ValueError, match="receipt required"):
        resumed.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    resumed.validate_candidate_evidence(rid, text, retry=True)
    assert not resumed.approval_intents()[0]["active"]
    resumed.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    assert [i["active"] for i in resumed.approval_intents()] == [False, True]
    resumed.publish_approved("synthetic-reviewer", True)
    assert DemoSession(resumed.workspace, analyser_factory=factory).read()[0]["requirements"][0]["bdd_ready"]
    assert all(p.read_bytes() == raw for p, raw in historical.items())


@pytest.mark.parametrize("failure", ["preflight", "journal"])
def test_explicit_retry_of_unjournalled_attempt_retains_it(review, monkeypatch, failure):
    session, rid, _, control, _ = review
    append = DemoSession._append
    if failure == "preflight":
        control["provenance_error"] = True
    else:
        def interrupted(*args, **kwargs):
            raise RuntimeError("synthetic journal interruption")
        monkeypatch.setattr(DemoSession, "_append", interrupted)
    with pytest.raises((RuntimeError, FileNotFoundError)):
        session.validate_candidate_evidence(rid, "The system shall retain logs.")
    retained = {p: p.read_bytes() for p in (session.workspace / "candidate_evidence").rglob("*") if p.is_file()}
    control.pop("provenance_error", None)
    monkeypatch.setattr(DemoSession, "_append", append)
    assert not session.candidate_grounding_context().receipts
    session.validate_candidate_evidence(rid, "The system shall retain logs.", retry=True)
    assert session.candidate_grounding_context().receipts
    assert all(p.read_bytes() == raw for p, raw in retained.items())


@pytest.mark.parametrize("review", [
    ("Shall encrypt the logs.", ["Shall encrypt the logs."]),
    ("The system shall save logs and the user shall view reports.",
     ["The system shall save logs and the user shall view reports."]),
], indirect=True)
def test_human_approval_cannot_override_structural_blockers(review):
    session, rid, _, _, _ = review
    original = session.read()[0]["requirements"][0]["original_text"]
    source = session.source.read_bytes()
    session.generate_review_questions([rid])
    record = session.review_read()[3]["requirements"][rid]
    assert record["questions"] and not record["answers"]
    session.review_action({"requirement_id": rid, "selected_candidate_text": original}, "synthetic-reviewer", True)
    session.validate_candidate_evidence(rid, original)
    with pytest.raises(ValueError, match="not eligible"):
        session.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    assert session.read()[0]["requirements"][0]["requirement_id"] == rid
    assert not session.read()[0]["requirements"][0]["bdd_ready"]
    assert session.source.read_bytes() == source


def test_textual_retry_action_replaces_error_with_current_evidence(review, monkeypatch):
    import asyncio
    from test_tui import run_journey, choose
    from c1_requirement_quality.tui import C1App, SessionScreen, Details
    session, rid, _, control, factory = review
    text = "The system shall retain logs."
    session.review_action({"requirement_id": rid, "selected_candidate_text": text}, "synthetic-reviewer", True)
    control["outer_error"] = True
    session.validate_candidate_evidence(rid, text)
    control["outer_error"] = False
    async def journey():
        finished = asyncio.Event()
        complete, failed = SessionScreen.completed, SessionScreen.operation_failed
        def completed(screen, *args):
            complete(screen, *args)
            finished.set()
        def failure(screen, *args):
            failed(screen, *args)
            finished.set()
        monkeypatch.setattr(SessionScreen, "completed", completed)
        monkeypatch.setattr(SessionScreen, "operation_failed", failure)
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            await choose(pilot, app.screen, 15)
            await asyncio.wait_for(finished.wait(), timeout=30)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, Details)
            fresh = DemoSession(session.workspace, analyser_factory=factory)
            assert fresh.approval_assessment(rid)["approval_eligible"]
    run_journey(journey(), connect=_SYSTEM_CONNECT)


def test_published_old_policy_has_read_only_history_and_fresh_analysis_recovery(review, monkeypatch, tmp_path):
    from c1_requirement_quality.demo_workflow import inspect_saved_history
    session, rid, _, _, factory = review
    current_policy = service.verification_policy
    old = copy.deepcopy(current_policy())
    old["configuration"].pop("quality")
    old["configuration"]["retrieval"] = "dense-srs-chunks-validated-scaled-cosine-v2"
    old["sha256"] = service.sha256(service._canonical(old["configuration"]))
    monkeypatch.setattr(service, "verification_policy", lambda: old)
    text = "The system shall retain logs."
    session.review_action({"requirement_id": rid, "selected_candidate_text": text}, "synthetic-reviewer", True)
    session.validate_candidate_evidence(rid, text)
    session.review_action({"requirement_id": rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    session.publish_approved("synthetic-reviewer", True)
    retained = {p: p.read_bytes() for p in session.workspace.rglob("*.json")}
    monkeypatch.setattr(service, "verification_policy", current_policy)
    with pytest.raises(ValueError, match="ancestry transition"):
        DemoSession(session.workspace, analyser_factory=factory)
    history = inspect_saved_history(session.workspace)
    assert history["current_policy_authorized"] is False
    assert history["artifact"]["requirements"][0]["final_text"] == text
    fresh = DemoSession.create(tmp_path / "fresh", source=history["source"],
        run_id="RUN-20261021-120000-aaaa", registry=tmp_path / "fresh-registry.json", mandatory_rag=True)
    fresh = DemoSession(fresh.workspace, analyser_factory=factory)
    fresh_rid = fresh.read()[0]["requirements"][0]["requirement_id"]
    assert not fresh.approval_intents()
    fresh.review_action({"requirement_id": fresh_rid, "selected_candidate_text": text}, "synthetic-reviewer", True)
    fresh.validate_candidate_evidence(fresh_rid, text)
    fresh.review_action({"requirement_id": fresh_rid, "human_decision": "approved"}, "synthetic-reviewer", True)
    fresh.publish_approved("synthetic-reviewer", True)
    assert fresh.read()[0]["requirements"][0]["bdd_ready"]
    assert all(p.read_bytes() == raw for p, raw in retained.items())


def test_saved_history_refuses_modified_source_and_journal(review):
    from c1_requirement_quality.demo_workflow import inspect_saved_history
    session, rid, _, _, _ = review
    source = session.source.read_bytes()
    session.source.write_bytes(b"synthetic changed source")
    with pytest.raises(ValueError, match="SRS changed"):
        inspect_saved_history(session.workspace)
    session.source.write_bytes(source)
    session.review_action({"requirement_id": rid, "selected_candidate_text": "The system shall retain logs."}, "synthetic-reviewer", True)
    event = next((session.workspace / "events").glob("*.json"))
    data = json.loads(event.read_bytes())
    data["reviewer"] = "changed actor"
    event.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="journal chain"):
        inspect_saved_history(session.workspace)


def test_textual_import_through_clarification_publication_and_c2_export(context, tmp_path, monkeypatch):
    import asyncio
    from textual.widgets import Input
    from test_initial_rag import Classifier
    from test_tui import run_journey, choose, submit
    from c1_requirement_quality import cli
    from c1_requirement_quality.contract import validate_contract_artifact
    from c1_requirement_quality.tui import C1App, AnalysisScreen, SessionScreen, Details, ReviewForm
    _, _, _, _, control, factory = context
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    original_text = "The system shall wait for [timeout]."
    control["passages"] = [original_text]
    source = tmp_path / "import.md"
    source.write_text("# Requirements\n1. " + original_text + "\n")
    original_bytes = source.read_bytes()
    destination = tmp_path / "export"
    async def journey():
        finished = asyncio.Event()
        ready, failed = AnalysisScreen.ready, AnalysisScreen.failed
        def success(screen, *args):
            ready(screen, *args)
            finished.set()
        def failure(screen, *args):
            failed(screen, *args)
            finished.set()
        monkeypatch.setattr(AnalysisScreen, "ready", success)
        monkeypatch.setattr(AnalysisScreen, "failed", failure)
        app = C1App(root=tmp_path.parent / "j", classifier=Classifier(), analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            await pilot.press("enter")
            app.screen.query_one(Input).value = str(source)
            assert await pilot.click("#preview")
            assert await pilot.click("#analyse")
            await asyncio.wait_for(finished.wait(), timeout=30)
            await app.workers.wait_for_complete()
            assert all(state == "completed" for state in app.screen.states.values())
            assert await pilot.click("#open-review")
            await pilot.pause()
            screen = app.screen
            assert isinstance(screen, SessionScreen)
            rid = screen.rid
            question = next(iter(screen.state["requirements"][rid]["questions"]))
            await choose(pilot, screen, 2)
            await submit(app, pilot, {"question": question, "answer": "2 seconds", "span": "[timeout]", "reviewer": "synthetic-reviewer"})
            await choose(pilot, screen, 3)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, Details)
            await pilot.press("escape")
            await choose(pilot, screen, 4)
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.pause()
            await submit(app, pilot, {"action": "select", "reviewer": "synthetic-reviewer"})
            await choose(pilot, screen, 7)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, ReviewForm)
            await submit(app, pilot, {"reviewer": "synthetic-reviewer"})
            assert screen.session.approval_intents()[-1]["active"]
            await choose(pilot, screen, 10)
            await submit(app, pilot, {"reviewer": "synthetic-reviewer"})
            assert screen.session.read()[0]["requirements"][0]["bdd_ready"]
            await choose(pilot, screen, 11)
            await submit(app, pilot, {"destination": str(destination), "format": "all"})
            assert isinstance(app.screen, Details)
    run_journey(journey(), connect=_SYSTEM_CONNECT)
    exported = json.loads((destination / "c1/validated_requirements.json").read_bytes())
    validate_contract_artifact(exported)
    assert exported["requirements"][0]["final_text"] == "The system shall wait for 2 seconds."
    assert exported["requirements"][0]["bdd_ready"]
    assert source.read_bytes() == original_bytes
