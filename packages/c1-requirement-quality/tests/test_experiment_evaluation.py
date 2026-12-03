"""Synthetic-only tests for C1 condition aggregation and blind packet creation."""
import copy
import csv
import hashlib
import json

import pytest

from c1_requirement_quality.experiment_evaluation import (aggregate_n1, aggregate_n2, cohen_kappa,
    prepare_n1_blinded_packet, prepare_n2_blinded_packet, prepare_n3_blinded_packet)
from c1_requirement_quality.n1_evaluation import evaluate_n1
from c1_requirement_quality.refinement import stable_candidate_id
from c1_requirement_quality.groq_generator import prompt_provenance


SOURCE = "The system shall retain records for 30 days."
SOURCE_SHA = hashlib.sha256(SOURCE.encode()).hexdigest()
INPUT_SHA = hashlib.sha256(b"frozen synthetic requirements").hexdigest()
MANIFEST = {"document_id": "SYNTH-DOC", "sha256": SOURCE_SHA, "artifact_sha256": INPUT_SHA}


def n1_condition(code):
    contract = "c1.experimental-ungrounded-proposals" if code.startswith("ungrounded") else "c1.candidate-suggestions"
    mode = "lexical" if code == "lexical_grounded" else "rag" if code == "rag_grounded" else None
    text = SOURCE
    cid = stable_candidate_id("R1", text)
    sidecar = {"contract": contract, "source_sha256": SOURCE_SHA, "input_sha256": INPUT_SHA,
        "generator": {"grounding_mode_used": mode},
        "experimental": {"arm": "ungrounded-proposal-only-v1", "publication_allowed": False} if mode is None else {},
        "requirements": [{"requirement_id": "R1", "original_text": SOURCE,
            "ranked_candidates": [{"candidate_id": cid, "text": text}], "diagnostic_suggestions": [], "rejected_candidates": []}]}
    result = evaluate_n1([], [], sidecar, MANIFEST, SOURCE, dataset_id="synthetic", dataset_version="v1", split="synthetic-test")
    result["candidate_quality_judgments"] = [{"candidate_id": cid, "quality_improvement": "yes"}]
    return result, cid


def test_n1_cross_condition_aggregation_requires_same_frame_and_keeps_synthetic_not_evaluated():
    conditions = []
    for code in ("ungrounded_proposal_only_v1", "lexical_grounded", "rag_grounded"):
        result, _ = n1_condition("lexical_grounded" if code == "rag_grounded" else code)
        # Aggregator rehearsal uses only explicit synthetic report fixtures;
        # authenticated RAG compatibility is independently exercised below.
        result["condition_code"] = code
        conditions.append({"condition_code": code, "runs": [{"evaluation": result,
            "attempts": [{"requirement_id": "R1", "status": "generated"}]}]})
    aggregate = aggregate_n1(conditions)
    assert aggregate["research_metrics_status"] == "Not Evaluated"
    assert aggregate["conditions"]["rag_grounded"]["candidate_count"] == 1
    assert aggregate["conditions"]["lexical_grounded"]["raw_quality_improvement_rate"] == 1
    assert aggregate["conditions"]["lexical_grounded"]["eligible_quality_improvement_rate"] == 1
    second_doc_conditions = []
    for condition in conditions:
        first = condition["runs"][0]
        second_eval = copy.deepcopy(first["evaluation"])
        second_eval["source_document_id"] = "SYNTH-DOC-2"
        second_eval["source_sha256"] = hashlib.sha256(b"second synthetic source").hexdigest()
        second_eval["candidate_inventory"] = [{**item, "candidate_id": item["candidate_id"] + "-DOC2"}
                                                for item in second_eval["candidate_inventory"]]
        second_eval["candidate_claim_judgments"] = {}
        second_eval["candidate_meaning_judgments"] = []
        second_eval["source_requirement_ids"] = ["R1"]
        second_doc_conditions.append({"condition_code": condition["condition_code"], "runs": [first,
            {"evaluation": second_eval, "attempts": [{"requirement_id": "R1", "status": "generated"}]}]})
    multi_doc = aggregate_n1(second_doc_conditions)
    assert len(multi_doc["sources"]) == 2
    broken = copy.deepcopy(conditions)
    broken[0]["runs"][0]["attempts"] = [{"requirement_id": "R2", "status": "failed"}]
    with pytest.raises(ValueError, match="attempt ledger"):
        aggregate_n1(broken)


