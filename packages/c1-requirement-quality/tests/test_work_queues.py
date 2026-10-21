"""Synthetic projections and UI journeys; queues confer no decision authority."""
import copy

import pytest
from textual.widgets import Button, DataTable, Input, Select, Static

from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.tui import C1App, workflow_overview
from test_candidate_validation import context
from test_grounded_review_intents import review
from test_tui import run_journey


def projection():
    rows, records = [], {}
    for i in range(10):
        rid = f"REQ-EX-{i+1:03}"
        rows.append({"requirement_id": rid, "original_text": "The service shall retain logs.",
                     "tier": "TIER_2_CLARIFY", "defects": [], "grounding": {"status": "supported"}})
        records[rid] = {"questions": {}, "answers": [], "candidates": {},
                        "clarification_requested": False, "escalation_active": False,
                        "human_decision": "pending"}
    return rows, {"requirements": records}


def test_ten_tier_two_requirements_do_not_imply_ten_questions_or_eligibility():
    rows, state = projection()
    state["requirements"][rows[0]["requirement_id"]]["clarification_requested"] = True
    before = copy.deepcopy((rows, state))
    view = workflow_overview(rows, state, set(), set(), [], [], {})
    assert view["tiers"]["TIER_2_CLARIFY"] == 10 and view["tiers"]["TIER_1_AUTO_REFINE"] == 0
    assert len(view["clarification"]) == 1 and view["open_questions"] == 0
    assert not view["ready"] and len(view["all"]) == 10
    assert (rows, state) == before


def test_overlapping_blockers_count_each_requirement_once_and_keep_all_pairs():
    rows, state = projection()
    a, b = [r["requirement_id"] for r in rows[:2]]
    state["requirements"][a].update(clarification_requested=True, escalation_active=True)
    conflicts = [{"requirement_ids": [a, b]}]
    comparisons = [{"requirement_ids": [a, b]}, {"requirement_ids": [a, rows[2]["requirement_id"]]}]
    before = copy.deepcopy((conflicts, comparisons))
    view = workflow_overview(rows, state, set(), set(), conflicts, comparisons, {})
    assert len(view["blocked"]) == 3 and len(view["consistency"]) == 3
    assert len(view["clarification"]) == 1 and len(view["conflict_ids"]) == 2
    assert (conflicts, comparisons) == before


@pytest.mark.parametrize("size", [(120, 46), (80, 42), (40, 30)])
def test_queue_filter_navigation_empty_search_and_reopening_preserve_state(review, size):
    session, rid, _, control, factory = review
    session.review_action({"requirement_id": rid, "clarification_questions": [
        "Which complete requirement wording should be used?"]}, "synthetic-reviewer", True)
    before = copy.deepcopy(session.review_read()[3])
    original = session.current.read_bytes(), session.source.read_bytes()
    analyses = control.get("analyses", 0)
    async def journey():
        app = C1App(session=DemoSession(session.workspace, analyser_factory=factory), analyser_factory=factory)
        async with app.run_test(size=size) as pilot:
            screen = app.screen
            assert "Needs clarification: 1 requirements / 1 unresolved questions" in screen.query_one("#summary", Static).content
            screen.query_one("#review-queue", Select).value = "clarification"
            await pilot.pause()
            assert screen.query_one(DataTable).row_count == 1
            screen.next_requirement()
            await pilot.pause()
            assert screen.rid == rid
            screen.query_one("#review-queue", Select).value = "published"
            await pilot.pause()
            assert screen.rid is None and screen.query_one(DataTable).row_count == 0
            assert screen.query_one("#continue-review", Button).disabled
            screen.query_one("#review-queue", Select).value = "all"
            await pilot.pause()
            screen.query_one("#search", Input).value = "no matching obligation"
            await pilot.pause()
            assert screen.rid is None
            screen.query_one("#search", Input).value = ""
            await pilot.pause()
            assert screen.rid == rid and screen.query_one(DataTable).row_count == 1
            screen.query_one("#next-requirement", Button).scroll_visible(animate=False)
            await pilot.pause()
            assert screen.query_one("#next-requirement", Button).region.right <= size[0]
    run_journey(journey())
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert reopened.review_read()[3] == before
    assert (reopened.current.read_bytes(), reopened.source.read_bytes()) == original
    assert control.get("analyses", 0) == analyses and not reopened.approval_intents()
