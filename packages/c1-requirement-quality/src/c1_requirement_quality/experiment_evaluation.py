"""Source-bound aggregation and blinded packet preparation for C1 pilots.

This module only aggregates explicit run artifacts and human review rows. It
does not infer missing labels or use internal ranking scores as outcomes.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import random
from collections import Counter
from pathlib import Path
from typing import Any


N1_CONDITIONS = {"ungrounded_proposal_only_v1", "lexical_grounded", "rag_grounded"}
N2_CONDITIONS = {"single_candidate", "multi_candidate"}


def _hash_file(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _rate(n: int, d: int) -> float | None:
    return n / d if d else None


def _actual_hosted_provider(observation: dict[str, Any]) -> tuple[str, str] | None:
    """Return the provider/model that supplied generated candidates, if recorded."""
    attempts = observation.get("provider_attempts")
    if not isinstance(attempts, list):
        raise ValueError("Hosted generation observation is missing provider attempts")
    received = [attempt for attempt in attempts
                if isinstance(attempt, dict) and attempt.get("status") == "received"]
    if not received:
        raise ValueError("Hosted generated candidates have no successful provider attempt")
    final = received[-1]
    provider, model = final.get("provider"), final.get("model")
    if not isinstance(provider, str) or not provider or not isinstance(model, str) or not model:
        raise ValueError("Hosted provider attempt is missing its actual provider or model identifier")
    if final.get("candidate_count_returned") != observation.get("actual_candidate_count_returned"):
        raise ValueError("Hosted provider attempt count does not match the per-requirement output count")
    return provider, model


def cohen_kappa(rows: list[dict[str, str]], *, item_key: str, annotator_key: str,
                label_key: str, annotator_a: str, annotator_b: str,
                excluded_labels: set[str] | None = None) -> dict[str, Any]:
    """Unweighted Cohen's kappa for two reviewers on the same categorical items."""
    excluded = excluded_labels or {"", "uncertain", "unassessed", "insufficient_evidence"}
    paired: dict[str, dict[str, str]] = {}
    for row in rows:
        item, reviewer, label = row.get(item_key, ""), row.get(annotator_key, ""), row.get(label_key, "")
        if not item or reviewer not in {annotator_a, annotator_b}:
            continue
        labels = paired.setdefault(item, {})
        if reviewer in labels:
            raise ValueError("Duplicate annotator label for agreement item")
        labels[reviewer] = label
    assessed = [(labels[annotator_a], labels[annotator_b]) for labels in paired.values()
                if annotator_a in labels and annotator_b in labels
                and labels[annotator_a] not in excluded and labels[annotator_b] not in excluded]
    n = len(assessed)
    if not n:
        return {"items_assessed": 0, "observed_agreement": None, "cohen_kappa": None,
                "excluded_or_unpaired_items": len(paired)}
    categories = set(value for pair in assessed for value in pair)
    observed = sum(a == b for a, b in assessed) / n
    expected = sum((sum(a == category for a, _ in assessed) / n) *
                   (sum(b == category for _, b in assessed) / n) for category in categories)
    kappa = (observed - expected) / (1 - expected) if expected < 1 else None
    return {"items_assessed": n, "observed_agreement": observed, "expected_agreement": expected,
            "cohen_kappa": kappa, "excluded_or_unpaired_items": len(paired) - n,
            "excluded_labels": sorted(excluded),
            "notice": "Report category prevalence and adjudication procedure with kappa; uncertain and missing labels are excluded, not treated as disagreements."}