def n2_run(condition, budget, cid):
    return {"study_id": "S", "dataset_id": "D", "dataset_version": "v1", "source_document_id": "DOC",
        "source_sha256": SOURCE_SHA, "split": "pilot", "requirement_id": "R1", "condition_code": condition,
        "base_config_sha256": "c" * 64, "generation_budget": budget, "runtime_seconds": 1.25,
        "generation_status": "generated", "candidate_ids": [cid], "eligible_candidate_ids": [cid],
        "diagnostic_candidate_ids": [], "rejected_candidate_ids": []}


def test_n2_aggregation_checks_paired_config_and_reports_counts_without_fabricating_effectiveness():
    runs = [n2_run("single_candidate", 1, "SINGLE"), n2_run("multi_candidate", 3, "MULTI")]
    runs[1]["candidate_ids"].append("DIAGNOSTIC")
    runs[1]["diagnostic_candidate_ids"] = ["DIAGNOSTIC"]
    result = aggregate_n2(runs, [], [], {"A": "single_candidate", "B": "multi_candidate"})
    assert result["research_metrics_status"] == "Not Evaluated"
    assert result["conditions"]["multi_candidate"]["candidate_count"] == 2
    assert result["conditions"]["multi_candidate"]["diagnostic_candidate_count"] == 1
    assert result["conditions"]["single_candidate"]["generation_budgets"] == [1]
    runs[1]["base_config_sha256"] = "d" * 64
    with pytest.raises(ValueError, match="identical requirements"):
        aggregate_n2(runs, [], [], {"A": "single_candidate", "B": "multi_candidate"})


def test_n2_independent_reviews_and_preference_are_bound_and_aggregated():
    runs = [n2_run("single_candidate", 1, "SINGLE"), n2_run("multi_candidate", 3, "MULTI")]
    review = {"study_id": "S", "dataset_id": "D", "dataset_version": "v1", "source_document_id": "DOC",
        "source_sha256": SOURCE_SHA, "split": "pilot", "requirement_id": "R1", "condition_code": "multi_candidate",
        "blind_candidate_id": "MULTI", "candidate_text": SOURCE,
        "candidate_sha256": hashlib.sha256(SOURCE.encode()).hexdigest(), "annotator_id": "reviewer-1",
        "protocol_version": "n2-v2", "label_source": "independent_human", "independence_confirmed": "true",
        "meaning_preservation": "preserved", "quality_assessed": "true", "quality_improved": "yes",
        "readiness_after": "ready"}
    pref = {"study_id": "S", "dataset_id": "D", "dataset_version": "v1", "source_document_id": "DOC",
        "source_sha256": SOURCE_SHA, "split": "pilot", "requirement_id": "R1",
        "blind_treatment_a": "A", "blind_treatment_b": "B", "preferred_treatment": "B",
        "label_source": "independent_human", "independence_confirmed": "true", "annotator_id": "reviewer-1",
        "protocol_version": "n2-v2"}
    result = aggregate_n2(runs, [review], [pref], {"A": "single_candidate", "B": "multi_candidate"})
    assert result["research_metrics_status"] == "Evaluated on supplied independent human labels"
    assert result["conditions"]["multi_candidate"]["meaning_preservation_rate"] == 1
    assert result["conditions"]["multi_candidate"]["quality_improvement_rate"] == 1
    assert result["human_preference_counts"] == {"multi_candidate": 1}


def test_blinded_packet_is_seeded_and_keeps_crosswalk_separate(tmp_path):
    sidecar = {"contract": "c1.candidate-suggestions", "source_sha256": SOURCE_SHA,
        "source_document": {"name": "SYNTH-DOC"}, "generator": {"grounding_mode_used": "lexical"},
        "requirements": [{"requirement_id": "R1", "original_text": SOURCE,
            "ranked_candidates": [{"candidate_id": stable_candidate_id("R1", SOURCE), "text": SOURCE}], "diagnostic_suggestions": [], "rejected_candidates": []}]}
    path = tmp_path / "lexical.json"; path.write_text(json.dumps(sidecar), encoding="utf-8")
    out, cross = tmp_path / "blind.csv", tmp_path / "secret-crosswalk.csv"
    summary = prepare_n1_blinded_packet([path], out, cross, seed=17)
    assert summary["packet_rows"] == 1
    assert "condition_code" not in out.read_text(encoding="utf-8").splitlines()[0]
    assert "lexical_grounded" in cross.read_text(encoding="utf-8")


