"""Textual Pilot journeys over real C1 services with injected offline models.

All reviewer input here is explicitly synthetic test data, not stakeholder
answers or actual user approval. Live requests are prohibited by the fixture.
"""
import asyncio
import hashlib
import json
import socket
from unittest.mock import patch

import pytest

pytest.importorskip("textual")
from textual.widgets import Checkbox, Input, OptionList, Select, SelectionList, Static, TextArea
from c1_requirement_quality.tui import (C1App, AnalysisScreen, Dashboard, Details, ImportScreen,
    QualitySummaryScreen, ReviewForm, SessionScreen, SessionsScreen)
from c1_requirement_quality.demo_workflow import DemoSession
from test_candidate_validation import context
from test_grounded_review_intents import review

_SYSTEM_CONNECT = socket.socket.connect


def run_journey(coroutine, *, connect=None):
    # Windows asyncio creates its internal socketpair using loopback TCP.
    # Construct that IPC pair before restoring the fixture's complete network
    # prohibition; no application operation runs while connect is restored.
    with patch.object(socket.socket, "connect", connect or _SYSTEM_CONNECT):
        loop = asyncio.new_event_loop()
    return asyncio.run(coroutine, loop_factory=lambda: loop)


async def choose(pilot, screen, index):
    # Commands have stable semantic IDs; visible positions now follow the step.
    if screen.rid and screen.action_handlers()[index] == screen.next_review_action(screen.rid)[1]:
        screen.query_one("#continue-review").focus()
        await pilot.press("enter")
        await pilot.pause()
        return
    if screen.query("#advanced"):
        screen.query_one("#advanced").collapsed = False
        await pilot.pause()
    menu = screen.query_one("#actions", OptionList)
    menu.highlighted = menu.get_option_index(str(index))
    menu.focus()
    await pilot.press("enter")
    await pilot.pause()


async def submit(app, pilot, values, *, confirm=True):
    await pilot.pause()  # A button may just have mounted this modal.
    form = app.screen
    assert isinstance(form, ReviewForm)
    for key, value in values.items():
        widget = form.query_one("#" + key)
        if isinstance(widget, TextArea):
            widget.load_text(value)
        elif isinstance(widget, SelectionList):
            widget.deselect_all()
            for selected in value:
                widget.select(selected)
        elif isinstance(widget, Select) and value == "":
            widget.clear()
        else:
            widget.value = value
    if confirm and form.query("#confirmed"):
        checkbox = form.query_one("#confirmed", Checkbox)
        checkbox.scroll_visible(animate=False)
        await pilot.wait_for_scheduled_animations()
        assert await pilot.click("#confirmed")
        assert checkbox.value
    # Mouse coordinates must follow settled layout, and dismissal callbacks
    # must register their workers before we wait for the operation to finish.
    await pilot.wait_for_scheduled_animations()
    save_button = form.query_one("#save")
    if save_button.has_class("-active"):
        # Textual ignores repeat clicks during its previous press animation.
        await pilot.pause(save_button.active_effect_duration)
    assert await pilot.click("#save")
    await pilot.wait_for_scheduled_animations()
    # Confirmed answers may schedule a second local generation worker.
    while app.workers:
        await app.workers.wait_for_complete()
        await pilot.pause()


@pytest.mark.parametrize("action", ["cancel-click", "cancel-enter", "escape", "submit", "details-cancel"])
def test_review_form_dismissal_returns_result_once(tmp_path, action):
    results = []
    async def journey():
        app = C1App(root=tmp_path / "sessions")
        async with app.run_test(size=(120, 42)) as pilot:
            owner = app.screen
            form = ReviewForm("Synthetic review", [{"id": "reviewer", "label": "Reviewer"}],
                              details="Synthetic validation details")
            await app.push_screen(form, results.append)
            await pilot.pause()
            await pilot.wait_for_scheduled_animations()
            assert not form.query_one("#confirmed", Checkbox).value
            if action == "details-cancel":
                assert await pilot.click("#technical")
                await pilot.pause()
                assert isinstance(app.screen, Details)
                assert results == []
                assert await pilot.click("#close")
                await pilot.pause()
                assert app.screen is form and results == []
            if action == "submit":
                await submit(app, pilot, {"reviewer": "synthetic-reviewer"})
            elif action == "escape":
                await pilot.press("escape")
            elif action == "cancel-enter":
                form.query_one("#cancel").focus()
                await pilot.press("enter")
            else:
                assert await pilot.click("#cancel")
            await pilot.pause()
            await pilot.wait_for_scheduled_animations()
            assert app.screen is owner
            assert results == ([{"reviewer": "synthetic-reviewer"}] if action == "submit" else [None])
        assert len(results) == 1
        assert not app.root.exists()
    run_journey(journey())


