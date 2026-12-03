"""Synthetic regression tests for the N3 research-evaluation harness."""
from __future__ import annotations

import copy
import csv
import hashlib
import json
import pytest

from c1_requirement_quality.pair_evaluation import (
    CSV_FIELDS, canonical_pair_id, evaluate_n3, evaluate_n3_files, read_annotation_csv,
    evaluate_n3_comparison, evaluate_n3_comparison_files, _v2_baseline_analyser,
    write_pinned_v2_diagnostics,
)


POLICY = "deterministic-consistency-policy-definitions-v3"
MANIFEST = {"document_id": "SYNTH-DOC-01", "sha256": "a" * 64}
DATASET = "synthetic-n3-test-fixture"


def pair(left, right, classification, applicability="potentially_related"):
    ids = [left, right]
    return {
        "requirement_ids": ids,
        "classification": classification,
        "explanation": "Synthetic test explanation.",
        "applicability": {
            "status": applicability,
            "reason": "Synthetic signal only.",
            "evidence": [
                {"requirement_id": left, "text": f"The system shall permit {left} to reserve a slot."},
                {"requirement_id": right, "text": f"The system shall deny {right} access to a slot."},
            ],
        },
    }


@pytest.fixture
def diagnostics():
    return {"policy_version": POLICY, "pairs": [
        pair("R1", "R2", "conflict"),
        pair("R3", "R4", "potential_conflict"),
        pair("R5", "R6", "unassessed", "insufficient_evidence"),
        pair("R7", "R8", "consistent"),
        pair("R9", "R10", "conflict"),
    ]}


def annotation(diagnostics, left, right, *, pair_class="conflict", applicability="applicable",
               relevance="yes", dataset=DATASET, sha=None, policy=POLICY):
    return {
        "dataset_id": dataset, "dataset_version": "synthetic-v1",
        "source_document_id": MANIFEST["document_id"], "source_sha256": sha or MANIFEST["sha256"],
        "split": "synthetic-test-only", "policy_version": policy,
        "pair_id": canonical_pair_id([left, right]), "left_requirement_id": left,
        "right_requirement_id": right, "annotator_id": "SYNTHETIC-TEST-FIXTURE-NOT-A-PERSON",
        "protocol_version": "n3-pair-adjudication-v1-draft", "label_source": "synthetic_test_fixture",
        "independence_confirmed": "false", "applicability_label": applicability,
        "final_pair_class": pair_class, "review_relevance": relevance,
        "conflict_subtype": "synthetic test only", "shared_actor": "synthetic actor",
        "shared_action": "synthetic action", "shared_object_or_attribute": "synthetic object",
        "unit": "", "left_value": "", "right_value": "", "left_bound_inclusive": "",
        "right_bound_inclusive": "", "condition_scope": "synthetic only", "left_condition": "",
        "right_condition": "", "temporal_scope": "", "organizational_scope": "",
        "exception_or_precedence": "", "evidence_left_locator": "synthetic://left",
        "evidence_left_quote": "Synthetic left evidence.", "evidence_right_locator": "synthetic://right",
        "evidence_right_quote": "Synthetic right evidence.", "missing_facts": "",
        "rationale": "Synthetic test label; not research ground truth.",
        "natural_or_planted": "synthetic", "annotation_timestamp": "2026-11-23T00:00:00Z",
    }


@pytest.fixture
def labels(diagnostics):
    return [
        annotation(diagnostics, "R1", "R2", pair_class="conflict"),
        annotation(diagnostics, "R3", "R4", pair_class="consistent_within_scope", relevance="yes"),
        annotation(diagnostics, "R5", "R6", pair_class="conflict", relevance="yes"),
        annotation(diagnostics, "R7", "R8", pair_class="consistent_within_scope", relevance="no"),
        annotation(diagnostics, "R9", "R10", pair_class="consistent_within_scope", relevance="no"),
    ]