def test_n2_blinded_packet_checks_same_source_and_hides_treatment(tmp_path):
    def sidecar(text):
        return {"contract": "c1.candidate-suggestions", "source_sha256": SOURCE_SHA,
            "input_sha256": INPUT_SHA, "source_document": {"name": "SYNTH-DOC"},
            "generator": {"backend": "Deterministic", "grounding_mode_used": "lexical"},
            "requirements": [{"requirement_id": "R1", "original_text": SOURCE,
                "ranked_candidates": [{"candidate_id": stable_candidate_id("R1", text), "text": text}],
                "diagnostic_suggestions": [], "rejected_candidates": []}]}
    single, multi = tmp_path / "single.json", tmp_path / "multi.json"
    single.write_text(json.dumps(sidecar(SOURCE)), encoding="utf-8")
    multi.write_text(json.dumps(sidecar("The system must retain records for 30 days.")), encoding="utf-8")
    packet, crosswalk = tmp_path / "n2.csv", tmp_path / "n2-private.csv"
    result = prepare_n2_blinded_packet(single, multi, packet, crosswalk, seed=31)
    assert result["packet_rows"] == 2
    assert "condition_code" not in packet.read_text(encoding="utf-8").splitlines()[0]
    with crosswalk.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert {row["condition_code"] for row in rows} == {"single_candidate", "multi_candidate"}


def test_n2_blinding_accepts_budget_specific_prompts_with_same_common_model_config(tmp_path):
    def sidecar(text, budget):
        return {"contract": "c1.candidate-suggestions", "source_sha256": SOURCE_SHA,
            "input_sha256": INPUT_SHA, "source_document": {"name": "SYNTH-DOC"},
            "generator": {"backend": "HybridQwenBackend", "generation_kind": "api_llm",
                "max_candidates_requested": budget,
                "generation_configuration": {"backend": "HybridQwenBackend", "generation_kind": "api_llm", "provider": "groq",
                    "configured_model_identifier": "qwen/test", "model_revision": None,
                    "temperature": 0, "timeout_seconds": 30, "max_output_tokens": 512,
                    "max_candidates": budget, "prompt_family": "c1-qwen-rewrite-v1",
                    "validation_policy": "current-c1-candidate-validation"},
                "prompt_provenance": prompt_provenance(budget),
                "generation_context": {"condition": "lexical_grounded",
                    "evidence_context_provided_to_generator": True,
                    "human_clarification_context_provided_to_generator": False}},
            "requirements": [{"requirement_id": "R1", "original_text": SOURCE,
                "generation": {"status": "generated", "requested_candidate_count": budget,
                    "actual_candidate_count_returned": budget, "failure_code": None,
                    "provider_attempts": [{"provider": "groq", "model": "qwen/test",
                        "status": "received", "candidate_count_returned": budget}]},
                "ranked_candidates": [{"candidate_id": stable_candidate_id("R1", text), "text": text}],
                "diagnostic_suggestions": [], "rejected_candidates": []}]}
    single, multi = tmp_path / "single.json", tmp_path / "multi.json"
    single.write_text(json.dumps(sidecar(SOURCE, 1)), encoding="utf-8")
    multi.write_text(json.dumps(sidecar("The system must retain records for 30 days.", 3)), encoding="utf-8")
    result = prepare_n2_blinded_packet(single, multi, tmp_path / "display.csv",
        tmp_path / "crosswalk.csv", seed=32)
    assert result["packet_rows"] == 2
    bad = sidecar("The system must retain records for 30 days.", 3)
    bad["requirements"][0]["generation"]["provider_attempts"][0]["provider"] = "hf:other"
    multi.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="different actual providers or models"):
        prepare_n2_blinded_packet(single, multi, tmp_path / "bad-provider.csv",
            tmp_path / "bad-provider-crosswalk.csv", seed=32)
    bad = sidecar("The system must retain records for 30 days.", 3)
    bad["generator"]["generation_configuration"]["configured_model_identifier"] = "qwen/other"
    multi.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="same provider, model"):
        prepare_n2_blinded_packet(single, multi, tmp_path / "bad-display.csv",
            tmp_path / "bad-crosswalk.csv", seed=32)


