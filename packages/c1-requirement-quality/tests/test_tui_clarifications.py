"""Phase 7 UI journeys over disposable sessions and synthetic stakeholder answers."""
import copy

import pytest

pytest.importorskip("textual")
from textual.widgets import Static

from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.tui import C1App, Dashboard, Details, ReviewForm, SessionScreen
from c1_requirement_quality.validation_lifecycle import clarification_resolution
from test_candidate_validation import context
from test_grounded_review_intents import review
from test_tui import choose, run_journey, submit


@pytest.mark.parametrize("review,origin,answer,span,resolved", [
    pytest.param(("The system shall allow librarians to manage books.", ["The system must retain logs."]),
                 "manual", "The system shall allow librarians to add and update book records.", None, True,
                 id="tier2-no-lexical-finding-manual-question"),
    pytest.param(("The system shall display catalogue search results quickly.",
                  ["The system shall display catalogue search results quickly."]),
                 "offline", "within 2 seconds", "quickly", True, id="offline-question-span-answer"),
    pytest.param(("The system shall display catalogue search results quickly.",
                  ["The system shall display catalogue search results quickly."]),
                 "offline", "within 2 seconds", None, False, id="persisted-but-unresolved-answer"),
], indirect=["review"])
def test_clarification_routes_persist_and_reopen(review, tmp_path, origin, answer, span, resolved):
    session, rid, _, control, factory = review
    artifact_before, source_before = session.current.read_bytes(), session.source.read_bytes()
    analyses_before = control["analyses"]
    async def journey():
        app = C1App(session=session, root=tmp_path, analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            owner = app.screen
            assert owner.row()["tier"] == "TIER_2_CLARIFY"
            assert not owner.state["requirements"][rid]["questions"]
            await choose(pilot, owner, 1)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, Details)
            if origin == "manual":
                assert not owner.row()["defects"]
                assert app.screen.heading == "No new offline clarification questions"
                assert rid in app.screen.content
                assert "Add clarification question manually" in app.screen.content
                assert app.screen.content.strip() != "[]"
                assert not owner.session.events
            else:
                assert "quickly" in app.screen.content
            await pilot.press("escape")
            if origin == "manual":
                await choose(pilot, owner, SessionScreen.ACTIONS.index("Add clarification question manually"))
                assert isinstance(app.screen, ReviewForm)
                await submit(app, pilot, {"question": "Which book management operations should this requirement allow?",
                                          "reviewer": "synthetic-reviewer"})
                assert "question saved" in owner.query_one("#operation-status", Static).content
            questions = owner.state["requirements"][rid]["questions"]
            assert len(questions) == 1
            qid = next(iter(questions))
            reopened = DemoSession(session.workspace, analyser_factory=factory)
            record = reopened.review_read()[3]["requirements"][rid]
            assert record["questions"] == questions and not record["answers"]
            assert record["questions"][qid]["status"] == "OPEN"

            await choose(pilot, owner, 2)
            form = app.screen
            assert isinstance(form, ReviewForm)
            assert "within 2 seconds" in form.explanation and "quickly" in form.explanation
            assert "complete rewritten obligation" in form.explanation
            assert "stakeholder-provided facts, not automatically verified facts" in form.explanation
            await submit(app, pilot, {"answer": answer, "reviewer": "synthetic-reviewer"}, confirm=False)
            assert app.screen is form
            assert "Complete: Clarification question" in form.query_one("#form-error", Static).content
            assert not owner.state["requirements"][rid]["answers"]
            assert await pilot.click("#cancel")
            await pilot.pause()
            cancelled = DemoSession(session.workspace, analyser_factory=factory).review_read()[3]["requirements"][rid]
            assert cancelled["questions"] == questions and not cancelled["answers"]
            await choose(pilot, owner, 2)
            values = {"question": qid, "answer": answer, "reviewer": "synthetic-reviewer"}
            if span is not None:
                values["span"] = span
            else:
                values["span"] = ""  # Explicitly clear the newly preselected unique span.
            await submit(app, pilot, values)
            assert app.screen is owner
            message = owner.query_one("#operation-status", Static).content
            assert rid in message and "Persisted question status: ANSWERED" in message
            assert f"Clarification resolved: {'yes' if resolved else 'no'}" in message
            assert "revalidation" in message and "not automatically verified" in message
            if not resolved:
                assert "Still unresolved" in message
            saved = copy.deepcopy(owner.state["requirements"][rid])
            assert saved["answers"][-1]["provenance"]["kind"] == "human_provided"
            assert saved["answers"][-1]["answer"] == answer
            assert saved["answers"][-1].get("replaces_span") == span
            resolution = clarification_resolution(saved, owner.row()["original_text"], [])
            assert resolution["assessments"][0]["resolved"] is resolved

            await pilot.press("ctrl+s")
            await pilot.pause()
            assert isinstance(app.screen, Dashboard)
            reopened = DemoSession(session.workspace, analyser_factory=factory)
            await app.push_screen(SessionScreen(reopened))
            await pilot.pause()
            assert app.screen.state["requirements"][rid] == saved
            assert reopened.current.read_bytes() == artifact_before
            assert not reopened.approval_intents()
            assert all(row["human_decision"] == "pending" and not row["bdd_ready"]
                       for row in reopened.read()[0]["requirements"])
    run_journey(journey())
    assert session.source.read_bytes() == source_before
    if origin == "offline" and span is not None and resolved:
        assert control["analyses"] > analyses_before  # Confirmed facts now continue to local validation.
    else:
        assert control["analyses"] == analyses_before


@pytest.mark.parametrize("cancel", ["button", "escape"])
def test_manual_question_requires_text_confirmation_and_cancellation_changes_nothing(review, tmp_path, cancel):
    session, rid, _, _, factory = review
    before = session.review_read()[3]
    async def journey():
        app = C1App(session=session, root=tmp_path, analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            owner = app.screen
            owner.results_only = True
            owner.show_requirement()
            assert SessionScreen.ACTIONS.index("Add clarification question manually") not in owner.available_action_indices()
            assert app.screen is owner and not owner.session.events
            owner.results_only = False
            owner.show_requirement()
            await choose(pilot, owner, SessionScreen.ACTIONS.index("Add clarification question manually"))
            await submit(app, pilot, {"question": "   ", "reviewer": "synthetic-reviewer"}, confirm=False)
            assert isinstance(app.screen, ReviewForm)
            assert "Complete:" in app.screen.query_one("#form-error", Static).content
            await submit(app, pilot, {"question": "Which logs are retained?", "reviewer": "synthetic-reviewer"}, confirm=False)
            assert isinstance(app.screen, ReviewForm)
            assert "Explicit confirmation" in app.screen.query_one("#form-error", Static).content
            if cancel == "button":
                assert await pilot.click("#cancel")
            else:
                await pilot.press("escape")
            await pilot.pause()
            assert app.screen is owner
            assert DemoSession(session.workspace, analyser_factory=factory).review_read()[3] == before
            assert not owner.session.events
    run_journey(journey())
