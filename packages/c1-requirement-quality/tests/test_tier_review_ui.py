"""Tier navigation with disposable sessions and injected offline test models."""
import copy

import pytest
from textual.containers import Horizontal
from textual.widgets import Button, Checkbox, Collapsible, OptionList, Select, Static

from c1_requirement_quality import cli
from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.refined_export import export_refined_srs
from c1_requirement_quality.tui import C1App, CandidateScreen, ConsistencyScreen, Details, ReviewForm
from test_candidate_validation import context
from test_grounded_review_intents import review
from test_tui import run_journey, submit


async def settle(app, pilot):
    await pilot.pause()
    while app.workers:
        await app.workers.wait_for_complete()
        await pilot.pause()


@pytest.mark.parametrize("size", [(120, 40), (100, 30), (80, 24)])
@pytest.mark.parametrize("review,tier,primary", [
    (("The system shall retain logs.", ["The system must retain logs."]),
     "TIER_1_AUTO_REFINE", "Review recommendation"),
    (("The system shall display search results quickly.", ["The system shall display search results quickly."]),
     "TIER_2_CLARIFY", "Answer question"),
], indirect=["review"])
def test_tier_path_primary_action_keyboard_and_confirmation_layout(review, tmp_path, size, tier, primary):
    session, rid, _, _, factory = review
    session.prepare_review_batch([rid])
    before = copy.deepcopy(session.review_read()[3]), session.current.read_bytes(), session.source.read_bytes()

    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=size) as pilot:
            owner = app.screen
            await settle(app, pilot)
            assert owner.row()["tier"] == tier
            assert owner.query_one("#advanced", Collapsible).collapsed
            assert str(owner.query_one("#continue-review", Button).label) == primary
            path = owner.query_one("#tier-flow", Static).content
            assert f"Tier {tier.split('_')[1]}:" in path and "Current step:" in path
            if tier == "TIER_1_AUTO_REFINE":
                assert "Original preserved — no rewrite required" in owner.query_one("#recommendation", Static).content.plain
            assert not {7, 10, 11, 14} & set(owner.available_action_indices())
            if tier == "TIER_2_CLARIFY":
                assert not {3, 4, 5, 8, 13, 15} & set(owner.available_action_indices())
            toolbar = [b.id for b in owner.query("#session-tools Button") if b.display]
            assert len(toolbar) <= 2 and "final-results" in toolbar

            # Tier and queue filters are independent and do not change stored decisions.
            other = "TIER_3_ESCALATE"
            tier_select = owner.query_one("#tier-filter", Select)
            tier_select.focus()
            await pilot.press("enter", "end", "enter")
            assert tier_select.value == other
            assert owner.rid is None and owner.query_one("#continue-review", Button).disabled, (
                owner.tier_filter, tier_select.value, owner.visible_ids)
            assert "Choose All tiers / All" in owner.query_one("#requirement-text", Static).content
            owner.query_one("#tier-filter", Select).value = tier
            await pilot.pause()
            assert owner.visible_ids == [rid]
            button = owner.query_one("#continue-review", Button)
            button.focus()
            button.scroll_visible(animate=False)
            await pilot.pause()
            assert 0 <= button.region.x < button.region.right <= size[0]
            assert 0 <= button.region.y < button.region.bottom < size[1]
            assert owner.query_one("#review-layout", Horizontal).max_scroll_x == 0
            app.save_screenshot(filename=f"tier-{tier.split('_')[1]}-{size[0]}x{size[1]}.svg", path=str(tmp_path))
            await pilot.press("enter")
            await settle(app, pilot)
            if tier == "TIER_1_AUTO_REFINE":
                assert isinstance(app.screen, CandidateScreen)
                await pilot.press("enter")
                await settle(app, pilot)
            form = app.screen
            assert isinstance(form, ReviewForm)
            confirmation = form.query_one("#confirmed", Checkbox)
            assert not confirmation.value
            confirmation.focus()
            confirmation.scroll_visible(animate=False)
            await pilot.pause()
            assert 0 <= confirmation.region.x < confirmation.region.right <= size[0]
            assert 0 <= confirmation.region.y < confirmation.region.bottom < size[1]
            for control in form.query(".buttons Button"):
                assert control.region.right <= size[0] and control.region.bottom < size[1]
            await pilot.press("space")
            assert confirmation.value
            await pilot.press("escape")
            if isinstance(app.screen, CandidateScreen):
                await pilot.press("escape")
            assert app.screen is owner

            # Expanded tools retain real keyboard access without the full command catalog.
            owner.query_one("#advanced", Collapsible).collapsed = False
            await pilot.pause()
            menu = owner.query_one("#actions", OptionList)
            menu.highlighted = menu.get_option_index("0")
            menu.focus()
            await pilot.pause()
            await pilot.press("enter")
            assert isinstance(app.screen, Details)
            await pilot.press("escape")
    run_journey(journey())
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert (reopened.review_read()[3], reopened.current.read_bytes(), reopened.source.read_bytes()) == before
    assert not reopened.approval_intents()