def test_keyboard_dashboard_help_import_and_cancel(tmp_path):
    async def journey():
        app = C1App(root=tmp_path / "sessions")
        async with app.run_test(size=(100, 38)) as pilot:
            await pilot.press("down", "down", "down", "enter")
            assert isinstance(app.screen, Details)
            await pilot.press("escape", "home", "enter")
            assert isinstance(app.screen, ImportScreen)
            app.screen.query_one(Input).value = str(tmp_path / "missing.docx")
            await pilot.click("#preview")
            assert "Unable" in str(app.screen.query_one("#preview-text", Static).render())
            await pilot.press("escape")
            assert isinstance(app.screen, Dashboard)
            assert not (tmp_path / "sessions").exists()
    run_journey(journey())


def test_selectable_human_answer_generation_approval_export_resume(context, tmp_path, monkeypatch):
    """Exercise import-created RAG review-to-export through Textual.

    The companion ``test_import_progress_uses_actual_stage_events_with_injected_models``
    independently checks stage progress and injected advisory-model provenance.
    This journey verifies the same import boundary through publication and export.
    """
    from c1_requirement_quality import cli
    from types import SimpleNamespace
    from c1_requirement_quality.ml.ml_defect_classifier import EXPERIMENT2_FILES, EXPERIMENT2_LABELS
    _, _, _, _, control, factory = context

    class Classifier:
        model_name = "distilbert-requirement-defects"

        def validate_checkpoint(self):
            return {"mapping_status": "VERIFIED", "checkpoint_sha256": EXPERIMENT2_FILES["model.safetensors"],
                    "mapping_provenance": "Injected test adapter; no actual model inference"}

        def classify(self, text, *, requirement_id):
            return SimpleNamespace(to_dict=lambda: {**self.validate_checkpoint(), "requirement_id": requirement_id,
                "text": text, "scores": {label: 0.2 for label in EXPERIMENT2_LABELS}, "threshold_applied": None,
                "predicted_defects": [], "model_name": self.model_name, "token_limit": 128, "truncated": False})

    source = tmp_path / "srs.md"
    source.write_text("# Requirements\n1. The system shall wait for [timeout].\n", encoding="utf-8")
    original = source.read_bytes()
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    # Keep the security-sensitive archived evidence path under MAX_PATH on
    # Windows; tmp_path itself has a long pytest-generated test-name segment.
    root = tmp_path.parent / "s"
    export = tmp_path / "handoff"
    async def journey():
        app = C1App(root=root, classifier=Classifier(), analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            await pilot.press("enter")
            assert isinstance(app.screen, ImportScreen)
            app.screen.query_one(Input).value = str(source)
            await pilot.click("#preview")
            assert app.screen.query_one("#analyse").disabled is False
            await pilot.click("#analyse")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, AnalysisScreen)
            assert all(state == "completed" for state in app.screen.states.values()), (
                app.screen.states, str(app.screen.query_one("#analysis-result", Static).render()))
            await pilot.click("#open-review")
            assert isinstance(app.screen, QualitySummaryScreen)
            await pilot.pause()
            await app.workers.wait_for_complete()
            await pilot.click("#start-guided-review")
            await pilot.pause()
            await app.workers.wait_for_complete()
            assert isinstance(app.screen, SessionScreen)
            screen = app.screen
            session = screen.session
            rid = session.read()[0]["requirements"][0]["requirement_id"]
            data, _, manifest, _ = session.read()
            assert session.meta["mandatory_rag"] is True
            assert manifest["rag_policy"] == "c1-initial-rag-v1"
            assert manifest["sha256"] == hashlib.sha256(original).hexdigest()
            assert session.source.read_bytes() == original
            assert data["requirements"][0]["original_text"].strip() == \
                "The system shall wait for [timeout]."
            assert (session.current.parent / "rag_diagnostics.json").is_file()
            screen.query_one("#search", Input).value = "wait"
            await pilot.pause()
            assert screen.query_one("#requirements").row_count == 1
            await choose(pilot, screen, 2)
            qid = next(iter(screen.state["requirements"][rid]["questions"]))
            values = {"question": qid, "answer": "2 seconds", "span": "[timeout]", "reviewer": "synthetic-reviewer"}
            await submit(app, pilot, values, confirm=False)
            assert isinstance(app.screen, ReviewForm)
            assert not DemoSession(session.workspace, analyser_factory=factory).review_read()[3]["requirements"][rid]["answers"]
            await submit(app, pilot, values)
            assert isinstance(app.screen, SessionScreen)
            await choose(pilot, screen, 3)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, Details)
            await pilot.press("escape")
            candidates = screen.session.review_read()[3]["requirements"][rid]["candidates"]
            assert candidates
            await choose(pilot, screen, 4)
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            await pilot.pause()
            await submit(app, pilot, {"action": "select", "reviewer": "synthetic-reviewer"})
            selected = screen.session.review_read()[3]["requirements"][rid]
            candidate_id = selected["selected_candidate_id"]
            assert candidate_id in selected["candidates"]
            candidate_text = selected["candidates"][candidate_id]["text"]
            receipt_status = screen.session.candidate_validation_status(rid, candidate_id)
            assert receipt_status["state"] == "COMPLETED"
            # The original SRS contains an unresolved placeholder. Its source
            # receipt must remain inconclusive; the confirmed answer is separate
            # attributed human evidence consumed by the approval assessment.
            assert receipt_status["verdict"] == "INCONCLUSIVE"
            receipt_context = screen.session.candidate_grounding_context()
            assert candidate_id in receipt_context.receipts
            receipt_path, receipt_sha256 = receipt_context.receipts[candidate_id]
            from c1_requirement_quality.rag.candidate_validation import load_candidate_validation
            receipt = load_candidate_validation(receipt_path, screen.session.current, screen.session.source,
                rid, candidate_text, expected_sha256=receipt_sha256, analyser_factory=factory)
            assert receipt["binding"]["candidate_id"] == candidate_id
            assert receipt["binding"]["requirement_id"] == rid
            assert receipt["binding"]["source_sha256"] == screen.session.read()[2]["sha256"]
            assert receipt["candidate_text"] == candidate_text
            assessment = screen.session.approval_assessment(rid)
            assert assessment["approval_eligible"]
            assert assessment["evaluation"]["grounding"]["meaning_preservation"]["status"] == \
                "traceable_to_explicit_human_clarification"
            await choose(pilot, screen, 7)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, ReviewForm)
            parent_snapshot = screen.session.current
            await submit(app, pilot, {"reviewer": "synthetic-reviewer"})
            intent = screen.session.approval_intents()[-1]
            assert intent["active"]
            assert intent["eligibility"]["candidate_id"] == candidate_id
            assert intent["eligibility"]["evaluation"]["grounding"]["validation_binding"] == receipt["binding"]
            assert screen.session.current == parent_snapshot  # approval intent is not publication
            await choose(pilot, screen, 10)
            await submit(app, pilot, {"reviewer": "synthetic-reviewer"})
            published, _, published_manifest, published_state = screen.session.read()
            assert published["requirements"][0]["bdd_ready"], screen.query_one("#operation-status", Static).content
            assert published["requirements"][0]["human_decision"] == "approved"
            assert published["requirements"][0]["final_text"] == candidate_text
            assert published_manifest["rag_ancestry_version"] == 1
            assert published_state["rag_publication"]["approval_intent_sha256s"]
            await choose(pilot, screen, 11)
            await submit(app, pilot, {"destination": str(export), "format": "all"})
            assert isinstance(app.screen, Details)
            await pilot.press("escape")
            await pilot.resize_terminal(80, 30)
            await pilot.pause()
            assert "narrow" in screen.classes
            await pilot.press("ctrl+s")
            assert isinstance(app.screen, Dashboard)
            menu = app.screen.query_one("#main-menu", OptionList)
            menu.highlighted = 1
            menu.focus()
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, SessionsScreen)
            sessions = app.screen.query_one("#sessions", OptionList)
            assert sessions.option_count == 1
            sessions.highlighted = 0
            sessions.focus()
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, SessionScreen)
            resumed_in_ui = app.screen.session
            assert resumed_in_ui.current == screen.session.current
    run_journey(journey())
    session = DemoSession(next(root.glob("session-*")), analyser_factory=factory)
    resumed = DemoSession(session.workspace, analyser_factory=factory)
    assert resumed.read()[0]["requirements"][0]["final_text"] == "The system shall wait for 2 seconds."
    contract = json.loads((export / "c1/validated_requirements.json").read_text())
    assert contract == resumed.read()[0]
    from c1_requirement_quality.contract import validate_contract_artifact
    validate_contract_artifact(contract)
    assert (export / "refined_srs.docx").is_file()
    assert (export / "decision_report.json").is_file()
    assert (export / "traceability_report.json").is_file()


