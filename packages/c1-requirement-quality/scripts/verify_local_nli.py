"""Actual local DeBERTa inference, separate from symbolic RAG fast paths."""
import argparse
import json
import os
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError("NLI evidence file already exists")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from c1_requirement_quality.ml.ml_diagnostics import _require_memory
    from c1_requirement_quality.rag.verifier import LocalNLI
    started = time.perf_counter()
    result = {"synthetic_input": True, "external_calls": 0, "downloads_allowed": False,
              "basis": "Model execution smoke only; raw scores are not calibrated probabilities or independent accuracy"}
    try:
        result["available_ram_bytes"] = _require_memory()
        model = LocalNLI()
        result["prediction"] = model.classify_with_diagnostics(
            "The service retains audit logs.", "The service keeps audit records.")
        result["loaded_model"] = model.loaded_model_name
        result["status"] = "completed"
    except Exception as error:
        result.update(status="blocked" if "RAM" in str(error) else "failed", error=str(error))
    result["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "completed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