def test_n1_blinding_requires_matched_budget_prompt_and_no_clarifications(tmp_path):
    sidecars = []
    candidates = {
        "ungrounded_proposal_only_v1": ("c1.experimental-ungrounded-proposals", "lexical", False),
        "lexical_grounded": ("c1.candidate-suggestions", "lexical", True),
        "rag_grounded": ("c1.candidate-suggestions", "rag", True),
    }
    for index, (condition, (contract, mode, evidence)) in enumerate(candidates.items()):
        candidate = SOURCE if index == 0 else "The system must retain records for 30 days."
        payload = {"contract": contract, "source_sha256": SOURCE_SHA,
            "source_document": {"document_id": "SYNTH-DOC"},
            "generator": {"grounding_mode_used": mode, "max_candidates_requested": 3,
                "generation_configuration": {"backend": "HybridQwenBackend", "generation_kind": "api_llm", "provider": "groq",
                    "configured_model_identifier": "qwen/test", "max_candidates": 3,
                    "prompt_family": "c1-qwen-rewrite-v1", "workflow_adapter": "cli" if index < 2 else "rag"},
                "prompt_provenance": prompt_provenance(3),
                "generation_context": {"condition": condition,
                    "evidence_context_provided_to_generator": evidence,
                    "human_clarification_context_provided_to_generator": False}},
            "requirements": [{"requirement_id": "R1", "original_text": SOURCE,
                "generation": {"status": "generated", "requested_candidate_count": 3,
                    "actual_candidate_count_returned": 1, "provider_attempts": [{
                        "provider": "groq", "model": "qwen/test", "status": "received",
                        "candidate_count_returned": 1}],
                    "evidence_context_provided_to_generator": evidence,
                    "human_clarification_context_provided_to_generator": False},
                "ranked_candidates": [{"candidate_id": stable_candidate_id("R1", candidate), "text": candidate}],
                "diagnostic_suggestions": [], "rejected_candidates": []}]}
        path = tmp_path / f"{condition}.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        sidecars.append(path)
    with pytest.raises(ValueError, match="all three declared conditions"):
        prepare_n1_blinded_packet(sidecars[:2], tmp_path / "partial-n1.csv",
            tmp_path / "partial-crosswalk.csv", seed=33)
    result = prepare_n1_blinded_packet(sidecars, tmp_path / "n1-display.csv",
        tmp_path / "n1-crosswalk.csv", seed=33)
    assert result["packet_rows"] == 3
    payload = json.loads(sidecars[2].read_text(encoding="utf-8"))
    payload["requirements"][0]["generation"]["provider_attempts"][0]["provider"] = "hf:other"
    sidecars[2].write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="different actual providers or models"):
        prepare_n1_blinded_packet(sidecars, tmp_path / "mismatched-provider.csv",
            tmp_path / "mismatched-provider-crosswalk.csv", seed=33)
    payload = json.loads(sidecars[1].read_text(encoding="utf-8"))
    payload["generator"]["generation_context"]["human_clarification_context_provided_to_generator"] = True
    sidecars[1].write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ValueError, match="human clarification"):
        prepare_n1_blinded_packet(sidecars, tmp_path / "bad-n1-display.csv",
            tmp_path / "bad-n1-crosswalk.csv", seed=33)


def test_cohen_kappa_excludes_uncertain_and_reports_zero_assessed():
    rows = [
        {"id": "1", "annotator_id": "a", "label": "yes"},
        {"id": "1", "annotator_id": "b", "label": "yes"},
        {"id": "2", "annotator_id": "a", "label": "no"},
        {"id": "2", "annotator_id": "b", "label": "yes"},
        {"id": "3", "annotator_id": "a", "label": "uncertain"},
        {"id": "3", "annotator_id": "b", "label": "no"},
    ]
    result = cohen_kappa(rows, item_key="id", label_key="label", annotator_key="annotator_id",
                         annotator_a="a", annotator_b="b")
    assert result["items_assessed"] == 2
    assert result["observed_agreement"] == .5
    assert result["cohen_kappa"] == 0
    empty = cohen_kappa([], item_key="id", label_key="label", annotator_key="annotator_id",
                        annotator_a="a", annotator_b="b")
    assert empty["cohen_kappa"] is None


def test_n3_packet_uses_complete_frozen_unordered_pair_frame_without_predictions(tmp_path):
    artifact = {"requirements": [
        {"requirement_id": "R2", "original_text": "The system shall deny access."},
        {"requirement_id": "R1", "original_text": "The system shall grant access."},
        {"requirement_id": "R3", "original_text": "The system shall log access."},
    ]}
    artifact_path = tmp_path / "validated.json"
    artifact_raw = json.dumps(artifact).encode()
    artifact_path.write_bytes(artifact_raw)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps({"document_id": "SYNTH-DOC", "sha256": SOURCE_SHA,
        "artifact_sha256": hashlib.sha256(artifact_raw).hexdigest()}), encoding="utf-8")
    out = tmp_path / "n3-packet.csv"
    result = prepare_n3_blinded_packet(artifact_path, manifest_path, out, dataset_id="synth",
        dataset_version="v1", split="synthetic-test", seed=19)
    assert result["pair_count"] == 3
    header = out.read_text(encoding="utf-8").splitlines()[0]
    assert "classification" not in header and "policy_version" not in header
    assert result["research_metrics_status"] == "Not Evaluated"