def test_pair_matching_separates_applicability_conflict_and_review_ranking(diagnostics, labels):
    result = evaluate_n3(diagnostics, MANIFEST, DATASET, labels)
    assert result["policy_version"] == POLICY
    assert result["labelled_pair_coverage"] == 1
    assert result["research_metrics_status"] == "Not Evaluated"
    assert result["label_source"] == "synthetic_test_fixture"
    assert result["metrics"] is None
    conflict = result["synthetic_metrics"]["conflict_detection"]
    # Potential/unassessed outputs abstain; one confirmed prediction is a false positive.
    assert conflict["confusion_matrix_decisive_predictions_only"] == {"tp": 1, "fp": 1, "fn": 0, "tn": 1}
    assert conflict["prediction_abstentions"] == 2
    assert conflict["coverage"] == .6
    assert conflict["metrics_counting_conflict_abstentions_as_missed_positives"]["fn"] == 1
    assert conflict["metrics_counting_conflict_abstentions_as_missed_positives"]["recall"] == .5
    assert len(conflict["false_positive_pair_ids"]) == 1
    assert conflict["missed_conflict_abstention_pair_ids"] == [canonical_pair_id(["R5", "R6"])]
    app = result["synthetic_metrics"]["applicability_signal_evaluation"]
    assert app["metrics_on_decisive_signals"]["tp"] == 4
    assert app["metrics_counting_applicability_abstentions_as_missed_positives"]["fn"] == 1
    assert app["prediction_abstentions"] == 1
    assert result["synthetic_metrics"]["review_prioritization"]["queue_size"] == 3
    assert result["synthetic_metrics"]["review_prioritization"]["relevant_pairs_in_queue"] == 2
    assert "3" in result["synthetic_metrics"]["review_prioritization"]["precision_at_k"]
    # Potential conflict is still an abstention for conflict classification.
    assert result["synthetic_metrics"]["analyzer_summary"]["counts"]["potential_conflict"] == 1


def test_no_labels_reports_not_evaluated_and_only_descriptive_counts(diagnostics):
    result = evaluate_n3(diagnostics, MANIFEST, DATASET, [])
    assert result["research_metrics_status"] == "Not Evaluated"
    assert result["metrics"] is None
    assert result["analyzer_summary"]["counts"]["potential_conflict"] == 1
    assert result["analyzer_summary"]["unassessed_pair_rate"] == .2
    assert result["labelled_pair_coverage"] == 0
    assert result["unlabelled_pair_count"] == 5
    assert "Not Evaluated" in result["notice"]


def test_pair_match_is_order_independent(diagnostics):
    row = annotation(diagnostics, "R2", "R1", pair_class="conflict")
    result = evaluate_n3(diagnostics, MANIFEST, DATASET, [row])
    assert result["label_count"] == 1
    assert result["synthetic_metrics"]["conflict_detection"]["metrics_on_decisive_predictions"]["tp"] == 1


def test_zero_positive_class_has_undefined_recall(diagnostics):
    only_negative = [annotation(diagnostics, "R7", "R8", pair_class="consistent_within_scope", relevance="no")]
    result = evaluate_n3(diagnostics, MANIFEST, DATASET, only_negative)
    conflict = result["synthetic_metrics"]["conflict_detection"]["metrics_on_decisive_predictions"]
    assert conflict["tp"] == 0 and conflict["fn"] == 0
    assert conflict["recall"] is None
    assert conflict["precision"] is None


@pytest.mark.parametrize("fault,match", [
    ("missing", "Missing required"), ("duplicate", "Duplicate human label"),
    ("pair_id", "canonical unordered"), ("dataset", "Dataset identity mismatch"),
    ("source", "Source SHA-256 mismatch"), ("document", "Source document identity mismatch"),
    ("policy", "policy_version does not match"), ("independence", "independence_confirmed=true"),
    ("adjudication", "Human adjudication requires"),
    ("absent_pair", "missing from analyzer output"),
])
def test_rejects_incomplete_duplicate_or_mismatched_annotations(diagnostics, labels, fault, match):
    rows = copy.deepcopy(labels[:1])
    if fault == "missing":
        rows[0]["annotator_id"] = ""
    elif fault == "duplicate":
        rows.append(copy.deepcopy(rows[0]))
    elif fault == "pair_id":
        rows[0]["pair_id"] = "PAIR-not-the-canonical-id"
    elif fault == "dataset":
        rows[0]["dataset_id"] = "other-dataset"
    elif fault == "source":
        rows[0]["source_sha256"] = "b" * 64
    elif fault == "document":
        rows[0]["source_document_id"] = "other-document"
    elif fault == "policy":
        rows[0]["policy_version"] = "deterministic-consistency-policy-definitions-v2"
    elif fault == "independence":
        rows[0]["label_source"] = "independent_human"
    elif fault == "adjudication":
        rows[0]["label_source"] = "human_adjudication"
    elif fault == "absent_pair":
        rows[0].update(left_requirement_id="missing-L", right_requirement_id="missing-R",
                       pair_id=canonical_pair_id(["missing-L", "missing-R"]))
    with pytest.raises(ValueError, match=match):
        evaluate_n3(diagnostics, MANIFEST, DATASET, rows)


