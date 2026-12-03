# C1 N3 Evaluation Runbook v1 â€” Draft

**Status: DRAFT. Do not start real annotation until dataset rights and protocol are approved.**  
This runbook evaluates the frozen deterministic v3 analyzer against human pair decisions. It does not resolve conflicts or publish requirements.

## 1. Freeze the evaluation inputs

1. Record approval for the exact dataset/version and each source documentâ€™s processing, annotation, quote, retention, and publication terms.
2. Preserve original source files unchanged. Compute SHA-256 from each original and record document ID, requirement IDs, and source locators in the manifest.
3. Freeze project/document splits, pair-frame construction, selection strata, inclusion probabilities, random seed, protocol version, and analyzer policy version. Keep synthetic and planted pairs in separate datasets/strata.
4. Run the analyzer before annotation and preserve its exact `consistency_diagnostics.json`, `source_manifest.json`, config/run ID, and hashes in an evaluator-only area.
5. Generate `evaluation-templates/n3-blinded-pair-packet-v1.csv` from source records only; store packet text separately from label forms and the custodian prediction/stratum key.  Remove analyzer class, applicability signal, explanation, scores, selection rank, and sampling cues. Independently verify the packetâ€™s hashes, quotes, and locators.

## 2. Collect and lock human labels

1. Two annotators independently fill one raw record per pair using `evaluation-templates/n3-pair-annotations-v2.csv` and the approved guide. Use unique pseudonymous IDs; do not copy any analyzer output into labels.
2. Lock both raw files before comparing labels or revealing predictions. Preserve immutable copies and SHA-256 hashes.
3. Calculate inter-annotator agreement and missing/uncertain rates from the raw forms **before adjudication**. The current `pair_evaluation.py` does not compute agreement; calculate it with a separately reviewed procedure and retain the denominator and label prevalence.
4. Resolve disagreements using `evaluation-templates/n3-disagreement-resolution-v1.csv`. Preserve both raw annotation IDs, adjudicator, evidence spans, decision rationale, and unresolved cases. If evidence is insufficient, retain `insufficient_evidence`.
5. Create the evaluator input with exactly one final row per canonical pair. For adjudicated output use `label_source=human_adjudication`, `independence_confirmed=false`, record ID, at least two source annotation IDs separated by semicolons, adjudicator ID, and rationale. Single-annotator rows use `independent_human` only when the annotation was genuinely independent and blinded. Keep dataset version, split, source, policy version, and natural/planted stratum uniform per invocation.

## 3. Evaluate one source document at a time

The current evaluator accepts one diagnostics artifact, one source manifest, and its manifest-bound `validated_requirements.json` per invocation. It verifies the artifact SHA-256 and recomputes the deterministic pair analysis from each requirement's original text before scoring. This prevents a diagnostics file from being paired with an unrelated source manifest. Do not combine document pairs under a fabricated source hash. Use one new output path per source document:

```powershell
Set-Location 'packages/c1-requirement-quality'
& '.venv/Scripts/python.exe' -m c1_requirement_quality.pair_evaluation `
  --diagnostics '<approved-run>/c1/consistency_diagnostics.json' `
  --source-manifest '<approved-run>/c1/internal/source_manifest.json' `
  --validated-requirements '<approved-run>/c1/validated_requirements.json' `
  --dataset-id '<frozen-dataset-id>' `
  --labels '<locked-final-labels.csv>' `
  --out '<new-output-path>/n3-evaluation.json'
```

For a deliberate no-label check, omit `--labels`; the output must say `Not Evaluated` and keep research `metrics` null. Never let a synthetic test fixture appear as research metrics; the evaluator keeps fixture metrics under `synthetic_metrics` and reports research status `Not Evaluated`.

## 4. Read the metrics correctly

- Applicability signal metrics are separate from conflict metrics. `potentially_related` is a signal, not verified applicability.
- Conflict decisions count only human `conflict` and `consistent_within_scope` labels. `potential_conflict` and `unassessed` are abstentions, not confirmed conflict predictions.
- Inspect selective metrics and coverage together. The evaluator reports decisive-prediction metrics and a conservative view that counts abstained positive labels as missed positives. Keep both explicitly named.
- Review P@K / Recall@K use the evaluatorâ€™s documented `n3-evaluation-review-ranking-v1` class ordering on **only supplied labeled pairs**. This is not the C1 interactive UI queue. Recall@K is meaningful only when the labeled frame supports the target queue population and sampling design.
- `not_applicable` and `insufficient_evidence` labels are not recoded as consistent. Zero positive cases make positive recall undefined; retain `null` and show the denominator.
- Use document/project-level splits. Do not tune policy v3 on the evaluation projects and report them as untouched holdout results.
- The current evaluator is single-document and has no cross-document aggregate report. Until a reviewed aggregator exists, report document-level results separately and do not average percentages casually. Pool raw confusion counts only when label definitions, policies, splits, and strata match; global ranking metrics are not available from separate per-document P@K files.

## 5. Verify the environment and run tests

The checked-in package environment was verified as Python 3.12.10 with the declared runtime dependencies and pytest installed. Use it; do not install packages as part of evaluation.

```powershell
Set-Location 'packages/c1-requirement-quality'
& '.venv/Scripts/python.exe' --version
& '.venv/Scripts/python.exe' -m pytest `
  --basetemp 'D:\Research\J26-SE-331-BDD-QA-Framework\.pytest-tmp\c1e-stage-e' `
  -p no:cacheprovider `
  tests/test_pair_evaluation.py `
  tests/test_consistency_analyser.py `
  tests/test_pair_applicability.py `
  tests/test_consistency_review.py `
  tests/test_effective_consistency.py
```

Record interpreter path/version, exact command, result counts, test output, policy, dataset/source hashes, label-file hashes, and whether the run used synthetic fixtures, independent raw annotations, or adjudicated labels. Software tests do not establish conflict-detection effectiveness.

## 6. Stop and report blockers

Stop if source terms are unresolved, reviewer materials reveal predictions, source hashes mismatch, IDs cannot map to context, labels were filled by the analyzer/model, reviewer independence is compromised, policy changed after labels were seen, or the evaluation artifact overwrites prior evidence. Record a blocker; never repair by inventing labels or mapping unknown outcomes to a negative class.