def test_cloud_consent_cancel_never_calls_provider(review, tmp_path):
    class Forbidden:
        def verify_availability(self):
            pytest.fail("Cancelled cloud action must not probe the provider")
    async def journey():
        app = C1App(session=review[0], root=tmp_path, analyser_factory=review[4], groq_backend=Forbidden())
        async with app.run_test(size=(100, 36)) as pilot:
            await choose(pilot, app.screen, 13)
            assert isinstance(app.screen, ReviewForm)
            await pilot.press("escape")
            await app.workers.wait_for_complete()
            assert isinstance(app.screen, SessionScreen)
    run_journey(journey())


@pytest.mark.parametrize("size", [(120, 42), (40, 18)])
@pytest.mark.parametrize("outcome", ["completed", "failed"])
def test_analysis_stage_display_and_review_gate(tmp_path, monkeypatch, size, outcome):
    from types import SimpleNamespace
    from textual.containers import VerticalScroll
    from textual.widgets import Button, ProgressBar
    from c1_requirement_quality.tui import AnalysisScreen
    from c1_requirement_quality.wizard import STAGES

    # Drive the existing UI callbacks without running models or creating a session.
    monkeypatch.setattr(AnalysisScreen, "analyse", lambda self: None)
    async def journey():
        app = C1App(root=tmp_path / "sessions")
        async with app.run_test(size=size) as pilot:
            screen = AnalysisScreen(tmp_path / "synthetic.md")
            await app.push_screen(screen)
            await pilot.pause()
            stages = screen.query_one("#stages", Static)
            current = screen.query_one("#analysis-current", Static)
            progress = screen.query_one(ProgressBar)
            button = screen.query_one("#open-review", Button)
            assert stages.content.plain.splitlines() == ["[ ] " + label for label in STAGES.values()]
            assert stages.content.plain.isascii()
            assert progress.progress == 0 and progress.percentage == 0
            assert progress.show_percentage and button.disabled

            screen.stage("read", "running", "")
            assert current.content == STAGES["read"]
            screen.stage("read", "completed", "Source bytes archived")
            screen.stage("extract", "completed", "3 requirements identified")
            assert current.content == "3 requirements identified"
            screen.stage("quality", "completed", "Rule-based checks")
            detail = "Deterministic grounding and consistency"
            screen.stage("grounding", "running", detail)
            assert current.content == detail
            assert "[OK] " + STAGES["quality"] in stages.content.plain
            assert "[>] " + STAGES["grounding"] in stages.content.plain
            assert "[ ] " + STAGES["ml"] in stages.content.plain
            assert stages.content.get_style_at_offset(app.console, stages.content.plain.index("[>]")).reverse
            assert progress.progress == 3 and progress.percentage == pytest.approx(3 / 7)
            assert screen.busy and button.disabled
            await pilot.press("escape")
            assert app.screen is screen  # A running analysis still protects navigation.
            assert current.region.bottom <= screen.query_one("#analysis-details").region.y
            assert current.region.right <= size[0]

            workspace = tmp_path / "synthetic-session"
            if outcome == "failed":
                screen.stage("grounding", "failed", "Synthetic offline error")
                screen.failed(workspace, "Synthetic offline error")
                assert "[X] " + STAGES["grounding"] in stages.content.plain
                assert "[ ] " + STAGES["ml"] in stages.content.plain
                result = screen.query_one("#analysis-result", Static).content
                assert "Existing data preserved" in result and "Synthetic offline error" in result
                assert str(workspace) in result and button.disabled
                assert progress.progress == 3
            else:
                for key in ("grounding", "tier", "ml", "review"):
                    screen.stage(key, "completed", STAGES[key])
                assert progress.percentage == 1 and button.disabled
                screen.ready(SimpleNamespace(workspace=workspace))
                assert stages.content.plain.count("[OK]") == 7
                assert "Analysis complete" in current.content and not button.disabled
                assert str(workspace) in screen.query_one("#analysis-result", Static).content
            assert not screen.busy
            await pilot.pause()
            assert screen.query_one("#analysis-details", VerticalScroll).max_scroll_x == 0
            assert progress.region.right <= size[0]
            assert button.region.bottom <= size[1] - 1
    run_journey(journey())


