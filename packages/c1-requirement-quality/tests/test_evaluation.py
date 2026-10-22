"""Known independent synthetic labels exercise counting, coverage and refusals."""
import copy
import json

import pytest

from c1_requirement_quality.evaluation import evaluate_report, evaluate_run, gold_template, NOTICE
from c1_requirement_quality.cli import main


@pytest.fixture
def report():
    rows = []
    for index, defects in enumerate((["vague"], ["ambiguous"], []), 1):
        rows.append({"requirement_id": f"REQ-EX-{index:03}", "original_defects": [{"type": d} for d in defects],
            "tier": "TIER_2_CLARIFY", "grounding": {"status": "unsupported"}, "consistency": {"status": "potential_conflict"},
            "candidate_review": []})
    return {"report_version": 1, "source": {"sha256": "a" * 64}, "artifact": {"snapshot_id": "synthetic"}, "requirements": rows,
            "observations": {"runtime_seconds": None, "human_review_events": 2}}


def labels(report):
    gold = gold_template(report)
    gold.update(annotator_id="independent-synthetic-test-annotator", independence_confirmed=True)
    for row, defects in zip(gold["requirements"], (["vague"], [], ["incomplete"])):
        row["defects"] = defects
    return gold


def test_known_multilabel_confusion_and_coverage(report):
    gold = labels(report)
    gold["requirements"][0].update(tier="TIER_1_AUTO_REFINE", eligible=True)
    result = evaluate_report(report, gold)
    # One true positive, one false positive, one missing independent defect.
    micro = result["metrics"]["defects"]["micro"]
    assert (micro["tp"], micro["fp"], micro["fn"], micro["tn"]) == (1, 1, 1, 12)
    assert (micro["precision"], micro["recall"], micro["f1"]) == (.5, .5, .5)
    assert result["metrics"]["tier"]["confusion_matrix"] == {"TIER_1_AUTO_REFINE": {"TIER_2_CLARIFY": 1}}
    assert result["metrics"]["tier"]["labelled"] == 1
    assert result["metrics"]["eligible"]["assessed"] == 0
    assert result["metrics"]["eligible"]["agreement"] is None
    assert result["observations"]["runtime_seconds"] is None


def test_no_gold_no_accuracy_or_fabricated_labels(report):
    result = evaluate_report(report)
    assert result["notice"] == NOTICE and result["metrics"] is None
    template = gold_template(report)
    assert template["independence_confirmed"] is False
    assert all(all(v is None for k, v in row.items() if k != "requirement_id") for row in template["requirements"])


@pytest.mark.parametrize("fault", ["model", "source", "duplicate", "unknown", "unlabelled", "bad_type", "unknown_defect"])
def test_invalid_or_unattributed_gold_cannot_generate_metrics(report, fault):
    gold = labels(report)
    if fault == "model": gold["label_source"] = "model"
    if fault == "source": gold["source_sha256"] = "b" * 64
    if fault == "duplicate": gold["requirements"].append(copy.deepcopy(gold["requirements"][0]))
    if fault == "unknown": gold["requirements"][0]["requirement_id"] = "REQ-EX-999"
    if fault == "unlabelled":
        for row in gold["requirements"]: row["defects"] = None
    if fault == "bad_type": gold["requirements"][0]["eligible"] = "true"
    if fault == "unknown_defect": gold["requirements"][0]["defects"] = ["invented"]
    with pytest.raises(ValueError): evaluate_report(report, gold)


def test_original_labels_are_not_compared_to_published_repair(report):
    row = report["requirements"][0]
    row["original_tier"] = "TIER_2_CLARIFY"
    row["tier"] = "TIER_1_AUTO_REFINE"
    gold = labels(report)
    gold["requirements"][0]["tier"] = "TIER_2_CLARIFY"
    assert evaluate_report(report, gold)["metrics"]["tier"]["agreement"] == 1


def test_cli_template_and_metrics_do_not_mutate_report_or_overwrite(report, tmp_path, capsys):
    source, out = tmp_path / "report.json", tmp_path / "evaluation.json"
    source.write_text(json.dumps(report))
    original = source.read_bytes()
    assert main(["evaluate-report", "--report", str(source), "--out", str(out)]) == 0
    assert NOTICE in capsys.readouterr().out
    assert json.loads(out.read_bytes())["metrics"] is None
    assert main(["evaluate-report", "--report", str(source), "--out", str(out)]) == 1
    assert source.read_bytes() == original
    template = tmp_path / "blank-gold.json"
    assert main(["evaluate-report", "--report", str(source), "--template", "--out", str(template)]) == 0
    assert json.loads(template.read_bytes())["requirements"][0]["defects"] is None


def test_duplicate_json_keys_are_rejected(report, tmp_path):
    source = tmp_path / "bad.json"
    source.write_text('{"report_version":1,"report_version":1}')
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        evaluate_run(source, tmp_path / "out.json")
