"""Reproducible actual-adapter smoke test. No injected models or provider calls.

Run with the package virtualenv and --out pointing at a fresh directory.
All data is disposable synthetic source. Failures are retained and reported.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError("Smoke output must be a fresh directory")
    args.out.mkdir(parents=True)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from c1_requirement_quality.demo_workflow import DemoSession
    from c1_requirement_quality.ml.ml_diagnostics import available_memory_bytes, defect_diagnostics_run
    from c1_requirement_quality.source_integrity import sha256
    from c1_requirement_quality.refined_export import export_refined_srs
    source = args.out / "smoke.md"
    source.write_text("# Functional requirements\n1. The system shall retain audit logs.\n", encoding="utf-8")
    original = source.read_bytes()
    results = {"recorded_at": datetime.now(timezone.utc).isoformat(), "synthetic_source": True,
        "injected_models": False, "external_provider_calls": 0, "downloads_allowed": False,
        "source_sha256": sha256(original), "available_ram_bytes": available_memory_bytes(), "stages": []}
    started = time.perf_counter()
    def stage(key, status, detail):
        results["stages"].append({"stage": key, "status": status, "detail": detail,
                                  "elapsed_seconds": round(time.perf_counter() - started, 3)})
    stamp = datetime.now(timezone.utc).strftime("RUN-%Y%m%d-%H%M%S-smok")
    try:
        session = DemoSession.create(args.out / "session", source=source, run_id=stamp,
            registry=args.out / "registry.json", mandatory_ml=True, mandatory_rag=True, stage_progress=stage)
        stage("review", "completed", "Verified session and saved ML predictions")
        results["analysis"] = {"status": "completed", "ml_predictions": len(session.initial_ml_predictions()["requirements"])}
        prepared = session.prepare_review_batch()
        results["preparation"] = [{"requirement_id": item["requirement_id"], "status": item["status"]} for item in prepared["requirements"]]
        paths = export_refined_srs(session, args.out / "bundle", include_handoff=True)
        reopened = DemoSession(session.workspace)
        results["reopened"] = reopened.read()[0] == session.read()[0]
        results["export_files"] = list(paths)
        results["decisions_recorded"] = False
    except Exception as error:
        results["analysis"] = {"status": "blocked" if "RAM" in str(error) else "failed", "error": str(error)}
        # Independently exercise the actual DistilBERT guard even if RAG stopped
        # before reaching ML. This lexical fixture is not a RAG success claim.
        try:
            baseline = DemoSession.create(args.out / "ml-baseline", source=source, run_id=stamp,
                                         registry=args.out / "ml-registry.json")
            defect_diagnostics_run(baseline.current, args.out / "actual-ml.json")
            results["independent_ml"] = {"status": "completed"}
        except Exception as ml_error:
            results["independent_ml"] = {"status": "blocked" if "RAM" in str(ml_error) else "failed", "error": str(ml_error)}
    results["source_unchanged"] = source.read_bytes() == original
    results["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    (args.out / "smoke-results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0 if results["analysis"]["status"] == "completed" and results["source_unchanged"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