def test_conflict_labels_require_applicability_and_evidence(diagnostics, labels):
    bad_scope = copy.deepcopy(labels[:1])
    bad_scope[0]["applicability_label"] = "insufficient_evidence"
    with pytest.raises(ValueError, match="requires an applicable"):
        evaluate_n3(diagnostics, MANIFEST, DATASET, bad_scope)
    bad_evidence = copy.deepcopy(labels[:1])
    bad_evidence[0]["evidence_right_quote"] = ""
    with pytest.raises(ValueError, match="two evidence quotes"):
        evaluate_n3(diagnostics, MANIFEST, DATASET, bad_evidence)


def test_v2_v3_comparison_preserves_abstentions_potential_alerts_and_unknowns():
    requirements = [
        {"requirement_id": "R1", "text": "The system shall allow a user to reserve a room."},
        {"requirement_id": "R2", "text": "The system shall deny a user from reserving a room."},
        {"requirement_id": "R3", "text": "The system shall respond quickly to requests."},
    ]
    v2 = _v2_baseline_analyser()(requirements)
    from c1_requirement_quality.analysis.consistency_analyser import analyse_consistency
    v3 = analyse_consistency(requirements)
    assert v2["policy_version"].endswith("v2") and v3["policy_version"].endswith("v3")
    # No annotations means no gold outcomes are invented or inferred.
    result = evaluate_n3_comparison(v2, v3, MANIFEST, DATASET, [])
    assert result["same_pair_frame"] is True
    assert result["per_policy_evaluation"]["v2"]["research_metrics_status"] == "Not Evaluated"
    assert result["per_policy_evaluation"]["v3"]["research_metrics_status"] == "Not Evaluated"
    assert result["decision_differences"]
    assert "potential_conflict and unassessed remain abstentions" in result["notice"]


def test_v2_v3_comparison_rejects_policy_or_pair_frame_mismatch(diagnostics):
    v2 = _v2_baseline_analyser()([{"requirement_id": "R1", "text": "The system shall keep logs."},
                                  {"requirement_id": "R2", "text": "The system shall store records."}])
    bad = copy.deepcopy(diagnostics)
    with pytest.raises(ValueError, match="pinned v2"):
        evaluate_n3_comparison(bad, diagnostics, MANIFEST, DATASET, [])
    with pytest.raises(ValueError, match="pair frames differ"):
        evaluate_n3_comparison(v2, diagnostics, MANIFEST, DATASET, [])


def test_policy_independent_labels_are_reused_for_both_versions(diagnostics, labels):
    v2 = copy.deepcopy(diagnostics)
    v2["policy_version"] = "deterministic-consistency-policy-definitions-v2"
    neutral_labels = copy.deepcopy(labels)
    for row in neutral_labels:
        row["policy_version"] = "n3-policy-independent-human-v1"
    result = evaluate_n3_comparison(v2, diagnostics, MANIFEST, DATASET, neutral_labels)
    assert result["label_count"] == len(neutral_labels)
    assert result["per_policy_evaluation"]["v2"]["label_count"] == len(neutral_labels)
    assert result["per_policy_evaluation"]["v3"]["label_count"] == len(neutral_labels)
    assert result["per_policy_evaluation"]["v2"]["research_metrics_status"] == "Not Evaluated"
    assert result["per_policy_evaluation"]["v3"]["research_metrics_status"] == "Not Evaluated"
    assert result["per_policy_evaluation"]["v2"]["synthetic_metrics"]["conflict_detection"]["prediction_abstentions"] == 2


def test_n3_comparison_retains_human_unknown_outcomes(diagnostics):
    v2 = copy.deepcopy(diagnostics)
    v2["policy_version"] = "deterministic-consistency-policy-definitions-v2"
    unknown = annotation(diagnostics, "R5", "R6", pair_class="insufficient_evidence",
                         applicability="insufficient_evidence", relevance="insufficient_evidence",
                         policy="n3-policy-independent-human-v1")
    result = evaluate_n3_comparison(v2, diagnostics, MANIFEST, DATASET, [unknown])
    for version in ("v2", "v3"):
        metrics = result["per_policy_evaluation"][version]["synthetic_metrics"]
        assert metrics["human_outcome_counts"] == {"insufficient_evidence": 1}
        assert metrics["human_unknown_outcome_count"] == 1


