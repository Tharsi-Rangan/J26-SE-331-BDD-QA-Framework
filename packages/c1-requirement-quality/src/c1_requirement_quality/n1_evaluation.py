"""Source-bound scoring for independently annotated N1 candidate claims.

The evaluator consumes human annotation files only. Internal C1 validation fields
are retained as provenance in the candidate artifact but never used as labels.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any


SUPPORT = {"supported", "unsupported", "contradicted", "uncertain"}
ATTRIBUTION = {"correct", "incorrect", "not_applicable", "uncertain"}
MEANING = {"preserved", "not_preserved", "uncertain"}
ADDITION = {"yes", "no", "uncertain", "not_applicable"}
CLAIM_FIELDS = (
    "study_id", "dataset_id", "dataset_version", "source_document_id", "source_sha256", "split",
    "requirement_id", "condition_code", "blind_candidate_id", "candidate_sha256", "label_source", "independence_confirmed", "claim_id",
    "claim_text", "claim_type", "candidate_start", "candidate_end", "evidence_locator",
    "evidence_quote", "annotator_id", "protocol_version", "support_judgment",
    "unsupported_factual_addition", "evidence_attribution_judgment", "rationale", "annotation_timestamp",
)
CANDIDATE_FIELDS = (
    "study_id", "dataset_id", "dataset_version", "source_document_id", "source_sha256", "split",
    "requirement_id", "condition_code", "blind_candidate_id", "candidate_sha256", "annotator_id",
    "protocol_version", "meaning_preservation", "label_source", "independence_confirmed", "rationale", "annotation_timestamp",
)
QUALITY = {"yes", "no", "uncertain", "not_applicable", ""}
CANDIDATE_FIELDS_V3 = CANDIDATE_FIELDS[:-1] + ("quality_improvement", CANDIDATE_FIELDS[-1])


def _read_csv(path: str | Path, fields: tuple[str, ...]) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != fields:
            raise ValueError("Annotation CSV headers do not match the N1 evaluation schema")
        return [{k: (v or "").strip() for k, v in row.items()} for row in reader]


def _candidate_rows(sidecar: dict[str, Any], source_text: str) -> dict[str, dict[str, Any]]:
    contract = sidecar.get("contract")
    if contract not in {"c1.candidate-suggestions", "c1.experimental-ungrounded-proposals"}:
        raise ValueError("Expected a C1 candidate-suggestions or isolated experimental proposal artifact")
    if contract == "c1.experimental-ungrounded-proposals":
        flags = sidecar.get("experimental", {})
        if flags.get("arm") != "ungrounded-proposal-only-v1" or flags.get("publication_allowed") is not False:
            raise ValueError("Experimental proposal artifact lacks its non-publication boundary")
    found: dict[str, dict[str, Any]] = {}
    if not isinstance(sidecar.get("source_sha256"), str):
        raise ValueError("Candidate artifact lacks source SHA-256 binding")
    for req in sidecar.get("requirements", []):
        rid = req.get("requirement_id")
        if not isinstance(rid, str) or not rid:
            raise ValueError("Candidate artifact contains a requirement without an ID")
        original = req.get("original_text")
        if not isinstance(original, str) or not original or original not in source_text:
            raise ValueError("Candidate artifact original requirement is not present in the bound source SRS")
        for key in ("ranked_candidates", "diagnostic_suggestions", "rejected_candidates"):
            for candidate in req.get(key, []):
                cid = candidate.get("candidate_id")
                text = candidate.get("text")
                if not cid or not isinstance(text, str):
                    continue
                digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
                from c1_requirement_quality.refinement import stable_candidate_id
                if cid != stable_candidate_id(rid, text):
                    raise ValueError("Candidate identity does not match exact requirement/text")
                if cid in found:
                    raise ValueError("Duplicate candidate identity in sidecar")
                found[cid] = {"requirement_id": rid, "text": text, "sha256": digest,
                              "validation_status": key}
    return found


def _expected_condition(sidecar: dict[str, Any]) -> str:
    if sidecar.get("contract") == "c1.experimental-ungrounded-proposals":
        return "ungrounded_proposal_only_v1"
    mode = sidecar.get("generator", {}).get("grounding_mode_used")
    if mode not in {"lexical", "rag"}:
        raise ValueError("Candidate artifact lacks a recognized grounding condition")
    return f"{mode}_grounded"


def _verify_rag_session(sidecar: dict[str, Any], sidecar_path: str | Path,
                        session_workspace: str | Path, *, analyser_factory=None) -> None:
    """Replay DemoSession source/workflow and journal receipts for every RAG candidate."""
    from c1_requirement_quality.demo_workflow import DemoSession
    from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
    from c1_requirement_quality.workflow_persistence import current_candidate_references

    workspace = Path(session_workspace).resolve()
    artifact_path = Path(sidecar_path).resolve()
    expected_dir = (workspace / "sidecars").resolve()
    if artifact_path.parent != expected_dir or not artifact_path.name.startswith("review-generation-"):
        raise ValueError("RAG evaluation requires the original DemoSession review-generation sidecar")
    if json.loads(artifact_path.read_text(encoding="utf-8")) != sidecar:
        raise ValueError("RAG candidate sidecar input differs from its persisted bytes")
    session = DemoSession(workspace, analyser_factory=analyser_factory)
    data, _source_text, manifest, _ = session.read()
    _, _, draft_manifest, _ = session.review_read()
    draft = session.review_read()[3]
    if (manifest.get("rag_policy") != "c1-initial-rag-v1"
            or sidecar.get("input_sha256") != manifest.get("artifact_sha256")
            or sidecar.get("source_sha256") != manifest.get("sha256")
            or sidecar.get("workflow_sha256") != manifest.get("workflow_sha256")
            or draft_manifest.get("artifact_sha256") != manifest.get("artifact_sha256")
            or sidecar.get("review_basis_anchor") != session._review_anchor()
            or not isinstance(sidecar.get("review_basis_sha256"), str)
            or len(sidecar["review_basis_sha256"]) != 64):
        raise ValueError("RAG generation sidecar does not match the current journal-backed review snapshot")
    if sidecar.get("source_document", {}).get("name") != data.get("source_document", {}).get("name"):
        raise ValueError("RAG generation sidecar source document identity mismatch")
    context = VerifiedWorkflowContext(session.current, session.source)
    references = current_candidate_references(workspace, session.events, context,
        analyser_factory=analyser_factory, allow_stale_models=False)
    requirements = {row["requirement_id"]: row for row in data["requirements"]}
    for req in sidecar.get("requirements", []):
        rid = req["requirement_id"]
        if rid not in requirements:
            raise ValueError("RAG sidecar references an unknown source requirement")
        for key in ("ranked_candidates", "diagnostic_suggestions", "rejected_candidates"):
            for candidate in req.get(key, []):
                cid, text = candidate.get("candidate_id"), candidate.get("text")
                record_candidate = draft["requirements"][rid]["candidates"].get(cid)
                if not cid or not isinstance(text, str) or not record_candidate or record_candidate.get("text") != text:
                    raise ValueError("RAG candidate is not the exact journaled proposal text")
                registered = references.get(cid)
                if registered is None:
                    raise ValueError("RAG candidate lacks a current journal-registered evidence receipt")
                _, reference, receipt = registered
                # Some rejection records are written before validation fields
                # are copied into the sidecar. A journal receipt is mandatory;
                # duplicated sidecar fields, when present, must agree with it.
                grounding = candidate.get("grounding") or candidate.get("evaluation", {}).get("grounding") or {}
                if (reference["requirement_id"] != rid or reference["candidate_text"] != text
                        or reference["candidate_id"] != cid
                        or ("validation_receipt_sha256" in grounding
                            and grounding["validation_receipt_sha256"] != reference["receipt_sha256"])
                        or ("validation_binding" in grounding and grounding["validation_binding"] != receipt["binding"])
                        or ("models" in grounding and grounding["models"] != receipt["models"])):
                    raise ValueError("RAG candidate receipt does not match its artifact validation fields")


def _provenance(row: dict[str, str], manifest: dict[str, Any], dataset_id: str,
                dataset_version: str, split: str) -> None:
    expected = {"dataset_id": dataset_id, "dataset_version": dataset_version,
                "source_document_id": str(manifest["document_id"]),
                "source_sha256": str(manifest["sha256"]).lower(), "split": split}
    for key, value in expected.items():
        actual = row.get(key, "")
        matches = actual.lower() == value.lower() if key == "source_sha256" else actual == value
        if not matches:
            raise ValueError(f"N1 annotation {key} does not match frozen source/dataset provenance")
    if not row.get("study_id") or not row.get("protocol_version") or not row.get("annotator_id"):
        raise ValueError("N1 annotation requires study, protocol and annotator provenance")
    if not row.get("annotation_timestamp"):
        raise ValueError("N1 annotation timestamp is required")
    if row.get("label_source") not in {"independent_human", "synthetic_test_fixture"}:
        raise ValueError("N1 label_source must be independently declared")
    if row.get("independence_confirmed", "").lower() not in {"true", "false"}:
        raise ValueError("N1 independence_confirmed must be true or false")
    independent = row["label_source"] == "independent_human"
    if independent != (row["independence_confirmed"].lower() == "true"):
        raise ValueError("Independent N1 annotations require independence_confirmed=true; other sources require false")


def evaluate_n1(claim_rows: list[dict[str, str]], candidate_rows: list[dict[str, str]],
                sidecar: dict[str, Any], manifest: dict[str, Any], source_text: str,
                *, dataset_id: str, dataset_version: str, split: str,
                source_bytes: bytes | None = None, sidecar_path: str | Path | None = None,
                rag_session_workspace: str | Path | None = None, analyser_factory=None) -> dict[str, Any]:
    """Validate source/candidate joins and calculate descriptive human-label metrics."""
    digest_bytes = source_bytes if source_bytes is not None else source_text.encode("utf-8")
    if hashlib.sha256(digest_bytes).hexdigest().lower() != str(manifest.get("sha256", "")).lower():
        raise ValueError("Original SRS bytes do not match the source manifest hash")
    candidates = _candidate_rows(sidecar, source_text)
    expected_condition = _expected_condition(sidecar)
    if expected_condition == "rag_grounded":
        if sidecar_path is None or rag_session_workspace is None:
            raise ValueError("RAG N1 evaluation requires the original sidecar and journal-backed DemoSession workspace")
        _verify_rag_session(sidecar, sidecar_path, rag_session_workspace, analyser_factory=analyser_factory)
    if sidecar["source_sha256"].lower() != str(manifest.get("sha256", "")).lower():
        raise ValueError("Candidate artifact source hash does not match the source manifest")
    if not isinstance(manifest.get("artifact_sha256"), str) or not manifest["artifact_sha256"]:
        raise ValueError("Source manifest lacks the validated-requirements artifact hash")
    if str(sidecar.get("input_sha256", "")).lower() != manifest["artifact_sha256"].lower():
        raise ValueError("Candidate sidecar input hash does not match manifest-bound validated requirements")
    candidate_annotations: dict[tuple[str, str], dict[str, str]] = {}
    claim_annotations: dict[tuple[str, str, str], dict[str, str]] = {}
    for row in candidate_rows:
        _provenance(row, manifest, dataset_id, dataset_version, split)
        cid = row["blind_candidate_id"]
        candidate = candidates.get(cid)
        if candidate is None or candidate["requirement_id"] != row["requirement_id"]:
            raise ValueError("Candidate identity does not join to the stated requirement")
        if row.get("condition_code") != expected_condition:
            raise ValueError("N1 condition_code does not match the generated candidate artifact")
        if row["candidate_sha256"].lower() != candidate["sha256"]:
            raise ValueError("Candidate text hash mismatch")
        if row["meaning_preservation"] not in MEANING:
            raise ValueError("Unknown meaning-preservation judgment")
        if row.get("quality_improvement", "") not in QUALITY:
            raise ValueError("Unknown independent quality-improvement judgment")
        key = (cid, row["annotator_id"])
        if key in candidate_annotations:
            raise ValueError("Duplicate candidate-level annotation")
        candidate_annotations[key] = row
    for row in claim_rows:
        _provenance(row, manifest, dataset_id, dataset_version, split)
        cid = row["blind_candidate_id"]
        candidate = candidates.get(cid)
        if candidate is None or candidate["requirement_id"] != row["requirement_id"]:
            raise ValueError("Claim candidate identity does not join to the stated requirement")
        if row.get("condition_code") != expected_condition:
            raise ValueError("N1 condition_code does not match the generated candidate artifact")
        if row["candidate_sha256"].lower() != candidate["sha256"]:
            raise ValueError("Candidate text hash mismatch")
        if row["support_judgment"] not in SUPPORT:
            raise ValueError("Unknown support judgment; uncertain must be explicit")
        if row["evidence_attribution_judgment"] not in ATTRIBUTION:
            raise ValueError("Unknown evidence-attribution judgment")
        if row["unsupported_factual_addition"] not in ADDITION:
            raise ValueError("Unknown unsupported-factual-addition judgment")
        try:
            start, end = int(row["candidate_start"]), int(row["candidate_end"])
        except (ValueError, TypeError) as exc:
            raise ValueError("Claim annotation requires exact candidate character offsets") from exc
        if start < 0 or end <= start or candidate["text"][start:end] != row["claim_text"]:
            raise ValueError("Claim span does not match the exact candidate text")
        quote = row["evidence_quote"]
        if quote and quote not in source_text:
            raise ValueError("Reviewed evidence quote is absent from the source SRS")
        if row["support_judgment"] in {"supported", "contradicted"} and (not quote or not row["evidence_locator"]):
            raise ValueError("Decisive support labels require a source quote and locator")
        key = (cid, row["claim_id"], row["annotator_id"])
        if key in claim_annotations:
            raise ValueError("Duplicate claim annotation")
        if not row["claim_id"] or not row["rationale"]:
            raise ValueError("Claim ID and rationale are required")
        claim_annotations[key] = row

    support_counts = Counter(row["support_judgment"] for row in claim_annotations.values())
    claim_counts_by_candidate: dict[str, Counter] = {}
    addition_counts_by_candidate: dict[str, Counter] = {}
    attribution_counts_by_candidate: dict[str, Counter] = {}
    for (cid, _claim_id, _annotator), row in claim_annotations.items():
        claim_counts_by_candidate.setdefault(cid, Counter())[row["support_judgment"]] += 1
        addition_counts_by_candidate.setdefault(cid, Counter())[row["unsupported_factual_addition"]] += 1
        attribution_counts_by_candidate.setdefault(cid, Counter())[row["evidence_attribution_judgment"]] += 1
    decisive = [row for row in claim_annotations.values() if row["support_judgment"] in {"supported", "unsupported", "contradicted"}]
    factual = [row for row in claim_annotations.values() if row["claim_type"] == "factual"]
    additions = [row for row in factual if row["unsupported_factual_addition"] in {"yes", "no"}]
    attribution = [row for row in claim_annotations.values() if row["evidence_attribution_judgment"] in {"correct", "incorrect"}]
    meaning = [row["meaning_preservation"] for row in candidate_annotations.values() if row["meaning_preservation"] != "uncertain"]
    quality = [row.get("quality_improvement", "") for row in candidate_annotations.values()
               if row.get("quality_improvement", "") in {"yes", "no"}]
    sources = {row["label_source"] for row in list(claim_annotations.values()) + list(candidate_annotations.values())}
    if len(sources) > 1:
        raise ValueError("Use one annotation source type per N1 evaluation")
    label_source = next(iter(sources), None)
    annotation_rows = list(claim_annotations.values()) + list(candidate_annotations.values())
    if len({row["study_id"] for row in annotation_rows}) > 1 or len({row["protocol_version"] for row in annotation_rows}) > 1:
        raise ValueError("Evaluate one study and annotation protocol per N1 invocation")
    research_status = ("Not Evaluated" if label_source in {None, "synthetic_test_fixture"}
                       else "Evaluated on supplied independent human labels")
    metrics = {
        "evaluation_version": 1, "research_metrics_status": research_status,
        "condition_code": expected_condition,
        "dataset_id": dataset_id, "dataset_version": dataset_version, "split": split,
        "source_document_id": manifest["document_id"], "source_sha256": manifest["sha256"],
        "source_requirement_ids": sorted(req["requirement_id"] for req in sidecar.get("requirements", [])),
        "candidate_inventory": [{"candidate_id": cid, "requirement_id": row["requirement_id"],
                                  "sha256": row["sha256"], "validation_status": row["validation_status"]}
                                 for cid, row in sorted(candidates.items())],
        "candidate_claim_judgments": {cid: dict(counts) for cid, counts in sorted(claim_counts_by_candidate.items())},
        "candidate_addition_judgments": {cid: dict(counts) for cid, counts in sorted(addition_counts_by_candidate.items())},
        "candidate_attribution_judgments": {cid: dict(counts) for cid, counts in sorted(attribution_counts_by_candidate.items())},
        "candidate_meaning_judgments": [{"candidate_id": cid, "meaning_preservation": row["meaning_preservation"]}
                                         for (cid, _annotator), row in sorted(candidate_annotations.items())],
        "candidate_quality_judgments": [{"candidate_id": cid, "quality_improvement": row.get("quality_improvement", "")}
                                         for (cid, _annotator), row in sorted(candidate_annotations.items())],
        "candidate_annotation_count": len(candidate_annotations), "claim_annotation_count": len(claim_annotations),
        "unannotated_candidate_count": max(0, len(candidates) - len({cid for cid, _ in candidate_annotations})),
        "candidates_without_claim_annotations": sorted(set(candidates) - {cid for cid, _, _ in claim_annotations}),
        "support_judgments": dict(support_counts),
        "decisive_support_rate": _ratio(sum(r["support_judgment"] == "supported" for r in decisive), len(decisive)),
        "unsupported_claim_rate": _ratio(sum(r["support_judgment"] == "unsupported" for r in decisive), len(decisive)),
        "contradicted_claim_rate": _ratio(sum(r["support_judgment"] == "contradicted" for r in decisive), len(decisive)),
        "unsupported_factual_addition_rate": _ratio(sum(r["unsupported_factual_addition"] == "yes" for r in additions), len(additions)),
        "unsupported_factual_addition_assessed": len(additions),
        "unsupported_factual_addition_yes_count": sum(r["unsupported_factual_addition"] == "yes" for r in additions),
        "evidence_attribution_accuracy": _ratio(sum(r["evidence_attribution_judgment"] == "correct" for r in attribution), len(attribution)),
        "evidence_attribution_assessed": len(attribution),
        "evidence_attribution_correct_count": sum(r["evidence_attribution_judgment"] == "correct" for r in attribution),
        "meaning_preservation_rate": _ratio(sum(v == "preserved" for v in meaning), len(meaning)),
        "meaning_preservation_assessed": len(meaning),
        "quality_improvement_rate": _ratio(sum(v == "yes" for v in quality), len(quality)),
        "quality_improvement_assessed": len(quality),
        "label_source": label_source,
        "notice": "Metrics use supplied human judgments only. C1 internal validator outputs are not used as labels; provenance declarations are not independently authenticated.",
    }
    if research_status == "Not Evaluated":
        metrics["synthetic_metrics"] = {key: metrics.pop(key) for key in (
            "support_judgments", "decisive_support_rate", "unsupported_claim_rate", "contradicted_claim_rate",
            "unsupported_factual_addition_rate", "unsupported_factual_addition_assessed",
            "evidence_attribution_accuracy", "evidence_attribution_assessed", "evidence_attribution_correct_count",
            "meaning_preservation_rate", "meaning_preservation_assessed", "quality_improvement_rate",
            "quality_improvement_assessed")}
    return metrics


def _ratio(n: int, d: int) -> float | None:
    return n / d if d else None


def evaluate_n1_files(sidecar_path: str | Path, manifest_path: str | Path, source_path: str | Path,
                      claims_path: str | Path | None, candidates_path: str | Path | None,
                      dataset_id: str, dataset_version: str, split: str, output_path: str | Path,
                      *, rag_session_workspace: str | Path | None = None, analyser_factory=None) -> dict[str, Any]:
    out = Path(output_path)
    if out.exists():
        raise FileExistsError("Refusing to overwrite existing N1 evaluation output")
    sidecar = json.loads(Path(sidecar_path).read_text(encoding="utf-8"))
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    source_bytes = Path(source_path).read_bytes()
    try:
        source_text = source_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("N1 evaluation source must use UTF-8 text; use the verified text extraction for binary SRS files") from exc
    if hashlib.sha256(source_bytes).hexdigest().lower() != str(manifest.get("sha256", "")).lower():
        raise ValueError("Source file hash does not match manifest")
    candidate_rows = []
    if candidates_path:
        with Path(candidates_path).open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if tuple(reader.fieldnames or ()) not in {CANDIDATE_FIELDS, CANDIDATE_FIELDS_V3}:
                raise ValueError("Candidate annotation CSV headers do not match a supported N1 schema")
            candidate_rows = [{key: (value or "").strip() for key, value in row.items()} for row in reader]
    result = evaluate_n1(_read_csv(claims_path, CLAIM_FIELDS) if claims_path else [],
                         candidate_rows,
                         sidecar, manifest, source_text, dataset_id=dataset_id,
                         dataset_version=dataset_version, split=split, source_bytes=source_bytes,
                         sidecar_path=sidecar_path, rag_session_workspace=rag_session_workspace,
                         analyser_factory=analyser_factory)
    result["candidate_artifact_sha256"] = hashlib.sha256(Path(sidecar_path).read_bytes()).hexdigest()
    result["annotation_files_sha256"] = {name: hashlib.sha256(Path(path).read_bytes()).hexdigest()
                                         for name, path in (("claims", claims_path), ("candidates", candidates_path)) if path}
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Score independently annotated, source-bound N1 candidates")
    parser.add_argument("--candidate-artifact", required=True)
    parser.add_argument("--source-manifest", required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument("--dataset-id", required=True)
    parser.add_argument("--dataset-version", required=True)
    parser.add_argument("--split", required=True)
    parser.add_argument("--claims")
    parser.add_argument("--candidate-reviews")
    parser.add_argument("--rag-session", help="DemoSession workspace; mandatory for RAG-grounded sidecars")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    result = evaluate_n1_files(args.candidate_artifact, args.source_manifest, args.source,
                               args.claims, args.candidate_reviews, args.dataset_id,
                               args.dataset_version, args.split, args.out,
                               rag_session_workspace=args.rag_session)
    print(result["research_metrics_status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