def test_import_progress_uses_actual_stage_events_with_injected_models(context, tmp_path, monkeypatch):
    """Exercise the actual Textual import/preview/mandatory-RAG start route.

    The companion selectable-review UI test uses the same supported import
    boundary and continues through candidate evidence, publication, and export.
    """
    from c1_requirement_quality import cli
    from c1_requirement_quality.ml.ml_defect_classifier import EXPERIMENT2_FILES, EXPERIMENT2_LABELS
    from types import SimpleNamespace
    from c1_requirement_quality.tui import AnalysisScreen
    _, _, _, _, control, factory = context
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    class Classifier:
        model_name = "distilbert-requirement-defects"
        def validate_checkpoint(self):
            return {"mapping_status": "VERIFIED", "checkpoint_sha256": EXPERIMENT2_FILES["model.safetensors"],
                    "mapping_provenance": "Injected test adapter; no actual model inference"}
        def classify(self, text, *, requirement_id):
            return SimpleNamespace(to_dict=lambda: {**self.validate_checkpoint(), "requirement_id": requirement_id,
                "text": text, "scores": {label: 0.2 for label in EXPERIMENT2_LABELS}, "threshold_applied": None,
                "predicted_defects": [], "model_name": self.model_name, "token_limit": 128, "truncated": False})
    source = tmp_path / "preview.md"
    source.write_text("# Requirements\n1. The system shall retain logs.\n")
    original = source.read_bytes()
    async def journey():
        analysis_finished = asyncio.Event()
        original_ready, original_failed = AnalysisScreen.ready, AnalysisScreen.failed
        def ready(screen, session):
            original_ready(screen, session)
            analysis_finished.set()
        def failed(screen, workspace, error):
            original_failed(screen, workspace, error)
            analysis_finished.set()
        monkeypatch.setattr(AnalysisScreen, "ready", ready)
        monkeypatch.setattr(AnalysisScreen, "failed", failed)
        app = C1App(root=tmp_path / "sessions", classifier=Classifier(), analyser_factory=factory)
        async with app.run_test(size=(120, 42)) as pilot:
            await pilot.press("enter")
            app.screen.query_one(Input).value = str(source)
            await pilot.click("#preview")
            await pilot.click("#analyse")
            # Mount may register the worker after a worker-manager snapshot.
            # Wait for the real terminal UI callback, including the failure path.
            await asyncio.wait_for(analysis_finished.wait(), timeout=30)
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, AnalysisScreen)
            assert all(state == "completed" for state in app.screen.states.values()), (
                app.screen.states, str(app.screen.query_one("#analysis-result", Static).render()))
            await pilot.click("#open-review")
            from c1_requirement_quality.tui import QualitySummaryScreen
            assert isinstance(app.screen, QualitySummaryScreen)
            await pilot.pause()
            await app.workers.wait_for_complete()
            await pilot.click("#start-guided-review")
            await pilot.pause()
            await app.workers.wait_for_complete()
            assert isinstance(app.screen, SessionScreen)
            session = app.screen.session
            data, _, manifest, _ = session.read()
            # This test covers import/analysis stage events and provenance. The
            # selectable-review test above exercises the complete UI journey.
            assert session.meta["mandatory_rag"] is True
            assert manifest["rag_policy"] == "c1-initial-rag-v1"
            assert manifest["sha256"] == hashlib.sha256(original).hexdigest()
            assert session.source.read_bytes() == original
            assert data["requirements"][0]["requirement_id"]
            assert data["requirements"][0]["original_text"] == "The system shall retain logs."
            assert (session.current.parent / "rag_diagnostics.json").is_file()
            assert control["analyses"] > 0
            assert app.screen.session.initial_ml_predictions()
            await pilot.press("ctrl+s", "down", "enter")
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, SessionScreen)
            assert app.screen.session.read()[0]["requirements"][0]["original_text"] == "The system shall retain logs."
    run_journey(journey())
    assert source.read_bytes() == original


