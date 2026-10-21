"""Batch preparation uses existing injected test models and explicit synthetic humans."""
import copy

import pytest

from c1_requirement_quality import cli
from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.tui import C1App
from test_candidate_validation import context
from test_grounded_review_intents import review
from test_tui import run_journey


def test_clear_original_is_prepared_without_selection_approval_or_repeat_inference(review):
    session, rid, _, control, factory = review
    original = session.current.read_bytes(), session.source.read_bytes()
    result = session.prepare_review_batch([rid])
    record = session.review_read()[3]["requirements"][rid]
    assert result["requirements"][0]["status"] == "eligible"
    assert next(iter(record["candidates"].values()))["text"] == session.read()[0]["requirements"][0]["original_text"]
    assert record["selected_candidate_id"] is None and not record["answers"]
    analyses = control["analyses"]
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    reopened.prepare_review_batch([rid])
    assert control["analyses"] == analyses
    assert not reopened.approval_intents() and not reopened.read()[0]["requirements"][0]["bdd_ready"]
    assert (reopened.current.read_bytes(), reopened.source.read_bytes()) == original


def test_batch_never_retries_interrupted_validation_or_invents_an_answer(review):
    session, rid, _, control, factory = review
    control["outer_error"] = True
    session.prepare_review_batch([rid])
    analyses = control["analyses"]
    control.pop("outer_error")
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    result = reopened.prepare_review_batch([rid])
    assert not result["requirements"][0]["recommendation"]["recommended_candidate_id"]
    assert control["analyses"] == analyses and not reopened.approval_intents()


def test_batch_approval_preflights_all_explicit_selections_and_never_publishes(context, tmp_path, monkeypatch):
    _, _, _, _, control, factory = context
    source = tmp_path / "two.md"
    source.write_text("# Requirements\n1. The system shall retain logs.\n2. The system must retain logs.\n", encoding="utf-8")
    control["passages"] = ["The system shall retain logs."]
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    cli.run(source, tmp_path / "run", "RUN-20261021-120000-bat1", registry_path=tmp_path / "registry.json",
            grounding_mode="rag", mandatory_rag=True)
    session = DemoSession.create(tmp_path / "s", artifact=tmp_path / "run/c1/validated_requirements.json", source=source)
    session = DemoSession(session.workspace, analyser_factory=factory)
    result = session.prepare_review_batch()
    assert len(result["requirements"]) == 2 and all(r["status"] == "eligible" for r in result["requirements"])
    selections = {r["requirement_id"]: r["recommendation"]["recommended_candidate_id"] for r in result["requirements"]}
    for rid, cid in selections.items():
        session.review_action({"requirement_id": rid, "selected_candidate_id": cid}, "synthetic-reviewer", True)
    before = copy.deepcopy(session.events)
    with pytest.raises(ValueError, match="confirmation"):
        session.approve_review_batch(selections, "synthetic-reviewer", False)
    invalid = {**selections, list(selections)[-1]: "not-the-selected-candidate"}
    with pytest.raises(ValueError, match="current candidate selection"):
        session.approve_review_batch(invalid, "synthetic-reviewer", True)
    assert session.events == before and not session.approval_intents()
    approved = session.approve_review_batch(selections, "synthetic-reviewer", True)
    assert set(approved["approved_requirement_ids"]) == set(selections)
    assert len([e for e in session.approval_intents() if e["active"]]) == 2
    assert not approved["publication_authorized"] and not session.pending
    assert all(not r["bdd_ready"] for r in session.read()[0]["requirements"])


def test_real_cli_auto_preparation_setting_does_not_replay_on_reopen(review):
    session, rid, _, control, factory = review
    async def journey():
        app = C1App(session=DemoSession(session.workspace, analyser_factory=factory), analyser_factory=factory, auto_prepare=True)
        async with app.run_test(size=(120, 46)) as pilot:
            await pilot.pause()
            while app.workers:
                await app.workers.wait_for_complete()
                await pilot.pause()
            assert app.screen.recommendations[rid]["recommended_candidate_id"]
            assert app.screen.state["requirements"][rid]["selected_candidate_id"] is None
    run_journey(journey())
    analyses = control["analyses"]
    run_journey(journey())
    assert control["analyses"] == analyses


def test_consolidated_approval_ui_has_no_preselection_and_final_results_keep_publication_separate(review):
    from textual.widgets import SelectionList, Static
    from c1_requirement_quality.tui import ReviewForm
    from test_tui import submit
    session, rid, _, _, factory = review
    prepared = session.prepare_review_batch([rid])
    cid = prepared["requirements"][0]["recommendation"]["recommended_candidate_id"]
    session.review_action({"requirement_id": rid, "selected_candidate_id": cid}, "synthetic-selector", True)
    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            owner = app.screen
            await pilot.pause()
            while app.workers:
                await app.workers.wait_for_complete()
                await pilot.pause()
            assert await pilot.click("#approve-batch")
            await app.workers.wait_for_complete()
            await pilot.pause()
            form = app.screen
            assert isinstance(form, ReviewForm)
            assert not form.query_one("#requirements", SelectionList).selected
            await submit(app, pilot, {"reviewer": "synthetic-reviewer"}, confirm=False)
            assert "Complete:" in form.query_one("#form-error", Static).content
            form.query_one("#requirements", SelectionList).select(rid)
            await submit(app, pilot, {"reviewer": "synthetic-reviewer"}, confirm=False)
            assert "Explicit confirmation" in form.query_one("#form-error", Static).content
            assert not owner.session.approval_intents()
            await submit(app, pilot, {"reviewer": "synthetic-reviewer"})
            assert owner.session.approval_intents()[-1]["active"]
            assert not owner.session.read()[0]["requirements"][0]["bdd_ready"]
            assert await pilot.click("#final-results")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, ReviewForm)
            assert "Approved / publication still required" in app.screen.explanation
            assert "Partial export" in app.screen.explanation
    run_journey(journey())
