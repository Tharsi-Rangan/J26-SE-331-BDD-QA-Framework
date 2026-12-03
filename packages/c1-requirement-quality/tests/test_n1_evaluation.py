"""Synthetic-only N1 evaluation contract tests; these are not research labels."""
import copy
import hashlib

import pytest

from c1_requirement_quality.n1_evaluation import evaluate_n1
from c1_requirement_quality.refinement import stable_candidate_id


SOURCE = "The system shall retain records for 30 days."
TEXT = "The system shall retain records for 30 days."
CID = stable_candidate_id("R1", TEXT)
INPUT_HASH = hashlib.sha256(b"synthetic validated requirements").hexdigest()
SIDECAR = {"contract": "c1.candidate-suggestions", "source_sha256": hashlib.sha256(SOURCE.encode()).hexdigest(),
           "input_sha256": INPUT_HASH,
           "generator": {"grounding_mode_used": "lexical"},
           "requirements": [{"requirement_id": "R1", "original_text": SOURCE,
                             "ranked_candidates": [{"candidate_id": CID, "text": TEXT}]}]}
MANIFEST = {"document_id": "SYNTH-DOC", "sha256": hashlib.sha256(SOURCE.encode()).hexdigest(),
            "artifact_sha256": INPUT_HASH}


def base(**updates):
    row = {"study_id": "synthetic", "dataset_id": "synthetic-fixture", "dataset_version": "v1",
        "source_document_id": "SYNTH-DOC", "source_sha256": MANIFEST["sha256"], "split": "synthetic-test",
        "requirement_id": "R1", "condition_code": "lexical_grounded", "blind_candidate_id": CID,
        "candidate_sha256": hashlib.sha256(TEXT.encode()).hexdigest(), "annotator_id": "SYNTHETIC-NOT-PERSON",
        "protocol_version": "test-v1", "rationale": "synthetic test only", "annotation_timestamp": "2026-01-01T00:00:00Z"}
    row.update(label_source="synthetic_test_fixture", independence_confirmed="false")
    row.update(updates)
    return row


def claim(**updates):
    row = base(claim_id="CL1", claim_text=TEXT, claim_type="factual", candidate_start=0,
        candidate_end=len(TEXT), evidence_locator="section 1", evidence_quote=SOURCE,
        support_judgment="supported", unsupported_factual_addition="no",
        evidence_attribution_judgment="correct")
    row.update(updates)
    return row


def run(claims, candidates=()):
    return evaluate_n1(claims, list(candidates), SIDECAR, MANIFEST, SOURCE,
                       dataset_id="synthetic-fixture", dataset_version="v1", split="synthetic-test")


def test_claim_join_and_human_metrics_distinguish_unsupported_and_contradicted():
    unsupported_text = "The system shall retain records for 90 days."
    sidecar = copy.deepcopy(SIDECAR)
    second_id = stable_candidate_id("R1", unsupported_text)
    sidecar["requirements"][0]["ranked_candidates"].append({"candidate_id": second_id, "text": unsupported_text})
    rows = [claim(), claim(claim_id="CL2", claim_text=unsupported_text, candidate_sha256=hashlib.sha256(unsupported_text.encode()).hexdigest(),
        blind_candidate_id=second_id, candidate_start=0, candidate_end=len(unsupported_text), support_judgment="contradicted",
        unsupported_factual_addition="yes", evidence_attribution_judgment="incorrect"),
        claim(claim_id="CL3", claim_text="records", candidate_start=24, candidate_end=31,
              support_judgment="unsupported", evidence_quote="", evidence_locator="", 
              unsupported_factual_addition="yes", evidence_attribution_judgment="not_applicable")]
    result = evaluate_n1(rows, [], sidecar, MANIFEST, SOURCE, dataset_id="synthetic-fixture", dataset_version="v1", split="synthetic-test")
    assert result["research_metrics_status"] == "Not Evaluated"
    assert result["synthetic_metrics"]["support_judgments"] == {"supported": 1, "contradicted": 1, "unsupported": 1}
    assert result["synthetic_metrics"]["unsupported_factual_addition_rate"] == pytest.approx(2 / 3)
    assert result["synthetic_metrics"]["evidence_attribution_accuracy"] == .5


def test_missing_labels_have_undefined_metrics_not_zero():
    result = run([])
    assert result["research_metrics_status"] == "Not Evaluated"
    assert result["synthetic_metrics"]["unsupported_claim_rate"] is None
    assert result["synthetic_metrics"]["meaning_preservation_rate"] is None
    assert result["unannotated_candidate_count"] == 1
    assert result["candidates_without_claim_annotations"] == [CID]


def test_duplicate_annotations_and_wrong_hash_or_candidate_fail_closed():
    row = claim()
    with pytest.raises(ValueError, match="Duplicate claim annotation"):
        run([row, copy.deepcopy(row)])
    with pytest.raises(ValueError, match="source_sha256"):
        run([claim(source_sha256="0" * 64)])
    with pytest.raises(ValueError, match="source_document_id"):
        run([claim(source_document_id="synth-doc")])
    with pytest.raises(ValueError, match="candidate identity"):
        run([claim(blind_candidate_id="UNKNOWN")])


def test_claim_offsets_and_source_evidence_are_exact():
    with pytest.raises(ValueError, match="candidate text"):
        run([claim(candidate_start=1)])
    with pytest.raises(ValueError, match="absent from the source"):
        run([claim(evidence_quote="invented text")])
    sidecar = copy.deepcopy(SIDECAR)
    sidecar["input_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="input hash"):
        evaluate_n1([], [], sidecar, MANIFEST, SOURCE,
                    dataset_id="synthetic-fixture", dataset_version="v1", split="synthetic-test")


def test_meaning_preservation_joins_candidate_hash_and_counts_uncertainty_separately():
    reviewed = base(meaning_preservation="uncertain")
    result = run([], [reviewed])
    assert result["synthetic_metrics"]["meaning_preservation_assessed"] == 0
    assert result["synthetic_metrics"]["meaning_preservation_rate"] is None
    with pytest.raises(ValueError, match="Candidate text hash"):
        run([], [base(candidate_sha256="0" * 64, meaning_preservation="preserved")])


def test_quality_improvement_is_independent_and_uncertainty_keeps_denominator():
    result = run([], [base(meaning_preservation="preserved", quality_improvement="yes")])
    assert result["synthetic_metrics"]["quality_improvement_rate"] == 1
    assert result["synthetic_metrics"]["quality_improvement_assessed"] == 1
    uncertain = run([], [base(meaning_preservation="preserved", quality_improvement="uncertain")])
    assert uncertain["synthetic_metrics"]["quality_improvement_rate"] is None
    assert uncertain["synthetic_metrics"]["quality_improvement_assessed"] == 0


def test_isolated_ungrounded_proposals_can_be_scored_but_keep_condition_binding():
    candidate = copy.deepcopy(SIDECAR)
    candidate.update(contract="c1.experimental-ungrounded-proposals",
        experimental={"arm": "ungrounded-proposal-only-v1", "publication_allowed": False})
    row = claim(condition_code="ungrounded_proposal_only_v1")
    result = evaluate_n1([row], [], candidate, MANIFEST, SOURCE,
        dataset_id="synthetic-fixture", dataset_version="v1", split="synthetic-test")
    assert result["label_source"] == "synthetic_test_fixture"
    with pytest.raises(ValueError, match="condition_code"):
        evaluate_n1([claim()], [], candidate, MANIFEST, SOURCE,
            dataset_id="synthetic-fixture", dataset_version="v1", split="synthetic-test")
