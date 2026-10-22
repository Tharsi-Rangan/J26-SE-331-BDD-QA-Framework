"""Optional independent human-label evaluation; never infer ground truth."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

NOTICE = "Accuracy metrics not available — no independent ground truth supplied."
TIERS = {"TIER_1_AUTO_REFINE", "TIER_2_CLARIFY", "TIER_3_ESCALATE"}
GROUNDING = {"supported", "partially_supported", "unsupported", "not_applicable"}
CONSISTENCY = {"consistent", "potential_conflict", "conflict"}


def defect_labels():
    from .contract import get_schema_dir
    return set(json.loads((get_schema_dir() / "common.schema.json").read_bytes())["$defs"]["defectType"]["enum"])


def _divide(a, b):
    return a / b if b else None


def _binary(tp, fp, fn, tn):
    precision, recall = _divide(tp, tp + fp), _divide(tp, tp + fn)
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": precision, "recall": recall,
            "f1": _divide(2 * tp, 2 * tp + fp + fn)}


def _agreement(pairs):
    assessed = [(a, b) for a, b in pairs if b is not None]
    matrix = {}
    for expected, predicted in assessed:
        matrix.setdefault(str(expected), {})[str(predicted)] = matrix.setdefault(str(expected), {}).get(str(predicted), 0) + 1
    return {"labelled": len(pairs), "assessed": len(assessed), "unassessed": len(pairs) - len(assessed),
            "agreement": _divide(sum(a == b for a, b in assessed), len(assessed)),
            "confusion_matrix": matrix, "matrix_axes": "rows: independent human label; columns: system result"}


def _rows(report):
    if report.get("report_version") != 1 or not isinstance(report.get("requirements"), list):
        raise ValueError("Use an authenticated C1 quality_report.json export")
    rows = {r["requirement_id"]: r for r in report["requirements"]}
    if len(rows) != len(report["requirements"]):
        raise ValueError("Duplicate requirement IDs in report")
    return rows


def gold_template(report):
    rows = _rows(report)
    return {"schema_version": 1, "label_source": "independent_human", "annotator_id": "", "independence_confirmed": False,
        "source_sha256": report["source"]["sha256"],
        "instructions": "Label the archived original SRS independently before inspecting predictions. Null means unlabelled. Defects=[] means independently judged clear. Eligibility concerns any retained candidate at this exact snapshot.",
        "requirements": [{"requirement_id": rid, "defects": None, "tier": None, "grounding": None,
                          "consistency": None, "eligible": None} for rid in rows]}


def evaluate_report(report, gold=None):
    rows = _rows(report)
    result = {"evaluation_version": 1, "source_sha256": report["source"]["sha256"],
        "snapshot_id": report["artifact"]["snapshot_id"], "total_requirements": len(rows),
        "observations": report.get("observations", {}), "metrics": None, "notice": NOTICE}
    if gold is None:
        return result
    if (not isinstance(gold, dict) or gold.get("schema_version") != 1
            or gold.get("label_source") != "independent_human" or gold.get("independence_confirmed") is not True
            or not isinstance(gold.get("annotator_id"), str) or not gold["annotator_id"].strip()):
        raise ValueError("Independent human labels require schema_version=1, annotator_id and explicit independence_confirmed=true")
    if gold.get("source_sha256") != report["source"]["sha256"]:
        raise ValueError("Gold source SHA-256 does not match this report")
    labels = gold.get("requirements")
    if not isinstance(labels, list) or not labels:
        raise ValueError("Gold requirements must be a nonempty list")
    known_labels, seen = defect_labels(), set()
    defect_pairs, dimensions = [], {key: [] for key in ("tier", "grounding", "consistency", "eligible")}
    for label in labels:
        if not isinstance(label, dict) or label.get("requirement_id") not in rows or label["requirement_id"] in seen:
            raise ValueError("Gold IDs must be unique and belong to the report")
        if set(label) - {"requirement_id", "defects", "tier", "grounding", "consistency", "eligible"}:
            raise ValueError("Unknown gold label field")
        rid = label["requirement_id"]
        seen.add(rid)
        row = rows[rid]
        defects = label.get("defects")
        if defects is not None:
            if (not isinstance(defects, list) or any(not isinstance(d, str) or d not in known_labels for d in defects)
                    or len(set(defects)) != len(defects)):
                raise ValueError("Gold defects must be unique shared-contract defect labels, [] or null")
            defect_pairs.append((set(defects), {d["type"] for d in row["original_defects"]}))
        for key, allowed in (("tier", TIERS), ("grounding", GROUNDING), ("consistency", CONSISTENCY)):
            value = label.get(key)
            if value is None:
                continue
            if not isinstance(value, str) or value not in allowed:
                raise ValueError("Invalid gold " + key + " label")
            actual = row.get("original_" + key, row[key])
            if isinstance(actual, dict):
                actual = actual["status"]
            dimensions[key].append((value, actual))
        eligible = label.get("eligible")
        if eligible is not None:
            if type(eligible) is not bool:
                raise ValueError("Gold eligible must be boolean or null")
            candidates = row.get("candidate_review", [])
            actual = (any(c["approval_eligible"] for c in candidates)
                      if candidates and all(type(c.get("approval_eligible")) is bool for c in candidates) else None)
            dimensions["eligible"].append((eligible, actual))
    if not defect_pairs and not any(dimensions.values()):
        raise ValueError("Gold file contains no independent labels; null template values cannot produce accuracy")
    per_class = {}
    for name in sorted(known_labels):
        per_class[name] = _binary(
            sum(name in a and name in b for a, b in defect_pairs),
            sum(name not in a and name in b for a, b in defect_pairs),
            sum(name in a and name not in b for a, b in defect_pairs),
            sum(name not in a and name not in b for a, b in defect_pairs))
    micro = _binary(*(sum(v[key] for v in per_class.values()) for key in ("tp", "fp", "fn", "tn")))
    result.update(notice="Metrics use supplied independent human labels. Independence is declared by the annotator and is not verified by the tool.",
        annotator_id=gold["annotator_id"], labelled_requirement_count=len(seen),
        metrics={"defects": {"basis": "original SRS rule findings; per-requirement label presence, not span detection or ML probability accuracy",
                            "labelled": len(defect_pairs), "micro": micro, "per_class": per_class},
                 **{key: _agreement(pairs) for key, pairs in dimensions.items()}})
    return result


def _loads(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key in evaluation input")
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Nonfinite evaluation input")))


def _load(path):
    return _loads(Path(path).read_bytes())


def evaluate_run(report_path, out, *, gold_path=None, template=False):
    out = Path(out)
    if out.exists():
        raise FileExistsError("Evaluation output already exists")
    raw = Path(report_path).read_bytes()
    report = _loads(raw)
    gold_raw = Path(gold_path).read_bytes() if gold_path else None
    result = gold_template(report) if template else evaluate_report(report, _loads(gold_raw) if gold_raw is not None else None)
    if not template:
        result["report_sha256"] = hashlib.sha256(raw).hexdigest()
        if gold_path:
            result["gold_sha256"] = hashlib.sha256(gold_raw).hexdigest()
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    return result