def test_api_failure_retains_review_and_reports_no_success(review, tmp_path):
    from c1_requirement_quality.groq_generator import GroqGenerationError
    class Failing:
        def verify_availability(self):
            raise GroqGenerationError("Synthetic provider timeout; no content request")
    before = review[0].current.read_bytes()
    events = list(review[0].events)
    async def journey():
        app = C1App(session=review[0], root=tmp_path, analyser_factory=review[4], groq_backend=Failing())
        async with app.run_test(size=(100, 38)) as pilot:
            screen = app.screen
            await choose(pilot, screen, 13)
            await submit(app, pilot, {"recipients": ["groq"], "reviewer": "synthetic-external-reviewer"})
            assert isinstance(app.screen, SessionScreen)
            assert "timeout" in str(screen.query_one("#operation-status", Static).render())
    run_journey(journey())
    resumed = DemoSession(review[0].workspace, analyser_factory=review[4])
    assert resumed.current.read_bytes() == before and resumed.events == events


def test_rag_review_selects_huggingface_as_primary_with_separate_consent(review, tmp_path, monkeypatch):
    from c1_requirement_quality.qwen_provider import HybridQwenBackend
    monkeypatch.setattr("c1_requirement_quality.qwen_provider.configuration_status", lambda: {
        "primary_model": "qwen/qwen3.8-27b",
        "fallback_model": "Qwen/Qwen2.5-Coder-7B-Instruct:nscale",
    })
    captured = {}
    class FakeBackend:
        provider = "hf:nscale"
        model = "Qwen/Qwen2.5-Coder-7B-Instruct:nscale"
        def verify_availability(self):
            raise RuntimeError("synthetic route stop before content generation")
    def selected_backend(cls, manifest, consent, *, progress=None, provider="groq", allow_fallback=True):
        captured.update(provider=provider, recipients=sorted(consent.recipients),
                        allow_fallback=allow_fallback, source_sha256=consent.source_sha256)
        return FakeBackend()
    monkeypatch.setattr(HybridQwenBackend, "from_environment", classmethod(selected_backend))
    async def journey():
        app = C1App(session=review[0], root=tmp_path, analyser_factory=review[4])
        async with app.run_test(size=(100, 38)) as pilot:
            screen = app.screen
            await choose(pilot, screen, 13)
            assert isinstance(app.screen, ReviewForm)
            await submit(app, pilot, {"recipients": ["hf:nscale"], "reviewer": "synthetic-reviewer"})
            assert isinstance(app.screen, SessionScreen)
    run_journey(journey())
    assert captured["provider"] == "hf:nscale"
    assert captured["recipients"] == ["hf:nscale"]
    assert captured["allow_fallback"] is False
    assert captured["source_sha256"] == review[0].read()[2]["sha256"]


