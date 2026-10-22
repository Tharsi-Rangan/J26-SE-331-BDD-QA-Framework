"""Real Textual events while a controlled offline preparation worker is busy."""
import asyncio
import copy
import threading

import pytest
from textual.widgets import Button, DataTable, Input, Select, Static

from c1_requirement_quality import cli
from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.tui import C1App, ConsistencyScreen, Details, ReviewForm
from test_candidate_validation import context
from test_grounded_review_intents import review
from test_tui import run_journey


@pytest.fixture
def many_requirements(context, tmp_path, monkeypatch):
    _, _, _, _, control, factory = context
    topics = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa",
              "lambda", "mu", "nu", "xi", "omicron", "pi", "rho", "sigma", "tau", "upsilon",
              "phi", "chi", "psi", "omega", "archive"]
    requirements = [f"The system shall allow a student to view the {topic} record." for topic in topics]
    source = tmp_path / "many.md"
    source.write_text("# Requirements\n" + "\n".join(f"{i}. {text}" for i, text in enumerate(requirements, 1)))
    control["passages"] = [requirements[0]]
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    cli.run(source, tmp_path / "run", "RUN-20261022-120000-resp", registry_path=tmp_path / "registry.json",
            grounding_mode="rag", mandatory_rag=True)
    session = DemoSession.create(tmp_path / "s", artifact=tmp_path / "run/c1/validated_requirements.json", source=source)
    return DemoSession(session.workspace, analyser_factory=factory), factory


@pytest.mark.parametrize("size", [(120, 40), (100, 30), (80, 24)])
def test_consistency_click_and_navigation_respond_during_preparation(many_requirements, monkeypatch, size):
    session, factory = many_requirements
    before = copy.deepcopy(session.review_read()[3]), session.current.read_bytes(), session.source.read_bytes()
    started, release = threading.Event(), threading.Event()

    def preparing(worker_session, requirement_ids=None, *, limit=100, progress=None):
        progress(1, 25, "REQ-EX-001")
        started.set()
        if not release.wait(20):
            raise RuntimeError("Test did not release its controlled preparation worker")
        return {"requirements": [], "remaining": [], "approval_authorized": False, "publication_authorized": False}

    monkeypatch.setattr(DemoSession, "prepare_review_batch", preparing)

    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=size) as pilot:
            owner = app.screen
            assert len(owner.review_pairs) == 300
            assert all(r["tier"] == "TIER_2_CLARIFY" for r in owner.data["requirements"])
            assert "25 have unverified peer consistency" in owner.query_one("#summary", Static).content
            assert "Analysis Tier 2 reason:" in owner.query_one("#requirement-text", Static).content
            gui_thread = threading.get_ident()
            original_read = owner.read_view
            original_pairs = DemoSession.consistency_pairs
            refreshed = []

            def read_view(worker_session):
                assert threading.get_ident() != gui_thread, "Snapshot verification blocked the UI thread"
                refreshed.append(True)
                return original_read(worker_session)

            def pairs(worker_session, **kwargs):
                assert threading.get_ident() != gui_thread, "Opening consistency rebuilt pairs on the UI thread"
                return original_pairs(worker_session, **kwargs)

            monkeypatch.setattr(owner, "read_view", read_view)
            monkeypatch.setattr(DemoSession, "consistency_pairs", pairs)
            owner.prepare_batch()
            try:
                assert await asyncio.to_thread(started.wait, 5)
                await pilot.pause()
                primary = owner.query_one("#continue-review", Button)
                assert owner.busy and str(primary.label) == "Review consistency" and not primary.disabled
                assert not owner.query_one("#next-requirement", Button).disabled
                primary.scroll_visible(animate=False)
                await pilot.pause()
                assert await pilot.click("#continue-review")
                assert isinstance(app.screen, ConsistencyScreen) and app.screen.read_only
                assert len(app.screen.all_pairs) == 24
                await pilot.press("enter")
                assert isinstance(app.screen, Details) and not isinstance(app.screen, ReviewForm)
                assert "inspection only" in app.screen.heading
                await pilot.press("escape", "escape")
                assert app.screen is owner and owner.busy
                previous = owner.rid
                owner.query_one("#next-requirement", Button).scroll_visible(animate=False)
                await pilot.pause()
                assert await pilot.click("#next-requirement")
                await pilot.pause()
                assert owner.rid != previous
                table = owner.query_one("#requirements", DataTable)
                assert owner.rid == str(table.get_row_at(table.cursor_row)[0])
                # Unsupported grounding has a separate evidence path, not a conflict verdict.
                assert owner.next_review_action(owner.rid)[1] == owner.evidence
                assert owner.workflow_label(owner.rid) == "Source review"
                assert str(primary.label) == "Review source evidence"
                primary.focus()
                await pilot.wait_for_scheduled_animations()
                primary.scroll_visible(animate=False)
                await pilot.pause()
                assert not primary.disabled and await pilot.click("#continue-review")
                assert isinstance(app.screen, Details) and "Source evidence" in app.screen.heading
                await pilot.press("escape")
                owner.query_one("#search", Input).value = "alpha"
                await pilot.pause()
                assert len(owner.visible_ids) == 1
                filtered_id = owner.visible_ids[0]
                owner.query_one("#tier-filter", Select).value = "TIER_1_AUTO_REFINE"
                await pilot.pause()
                assert not owner.visible_ids and owner.rid is None
                owner.query_one("#tier-filter", Select).focus()
                await pilot.press("enter", "home", "enter")
                assert owner.rid == filtered_id and owner.busy
            finally:
                release.set()
                await app.workers.wait_for_complete()
                await pilot.pause()
            assert not owner.busy and refreshed
            assert not owner.query_one("#continue-review", Button).disabled
    run_journey(journey())
    assert (session.review_read()[3], session.current.read_bytes(), session.source.read_bytes()) == before
    assert not session.events and not session.approval_intents()


def test_decision_button_explains_why_it_waits_during_processing(review):
    session, rid, _, _, factory = review

    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(100, 30)) as pilot:
            owner = app.screen
            owner.set_busy(True)
            button = owner.query_one("#continue-review", Button)
            assert button.disabled and str(button.label) == "Checks running…"
            assert "save decisions after completion" in owner.query_one("#review-guidance", Static).content
            owner.set_busy(False)
            assert not button.disabled
    run_journey(journey())


@pytest.mark.parametrize("review", [("The system shall display search results quickly.",
    ["The system shall display search results quickly."])], indirect=True)
def test_checked_candidate_tier_is_separate_from_saved_analysis_tier(review):
    from test_guided_review import confirmed_answer
    session, rid, _, _, factory = review
    confirmed_answer(session, rid)
    session.generate_review_candidates([rid])
    before = copy.deepcopy(session.review_read()[3])

    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(120, 40)) as pilot:
            owner = app.screen
            await pilot.pause()
            while app.workers:
                await app.workers.wait_for_complete()
                await pilot.pause()
            assert owner.row()["tier"] == "TIER_2_CLARIFY"
            path = owner.query_one("#tier-flow", Static).content
            assert "Analysis Tier 2:" in path and "Current checked candidate: Tier 1" in path
            assert str(owner.query_one("#continue-review", Button).label) == "Review recommendation"
            assert not owner.state["requirements"][rid]["selected_candidate_id"]
    run_journey(journey())
    assert session.review_read()[3] == before and not session.approval_intents()
