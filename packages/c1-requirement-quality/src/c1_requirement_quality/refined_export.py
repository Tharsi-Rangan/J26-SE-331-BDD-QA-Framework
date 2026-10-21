"""Readable exports from authenticated snapshots; never grant readiness."""
from __future__ import annotations

import json
import tempfile
from collections import Counter
from pathlib import Path

from c1_requirement_quality.source_integrity import sha256


def export_refined_srs(session, out: Path, *, include_handoff: bool = False, formats=None):
    """Create a fresh DOCX/report bundle. Unpublished drafts remain original text."""
    from docx import Document
    from c1_requirement_quality.demo_workflow import DemoSession
    enabled = set(formats) if formats is not None else ({"docx", "quality", "json", "decisions", "traceability"}
        if include_handoff else {"docx", "quality"})
    if not enabled or enabled - {"docx", "quality", "json", "decisions", "traceability"}:
        raise ValueError("Select supported nonempty export formats")
    session = DemoSession(session.workspace, analyser_factory=getattr(session, "_analyser_factory", None))
    if out.exists():
        raise FileExistsError("Export folder already exists; choose a new folder")
    data, _, manifest, state = session.read()
    from c1_requirement_quality.ingest.dispatcher import load_srs_document
    source_items = load_srs_document(session.source).requirements
    draft = session.review_read()[3]
    initial_rag = []
    if manifest.get("rag_policy"):
        from c1_requirement_quality.workflow_persistence import MAX_SNAPSHOT_ANCESTORS, _reject_ancestry_reparse
        root, ledger = session.current, state
        for _ in range(MAX_SNAPSHOT_ANCESTORS):
            parent = ledger.get("parent")
            if parent is None:
                break
            root = root.parent / parent["artifact_path"]
            _reject_ancestry_reparse(root)
            workflow = root.parent / "internal/workflow_snapshot.json"
            _reject_ancestry_reparse(workflow)
            raw = workflow.read_bytes()
            if sha256(raw) != parent["workflow_sha256"]:
                raise ValueError("Report ancestor workflow digest mismatch")
            ledger = json.loads(raw)
        else:
            raise ValueError("Report ancestry exceeds verification limit")
        path = root.parent / "rag_diagnostics.json"
        _reject_ancestry_reparse(path)
        raw = path.read_bytes()
        if sha256(raw) != manifest["rag_diagnostics_sha256"]:
            raise ValueError("Report original RAG evidence digest mismatch")
        initial_rag = json.loads(raw)
    initial_by_id = {item["requirement_id"]: item for item in initial_rag}
    published_intents = [event for event in session.events if event["kind"] == "approval_intent"
        and event["sha256"] in state.get("rag_publication", {}).get("approval_intent_sha256s", [])]
    active_intents = [event for event in session.approval_intents() if event["active"]] if manifest.get("rag_policy") else []
    approved_unpublished = {event["action"]["requirement_id"] for event in active_intents}
    from c1_requirement_quality.consistency_review import review_focus
    from c1_requirement_quality.validation_lifecycle import clarification_resolution
    cases = [{"pair_id": p["pair_id"], "requirement_ids": p["requirement_ids"],
              "label": review_focus(p)[1], "rationale": review_focus(p)[2], "decision": p["decision"],
              "deterministic_result": p["current_deterministic"]["classification"], "decision_effect": "none"}
             for p in session.consistency_pairs(gate_policy=True)
             if review_focus(p)[0] < 3 and p["decision"] in {"unresolved", "conflict_confirmed"}]
    case_ids = {rid for case in cases for rid in case["requirement_ids"]}
    rows = []
    before = Counter()
    after = Counter()
    for row in data["requirements"]:
        rid = row["requirement_id"]
        record = state["requirements"][rid]
        baseline = record["original_assessment"]
        before.update(d["type"] for d in baseline.get("defects") or [])
        approved = row["human_decision"] in {"approved", "edited", "not_required"} and row["validation"]["status"] == "passed"
        display_defects = row["defects"] if approved else baseline.get("defects") or []
        after.update(d["type"] for d in display_defects)
        # The snapshot loader has independently verified any initial-RAG approval.
        final = row["final_text"] if approved else row["original_text"]
        pending = draft["requirements"][rid]
        selected = pending["candidates"].get(pending["selected_candidate_id"])
        status = "approved" if approved else "rejected" if row["human_decision"] == "rejected" or selected and selected["status"] == "REJECTED" else "unresolved"
        unresolved = clarification_resolution(pending, row["original_text"], [])["unresolved_questions"]
        workflow_status = ("published" if approved and row["bdd_ready"] else
            "approved_unpublished" if rid in approved_unpublished else "rejected" if status == "rejected" else
            "clarification_pending" if unresolved or pending["clarification_requested"] else
            "consistency_pending" if rid in case_ids else "verification_blocked")
        rows.append({"requirement_id": rid, "source_location": row.get("source"),
            "source_document_item": next((item.doc_item_number for item in source_items
                if item.raw_text == row["original_text"] and item.to_source_dict() == row.get("source")), None),
            "original_text": row["original_text"], "final_text": final,
            "status": status, "workflow_status": workflow_status, "human_decision": row["human_decision"],
            "unresolved_questions": unresolved,
            "tier": row["tier"] if approved else baseline.get("tier", row["tier"]),
            "defects": display_defects, "original_defects": baseline["defects"],
            "candidate_review": copy_candidates(pending["candidates"]),
            "grounding": row["grounding"] if approved else baseline.get("grounding") or row["grounding"],
            "consistency": row["consistency"] if approved else baseline.get("consistency") or row["consistency"],
            "validation": row["validation"],
            "original_rag_evidence": initial_by_id.get(rid),
            "bdd_ready": bool(approved and row["bdd_ready"]), "selected_candidate_id": row.get("selected_candidate_id"),
            "clarifications": {"questions": list(pending["questions"].values()), "answers": pending["answers"],
                               "basis": "session_review_not_source_evidence"},
            "approval_intent_sha256s": [event["sha256"] for event in published_intents
                                       if event["action"]["requirement_id"] == rid]})
    counts = Counter(r["status"] for r in rows)
    report = {"report_version": 1, "source": {"filename": manifest["original_filename"],
        "document_id": manifest["document_id"], "sha256": manifest["sha256"]},
        "artifact": {"path": str(session.current), "sha256": manifest["artifact_sha256"],
                     "snapshot_id": state["snapshot_id"], "workflow_sha256": manifest.get("workflow_sha256")},
        "scope": "readable inspection export; readiness derives only from the authenticated C1 snapshot",
        "summary": {"total_requirements": len(rows), "approved": counts["approved"], "rejected": counts["rejected"],
            "unresolved": counts["unresolved"], "bdd_ready": sum(r["bdd_ready"] for r in rows),
            "quality_issues_before": sum(before.values()), "quality_issues_after": sum(after.values()),
            "smell_categories_before": dict(before), "smell_categories_after": dict(after),
            "tiers": dict(Counter(r["tier"] for r in rows)),
            "grounding_outcomes": dict(Counter(r["grounding"]["status"] for r in rows)),
            "contradictions": sum(r["consistency"]["status"] == "conflict" or r["tier"] == "TIER_3_ESCALATE" for r in rows)},
        "requirements": rows}
    report["initial_rag_diagnostics"] = initial_rag
    report["summary"]["workflow_statuses"] = dict(Counter(r["workflow_status"] for r in rows))
    report["consistency_review_cases"] = cases
    report["approved_unpublished_intents"] = active_intents
    intent_ids = state.get("rag_publication", {}).get("approval_intent_sha256s", [])
    report["published_candidate_checks"] = [e["eligibility"] for e in session.events
        if e["kind"] == "approval_intent" and e["sha256"] in intent_ids]
    if session.meta.get("mandatory_ml"):
        report["ml_diagnostics"] = session.initial_ml_predictions()
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".c1-export-pending-", dir=out.parent))
    document = Document()
    document.add_heading("Refined Software Requirements Specification", 0)
    document.add_paragraph("Source: " + manifest["original_filename"])
    document.add_paragraph("Source SHA-256: " + manifest["sha256"])
    document.add_paragraph("Snapshot: " + state["snapshot_id"])
    summary = report["summary"]
    lines = ["# C1 Quality and Traceability Report", "", "Source: " + manifest["original_filename"],
             "Snapshot: " + state["snapshot_id"], "", json.dumps(summary, indent=2, ensure_ascii=False), ""]
    document.add_heading("Quality summary", 1)
    document.add_paragraph(f"Requirements: {len(rows)}; approved: {counts['approved']}; rejected: {counts['rejected']}; unresolved: {counts['unresolved']}; BDD-ready: {summary['bdd_ready']}.")
    document.add_paragraph(f"Quality findings: {summary['quality_issues_before']} before, {summary['quality_issues_after']} after. Unsupported details are not filled in.")
    for row in rows:
        document.add_heading(row["requirement_id"] + " — " + row["status"].upper(), 1)
        if row["source_document_item"]:
            document.add_paragraph("Original document ID: " + row["source_document_item"])
        document.add_paragraph(row["final_text"])
        document.add_paragraph("Original: " + row["original_text"])
        document.add_paragraph(f"Tier: {row['tier']}; approval: {row['human_decision']}; BDD-ready: {row['bdd_ready']}.")
        document.add_paragraph("Current workflow: " + row["workflow_status"] + ". Approval intents do not change published wording.")
        document.add_paragraph("Grounding: " + row["grounding"]["status"] + "; consistency: " + row["consistency"]["status"])
        outcomes = Counter(item.get("outcome", "unresolved") for item in (row["original_rag_evidence"] or {}).get("diagnostics", []))
        if outcomes:
            document.add_paragraph("Original SRS grounding outcomes: " + str(dict(outcomes)))
        for question in row["clarifications"]["questions"]:
            document.add_paragraph("Clarification (" + question["status"] + "): " + question["text"])
        for answer in row["clarifications"]["answers"]:
            document.add_paragraph("Human answer (" + answer["actor_id"] + "): " + answer["answer"])
        lines.extend(["## " + row["requirement_id"] + " — " + row["status"].upper(),
            "Original document ID: " + (row["source_document_item"] or "not specified"),
            "Current workflow: " + row["workflow_status"],
            "Original: " + row["original_text"], "Final: " + row["final_text"],
            "Tier: " + row["tier"], "BDD-ready: " + str(row["bdd_ready"]),
            "Grounding: " + json.dumps(row["grounding"], ensure_ascii=False),
            "Original RAG evidence: " + json.dumps(row["original_rag_evidence"], ensure_ascii=False),
            "Consistency: " + json.dumps(row["consistency"], ensure_ascii=False),
            "Quality issues: " + json.dumps(row["defects"], ensure_ascii=False),
            "Clarifications: " + json.dumps(row["clarifications"], ensure_ascii=False), ""])
    names = []
    if "docx" in enabled:
        document.save(stage / "refined_srs.docx")
        names.append("refined_srs.docx")
    if "quality" in enabled:
        (stage / "quality_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        (stage / "quality_report.md").write_text("\n".join(lines), encoding="utf-8")
        names.extend(["quality_report.json", "quality_report.md"])
    if enabled & {"json", "decisions", "traceability"}:
        # Copy the authenticated contract bytes, not the display-only draft.
        # C2 consumes bdd_ready rows; blocked rows stay present and non-ready.
        raw = session.current.read_bytes()
        if sha256(raw) != manifest["artifact_sha256"]:
            raise ValueError("Handoff artifact changed during export")
        from c1_requirement_quality.contract import validate_contract_artifact
        validate_contract_artifact(json.loads(raw))
        if "json" in enabled:
            target = stage / "c1/validated_requirements.json"
            target.parent.mkdir()
            target.write_bytes(raw)
            source_target = stage / "c1/internal/source" / manifest["original_filename"]
            source_target.parent.mkdir(parents=True)
            original_bytes = session.source.read_bytes()
            if sha256(original_bytes) != manifest["sha256"]:
                raise ValueError("Handoff source changed during export")
            source_target.write_bytes(original_bytes)
            names.append("c1/validated_requirements.json")
        decisions = {"artifact": report["artifact"], "scope": report["scope"],
            "requirements": [{k: r[k] for k in ("requirement_id", "status", "human_decision",
                "workflow_status", "unresolved_questions", "clarifications", "approval_intent_sha256s", "candidate_review")} for r in rows]}
        traceability = {"source": report["source"], "artifact": report["artifact"],
            "notice": "C2 handoff copy. Resume and provenance verification use the originating session and run family.",
            "requirements": [{k: r[k] for k in ("requirement_id", "source_document_item", "source_location",
                "original_text", "final_text", "status", "bdd_ready")} for r in rows]}
        for name, value in (("decision_report.json", decisions), ("traceability_report.json", traceability)):
            if ("decisions" if name == "decision_report.json" else "traceability") not in enabled:
                continue
            (stage / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            names.append(name)
    latest, _, current_manifest, current_state = session.read()
    if latest != data or current_manifest != manifest or current_state != state or session.review_read()[3] != draft:
        raise ValueError("Snapshot or review changed during export; staged files retained")
    if out.exists():
        raise FileExistsError(out)
    stage.rename(out)
    return {name: out / name for name in names}


def copy_candidates(candidates):
    return [{"candidate_id": cid, "text": item["text"], "review_status": item["status"],
             "validation_error": item.get("validation_error"), "proposal": item.get("proposal")}
            for cid, item in candidates.items()]