def test_interactive_cli_dispatches_to_textual(monkeypatch):
    import sys
    from unittest.mock import Mock
    from c1_requirement_quality import cli, tui
    launch = Mock(return_value=0)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(tui, "launch", launch)
    assert cli.main([]) == 0
    launch.assert_called_once_with(root=None)


def test_selectable_consistency_evidence_is_saved_only_with_confirmation(context, tmp_path, monkeypatch):
    from c1_requirement_quality import cli
    from textual.widgets import SelectionList
    _, _, _, _, _, factory = context
    source = tmp_path / "pair.md"
    source.write_text("# Requirements\n1. The system shall retain logs.\n2. The user shall view reports.\n")
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    cli.run(source, tmp_path / "pair", "RUN-20261020-120000-tuiu", registry_path=tmp_path / "pair-registry.json",
            grounding_mode="rag", mandatory_rag=True)
    session = DemoSession.create(tmp_path / "pair-review", artifact=tmp_path / "pair/c1/validated_requirements.json", source=source)
    session = DemoSession(session.workspace, analyser_factory=factory)
    async def journey():
        app = C1App(session=session, root=tmp_path, analyser_factory=factory)
        async with app.run_test(size=(120, 46)) as pilot:
            owner = app.screen
            await choose(pilot, owner, 6)
            app.screen.query_one("#all-pairs", Checkbox).value = True
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            values = {"decision": "not_applicable", "scope": "Entire synthetic pair",
                "conditions": "No shared condition", "rationale": "The reviewed obligations concern different actions",
                "coverage": "complete", "reviewer": "synthetic-reviewer"}
            app.screen.query_one(SelectionList).select_all()
            await submit(app, pilot, values, confirm=False)
            assert not owner.session.events
            await submit(app, pilot, values)
            assert isinstance(app.screen, SessionScreen)
            assert owner.session.consistency_pairs(gate_policy=True)[0]["decision"] == "not_applicable"
    run_journey(journey())
