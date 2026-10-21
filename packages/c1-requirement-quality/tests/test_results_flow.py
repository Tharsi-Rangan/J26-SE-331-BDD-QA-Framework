"""Real export services over disposable synthetic sessions and injected test models."""
import json

from docx import Document

from c1_requirement_quality import cli
from c1_requirement_quality.contract import validate_contract_artifact
from c1_requirement_quality.demo_workflow import DemoSession
from c1_requirement_quality.refined_export import export_refined_srs
from test_candidate_validation import context
from test_grounded_review_intents import review


def test_approved_unpublished_report_keeps_handoff_and_docx_non_ready(review, tmp_path):
    session, rid, _, _, _ = review
    result = session.prepare_review_batch([rid])
    cid = result["requirements"][0]["recommendation"]["recommended_candidate_id"]
    session.review_action({"requirement_id": rid, "selected_candidate_id": cid}, "synthetic-reviewer", True)
    session.approve_review_batch({rid: cid}, "synthetic-reviewer", True)
    before = session.current.read_bytes(), session.source.read_bytes()
    out = tmp_path / "unpublished-export"
    export_refined_srs(session, out, include_handoff=True)
    report = json.loads((out / "quality_report.json").read_bytes())
    assert report["requirements"][0]["workflow_status"] == "approved_unpublished"
    assert not report["requirements"][0]["bdd_ready"]
    handoff = json.loads((out / "c1/validated_requirements.json").read_bytes())
    validate_contract_artifact(handoff)
    assert not handoff["requirements"][0]["bdd_ready"]
    assert (out / "c1/validated_requirements.json").read_bytes() == before[0]
    assert "approved_unpublished" in "\n".join(p.text for p in Document(out / "refined_srs.docx").paragraphs)
    assert (session.current.read_bytes(), session.source.read_bytes()) == before


def test_mixed_published_and_unresolved_export_keeps_originals_and_source(context, tmp_path, monkeypatch):
    _, _, _, _, control, factory = context
    source = tmp_path / "mixed.md"
    source.write_text("# Requirements\n1. The system shall retain logs.\n2. The system must retain logs.\n", encoding="utf-8")
    control["passages"] = ["The system shall retain logs."]
    monkeypatch.setattr(cli, "RAGGroundingAnalyser", factory)
    cli.run(source, tmp_path / "run", "RUN-20261021-120000-mix1", registry_path=tmp_path / "registry.json",
            grounding_mode="rag", mandatory_rag=True)
    session = DemoSession.create(tmp_path / "s", artifact=tmp_path / "run/c1/validated_requirements.json", source=source)
    session = DemoSession(session.workspace, analyser_factory=factory)
    rows = session.read()[0]["requirements"]
    a, b = [r["requirement_id"] for r in rows]
    original = source.read_bytes()
    session.review_action({"requirement_id": b, "clarification_questions": ["Which complete obligation should be confirmed?"]}, "synthetic-reviewer", True)
    prepared = session.prepare_review_batch([a])
    cid = prepared["requirements"][0]["recommendation"]["recommended_candidate_id"]
    session.review_action({"requirement_id": a, "selected_candidate_id": cid}, "synthetic-reviewer", True)
    session.approve_review_batch({a: cid}, "synthetic-reviewer", True)
    session.publish_approved("synthetic-publisher", True, requirement_ids=[a])
    out = tmp_path / "mixed-export"
    export_refined_srs(session, out, include_handoff=True)
    handoff = json.loads((out / "c1/validated_requirements.json").read_bytes())
    validate_contract_artifact(handoff)
    assert [r["bdd_ready"] for r in handoff["requirements"]] == [True, False]
    assert handoff["requirements"][1]["final_text"] == rows[1]["original_text"]
    report = json.loads((out / "quality_report.json").read_bytes())
    assert report["requirements"][0]["workflow_status"] == "published"
    assert report["requirements"][1]["workflow_status"] == "clarification_pending"
    assert source.read_bytes() == original
    assert DemoSession(session.workspace, analyser_factory=factory).read()[0] == handoff