def _condition_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    support = Counter()
    addition_yes = addition_assessed = meaning_yes = meaning_assessed = 0
    addition_counts = Counter()
    attribution_counts = Counter()
    eligible_claims = Counter()
    eligible_additions = Counter()
    eligible_attribution = Counter()
    quality_counts = Counter()
    eligible_quality = Counter()
    eligible_meaning = Counter()
    inventory: dict[tuple[str, str, str], str] = {}
    for run in rows:
        result = run["evaluation"]
        source_key = (result["source_document_id"], result["source_sha256"])
        statuses = {(source_key, item["candidate_id"]): item["validation_status"]
                    for item in result.get("candidate_inventory", [])}
        for cid, judgments in result.get("candidate_claim_judgments", {}).items():
            support.update(judgments)
            if statuses.get((source_key, cid)) == "ranked_candidates":
                eligible_claims.update(judgments)
        for cid, judgments in result.get("candidate_addition_judgments", {}).items():
            addition_counts.update(judgments)
            if statuses.get((source_key, cid)) == "ranked_candidates":
                eligible_additions.update(judgments)
        for cid, judgments in result.get("candidate_attribution_judgments", {}).items():
            attribution_counts.update(judgments)
            if statuses.get((source_key, cid)) == "ranked_candidates":
                eligible_attribution.update(judgments)
        for judgment in result.get("candidate_quality_judgments", []):
            label = judgment["quality_improvement"]
            if label in {"yes", "no", "uncertain"}:
                quality_counts[label] += 1
                if statuses.get((source_key, judgment["candidate_id"])) == "ranked_candidates":
                    eligible_quality[label] += 1
        # Per-candidate summary is retained in the run evaluation. Meaning rows
        # are one per annotator; denominators include only decisive judgments.
        for judgment in result.get("candidate_meaning_judgments", []):
            cid, label = judgment["candidate_id"], judgment["meaning_preservation"]
            if label in {"preserved", "not_preserved"}:
                meaning_assessed += 1
                meaning_yes += label == "preserved"
            if statuses.get((source_key, cid)) == "ranked_candidates":
                    eligible_meaning["assessed"] += 1
                    eligible_meaning["preserved"] += label == "preserved"
        addition_assessed += addition_counts["yes"] + addition_counts["no"]
        for item in result.get("candidate_inventory", []):
            cid = item["candidate_id"]
            identity = (source_key[0], source_key[1], cid)
            if identity in inventory:
                raise ValueError("Candidate identity appears in repeated N1 runs for the same frozen source")
            inventory[identity] = item["validation_status"]
    attempts = [attempt for run in rows for attempt in run["attempts"]]
    attempt_counts = Counter(attempt["status"] for attempt in attempts)
    addition_yes = addition_counts["yes"]
    raw_decisive = sum(support[label] for label in ("supported", "unsupported", "contradicted"))
    eligible_decisive = sum(eligible_claims[label] for label in ("supported", "unsupported", "contradicted"))
    eligible_ids = {identity for identity, status in inventory.items() if status == "ranked_candidates"}
    return {
        "requirement_attempts": len(attempts), "generation_attempt_status": dict(attempt_counts),
        "candidate_count": len(inventory), "eligible_candidate_count": len(eligible_ids),
        "raw_proposal_claim_judgments": dict(support),
        "raw_unsupported_claim_rate": _rate(support["unsupported"], raw_decisive),
        "raw_contradicted_claim_rate": _rate(support["contradicted"], raw_decisive),
        "raw_decisive_claim_count": raw_decisive,
        "raw_uncertain_claim_count": support["uncertain"],
        "raw_unsupported_factual_addition_rate": _rate(addition_yes, addition_assessed),
        "raw_unsupported_additions_uncertain": addition_counts["uncertain"],
        "raw_evidence_attribution_accuracy": _rate(attribution_counts["correct"], attribution_counts["correct"] + attribution_counts["incorrect"]),
        "raw_evidence_attribution_assessed": attribution_counts["correct"] + attribution_counts["incorrect"],
        "raw_meaning_preservation_rate": _rate(meaning_yes, meaning_assessed),
        "raw_quality_improvement_rate": _rate(quality_counts["yes"], quality_counts["yes"] + quality_counts["no"]),
        "raw_quality_improvement_assessed": quality_counts["yes"] + quality_counts["no"],
        "raw_quality_improvement_uncertain": quality_counts["uncertain"],
        "eligible_candidate_claim_judgments": dict(eligible_claims),
        "eligible_unsupported_claim_rate": _rate(eligible_claims["unsupported"], eligible_decisive),
        "eligible_contradicted_claim_rate": _rate(eligible_claims["contradicted"], eligible_decisive),
        "eligible_decisive_claim_count": eligible_decisive,
        "eligible_uncertain_claim_count": eligible_claims["uncertain"],
        "eligible_unsupported_factual_addition_rate": _rate(eligible_additions["yes"], eligible_additions["yes"] + eligible_additions["no"]),
        "eligible_unsupported_factual_additions_assessed": eligible_additions["yes"] + eligible_additions["no"],
        "eligible_unsupported_additions_uncertain": eligible_additions["uncertain"],
        "eligible_evidence_attribution_accuracy": _rate(eligible_attribution["correct"], eligible_attribution["correct"] + eligible_attribution["incorrect"]),
        "eligible_evidence_attribution_assessed": eligible_attribution["correct"] + eligible_attribution["incorrect"],
        "eligible_quality_improvement_rate": _rate(eligible_quality["yes"], eligible_quality["yes"] + eligible_quality["no"]),
        "eligible_quality_improvement_assessed": eligible_quality["yes"] + eligible_quality["no"],
        "eligible_quality_improvement_uncertain": eligible_quality["uncertain"],
        "eligible_meaning_preservation_rate": _rate(eligible_meaning["preserved"], eligible_meaning["assessed"]),
        "meaning_assessed": meaning_assessed,
        "unsupported_additions_assessed": addition_assessed,
    }


