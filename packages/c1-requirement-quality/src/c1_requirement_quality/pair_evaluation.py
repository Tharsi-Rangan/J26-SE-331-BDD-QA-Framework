"""Label-driven N3 evaluation for deterministic pair-analysis artifacts.

Human annotations are input data; analyzer predictions are never used as labels.
The module reports selective metrics with abstention and checks source/policy
identity before comparing any pair.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import types
from collections import Counter
from pathlib import Path
from typing import Any


PAIR_CLASSES = {"conflict", "consistent_within_scope", "not_applicable", "insufficient_evidence"}
APPLICABILITY_LABELS = {"applicable", "not_applicable", "insufficient_evidence"}
REVIEW_LABELS = {"yes", "no", "insufficient_evidence"}
ANNOTATION_SOURCES = {"independent_human", "human_adjudication", "synthetic_test_fixture"}
ANNOTATION_STRATA = {"natural", "planted", "synthetic"}
CSV_FIELDS = (
    "dataset_id", "dataset_version", "source_document_id", "source_sha256", "split",
    "policy_version", "pair_id", "left_requirement_id", "right_requirement_id",
    "annotator_id", "protocol_version", "label_source", "independence_confirmed",
    "applicability_label", "final_pair_class", "review_relevance", "conflict_subtype",
    "shared_actor", "shared_action", "shared_object_or_attribute", "unit", "left_value",
    "right_value", "left_bound_inclusive", "right_bound_inclusive", "condition_scope",
    "left_condition", "right_condition", "temporal_scope", "organizational_scope",
    "exception_or_precedence", "evidence_left_locator", "evidence_left_quote",
    "evidence_right_locator", "evidence_right_quote", "missing_facts", "rationale",
    "natural_or_planted", "annotation_timestamp", "adjudication_record_id",
    "source_annotation_ids", "adjudicator_id", "adjudication_rationale",
)


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def canonical_pair_id(requirement_ids: list[str]) -> str:
    """Match C1's stable unordered pair identifier without importing review code."""
    return "PAIR-" + _hash(sorted(requirement_ids))


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def _binary(tp: int, fp: int, fn: int, tn: int) -> dict[str, Any]:
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": _ratio(tp, tp + fp), "recall": _ratio(tp, tp + fn),
            "f1": _ratio(2 * tp, 2 * tp + fp + fn)}


def _label_bool(value: str, field: str) -> bool:
    normalized = value.strip().casefold()
    if normalized not in {"true", "false"}:
        raise ValueError(f"{field} must be true or false")
    return normalized == "true"


def read_annotation_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or tuple(reader.fieldnames) != CSV_FIELDS:
            raise ValueError("Annotation CSV headers do not match the N3 pair evaluation schema")
        return [{key: (value or "").strip() for key, value in row.items()} for row in reader]


