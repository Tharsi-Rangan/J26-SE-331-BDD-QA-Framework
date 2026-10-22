import copy

import pytest
from textual.widgets import Button, Static

from c1_requirement_quality.tui import C1App, QualitySummaryScreen
from test_candidate_validation import context
from test_grounded_review_intents import review
from test_tui import run_journey


@pytest.mark.parametrize("prepared", [False, True])
def test_quality_summary_counts_use_verified_candidates_without_running_inference(review, prepared):
    session, rid, _, control, factory = review
    if prepared:
        session.prepare_review_batch([rid])
    before = session.current.read_bytes(), session.source.read_bytes(), copy.deepcopy(session.review_read()[3])
    analysed = control["analyses"]
    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(100, 38)) as pilot:
            assert f"Eligibility previews pending: {int(prepared)}" in app.screen.query_one("#summary", Static).content
            app.push_screen(QualitySummaryScreen(session))
            await pilot.pause()
            await app.workers.wait_for_complete()
            await pilot.pause()
            text = app.screen.query_one("#quality-summary", Static).content
            assert f"Eligible recommendations: {int(prepared)}" in text
            assert "Approved unpublished: 0" in text and "Published BDD-ready: 0" in text
            assert "Blocked requirements:" in text and "blocker queues can overlap" in text
            assert not app.screen.query_one("#start-guided-review", Button).disabled
    run_journey(journey())
    assert control["analyses"] == analysed
    assert (session.current.read_bytes(), session.source.read_bytes(), session.review_read()[3]) == before