def aggregate_n1(conditions: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine one or more run reports per N1 condition after source/frame checks.

    Each condition object contains ``condition_code`` and ``runs``. A run has
    ``evaluation`` (from evaluate_n1) and one attempt row per frozen requirement
    with status generated, failed, or no_candidate.
    """
    if len(conditions) != len(N1_CONDITIONS) or {row.get("condition_code") for row in conditions} != N1_CONDITIONS:
        raise ValueError("N1 aggregation requires exactly the three declared conditions")
    condition_sources: dict[str, dict[tuple[str, str], tuple[Any, ...]]] = {}
    output = {}
    all_human = True
    for condition in conditions:
        code = condition["condition_code"]
        runs = condition.get("runs", [])
        if not runs:
            raise ValueError(f"N1 condition {code} has no run or explicit failed-attempt ledger")
        frames: dict[tuple[str, str], tuple[Any, ...]] = {}
        for run in runs:
            evaluation = run["evaluation"]
            if evaluation.get("condition_code", code) != code:
                raise ValueError("N1 run condition identity mismatch")
            source_key = (evaluation.get("source_document_id"), evaluation.get("source_sha256"))
            frame = (evaluation.get("dataset_id"), evaluation.get("dataset_version"), evaluation.get("split"),
                     tuple(sorted(evaluation.get("source_requirement_ids", []))))
            if source_key in frames:
                raise ValueError(f"N1 condition {code} repeats the same frozen source document")
            frames[source_key] = frame
            attempts = run.get("attempts", [])
            attempt_ids = [item.get("requirement_id") for item in attempts]
            if not attempt_ids or len(set(attempt_ids)) != len(attempt_ids):
                raise ValueError("N1 attempts must explicitly cover unique frozen requirement IDs")
            if set(attempt_ids) != set(frame[-1]):
                raise ValueError("N1 attempt ledger does not match its evaluated requirement frame")
            if any(item.get("status") not in {"generated", "failed", "no_candidate"} for item in attempts):
                raise ValueError("Unknown N1 generation attempt status")
            if not {item["requirement_id"] for item in evaluation.get("candidate_inventory", [])} <= set(attempt_ids):
                raise ValueError("N1 candidate inventory contains a requirement absent from the attempt frame")
            if evaluation.get("research_metrics_status") != "Evaluated on supplied independent human labels":
                all_human = False
        condition_sources[code] = frames
        output[code] = _condition_summary(runs)
    expected_sources = condition_sources[next(iter(N1_CONDITIONS))]
    for code, frames in condition_sources.items():
        if frames != expected_sources:
            raise ValueError(f"N1 condition {code} does not use the same source documents, datasets, splits, and requirement IDs")
    sources = [{"source_document_id": doc_id, "source_sha256": digest,
                "dataset_id": frame[0], "dataset_version": frame[1], "split": frame[2],
                "requirement_ids": list(frame[3])}
               for (doc_id, digest), frame in sorted(expected_sources.items())]
    return {"evaluation_version": 1,
            "research_metrics_status": "Evaluated on supplied independent human labels" if all_human else "Not Evaluated",
            "sources": sources, "conditions": output,
            "notice": "Human judgments only. Eligible output is status-ranked candidates; validator outcomes are not research labels."}


def aggregate_n2(run_rows: list[dict[str, Any]], review_rows: list[dict[str, Any]],
                 preference_rows: list[dict[str, Any]], treatment_map: dict[str, str]) -> dict[str, Any]:
    """Aggregate N2 run observations and explicitly independent reviews.

    Required run fields: study/dataset/version/source ID/hash/split, requirement
    ID, condition_code, base_config_sha256, generation_budget, runtime_seconds,
    candidate IDs, eligible IDs and rejected IDs. Reviews carry matching source
    identity and a candidate ID, plus independent label provenance.
    """
    if set(treatment_map.values()) != N2_CONDITIONS:
        raise ValueError("N2 blinded treatment map must map exactly to the two conditions")
    if not run_rows:
        raise ValueError("N2 run observations are required")
    source_identity = {(r["study_id"], r["dataset_id"], r["dataset_version"], r["source_document_id"],
                        r["source_sha256"].lower(), r["split"], r["requirement_id"], r["base_config_sha256"], r["condition_code"])
                       for r in run_rows}
    if len(source_identity) != len(run_rows):
        raise ValueError("Duplicate N2 run observation or mismatched comparison identity")
    grouped: dict[str, list[dict[str, Any]]] = {c: [] for c in N2_CONDITIONS}
    for row in run_rows:
        condition = row.get("condition_code")
        if condition not in N2_CONDITIONS:
            raise ValueError("Unknown N2 condition")
        ids = row.get("candidate_ids", [])
        eligible = row.get("eligible_candidate_ids", [])
        diagnostic = row.get("diagnostic_candidate_ids", [])
        rejected = row.get("rejected_candidate_ids", [])
        categories = [set(eligible), set(diagnostic), set(rejected)]
        if (len(ids) != len(set(ids)) or any(categories[i] & categories[j] for i in range(3) for j in range(i + 1, 3))
                or not set.union(*categories) <= set(ids)):
            raise ValueError("N2 generated/eligible/rejected candidate identities are inconsistent")
        if row.get("generation_budget") != (1 if condition == "single_candidate" else 3):
            raise ValueError("N2 generation budget does not match its declared condition")
        if row.get("generation_status") not in {"generated", "failed", "no_candidate"}:
            raise ValueError("N2 generation status must preserve failures and empty outputs")
        if row["candidate_ids"] and row["generation_status"] != "generated":
            raise ValueError("N2 candidate IDs conflict with generation status")
        if float(row.get("runtime_seconds", -1)) < 0:
            raise ValueError("N2 runtime must be a nonnegative observed duration")
        grouped[condition].append(row)
    pair_keys = lambda rows: {(r["study_id"], r["dataset_id"], r["dataset_version"], r["source_document_id"],
                               r["source_sha256"].lower(), r["split"], r["requirement_id"], r["base_config_sha256"])
                              for r in rows}
    if pair_keys(grouped["single_candidate"]) != pair_keys(grouped["multi_candidate"]):
        raise ValueError("N2 conditions must use identical requirements and base model configuration")
    run_by_condition_candidate = {
        (condition, cid): row for condition, rows in grouped.items() for row in rows for cid in row["candidate_ids"]
    }
    review_keys = set()
    run_study_ids = {r["study_id"] for r in run_rows}
    if len(run_study_ids) != 1:
        raise ValueError("N2 comparison must use one study identity")
    for row in review_rows:
        if row.get("label_source") != "independent_human" or row.get("independence_confirmed") != "true":
            raise ValueError("N2 effectiveness aggregation requires declared independent human reviews")
        if row.get("condition_code") not in N2_CONDITIONS or row.get("meaning_preservation") not in {"preserved", "not_preserved", "uncertain"}:
            raise ValueError("Invalid N2 review condition or meaning judgment")
        if row.get("candidate_sha256") != hashlib.sha256(row["candidate_text"].encode("utf-8")).hexdigest():
            raise ValueError("N2 reviewed candidate text hash mismatch")
        key = (row["requirement_id"], row["condition_code"], row["blind_candidate_id"], row["annotator_id"])
        if key in review_keys:
            raise ValueError("Duplicate N2 candidate review")
        review_keys.add(key)
        run = run_by_condition_candidate.get((row["condition_code"], row["blind_candidate_id"]))
        if run is None or run["requirement_id"] != row["requirement_id"]:
            raise ValueError("N2 reviewed candidate is absent from run observations")
        if (row.get("study_id") != run["study_id"]
                or row.get("source_sha256", "").lower() != run["source_sha256"].lower()
                or row.get("source_document_id") != run["source_document_id"]
                or row.get("dataset_id") != run["dataset_id"]
                or row.get("dataset_version") != run["dataset_version"]
                or row.get("split") != run["split"]):
            raise ValueError("N2 review source/dataset provenance does not match its run")
        if row.get("quality_assessed") not in {"true", "false"} or row.get("quality_improved") not in {"yes", "no", "uncertain", "not_applicable"}:
            raise ValueError("N2 quality assessment fields must preserve unassessed and uncertain states")
    prefs = Counter()
    preference_keys = set()
    pref_count = 0
    for row in preference_rows:
        a, b, chosen = row.get("blind_treatment_a"), row.get("blind_treatment_b"), row.get("preferred_treatment")
        if a not in treatment_map or b not in treatment_map or a == b:
            raise ValueError("N2 preference treatment IDs must match a blinded two-arm comparison")
        if row.get("label_source") != "independent_human" or row.get("independence_confirmed") != "true":
            raise ValueError("N2 preference requires independent human provenance")
        if not row.get("annotator_id") or not row.get("protocol_version"):
            raise ValueError("N2 preference requires annotator and protocol provenance")
        preference_key = (row.get("study_id"), row.get("dataset_id"), row.get("dataset_version"),
            row.get("source_document_id"), row.get("source_sha256", "").lower(), row.get("split"),
            row.get("requirement_id"))
        if not any(key[:7] == preference_key for key in pair_keys(grouped["single_candidate"])):
            raise ValueError("N2 preference does not join to the paired source requirement")
        if chosen not in {a, b, "neither", "no_preference"}:
            raise ValueError("Invalid N2 preference judgment")
        if chosen in {a, b}:
            prefs[treatment_map[chosen]] += 1
        else:
            prefs[chosen] += 1
        pref_key = (row.get("requirement_id"), row.get("annotator_id"))
        if pref_key in preference_keys:
            raise ValueError("Duplicate N2 treatment preference from the same reviewer")
        preference_keys.add(pref_key)
        pref_count += 1
    condition_results = {}
    for condition, rows in grouped.items():
        generated_ids = [cid for r in rows for cid in r["candidate_ids"]]
        candidate_count = len(generated_ids)
        eligible_count = sum(len(r["eligible_candidate_ids"]) for r in rows)
        rejected_count = sum(len(r["rejected_candidate_ids"]) for r in rows)
        diagnostic_count = sum(len(r.get("diagnostic_candidate_ids", [])) for r in rows)
        candidate_reviews = [r for r in review_rows if r["condition_code"] == condition]
        decisive_meaning = [r for r in candidate_reviews if r["meaning_preservation"] != "uncertain"]
        quality_assessed = [r for r in candidate_reviews if r.get("quality_assessed") == "true" and r.get("quality_improved") in {"yes", "no"}]
        bdd = [r for r in candidate_reviews if r.get("readiness_after") in {"ready", "not_ready"}]
        condition_results[condition] = {
            "requirements": len(rows), "candidate_count": candidate_count,
            "distinct_candidate_count": len(set(generated_ids)), "eligible_candidate_count": eligible_count,
            "diagnostic_candidate_count": diagnostic_count,
            "candidate_rejection_rate": _rate(rejected_count, candidate_count),
            "no_eligible_candidate_rate": _rate(sum(not r["eligible_candidate_ids"] for r in rows), len(rows)),
            "meanings_assessed": len(decisive_meaning),
            "meaning_preservation_rate": _rate(sum(r["meaning_preservation"] == "preserved" for r in decisive_meaning), len(decisive_meaning)),
            "quality_review_count": len(quality_assessed),
            "quality_improved_count": sum(r.get("quality_improved") == "yes" for r in quality_assessed),
            "quality_improvement_rate": _rate(sum(r.get("quality_improved") == "yes" for r in quality_assessed), len(quality_assessed)),
            "bdd_assessed": len(bdd), "bdd_ready_rate": _rate(sum(r["readiness_after"] == "ready" for r in bdd), len(bdd)),
            "runtime_seconds": [float(r["runtime_seconds"]) for r in rows],
            "generation_budgets": sorted({int(r["generation_budget"]) for r in rows}),
            "generation_status_counts": dict(Counter(r["generation_status"] for r in rows)),
        }
    return {"evaluation_version": 1,
            "research_metrics_status": "Evaluated on supplied independent human labels" if review_rows and preference_rows else "Not Evaluated",
            "conditions": condition_results, "human_preference_counts": dict(prefs),
            "human_preference_assessed": pref_count,
            "notice": "No analyzer ranking scores used. Runtime and candidate counts are descriptive observations; effectiveness uses independent human labels."}


def prepare_n1_blinded_packet(sidecars: list[str | Path], output_csv: str | Path,
                              crosswalk_path: str | Path, *, seed: int) -> dict[str, Any]:
    """Write reviewer-facing candidate rows and a separate private condition crosswalk."""
    out, crosswalk = Path(output_csv), Path(crosswalk_path)
    if out.exists() or crosswalk.exists():
        raise FileExistsError("Refusing to overwrite blinded packet or condition crosswalk")
    candidates = []
    sidecar_records = []
    for path in sidecars:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        contract = data.get("contract")
        condition = ("ungrounded_proposal_only_v1" if contract == "c1.experimental-ungrounded-proposals"
                     else f"{data.get('generator', {}).get('grounding_mode_used')}_grounded")
        if condition not in N1_CONDITIONS:
            raise ValueError("Unsupported N1 candidate sidecar condition")
        sidecar_records.append((condition, data))
        for req in data.get("requirements", []):
            for kind in ("ranked_candidates", "diagnostic_suggestions", "rejected_candidates"):
                for candidate in req.get(kind, []):
                    from c1_requirement_quality.refinement import stable_candidate_id
                    if candidate.get("candidate_id") != stable_candidate_id(req["requirement_id"], candidate.get("text", "")):
                        raise ValueError("N1 packet candidate ID does not bind to requirement and exact text")
                    candidates.append({"condition": condition, "candidate_id": candidate["candidate_id"],
                        "requirement_id": req["requirement_id"], "original_text": req["original_text"],
                        "candidate_text": candidate["text"], "candidate_sha256": hashlib.sha256(candidate["text"].encode()).hexdigest(),
                        "source_sha256": data["source_sha256"], "source_document_id":
                            data.get("source_document", {}).get("document_id") or data.get("source_document", {}).get("name", "")})
    if len({condition for condition, _ in sidecar_records}) > 1:
        metadata = [data.get("generator", {}) for _, data in sidecar_records]
        if (any(isinstance(item.get("generation_configuration"), dict) for item in metadata)
                and {condition for condition, _ in sidecar_records} != N1_CONDITIONS):
            raise ValueError("Comparable N1 hosted arms require all three declared conditions")
        if any(not isinstance(item.get("generation_configuration"), dict)
               or not isinstance(item.get("prompt_provenance"), dict) for item in metadata):
            raise ValueError("Comparable N1 sidecars require generation and prompt provenance")
        def common_configuration(item):
            return {key: value for key, value in item["generation_configuration"].items()
                    if key != "workflow_adapter"}
        first = metadata[0]
        if any(common_configuration(item) != common_configuration(first)
               or item["prompt_provenance"] != first["prompt_provenance"]
               or item.get("max_candidates_requested") != first.get("max_candidates_requested")
               for item in metadata[1:]):
            raise ValueError("N1 conditions must share model, settings, prompt, and candidate budget")
        frames_by_source = {}
        for condition, data in sidecar_records:
            source_key = (data.get("source_sha256"),
                data.get("source_document", {}).get("document_id") or
                data.get("source_document", {}).get("name"))
            by_condition = frames_by_source.setdefault(source_key, {})
            if condition in by_condition:
                raise ValueError("N1 packet repeats a condition for the same frozen source")
            by_condition[condition] = tuple(sorted(row.get("requirement_id")
                                                    for row in data.get("requirements", [])))
        expected_conditions = {condition for condition, _ in sidecar_records}
        if any(set(by_condition) != expected_conditions or len(set(by_condition.values())) != 1
               for by_condition in frames_by_source.values()):
            raise ValueError("N1 conditions must use the same requirement IDs for each frozen source")
        contexts = [item.get("generation_context") for item in metadata]
        if any(not isinstance(context, dict) for context in contexts):
            raise ValueError("N1 comparison requires recorded generation-context provenance")
        if any(context.get("human_clarification_context_provided_to_generator") is not False
               for context in contexts):
            raise ValueError("N1 grounding comparison requires human clarification to be absent in every condition")
        for condition, data in sidecar_records:
            context = data["generator"]["generation_context"]
            expected = {"ungrounded_proposal_only_v1": "ungrounded_proposal_only_v1",
                        "lexical_grounded": "lexical_grounded", "rag_grounded": "rag_grounded"}[condition]
            if context.get("condition") != expected:
                raise ValueError("N1 sidecar generation context does not match its declared condition")
            if condition == "ungrounded_proposal_only_v1" and context.get("evidence_context_provided_to_generator") is not False:
                raise ValueError("Ungrounded N1 proposals must not receive evidence context")
        from c1_requirement_quality.groq_generator import prompt_provenance
        for item in metadata:
            configuration = item["generation_configuration"]
            if configuration.get("generation_kind") == "api_llm":
                budget = item.get("max_candidates_requested")
                if item["prompt_provenance"] != prompt_provenance(budget):
                    raise ValueError("N1 hosted prompt provenance does not match the current prompt for its budget")
        actual_models = {}
        for condition, data in sidecar_records:
            generator = data["generator"]
            if generator["generation_configuration"].get("generation_kind") != "api_llm":
                continue
            source_key = (data.get("source_sha256"),
                data.get("source_document", {}).get("document_id") or
                data.get("source_document", {}).get("name"))
            for requirement in data.get("requirements", []):
                observation = requirement.get("generation", {})
                if observation.get("status") == "generated":
                    actual = _actual_hosted_provider(observation)
                    actual_models.setdefault((source_key, requirement["requirement_id"]), {})[condition] = actual
        if any(len(set(used.values())) > 1 for used in actual_models.values()):
            raise ValueError("N1 generated candidates used different actual providers or models across conditions")
    ids = [(row["condition"], row["candidate_id"]) for row in candidates]
    if len(ids) != len(set(ids)):
        raise ValueError("Candidate IDs must be unique within each N1 condition")
    random.Random(seed).shuffle(candidates)
    out.parent.mkdir(parents=True, exist_ok=True)
    crosswalk.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="") as stream:
        fields = ("blind_candidate_id", "requirement_id", "original_text", "candidate_text", "candidate_sha256", "source_document_id", "source_sha256")
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader()
        for i, row in enumerate(candidates, 1):
            row["blind_candidate_id"] = f"BLIND-{i:06d}"
            writer.writerow({key: row[key] for key in fields})
    with crosswalk.open("x", encoding="utf-8", newline="") as stream:
        fields = ("blind_candidate_id", "candidate_id", "condition_code", "requirement_id", "candidate_sha256")
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader()
        for i, row in enumerate(candidates, 1):
            writer.writerow({"blind_candidate_id": f"BLIND-{i:06d}", "candidate_id": row["candidate_id"],
                             "condition_code": row["condition"], "requirement_id": row["requirement_id"],
                             "candidate_sha256": row["candidate_sha256"]})
    return {"packet_rows": len(candidates), "seed": seed,
            "packet_sha256": _hash_file(out), "crosswalk_sha256": _hash_file(crosswalk)}


def prepare_n2_blinded_packet(single_sidecar: str | Path, multi_sidecar: str | Path,
                              output_csv: str | Path, crosswalk_path: str | Path, *, seed: int) -> dict[str, Any]:
    """Blind candidate identities and treatment while checking paired N2 inputs."""
    out, crosswalk = Path(output_csv), Path(crosswalk_path)
    if out.exists() or crosswalk.exists():
        raise FileExistsError("Refusing to overwrite N2 packet or treatment crosswalk")
    def load(path: str | Path, condition: str):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.get("contract") != "c1.candidate-suggestions":
            raise ValueError("N2 packet requires normal independently validated candidate sidecars")
        rows = {}
        for req in data.get("requirements", []):
            rid, original = req.get("requirement_id"), req.get("original_text")
            if not rid or not original or rid in rows:
                raise ValueError("N2 sidecar requirement IDs/text must be present and unique")
            rows[rid] = {"original_text": original, "candidates": []}
            for kind in ("ranked_candidates", "diagnostic_suggestions", "rejected_candidates"):
                for candidate in req.get(kind, []):
                    from c1_requirement_quality.refinement import stable_candidate_id
                    text, cid = candidate.get("text"), candidate.get("candidate_id")
                    if not isinstance(text, str) or cid != stable_candidate_id(rid, text):
                        raise ValueError("N2 candidate identity does not bind to exact requirement/text")
                    rows[rid]["candidates"].append({"candidate_id": cid, "candidate_text": text,
                        "candidate_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                        "validation_status": kind, "condition": condition})
        return data, rows
    single, single_rows = load(single_sidecar, "single_candidate")
    multi, multi_rows = load(multi_sidecar, "multi_candidate")
    sidecars_by_condition = ((single, "single_candidate", 1), (multi, "multi_candidate", 3))
    generation_metadata = []
    for data, condition, expected_budget in sidecars_by_condition:
        generator = data.get("generator", {})
        config = generator.get("generation_configuration")
        declared = generator.get("max_candidates_requested", generator.get("requested_candidate_count"))
        if isinstance(config, dict) or declared is not None or "prompt_provenance" in generator:
            if (not isinstance(config, dict) or declared != expected_budget
                    or config.get("max_candidates") != expected_budget):
                raise ValueError(f"N2 {condition} sidecar does not record its requested candidate budget")
            prompt = generator.get("prompt_provenance")
            if config.get("generation_kind") == "api_llm":
                from c1_requirement_quality.groq_generator import prompt_provenance
                if not isinstance(prompt, dict) or prompt != prompt_provenance(expected_budget):
                    raise ValueError(f"N2 {condition} prompt provenance does not match its candidate budget")
            for req in data.get("requirements", []):
                observation = req.get("generation")
                if not isinstance(observation, dict):
                    raise ValueError("N2 generation sidecar is missing per-requirement generation observations")
                status = observation.get("status")
                count = observation.get("actual_candidate_count_returned")
                if (observation.get("requested_candidate_count") != expected_budget
                        or status not in {"generated", "failed", "no_candidate"}
                        or count is not None and (type(count) is not int or not 0 <= count <= expected_budget)
                        or status == "generated" and (type(count) is not int or count < 1)
                        or status == "failed" and count is not None
                        or status == "no_candidate" and count != 0):
                    raise ValueError("N2 per-requirement generation count/status is inconsistent")
            generation_metadata.append((condition, config, generator.get("generation_context")))
    if generation_metadata:
        if len(generation_metadata) != 2:
            raise ValueError("Both N2 conditions must preserve generation metadata")
        _, single_config, single_context = generation_metadata[0]
        _, multi_config, multi_context = generation_metadata[1]
        if ({key: value for key, value in single_config.items() if key != "max_candidates"}
                != {key: value for key, value in multi_config.items() if key != "max_candidates"}):
            raise ValueError("N2 conditions must use the same provider, model, settings, and validation policy")
        if (single_context is None) != (multi_context is None) or (
                single_context is not None and single_context != multi_context):
            raise ValueError("N2 conditions must use the same grounding and clarification context")
        if single_config.get("generation_kind") == "api_llm":
            single_by_id = {row["requirement_id"]: row for row in single.get("requirements", [])}
            multi_by_id = {row["requirement_id"]: row for row in multi.get("requirements", [])}
            actual_models = {}
            for condition, requirements in (("single_candidate", single_by_id), ("multi_candidate", multi_by_id)):
                for rid, requirement in requirements.items():
                    observation = requirement.get("generation", {})
                    if observation.get("status") == "generated":
                        actual_models.setdefault(rid, {})[condition] = _actual_hosted_provider(observation)
            if any(len(set(used.values())) > 1 for used in actual_models.values()):
                raise ValueError("N2 conditions used different actual providers or models for the same requirement")
    def identity(data):
        generator = data.get("generator", {})
        config = generator.get("generation_configuration") or generator.get("configuration")
        if not isinstance(config, dict):
            config = {key: generator.get(key) for key in
                      ("backend", "model", "model_version", "temperature", "prompt_sha256", "generation_prompt_sha256")}
        else:
            config = {key: value for key, value in config.items() if key != "max_candidates"}
        return (data.get("source_sha256"), data.get("input_sha256"),
            data.get("source_document", {}).get("name"), config)
    if identity(single) != identity(multi) or set(single_rows) != set(multi_rows):
        raise ValueError("N2 sidecars must share frozen source/input, model configuration, and requirement IDs")
    for rid in single_rows:
        if single_rows[rid]["original_text"] != multi_rows[rid]["original_text"]:
            raise ValueError("N2 original requirement text differs between candidate budgets")
    rows = []
    for condition_rows in (single_rows, multi_rows):
        for rid, record in condition_rows.items():
            for candidate in record["candidates"]:
                rows.append({**candidate, "requirement_id": rid, "original_text": record["original_text"],
                    "source_sha256": single["source_sha256"],
                    "source_document_id": single.get("source_document", {}).get("document_id") or
                        single.get("source_document", {}).get("name", "")})
    all_keys = [(row["condition"], row["candidate_id"]) for row in rows]
    if len(all_keys) != len(set(all_keys)):
        raise ValueError("Duplicate candidate identity within one N2 arm")
    random.Random(seed).shuffle(rows)
    out.parent.mkdir(parents=True, exist_ok=True); crosswalk.parent.mkdir(parents=True, exist_ok=True)
    display_fields = ("blind_candidate_id", "requirement_id", "original_text", "candidate_text",
        "candidate_sha256", "source_document_id", "source_sha256")
    with out.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=display_fields); writer.writeheader()
        for index, row in enumerate(rows, 1):
            row["blind_candidate_id"] = f"N2-BLIND-{index:06d}"
            writer.writerow({key: row[key] for key in display_fields})
    cross_fields = ("blind_candidate_id", "candidate_id", "condition_code", "validation_status", "requirement_id", "candidate_sha256")
    with crosswalk.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=cross_fields); writer.writeheader()
        for index, row in enumerate(rows, 1):
            writer.writerow({"blind_candidate_id": f"N2-BLIND-{index:06d}", "candidate_id": row["candidate_id"],
                "condition_code": row["condition"], "validation_status": row["validation_status"],
                "requirement_id": row["requirement_id"], "candidate_sha256": row["candidate_sha256"]})
    return {"packet_rows": len(rows), "seed": seed, "packet_sha256": _hash_file(out),
            "crosswalk_sha256": _hash_file(crosswalk)}


def prepare_n3_blinded_packet(validated_requirements_path: str | Path, manifest_path: str | Path,
                              output_csv: str | Path, *, dataset_id: str, dataset_version: str,
                              split: str, seed: int) -> dict[str, Any]:
    """Create a policy-blind pair frame from the exact frozen C1 requirement artifact."""
    out = Path(output_csv)
    if out.exists():
        raise FileExistsError("Refusing to overwrite N3 packet")
    artifact_raw = Path(validated_requirements_path).read_bytes()
    manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
    if hashlib.sha256(artifact_raw).hexdigest() != manifest.get("artifact_sha256"):
        raise ValueError("N3 packet source artifact hash does not match frozen manifest")
    artifact = json.loads(artifact_raw.decode("utf-8-sig"))
    requirements = artifact.get("requirements")
    if not isinstance(requirements, list) or len(requirements) < 2:
        raise ValueError("N3 packet requires at least two manifest-bound requirements")
    ids = [row.get("requirement_id") for row in requirements]
    if any(not isinstance(rid, str) or not rid for rid in ids) or len(ids) != len(set(ids)):
        raise ValueError("N3 requirement IDs must be present and unique")
    by_id = {row["requirement_id"]: row for row in requirements}
    pairs = list(itertools.combinations(sorted(ids), 2))
    random.Random(seed).shuffle(pairs)
    from c1_requirement_quality.pair_evaluation import canonical_pair_id
    # The packet header is a separate display schema, intentionally containing
    # no analyzer class, policy version, score, rank, or condition identity.
    fields = ("packet_id", "dataset_id", "dataset_version", "source_document_id", "source_sha256", "pair_id",
        "left_requirement_id", "left_requirement_text", "left_source_locator", "right_requirement_id",
        "right_requirement_text", "right_source_locator", "context_text", "context_source_locator",
        "context_window_policy", "packet_version")
    rows = []
    for index, (left_id, right_id) in enumerate(pairs, 1):
        left, right = by_id[left_id], by_id[right_id]
        rows.append({"packet_id": f"N3-{index:06d}", "dataset_id": dataset_id,
            "dataset_version": dataset_version, "source_document_id": manifest["document_id"],
            "source_sha256": manifest["sha256"], "pair_id": canonical_pair_id([left_id, right_id]),
            "left_requirement_id": left_id, "left_requirement_text": left.get("original_text", ""),
            "left_source_locator": str(left.get("source_locator", "")), "right_requirement_id": right_id,
            "right_requirement_text": right.get("original_text", ""),
            "right_source_locator": str(right.get("source_locator", "")),
            "context_text": "", "context_source_locator": "", "context_window_policy": "pair-requirements-only; consult frozen SRS for cited context",
            "packet_version": "n3-blinded-pair-packet-v1"})
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader(); writer.writerows(rows)
    return {"pair_count": len(rows), "seed": seed, "packet_sha256": _hash_file(out),
            "source_artifact_sha256": hashlib.sha256(artifact_raw).hexdigest(), "split": split,
            "research_metrics_status": "Not Evaluated"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Aggregate C1 research conditions or prepare a blinded N1 packet")
    sub = parser.add_subparsers(dest="command", required=True)
    n1 = sub.add_parser("aggregate-n1"); n1.add_argument("--input", required=True); n1.add_argument("--out", required=True)
    n2 = sub.add_parser("aggregate-n2"); n2.add_argument("--input", required=True); n2.add_argument("--out", required=True)
    packet = sub.add_parser("blind-n1"); packet.add_argument("--sidecar", action="append", required=True)
    packet.add_argument("--out", required=True); packet.add_argument("--crosswalk", required=True); packet.add_argument("--seed", type=int, required=True)
    n2packet = sub.add_parser("blind-n2"); n2packet.add_argument("--single", required=True); n2packet.add_argument("--multi", required=True)
    n2packet.add_argument("--out", required=True); n2packet.add_argument("--crosswalk", required=True); n2packet.add_argument("--seed", type=int, required=True)
    n3packet = sub.add_parser("blind-n3"); n3packet.add_argument("--validated-requirements", required=True)
    n3packet.add_argument("--source-manifest", required=True); n3packet.add_argument("--dataset-id", required=True)
    n3packet.add_argument("--dataset-version", required=True); n3packet.add_argument("--split", required=True)
    n3packet.add_argument("--seed", type=int, required=True); n3packet.add_argument("--out", required=True)
    agreement = sub.add_parser("agreement"); agreement.add_argument("--annotations", required=True)
    agreement.add_argument("--item-key", required=True); agreement.add_argument("--annotator-key", default="annotator_id")
    agreement.add_argument("--label-key", required=True); agreement.add_argument("--annotator-a", required=True)
    agreement.add_argument("--annotator-b", required=True); agreement.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if args.command == "blind-n1":
        result = prepare_n1_blinded_packet(args.sidecar, args.out, args.crosswalk, seed=args.seed)
    elif args.command == "blind-n2":
        result = prepare_n2_blinded_packet(args.single, args.multi, args.out, args.crosswalk, seed=args.seed)
    elif args.command == "blind-n3":
        result = prepare_n3_blinded_packet(args.validated_requirements, args.source_manifest, args.out,
            dataset_id=args.dataset_id, dataset_version=args.dataset_version, split=args.split, seed=args.seed)
    elif args.command == "agreement":
        output = Path(args.out)
        if output.exists(): raise FileExistsError("Refusing to overwrite existing agreement output")
        with Path(args.annotations).open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        result = cohen_kappa(rows, item_key=args.item_key, annotator_key=args.annotator_key,
                             label_key=args.label_key, annotator_a=args.annotator_a, annotator_b=args.annotator_b)
        result["annotation_file_sha256"] = _hash_file(args.annotations)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    else:
        output = Path(args.out)
        if output.exists(): raise FileExistsError("Refusing to overwrite existing aggregate output")
        payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = aggregate_n1(payload["conditions"]) if args.command == "aggregate-n1" else aggregate_n2(
            payload["runs"], payload["reviews"], payload["preferences"], payload["treatment_map"])
        result["input_sha256"] = _hash_file(args.input)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    print(result.get("research_metrics_status", "packet prepared"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