def _pair_rows(diagnostics: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(diagnostics, dict) or not isinstance(diagnostics.get("pairs"), list):
        raise ValueError("Analyzer input must contain a pairs list")
    if not isinstance(diagnostics.get("policy_version"), str) or not diagnostics["policy_version"]:
        raise ValueError("Analyzer policy_version is required")
    rows: dict[str, dict[str, Any]] = {}
    for row in diagnostics["pairs"]:
        ids = row.get("requirement_ids")
        if not isinstance(ids, list) or len(ids) != 2 or not all(isinstance(x, str) and x for x in ids) or ids[0] == ids[1]:
            raise ValueError("Each analyzer pair must have two distinct requirement IDs")
        pid = canonical_pair_id(ids)
        if pid in rows:
            raise ValueError("Duplicate analyzer requirement pair")
        if row.get("classification") not in {"conflict", "consistent", "potential_conflict", "unassessed"}:
            raise ValueError(f"Unsupported analyzer class for {pid}")
        rows[pid] = row
    return rows


def _analyzer_summary(pair_rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    counts = Counter(row["classification"] for row in pair_rows.values())
    total = len(pair_rows)
    confirmed = counts["conflict"] + counts["consistent"]
    potential = counts["potential_conflict"]
    unassessed = counts["unassessed"]
    return {
        "counts": dict(counts), "total_pairs": total,
        "confirmed_decision_coverage": _ratio(confirmed, total),
        "confirmed_decision_count": confirmed,
        "abstention_rate": _ratio(total - confirmed, total),
        "potential_conflict_count": potential,
        "potential_conflict_rate": _ratio(potential, total),
        "unassessed_count": unassessed,
        "unassessed_pair_rate": _ratio(unassessed, total),
        "interpretation": "potential_conflict is an alert and counts as abstention for confirmed-decision coverage",
    }


def _validate_labels(labels: list[dict[str, Any]], *, pair_rows: dict[str, dict[str, Any]],
                     source_manifest: dict[str, Any], dataset_id: str,
                     policy_version: str) -> dict[str, dict[str, Any]]:
    if not isinstance(labels, list):
        raise ValueError("Labels must be a list of human annotation rows")
    seen: dict[str, dict[str, Any]] = {}
    for raw in labels:
        if not isinstance(raw, dict):
            raise ValueError("Each annotation must be a mapping")
        row = {key: str(value or "").strip() for key, value in raw.items()}
        required = ("dataset_id", "dataset_version", "source_document_id", "source_sha256", "split",
                    "policy_version", "pair_id", "left_requirement_id", "right_requirement_id",
                    "annotator_id", "protocol_version", "label_source", "independence_confirmed",
                    "applicability_label", "final_pair_class", "review_relevance", "rationale",
                    "natural_or_planted", "annotation_timestamp")
        missing = [key for key in required if not row.get(key)]
        if missing:
            raise ValueError("Missing required annotation provenance/evidence fields: " + ", ".join(missing))
        ids = [row["left_requirement_id"], row["right_requirement_id"]]
        if ids[0] == ids[1]:
            raise ValueError("A pair must contain two distinct requirement IDs")
        pid = canonical_pair_id(ids)
        if row["pair_id"] != pid:
            raise ValueError("pair_id does not match the canonical unordered requirement pair")
        if pid in seen:
            raise ValueError("Duplicate human label for exact requirement pair")
        if pid not in pair_rows:
            raise ValueError("Human-labeled pair is missing from analyzer output")
        if sorted(ids) != sorted(pair_rows[pid]["requirement_ids"]):
            raise ValueError("Human-labeled requirement IDs do not match analyzer pair")
        if row["dataset_id"] != dataset_id:
            raise ValueError("Dataset identity mismatch")
        if row["source_document_id"] != source_manifest.get("document_id"):
            raise ValueError("Source document identity mismatch")
        if row["source_sha256"].casefold() != str(source_manifest.get("sha256", "")).casefold():
            raise ValueError("Source SHA-256 mismatch")
        if policy_version is not None and row["policy_version"] != policy_version:
            raise ValueError("Annotation policy_version does not match analyzer output")
        if row["label_source"] not in ANNOTATION_SOURCES:
            raise ValueError("label_source must be independent_human, human_adjudication or synthetic_test_fixture")
        independence = _label_bool(row["independence_confirmed"], "independence_confirmed")
        if row["natural_or_planted"] not in ANNOTATION_STRATA:
            raise ValueError("natural_or_planted must be natural, planted or synthetic")
        if row["label_source"] == "independent_human" and not independence:
            raise ValueError("Independent human labels require independence_confirmed=true")
        if row["label_source"] == "human_adjudication":
            references = [item.strip() for item in row.get("source_annotation_ids", "").split(";") if item.strip()]
            if (independence or not row.get("adjudication_record_id") or not row.get("adjudicator_id")
                    or not row.get("adjudication_rationale") or len(set(references)) < 2):
                raise ValueError("Human adjudication requires an adjudicator, rationale, record ID, two source annotation IDs, and independence_confirmed=false")
        if row["label_source"] == "synthetic_test_fixture" and (independence or row["natural_or_planted"] != "synthetic"):
            raise ValueError("Synthetic test fixtures must be marked synthetic with independence_confirmed=false")
        if row["final_pair_class"] not in PAIR_CLASSES:
            raise ValueError("Unknown final_pair_class")
        if row["applicability_label"] not in APPLICABILITY_LABELS:
            raise ValueError("Unknown applicability_label")
        if row["review_relevance"] not in REVIEW_LABELS:
            raise ValueError("Unknown review_relevance")
        if row["final_pair_class"] in {"conflict", "consistent_within_scope"} and row["applicability_label"] != "applicable":
            raise ValueError("A decided consistency class requires an applicable pair label")
        if row["final_pair_class"] == "not_applicable" and row["applicability_label"] != "not_applicable":
            raise ValueError("not_applicable class must agree with applicability label")
        if row["final_pair_class"] != "insufficient_evidence" and not (
            row["evidence_left_quote"] and row["evidence_right_quote"] and row["rationale"]
        ):
            raise ValueError("Decisive labels require two evidence quotes and a rationale")
        seen[pid] = row
    return seen


def _pair_texts(row: dict[str, Any]) -> dict[str, str]:
    evidence = row.get("applicability", {}).get("evidence", [])
    result = {item.get("requirement_id"): item.get("text") for item in evidence
              if isinstance(item, dict) and isinstance(item.get("text"), str)}
    ids = row["requirement_ids"]
    if any(not result.get(rid) for rid in ids):
        raise ValueError("Pair output lacks full source requirement text needed to reproduce review ranking")
    return result


def _evaluation_result(labels: dict[str, dict[str, Any]], pair_rows: dict[str, dict[str, Any]]) -> dict[str, Any]:
    applicability_counts = Counter()
    conflict_counts = Counter()
    app_abstentions = 0
    applicable_abstentions = 0
    conflict_abstentions = 0
    conflict_positive_abstentions = 0
    missed_conflict_abstentions = []
    review_rows = []
    false_positive_examples = []
    false_negative_examples = []

    for pid, label in labels.items():
        prediction = pair_rows[pid]
        actual_app = label["applicability_label"]
        predicted_app = prediction.get("applicability", {}).get("status")
        if actual_app != "insufficient_evidence":
            if predicted_app == "potentially_related":
                applicability_counts[(actual_app == "applicable", True)] += 1
            elif predicted_app == "not_applicable":
                applicability_counts[(actual_app == "applicable", False)] += 1
            else:
                app_abstentions += 1
                if actual_app == "applicable":
                    applicable_abstentions += 1

        actual_class = label["final_pair_class"]
        predicted_class = prediction["classification"]
        if actual_class in {"conflict", "consistent_within_scope"}:
            if predicted_class == "conflict":
                conflict_counts[(actual_class == "conflict", True)] += 1
            elif predicted_class == "consistent":
                conflict_counts[(actual_class == "conflict", False)] += 1
            else:
                conflict_abstentions += 1
                if actual_class == "conflict":
                    missed_conflict_abstentions.append(pid)
                    conflict_positive_abstentions += 1
            if actual_class == "conflict" and predicted_class == "consistent":
                false_negative_examples.append(pid)
            if actual_class == "consistent_within_scope" and predicted_class == "conflict":
                false_positive_examples.append(pid)

        # This versioned evaluation ordering uses only published analyzer
        # fields. It does not pretend the diagnostics artifact contains the
        # interactive UI's richer, source-context review-focus score.
        classification = prediction["classification"]
        applicability = prediction.get("applicability", {}).get("status")
        priority = (0 if classification == "conflict" else
                    1 if classification == "potential_conflict" else
                    2 if applicability == "potentially_related" else 3)
        reason = "N3 evaluation ranking signal: " + (
            "confirmed analyzer conflict" if priority == 0 else
            "potential-conflict alert" if priority == 1 else
            "potentially-related applicability signal" if priority == 2 else
            "no explicit review signal" if priority == 3 else ""
        )
        review_rows.append((priority, pid, label["review_relevance"], reason))

    app_tp = applicability_counts[(True, True)]
    app_fp = applicability_counts[(False, True)]
    app_fn = applicability_counts[(True, False)]
    app_tn = applicability_counts[(False, False)]
    conflict = _binary(conflict_counts[(True, True)], conflict_counts[(False, True)],
                       conflict_counts[(True, False)], conflict_counts[(False, False)])
    conflict_including_abstained_positives = _binary(
        conflict_counts[(True, True)], conflict_counts[(False, True)],
        conflict_counts[(True, False)] + conflict_positive_abstentions,
        conflict_counts[(False, False)])
    conflict_decided = sum(conflict_counts.values())
    app_decided = sum(applicability_counts.values())

    ordered = sorted(review_rows, key=lambda item: (item[0], item[1]))
    ranked_decisive = [item for item in ordered if item[2] != "insufficient_evidence"]
    relevant_total = sum(item[2] == "yes" for item in ordered)
    workload = sum(item[0] <= 1 for item in ordered)
    review_labelled = sum(item[2] != "insufficient_evidence" for item in ordered)
    ranking = {"policy_version": "n3-evaluation-review-ranking-v1",
               "basis": "analyzer class: conflict=0, potential_conflict=1, potentially_related=2, other=3; canonical pair ID breaks ties",
               "review_queue_rule": "priority <= 1 in this evaluation ranking; not the interactive UI queue",
               "queue_size": workload, "relevant_pairs_in_queue": sum(item[2] == "yes" for item in ordered if item[0] <= 1),
               "evaluation_universe": "supplied labeled pairs only; workload generalization requires a representative or complete pair sample",
               "review_workload_rate": _ratio(workload, len(ordered)),
               "review_relevance_labelled_pairs": review_labelled,
               "review_relevance_unassessed_pairs": len(ordered) - review_labelled,
               "precision_at_k": {}, "recall_at_k": {}}
    for k in sorted({1, 3, 5, 10, len(ranked_decisive)} - {0}):
        top = ranked_decisive[:k]
        relevant_top = sum(item[2] == "yes" for item in top)
        ranking["precision_at_k"][str(k)] = _ratio(relevant_top, len(top))
        ranking["recall_at_k"][str(k)] = _ratio(relevant_top, relevant_total)

    return {
        "human_outcome_counts": dict(Counter(row["final_pair_class"] for row in labels.values())),
        "human_unknown_outcome_count": sum(row["final_pair_class"] == "insufficient_evidence" for row in labels.values()),
        "applicability_signal_evaluation": {
            "interpretation": "potentially_related is a review signal, not verified applicability; insufficient_evidence predictions are abstentions",
            "confusion_matrix": {"tp": app_tp, "fp": app_fp, "fn": app_fn, "tn": app_tn},
            "metrics_on_decisive_signals": _binary(app_tp, app_fp, app_fn, app_tn),
            "metrics_counting_applicability_abstentions_as_missed_positives": _binary(
                app_tp, app_fp, app_fn + applicable_abstentions, app_tn),
            "labelled_decisive": sum(label["applicability_label"] != "insufficient_evidence" for label in labels.values()),
            "prediction_abstentions": app_abstentions, "coverage": _ratio(app_decided, app_decided + app_abstentions),
            "abstention_rate": _ratio(app_abstentions, app_decided + app_abstentions),
        },
        "conflict_detection": {
            "interpretation": "Only human conflict/consistent_within_scope labels are scored; potential_conflict and unassessed are abstentions, never conflict predictions",
            "confusion_matrix_decisive_predictions_only": {"tp": conflict["tp"], "fp": conflict["fp"], "fn": conflict["fn"], "tn": conflict["tn"]},
            "metrics_on_decisive_predictions": conflict,
            "metrics_counting_conflict_abstentions_as_missed_positives": conflict_including_abstained_positives,
            "labelled_decisive": sum(label["final_pair_class"] in {"conflict", "consistent_within_scope"} for label in labels.values()),
            "prediction_abstentions": conflict_abstentions,
            "coverage": _ratio(conflict_decided, conflict_decided + conflict_abstentions),
            "abstention_rate": _ratio(conflict_abstentions, conflict_decided + conflict_abstentions),
            "false_positive_pair_ids": false_positive_examples,
            "false_negative_pair_ids": false_negative_examples,
            "missed_conflict_abstention_pair_ids": missed_conflict_abstentions,
        },
        "review_prioritization": ranking,
        "analyzer_summary": _analyzer_summary(pair_rows),
    }


def evaluate_n3(diagnostics: dict[str, Any], source_manifest: dict[str, Any], dataset_id: str,
                labels: list[dict[str, Any]] | None = None, *,
                policy_independent_labels: bool = False) -> dict[str, Any]:
    """Evaluate exact human-labeled pairs against one source/policy-bound artifact."""
    if not isinstance(source_manifest, dict) or not source_manifest.get("document_id") or not source_manifest.get("sha256"):
        raise ValueError("Source manifest must provide document_id and sha256")
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        raise ValueError("dataset_id is required")
    pair_rows = _pair_rows(diagnostics)
    base = {"evaluation_version": 1, "dataset_id": dataset_id,
            "source_document_id": source_manifest["document_id"],
            "source_sha256": source_manifest["sha256"],
            "policy_version": diagnostics["policy_version"],
            "analyzer_pair_count": len(pair_rows),
            "label_count": len(labels or []),
            "labelled_pair_coverage": _ratio(len(labels or []), len(pair_rows)),
            "unlabelled_pair_count": max(0, len(pair_rows) - len(labels or [])),
            "research_metrics_status": "Not Evaluated", "metrics": None}
    if not labels:
        base["notice"] = "Not Evaluated: no independently supplied human pair labels. Analyzer counts are descriptive only."
        base["analyzer_summary"] = _analyzer_summary(pair_rows)
        return base
    validated = _validate_labels(labels, pair_rows=pair_rows, source_manifest=source_manifest,
                                 dataset_id=dataset_id,
                                 policy_version=None if policy_independent_labels else diagnostics["policy_version"])
    versions = {row["dataset_version"] for row in validated.values()}
    annotation_policies = {row["policy_version"] for row in validated.values()}
    splits = {row["split"] for row in validated.values()}
    strata = {row["natural_or_planted"] for row in validated.values()}
    sources = {row["label_source"] for row in validated.values()}
    if (len(versions) != 1 or len(annotation_policies) != 1 or len(splits) != 1
            or len(strata) != 1 or len(sources) != 1):
        raise ValueError("Evaluate one dataset version, split, evidence stratum and label source per invocation")
    base.update(dataset_version=next(iter(versions)), split=next(iter(splits)),
                annotation_policy_version=next(iter(annotation_policies)),
                annotation_stratum=next(iter(strata)), label_source=next(iter(sources)))
    scored = _evaluation_result(validated, pair_rows)
    if next(iter(sources)) == "synthetic_test_fixture" or next(iter(strata)) == "synthetic":
        base["research_metrics_status"] = "Not Evaluated"
        base["synthetic_metrics"] = scored
        base["notice"] = "Synthetic fixture metrics are software diagnostics only; they are not human annotations or research performance results."
    elif next(iter(sources)) == "human_adjudication":
        base["research_metrics_status"] = "Evaluated on supplied human-adjudicated labels"
        base["metrics"] = scored
        base["notice"] = "Adjudication provenance is declared by the input record and is not independently authenticated by this evaluator."
    else:
        base["research_metrics_status"] = "Evaluated on supplied independent human labels"
        base["metrics"] = scored
        base["notice"] = "Label provenance is declared by the input annotator and is not independently authenticated by this evaluator."
    return base


_V2_BASELINE_COMMIT = "43cdc260d0e6fbc573153196fe80a323f90afcd9"
_V2_BASELINE_PATH = "packages/c1-requirement-quality/src/c1_requirement_quality/analysis/consistency_analyser.py"
_V2_BASELINE_SHA256 = "f7fea097d00358362114d664c1159c9a0d67235543a6e755b437dfbd23b8b158"


def _v2_baseline_analyser():
    """Load the immutable v2 analyzer from its pinned local git object and verify its bytes."""
    raw = subprocess.check_output(["git", "show", f"{_V2_BASELINE_COMMIT}:{_V2_BASELINE_PATH}"])
    if hashlib.sha256(raw).hexdigest() != _V2_BASELINE_SHA256:
        raise ValueError("Pinned v2 analyzer source hash mismatch; refusing historical replay")
    module = types.ModuleType("c1_requirement_quality.analysis._pinned_consistency_v2")
    module.__package__ = "c1_requirement_quality.analysis"
    exec(compile(raw, f"{_V2_BASELINE_COMMIT}:{_V2_BASELINE_PATH}", "exec"), module.__dict__)
    return module.analyse_consistency


def _reproduce_diagnostics(diagnostics: dict[str, Any], artifact: dict[str, Any], analyzer) -> None:
    requirements = artifact.get("requirements")
    if not isinstance(requirements, list):
        raise ValueError("Validated requirements artifact has no requirements list")
    reproduced = analyzer([{"requirement_id": item.get("requirement_id"), "text": item.get("original_text")}
                          for item in requirements if isinstance(item, dict)])
    if len(reproduced["pairs"]) != len(requirements) * (len(requirements) - 1) // 2:
        raise ValueError("Validated requirements contain malformed pair inputs")
    for key in ("policy_version", "analysis_state", "requirements_analyzed", "pairs_analyzed", "pairs_unassessed", "pairs"):
        if diagnostics.get(key) != reproduced.get(key):
            raise ValueError(f"{diagnostics.get('policy_version')} diagnostics do not reproduce from bound source requirements")


def write_pinned_v2_diagnostics(validated_requirements_path: str | Path, manifest_path: str | Path,
                                output_path: str | Path) -> dict[str, Any]:
    """Replay and preserve v2 output for exact manifest-bound source requirements."""
    output = Path(output_path)
    if output.exists():
        raise FileExistsError("Refusing to overwrite existing v2 diagnostics")
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    raw = Path(validated_requirements_path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest.get("artifact_sha256"):
        raise ValueError("Validated requirements hash does not match source manifest")
    artifact = json.loads(raw.decode("utf-8-sig"))
    requirements = artifact.get("requirements")
    if not isinstance(requirements, list):
        raise ValueError("Validated requirements artifact has no requirements list")
    started = __import__("time").perf_counter()
    diagnostics = _v2_baseline_analyser()([
        {"requirement_id": row.get("requirement_id"), "text": row.get("original_text")}
        for row in requirements if isinstance(row, dict)
    ])
    if len(diagnostics["pairs"]) != len(requirements) * (len(requirements) - 1) // 2:
        raise ValueError("Validated requirements contain malformed pair inputs")
    diagnostics["replay_provenance"] = {"commit": _V2_BASELINE_COMMIT,
        "analyzer_source_sha256": _V2_BASELINE_SHA256,
        "validated_requirements_sha256": hashlib.sha256(raw).hexdigest(),
        "source_manifest_sha256": hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest(),
        "source_document_id": manifest.get("document_id"), "source_sha256": manifest.get("sha256"),
        "runtime_seconds": round(__import__("time").perf_counter() - started, 6)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(diagnostics, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return diagnostics


def evaluate_n3_comparison(v2: dict[str, Any], v3: dict[str, Any], source_manifest: dict[str, Any],
                           dataset_id: str, labels: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Compare two policy outputs on one exact, independently annotated pair frame."""
    if v2.get("policy_version") != "deterministic-consistency-policy-definitions-v2":
        raise ValueError("First analyzer artifact must declare the pinned v2 policy")
    if v3.get("policy_version") != "deterministic-consistency-policy-definitions-v3":
        raise ValueError("Second analyzer artifact must declare the current v3 policy")
    left, right = _pair_rows(v2), _pair_rows(v3)
    if set(left) != set(right):
        raise ValueError("v2/v3 pair frames differ; source requirements or identities are mismatched")
    label_rows = labels or []
    results = {
        "v2": evaluate_n3(v2, source_manifest, dataset_id, label_rows, policy_independent_labels=True),
        "v3": evaluate_n3(v3, source_manifest, dataset_id, label_rows, policy_independent_labels=True),
    }
    differences = []
    detected_v2, detected_v3 = set(), set()
    for pid in sorted(left):
        c2, c3 = left[pid]["classification"], right[pid]["classification"]
        if c2 == "conflict": detected_v2.add(pid)
        if c3 == "conflict": detected_v3.add(pid)
        if c2 != c3 or left[pid].get("applicability", {}).get("status") != right[pid].get("applicability", {}).get("status"):
            differences.append({"pair_id": pid, "v2_classification": c2, "v3_classification": c3,
                "v2_applicability": left[pid].get("applicability", {}).get("status"),
                "v3_applicability": right[pid].get("applicability", {}).get("status"),
                "confirmed_conflict_added_in_v3": c2 != "conflict" and c3 == "conflict",
                "confirmed_conflict_missed_in_v3": c2 == "conflict" and c3 != "conflict"})
    return {
        "comparison_version": 1, "dataset_id": dataset_id,
        "source_document_id": source_manifest["document_id"], "source_sha256": source_manifest["sha256"],
        "label_count": len(label_rows), "same_pair_frame": True,
        "policy_versions": {"v2": v2["policy_version"], "v3": v3["policy_version"]},
        "per_policy_evaluation": results,
        "decision_differences": differences,
        "confirmed_conflict_pair_ids": {"v2": sorted(detected_v2), "v3": sorted(detected_v3),
            "added_in_v3": sorted(detected_v3 - detected_v2), "no_longer_confirmed_in_v3": sorted(detected_v2 - detected_v3)},
        "notice": "potential_conflict and unassessed remain abstentions for confirmed-conflict metrics; unknown human outcomes are not coerced. This comparison does not alter live v3 policy.",
    }


def evaluate_n3_comparison_files(v2_path: str | Path, v3_path: str | Path, manifest_path: str | Path,
                                 validated_requirements_path: str | Path, labels_path: str | Path | None,
                                 dataset_id: str, output_path: str | Path) -> dict[str, Any]:
    output = Path(output_path)
    if output.exists():
        raise FileExistsError("Refusing to overwrite existing comparison output")
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    artifact_path = Path(validated_requirements_path)
    artifact_raw = artifact_path.read_bytes()
    if hashlib.sha256(artifact_raw).hexdigest() != manifest.get("artifact_sha256"):
        raise ValueError("Validated requirements hash does not match source manifest")
    artifact = json.loads(artifact_raw.decode("utf-8-sig"))
    v2 = json.loads(Path(v2_path).read_text(encoding="utf-8"))
    v3 = json.loads(Path(v3_path).read_text(encoding="utf-8"))
    started = __import__("time").perf_counter()
    _reproduce_diagnostics(v2, artifact, _v2_baseline_analyser())
    from c1_requirement_quality.analysis.consistency_analyser import analyse_consistency
    _reproduce_diagnostics(v3, artifact, analyse_consistency)
    labels = read_annotation_csv(labels_path) if labels_path else None
    result = evaluate_n3_comparison(v2, v3, manifest, dataset_id, labels)
    result["artifact_sha256"] = hashlib.sha256(artifact_raw).hexdigest()
    result["source_manifest_sha256"] = hashlib.sha256(Path(manifest_path).read_bytes()).hexdigest()
    result["analyzer_artifact_sha256"] = {"v2": hashlib.sha256(Path(v2_path).read_bytes()).hexdigest(),
                                          "v3": hashlib.sha256(Path(v3_path).read_bytes()).hexdigest()}
    result["v2_replay"] = {"commit": _V2_BASELINE_COMMIT, "source_sha256": _V2_BASELINE_SHA256}
    analyzer_source = Path(__import__("c1_requirement_quality.analysis.consistency_analyser", fromlist=["__file__"]).__file__)
    result["v3_replay"] = {"source_sha256": hashlib.sha256(analyzer_source.read_bytes()).hexdigest(),
                           "policy_version": v3["policy_version"]}
    result["replay_runtime_seconds"] = round(__import__("time").perf_counter() - started, 6)
    if labels_path:
        result["annotation_file_sha256"] = hashlib.sha256(Path(labels_path).read_bytes()).hexdigest()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return result


def evaluate_n3_files(diagnostics_path: str | Path, manifest_path: str | Path,
                      validated_requirements_path: str | Path,
                      labels_path: str | Path | None, dataset_id: str,
                      output_path: str | Path) -> dict[str, Any]:
    output = Path(output_path)
    if output.exists():
        raise FileExistsError("Refusing to overwrite existing evaluation output")
    diagnostics = json.loads(Path(diagnostics_path).read_text(encoding="utf-8"))
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    artifact_path = Path(validated_requirements_path)
    artifact_raw = artifact_path.read_bytes()
    if hashlib.sha256(artifact_raw).hexdigest() != manifest.get("artifact_sha256"):
        raise ValueError("Validated requirements hash does not match source manifest")
    artifact = json.loads(artifact_raw.decode("utf-8-sig"))
    requirements = artifact.get("requirements")
    if not isinstance(requirements, list):
        raise ValueError("Validated requirements artifact has no requirements list")
    from c1_requirement_quality.analysis.consistency_analyser import analyse_consistency
    reproduced = analyse_consistency([
        {"requirement_id": item.get("requirement_id"), "text": item.get("original_text")}
        for item in requirements if isinstance(item, dict)
    ])
    # Bind the diagnostics to the exact original requirement texts committed
    # by the source manifest, not merely to a caller-supplied source hash.
    if len(reproduced["pairs"]) != len(requirements) * (len(requirements) - 1) // 2:
        raise ValueError("Validated requirements contain malformed pair inputs")
    for key in ("policy_version", "analysis_state", "requirements_analyzed",
                "pairs_analyzed", "pairs_unassessed", "pairs"):
        if diagnostics.get(key) != reproduced.get(key):
            raise ValueError("Consistency diagnostics do not match the manifest-bound original requirements")
    labels = read_annotation_csv(labels_path) if labels_path else None
    result = evaluate_n3(diagnostics, manifest, dataset_id, labels)
    result["analyzer_artifact_sha256"] = hashlib.sha256(Path(diagnostics_path).read_bytes()).hexdigest()
    result["validated_requirements_sha256"] = hashlib.sha256(artifact_raw).hexdigest()
    if labels_path:
        result["annotation_file_sha256"] = hashlib.sha256(Path(labels_path).read_bytes()).hexdigest()
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate C1 N3 pair output against independent human labels")
    parser.add_argument("--diagnostics", help="single-policy diagnostics (ordinary scorer)")
    parser.add_argument("--v2-diagnostics", help="source-reproducible pinned v2 output for comparative mode")
    parser.add_argument("--v3-diagnostics", help="source-reproducible current v3 output for comparative mode")
    parser.add_argument("--source-manifest", required=True)
    parser.add_argument("--validated-requirements", required=True,
                        help="Manifest-bound validated_requirements.json used for consistency analysis")
    parser.add_argument("--dataset-id")
    parser.add_argument("--generate-v2", action="store_true",
                        help="replay pinned v2 against manifest-bound requirements and write diagnostics to --out")
    parser.add_argument("--labels", help="N3 annotation CSV; omit for explicit Not Evaluated report")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if args.generate_v2:
        if args.diagnostics or args.v2_diagnostics or args.v3_diagnostics or args.labels:
            parser.error("--generate-v2 cannot be combined with analyzer inputs or labels")
        result = write_pinned_v2_diagnostics(args.validated_requirements, args.source_manifest, args.out)
        print(result["policy_version"])
        return 0
    if not args.dataset_id:
        parser.error("--dataset-id is required for evaluation")
    if bool(args.v2_diagnostics) != bool(args.v3_diagnostics):
        parser.error("--v2-diagnostics and --v3-diagnostics must be supplied together")
    if args.v2_diagnostics:
        if args.diagnostics:
            parser.error("Use either --diagnostics or the v2/v3 comparison pair")
        result = evaluate_n3_comparison_files(args.v2_diagnostics, args.v3_diagnostics,
            args.source_manifest, args.validated_requirements, args.labels, args.dataset_id, args.out)
        print("Not Evaluated" if not args.labels else "Comparison completed on supplied labels")
        return 0
    if not args.diagnostics:
        parser.error("--diagnostics is required unless both v2 and v3 comparison artifacts are provided")
    result = evaluate_n3_files(args.diagnostics, args.source_manifest, args.validated_requirements,
                               args.labels, args.dataset_id, args.out)
    print(result["research_metrics_status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
