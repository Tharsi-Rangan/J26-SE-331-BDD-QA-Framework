"""Ten-case synthetic Library fixture with explicitly injected offline test models."""
import copy

from docx import Document
from textual.widgets import DataTable, Select

from c1_requirement_quality import cli
from c1_requirement_quality.consistency_review import review_focus
from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.tui import C1App
from test_candidate_validation import context
from test_tui import run_journey


REQUIREMENTS = [
    "The system shall allow students to sign in using their active university accounts.",
    "The system shall display catalogue search results quickly.",
    "The system shall allow librarians to manage books.",
    "The system shall send notifications to students.",
    "The system shall allow undergraduate students to borrow a maximum of 5 books simultaneously.",
    "The system shall allow undergraduate students to borrow a maximum of 3 books simultaneously.",
    "The system shall record the return date when a librarian marks a borrowed book as returned.",
    "The system shall generate borrowing reports and send reminder emails to students.",
    "The system shall maintain secure and reliable borrowing records.",
    "The system shall prevent undergraduate students from borrowing additional books once they reach the approved borrowing limit.",
]


def test_ten_tier_two_library_requirements_have_only_real_exception_questions(context, tmp_path, monkeypatch):
    _, _, _, _, control, factory = context
    source = tmp_path / "synthetic-library.docx"
    doc = Document()
    doc.add_heading("Synthetic Library Requirements", 0)
    for i, text in enumerate(REQUIREMENTS, 1):
        doc.add_paragraph(f"FR-{i:02}  {text}")
    doc.save(source)
    original = source.read_bytes()
    # Explicitly incomplete injected retrieval exercises the conservative route.
    control["passages"] = []
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    cli.run(source, tmp_path / "run", "RUN-20261021-120000-lib1", registry_path=tmp_path / "registry.json",
            grounding_mode="rag", mandatory_rag=True)
    session = DemoSession.create(tmp_path / "s", artifact=tmp_path / "run/c1/validated_requirements.json", source=source)
    session = DemoSession(session.workspace, analyser_factory=factory)
    before = session.read()[0]
    assert len(before["requirements"]) == 10
    assert all(r["tier"] == "TIER_2_CLARIFY" for r in before["requirements"])
    session.prepare_review_batch()
    state = session.review_read()[3]
    questions = {rid for rid, record in state["requirements"].items() if record["questions"]}
    assert 0 < len(questions) < 10
    assert all(not record["answers"] and record["selected_candidate_id"] is None for record in state["requirements"].values())
    pairs = session.consistency_pairs(gate_policy=True)
    assert len(pairs) == 45
    assert len([p for p in pairs if review_focus(p)[1] == "Potential policy disagreement"]) == 1
    assert not session.approval_intents()
    saved = copy.deepcopy(state)
    async def journey():
        app = C1App(session=session, analyser_factory=factory)
        async with app.run_test(size=(80, 42)) as pilot:
            owner = app.screen
            await pilot.pause()
            while app.workers:
                await app.workers.wait_for_complete()
                await pilot.pause()
            owner.query_one("#review-queue", Select).value = "clarification"
            await pilot.pause()
            assert set(owner.visible_ids) == questions
            assert owner.query_one(DataTable).row_count == len(questions)
            first = owner.rid
            owner.next_requirement()
            await pilot.pause()
            assert owner.rid in questions and owner.rid != first
            owner.query_one("#review-queue", Select).value = "consistency"
            await pilot.pause()
            assert len(owner.visible_ids) < 10
            assert len(owner.blocked_consistency) == 10
    run_journey(journey())
    reopened = DemoSession(session.workspace, analyser_factory=factory)
    assert reopened.review_read()[3] == saved
    assert reopened.read()[0] == before and source.read_bytes() == original
