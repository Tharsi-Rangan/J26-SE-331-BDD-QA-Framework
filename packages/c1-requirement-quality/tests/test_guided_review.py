"""Guided review uses real workflow services with explicitly injected test models."""
import copy
import json
import socket

import pytest

from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.refinement import stable_candidate_id
from test_candidate_validation import context
from test_grounded_review_intents import review

_SYSTEM_CONNECT = socket.socket.connect
_REQUIREMENT = ("The system shall display search results quickly.",
                ["The system shall display search results quickly."])
_FINAL = "The system shall display search results within 2 seconds."


def confirmed_answer(session, rid, value="within 2 seconds"):
    session.generate_review_questions([rid])
    qid = next(iter(session.review_read()[3]["requirements"][rid]["questions"]))
    session.review_action({"requirement_id": rid, "clarification_answers": [{
        "question_id": qid, "answer": value, "replaces_span": "quickly"}]}, "synthetic-stakeholder", True)
    return qid


@pytest.mark.parametrize("review", [_REQUIREMENT], indirect=True)
def test_recommendation_independently_checks_candidates_without_selection_or_inference(review):
    session, rid, _, control, factory = review
    confirmed_answer(session, rid)
    original = session.read()[0]["requirements"][0]["original_text"]
    class Backend:
        def generate(self, *args, **kwargs):
            return [{"text": t, "strategy": "synthetic", "source_evidence": {}}
                    for t in [original, _FINAL]]
    session.generate_review_candidates([rid], backend=Backend())
    state, events = copy.deepcopy(session.review_read()[3]), copy.deepcopy(session.events)
    assert next(iter(state["requirements"][rid]["candidates"])) == stable_candidate_id(rid, original)
    analyses = control["analyses"]
    result = session.review_recommendation(rid)
    assert result["recommended_candidate_id"] == stable_candidate_id(rid, _FINAL)
    assert result["candidates"][0]["rank"] == 1
    from c1_requirement_quality.tui import recommendation_text
    explanation = recommendation_text(original, result).plain
    assert "C1 ordering aid" in explanation and "heuristic score" in explanation
    assert "grounding gate passed" in explanation and "BDD-readiness gate passed" in explanation
    assert "uncalibrated ordering aid" in explanation and "downstream outcomes" in explanation
    assert "more linked evidence, shorter wording, then stable candidate ID" in explanation
    assert any(item["text"] == original for item in result["blocked"])
    assert result["requires_explicit_human_review"] and not result["approval_authorized"]
    assert all(v == "pass" or k == "consistency" and v == "skipped"
               for k, v in result["candidates"][0]["validation"]["checks"].items())
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert reopened.review_read()[3] == state and reopened.events == events
    assert control["analyses"] == analyses and not reopened.approval_intents()
    assert reopened.review_read()[3]["requirements"][rid]["selected_candidate_id"] is None
    assert not reopened.read()[0]["requirements"][0]["bdd_ready"]


@pytest.mark.parametrize("review", [_REQUIREMENT], indirect=True)
def test_two_candidate_proposals_are_independently_checked_before_ranking(review):
    session, rid, _, _, _ = review
    confirmed_answer(session, rid)
    texts = [_FINAL, "Within 2 seconds, the system shall display search results."]

    class Backend:
        def generate(self, *args, **kwargs):
            return [{"text": text, "strategy": "synthetic-proposal", "source_evidence": {}}
                    for text in texts]

    result = session.generate_review_candidates([rid], backend=Backend())["requirements"][0]
    assert [candidate["text"] for candidate in result["ranked_candidates"]] == texts[:1]
    assert any(candidate["text"] == texts[1] for candidate in result["rejected_candidates"])
    assert result["rejected_candidates"]
    receipts = session.candidate_grounding_context().receipts
    for text in texts:
        cid = stable_candidate_id(rid, text)
        status = session.candidate_validation_status(rid, cid)
        assert status["state"] == "COMPLETED"
        assert cid in receipts
        assert status["verdict"] == "INCONCLUSIVE"  # original SRS has a placeholder
    recommendation = session.review_recommendation(rid)
    assert len(recommendation["candidates"]) == 1
    assert recommendation["recommended_candidate_id"] in {
        stable_candidate_id(rid, text) for text in texts}
    assert recommendation["requires_explicit_human_review"]
    assert not recommendation["approval_authorized"]
    assert not session.approval_intents()