def test_comparison_file_runner_replays_both_policies_from_same_bound_requirements(tmp_path):
    requirements = {"contract": "c1.validated-requirements", "requirements": [
        {"requirement_id": "R1", "original_text": "The system shall allow a user to reserve a room."},
        {"requirement_id": "R2", "original_text": "The system shall deny a user from reserving a room."},
    ]}
    artifact_path = tmp_path / "validated_requirements.json"
    artifact_path.write_text(json.dumps(requirements), encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({**MANIFEST, "artifact_sha256": hashlib.sha256(artifact_path.read_bytes()).hexdigest()}), encoding="utf-8")
    reqs = [{"requirement_id": x["requirement_id"], "text": x["original_text"]} for x in requirements["requirements"]]
    v2_path, v3_path, out = (tmp_path / name for name in ("v2.json", "v3.json", "comparison.json"))
    v2 = write_pinned_v2_diagnostics(artifact_path, manifest_path, v2_path)
    from c1_requirement_quality.analysis.consistency_analyser import analyse_consistency
    v3 = analyse_consistency(reqs)
    v3_path.write_text(json.dumps(v3), encoding="utf-8")
    result = evaluate_n3_comparison_files(v2_path, v3_path, manifest_path, artifact_path, None, DATASET, out)
    assert result["same_pair_frame"] is True
    assert result["v2_replay"]["commit"].startswith("43cdc260")
    assert result["per_policy_evaluation"]["v3"]["research_metrics_status"] == "Not Evaluated"
    bad_out = tmp_path / "comparison-tampered.json"
    v2["pairs"][0]["classification"] = "potential_conflict"
    v2_path.write_text(json.dumps(v2), encoding="utf-8")
    with pytest.raises(ValueError, match="do not reproduce"):
        evaluate_n3_comparison_files(v2_path, v3_path, manifest_path, artifact_path, None, DATASET, bad_out)


def test_csv_import_requires_exact_versioned_header(tmp_path):
    path = tmp_path / "annotations.csv"
    path.write_text(",".join(CSV_FIELDS) + "\n", encoding="utf-8")
    assert read_annotation_csv(path) == []
    path.write_text("pair_id,left_requirement_id\n", encoding="utf-8")
    with pytest.raises(ValueError, match="headers do not match"):
        read_annotation_csv(path)


def test_csv_import_reads_annotation_provenance(diagnostics, tmp_path):
    path = tmp_path / "human-labels.csv"
    row = annotation(diagnostics, "R1", "R2")
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerow(row)
    imported = read_annotation_csv(path)
    assert imported[0]["pair_id"] == canonical_pair_id(["R1", "R2"])
    result = evaluate_n3(diagnostics, MANIFEST, DATASET, imported)
    assert result["label_source"] == "synthetic_test_fixture"


def test_file_evaluation_binds_diagnostics_to_manifest_bound_requirements(tmp_path):
    from c1_requirement_quality.analysis.consistency_analyser import analyse_consistency

    requirements = {
        "contract": "c1.validated-requirements",
        "source_document": {"name": "synthetic.txt"},
        "requirements": [
            {"requirement_id": "R1", "original_text": "The system shall allow a user to reserve a room."},
            {"requirement_id": "R2", "original_text": "The system shall deny a user from reserving a room."},
        ],
    }
    artifact_path = tmp_path / "validated_requirements.json"
    artifact_path.write_text(json.dumps(requirements), encoding="utf-8")
    artifact_hash = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
    manifest_path = tmp_path / "source_manifest.json"
    manifest_path.write_text(json.dumps({**MANIFEST, "artifact_sha256": artifact_hash}), encoding="utf-8")
    diagnostics_path = tmp_path / "consistency_diagnostics.json"
    diagnostics_path.write_text(json.dumps(analyse_consistency([
        {"requirement_id": item["requirement_id"], "text": item["original_text"]}
        for item in requirements["requirements"]
    ])), encoding="utf-8")
    output_path = tmp_path / "evaluation.json"

    result = evaluate_n3_files(diagnostics_path, manifest_path, artifact_path, None, DATASET, output_path)
    assert result["research_metrics_status"] == "Not Evaluated"
    assert result["validated_requirements_sha256"] == artifact_hash

    tampered = json.loads(diagnostics_path.read_text(encoding="utf-8"))
    tampered["pairs"][0]["classification"] = "conflict"
    diagnostics_path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError, match="do not match"):
        evaluate_n3_files(diagnostics_path, manifest_path, artifact_path, None, DATASET,
                          tmp_path / "rejected.json")


def test_file_evaluation_rejects_artifact_hash_mismatch(tmp_path):
    diagnostics_path = tmp_path / "diagnostics.json"
    diagnostics_path.write_text("{}", encoding="utf-8")
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({**MANIFEST, "artifact_sha256": "0" * 64}), encoding="utf-8")
    artifact_path = tmp_path / "validated.json"
    artifact_path.write_text('{"requirements": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="hash does not match"):
        evaluate_n3_files(diagnostics_path, manifest_path, artifact_path, None, DATASET,
                          tmp_path / "evaluation.json")