def test_tier_three_routes_to_conflict_review_and_never_offers_approval(context, tmp_path, monkeypatch):
    _, _, _, _, control, factory = context
    source = tmp_path / "conflict.md"
    source.write_text("# Requirements\n1. The system shall retain logs.\n2. The system shall not retain logs.\n")
    control["passages"] = ["The system shall retain logs.", "The system shall not retain logs."]
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    cli.run(source, tmp_path / "run", "RUN-20261021-120000-tier", registry_path=tmp_path / "registry.json",
            grounding_mode="rag", mandatory_rag=True)
    session = DemoSession.create(tmp_path / "s", artifact=tmp_path / "run/c1/validated_requirements.json", source=source)
    session = DemoSession(session.workspace, analyser_factory=factory)
    before = copy.deepcopy(session.review_read()[3])

    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(100, 30)) as pilot:
            owner = app.screen
            assert owner.row()["tier"] == "TIER_3_ESCALATE"
            assert str(owner.query_one("#continue-review", Button).label) == "Review consistency"
            assert "Resolve and recheck" in owner.query_one("#tier-flow", Static).content
            assert not {3, 7, 8, 10, 13} & set(owner.available_action_indices())
            owner.query_one("#continue-review", Button).focus()
            await pilot.press("enter")
            assert isinstance(app.screen, ConsistencyScreen)
            await pilot.press("escape")
    run_journey(journey())
    assert session.review_read()[3] == before and not session.events


def test_export_destination_error_preserves_eligible_display_and_saved_state(review, tmp_path):
    session, rid, _, control, factory = review
    session.prepare_review_batch([rid])
    destination = tmp_path / "existing"
    destination.mkdir()
    sentinel = destination / "keep.txt"
    sentinel.write_text("Previous export")
    before = copy.deepcopy(session.review_read()[3]), session.current.read_bytes(), session.source.read_bytes()

    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(100, 30)) as pilot:
            owner = app.screen
            await settle(app, pilot)
            preview = copy.deepcopy(owner.recommendations)
            analyses = control["analyses"]
            assert rid in owner.overview["ready"] and rid not in owner.overview["blocked"]
            # Exercise the worker's real export error, including a destination created after the form check.
            owner.perform(lambda s: export_refined_srs(s, destination), operation_kind="export")
            await settle(app, pilot)
            assert owner.recommendations == preview
            assert rid in owner.overview["ready"] and rid not in owner.overview["blocked"]
            message = owner.query_one("#operation-status", Static).content
            assert "Choose a new folder" in message and "saved decisions are unchanged" in message
            assert "Retry" not in message and control["analyses"] == analyses
            owner.export()
            await submit(app, pilot, {"format": "all", "destination": str(destination)})
            assert isinstance(app.screen, ReviewForm)
            assert "Choose a new folder" in app.screen.query_one("#form-error", Static).content
            await pilot.press("escape")
            # A recommendation cache miss is pending verification, not failed validation.
            owner.recommendations.clear()
            owner.refresh_overview()
            assert rid not in owner.overview["blocked"] and rid not in owner.overview["ready"]
    run_journey(journey())
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert (reopened.review_read()[3], reopened.current.read_bytes(), reopened.source.read_bytes()) == before
    assert reopened.review_recommendation(rid)["recommended_candidate_id"]
    assert sentinel.read_text() == "Previous export" and not reopened.approval_intents()