@pytest.mark.parametrize("review", [_REQUIREMENT], indirect=True)
@pytest.mark.parametrize("change", ["answer", "escalation", "reopen", "models", "reject"])
def test_recommendation_rechecks_current_facts_policy_models_and_human_rejection(review, change):
    session, rid, _, control, factory = review
    qid = confirmed_answer(session, rid)
    session.generate_review_candidates([rid])
    cid = stable_candidate_id(rid, _FINAL)
    if change == "answer":
        session.review_action({"requirement_id": rid, "clarification_answers": [{
            "question_id": qid, "answer": "within 9 seconds", "replaces_span": "quickly"}]}, "synthetic-stakeholder", True)
    elif change == "models":
        control["models"]["nli"]["asset_sha256"]["weights"] = "changed-synthetic-model"
    elif change == "reject":
        session.review_action({"requirement_id": rid, "selected_candidate_id": cid,
                              "human_decision": "rejected"}, "synthetic-reviewer", True)
    else:
        session.review_action({"requirement_id": rid, "workflow_action": "escalate" if change == "escalation" else "reopen"},
                             "synthetic-reviewer", True)
    result = session.review_recommendation(rid)
    assert not result["recommended_candidate_id"] and not result["candidates"]
    assert not session.approval_intents()


@pytest.mark.parametrize("review", [_REQUIREMENT], indirect=True)
def test_guided_textual_answer_recommend_select_approve_publish_export_and_reopen(review, tmp_path):
    from docx import Document
    from textual.widgets import Collapsible, Static
    from c1_requirement_quality.contract import validate_contract_artifact
    from c1_requirement_quality.tui import C1App, CandidateScreen, Details, ReviewForm
    from test_tui import run_journey, submit
    session, rid, _, control, factory = review
    original = session.source.read_bytes()
    destination = tmp_path / "handoff"
    async def settle(app, pilot):
        await pilot.pause()
        while app.workers:
            await app.workers.wait_for_complete()
            await pilot.pause()
    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            owner = app.screen
            assert owner.query_one("#advanced", Collapsible).collapsed
            assert "clarification" in owner.query_one("#review-guidance", Static).content
            assert await pilot.click("#continue-review")
            await settle(app, pilot)
            assert isinstance(app.screen, Details)
            assert not app.screen.content.lstrip().startswith("[")
            await pilot.press("escape")
            qid = next(iter(owner.state["requirements"][rid]["questions"]))
            assert await pilot.click("#continue-review")
            assert isinstance(app.screen, ReviewForm)
            await submit(app, pilot, {"question": qid, "answer": "within 2 seconds", "span": "quickly",
                                      "reviewer": "synthetic-stakeholder"})
            await settle(app, pilot)
            assert app.screen is owner
            assert owner.state["requirements"][rid]["questions"][qid]["status"] == "ANSWERED"
            assert owner.recommendations[rid]["recommended_candidate_id"] == stable_candidate_id(rid, _FINAL)
            assert owner.state["requirements"][rid]["selected_candidate_id"] is None
            content = owner.query_one("#recommendation", Static).content.plain
            assert _FINAL in content and "[-quickly.-]" in content and "[+within 2 seconds.+]" in content
            assert "Confirmed human answer" in content and not owner.session.approval_intents()
            assert await pilot.click("#continue-review")
            assert isinstance(app.screen, CandidateScreen)
            assert app.screen.items[0][0] == stable_candidate_id(rid, _FINAL)
            await pilot.press("enter")
            await settle(app, pilot)
            await submit(app, pilot, {"action": "select", "reviewer": "synthetic-reviewer"}, confirm=False)
            assert isinstance(app.screen, ReviewForm)
            assert owner.state["requirements"][rid]["selected_candidate_id"] is None
            await submit(app, pilot, {"action": "select", "reviewer": "synthetic-reviewer"})
            await settle(app, pilot)
            assert await pilot.click("#continue-review")
            await settle(app, pilot)
            assert isinstance(app.screen, ReviewForm)
            await pilot.press("escape")
            assert not owner.session.approval_intents()
            assert await pilot.click("#continue-review")
            await settle(app, pilot)
            await submit(app, pilot, {"reviewer": "synthetic-reviewer"})
            assert owner.session.approval_intents()[-1]["active"]
            assert not owner.session.read()[0]["requirements"][0]["bdd_ready"]
            assert not owner.query_one("#recommendation", Static).content
            assert "Request publication" in owner.query_one("#review-guidance", Static).content
            assert await pilot.click("#continue-review")
            await settle(app, pilot)
            assert app.screen.heading == "Publish current verified approvals"
            await submit(app, pilot, {"reviewer": "synthetic-reviewer"})
            assert owner.session.read()[0]["requirements"][0]["bdd_ready"]
            assert not owner.query_one("#recommendation", Static).content
            assert await pilot.click("#continue-review")
            await submit(app, pilot, {"format": "all", "destination": str(destination)})
            assert isinstance(app.screen, Details)
    run_journey(journey(), connect=_SYSTEM_CONNECT)
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert reopened.review_read()[3]["requirements"][rid]["answers"]
    exported = json.loads((destination / "c1/validated_requirements.json").read_bytes())
    validate_contract_artifact(exported)
    assert exported == reopened.read()[0]
    assert exported["requirements"][0]["final_text"] == _FINAL and exported["requirements"][0]["bdd_ready"]
    assert _FINAL in "\n".join(p.text for p in Document(destination / "refined_srs.docx").paragraphs)
    assert session.source.read_bytes() == original


@pytest.mark.parametrize("review", [_REQUIREMENT], indirect=True)
def test_automatic_continuation_does_not_retry_retained_interruption(review):
    from c1_requirement_quality.tui import C1App, Details
    from test_tui import run_journey, submit
    session, rid, _, control, factory = review
    qid = confirmed_answer(session, rid)
    control["provenance_error"] = True
    with pytest.raises(FileNotFoundError):
        session.generate_review_candidates([rid])
    control.pop("provenance_error")
    session = DemoSession(session.workspace, analyser_factory=factory)
    before = control.get("analyses", 0)
    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            owner = app.screen
            while app.workers:
                await app.workers.wait_for_complete()
                await pilot.pause()
            owner.answer()
            await submit(app, pilot, {"question": qid, "answer": "within 2 seconds", "span": "quickly",
                                      "reviewer": "synthetic-stakeholder"})
            assert isinstance(app.screen, Details)
            assert "explicit retry" in app.screen.content and control.get("analyses", 0) == before
            assert not owner.session.approval_intents()
    run_journey(journey(), connect=_SYSTEM_CONNECT)


@pytest.mark.parametrize("review", [_REQUIREMENT], indirect=True)
def test_explicit_retry_refreshes_recommendation_without_changing_selection(review):
    from c1_requirement_quality.tui import C1App, Details, ReviewForm
    from test_tui import run_journey, submit
    session, rid, _, control, factory = review
    confirmed_answer(session, rid)
    control["provenance_error"] = True
    with pytest.raises(FileNotFoundError):
        session.generate_review_candidates([rid])
    control.pop("provenance_error")
    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            owner = app.screen
            await pilot.pause()
            while app.workers:
                await app.workers.wait_for_complete()
                await pilot.pause()
            assert not owner.recommendations[rid]["recommended_candidate_id"]
            assert await pilot.click("#continue-review")
            await pilot.pause()
            assert isinstance(app.screen, ReviewForm)
            assert app.screen.heading == "Retry unselected candidate validation"
            await submit(app, pilot, {"candidate": stable_candidate_id(rid, _FINAL)})
            assert isinstance(app.screen, Details)
            await pilot.press("escape")
            while app.workers:
                await app.workers.wait_for_complete()
                await pilot.pause()
            assert owner.recommendations[rid]["recommended_candidate_id"] == stable_candidate_id(rid, _FINAL)
            assert owner.state["requirements"][rid]["selected_candidate_id"] is None
            assert not owner.session.approval_intents()
    run_journey(journey(), connect=_SYSTEM_CONNECT)


@pytest.mark.parametrize("size", [(120, 46), (80, 42)])
def test_guidance_preserves_unassessed_comparisons_and_next_requirement(context, tmp_path, monkeypatch, size):
    from c1_requirement_quality import cli
    from c1_requirement_quality.tui import C1App, ConsistencyScreen
    from textual.widgets import Static
    from test_tui import run_journey
    _, _, _, _, _, factory = context
    source = tmp_path / "pair.md"
    source.write_text("# Requirements\n1. The system shall retain logs.\n2. The user shall view reports.\n")
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    cli.run(source, tmp_path / "pair", "RUN-20261021-120000-guid", registry_path=tmp_path / "pair-registry.json",
            grounding_mode="rag", mandatory_rag=True)
    session = DemoSession.create(tmp_path / "pair-review", artifact=tmp_path / "pair/c1/validated_requirements.json", source=source)
    session = DemoSession(session.workspace, analyser_factory=factory)
    before = copy.deepcopy(session.review_read()[3])
    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=size) as pilot:
            owner = app.screen
            first = owner.rid
            assert first in owner.blocked_consistency
            assert first not in owner.human_consistency
            assert not owner.state["requirements"][first]["escalation_active"]
            assert await pilot.click("#next-requirement")
            await pilot.pause()
            second = owner.rid
            assert second != first
            owner.load_view()
            await pilot.pause()
            assert owner.rid == second
            owner.consistency()  # Advanced inspection still exposes all unassessed coverage.
            await pilot.pause()
            assert isinstance(app.screen, ConsistencyScreen)
            assert not app.screen.pairs
            app.screen.query_one("#all-pairs").value = True
            await pilot.pause()
            assert all(second in p["requirement_ids"] for p in app.screen.pairs)
            await pilot.press("escape")
            assert owner.session.review_read()[3] == before
            assert not owner.session.events and not owner.session.approval_intents()
    run_journey(journey(), connect=_SYSTEM_CONNECT)
