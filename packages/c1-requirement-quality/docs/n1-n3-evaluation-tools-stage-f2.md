# Stage F.2 evaluation tools

This stage adds source-bound N1 annotation scoring, an isolated ungrounded proposal arm, and policy-independent N3 comparison. Software tests use synthetic fixtures only and do not establish research effectiveness.

## N1 annotations and scoring

Use `evaluation-templates/n1-claim-review-v2.csv` for one row per exact candidate claim and annotator. `candidate_start`/`candidate_end` are zero-based Python character offsets into the exact candidate text, with an exclusive end. Candidate text hashes and stable C1 candidate IDs must match. Decisive `supported` and `contradicted` labels require a verbatim source quote and locator. Use `unsupported` when the source does not establish the claim and `uncertain` when the reviewer cannot decide. `unsupported_factual_addition` is `yes`, `no`, or `uncertain`; evidence attribution is `correct`, `incorrect`, `not_applicable`, or `uncertain`.

Use `n1-candidate-review-v2.csv` for meaning preservation. Do not derive labels from C1 validation fields. `label_source` and `independence_confirmed` are required; synthetic fixtures remain `Not Evaluated` for research purposes. Missing rows remain missing and produce explicit denominators/undefined ratios, never negative labels.

Generate the lexical grounded condition through the supported candidate path (use a separate fresh output file per run):

```powershell
$env:PYTHONPATH = 'packages/c1-requirement-quality/src'
packages\c1-requirement-quality\.venv\Scripts\python.exe -m c1_requirement_quality.cli generate-candidates `
  --in <validated_requirements.json> --srs <original-srs.txt> --out <lexical-candidates.json> --max-candidates 1
```

Use `--max-candidates 3` for the multi-candidate condition. The ungrounded command is below. The N1 scorer accepts grounded sidecars only when their `generator.grounding_mode_used` and the annotation condition agree. The current standalone candidate CLI supports lexical validation; RAG refinement remains on the authenticated review path, so do not label a lexical sidecar as RAG or bypass the review receipt to create one.

Command (UTF-8 text SRS and its source manifest):

```powershell
$env:PYTHONPATH = 'packages/c1-requirement-quality/src'
packages\c1-requirement-quality\.venv\Scripts\python.exe -m c1_requirement_quality.n1_evaluation `
  --candidate-artifact <candidate_suggestions.json> --source-manifest <source_manifest.json> `
  --source <original-srs.txt> --dataset-id <dataset-id> --dataset-version <version> --split <split> `
  --claims <n1-claim-review-v2.csv> --candidate-reviews <n1-candidate-review-v2.csv> --out <fresh-output.json>
```

The current evaluator requires a UTF-8 source file. PDF/DOCX/PDF text must first be represented by the exact source snapshot used in the C1 run; do not substitute normalized text while claiming its bytes match a manifest. The output records candidate and annotation file hashes and refuses to overwrite.

## Ungrounded proposal arm

```powershell
$env:PYTHONPATH = 'packages/c1-requirement-quality/src'
packages\c1-requirement-quality\.venv\Scripts\python.exe -m c1_requirement_quality.cli experimental-ungrounded-proposals `
  --in <validated_requirements.json> --srs <original-srs.txt> --out <fresh-experimental-sidecar.json> --max-candidates 1
```

Use `--max-candidates 3` for the multi-proposal condition. The generator receives no retrieved evidence; afterward each proposal is processed by the regular C1 validation code. Output uses `c1.experimental-ungrounded-proposals`, not `c1.candidate-suggestions`, and explicitly records approval/publication as disallowed. It is not an accepted workflow candidate and cannot pass the C1 artifact contract. The ordinary source, consent, and local privacy checks still apply. Hosted backends additionally require the same source-bound consent as ordinary candidate generation. Generation failures are recorded without exception payloads.

## N3 v2/v3 comparison

First create/freeze the C1 input once. Its `validated_requirements.json` and `internal/source_manifest.json` are the shared source snapshot. Current v3 diagnostics are written by this run:

```powershell
$env:PYTHONPATH = 'packages/c1-requirement-quality/src'
packages\c1-requirement-quality\.venv\Scripts\python.exe -m c1_requirement_quality.cli run `
  --srs <original-srs> --out <frozen-run-directory> --run-id <valid-C1-run-id>
```

Generate v2 diagnostics from the pinned local historical analyzer (the command verifies the validated artifact hash first):

```powershell
packages\c1-requirement-quality\.venv\Scripts\python.exe -m c1_requirement_quality.pair_evaluation `
  --generate-v2 --source-manifest <frozen-run-directory>\c1\internal\source_manifest.json `
  --validated-requirements <frozen-run-directory>\c1\validated_requirements.json --out <v2-diagnostics.json>
```

Then annotate the common pair frame using the policy-independent template and run:

```powershell
$env:PYTHONPATH = 'packages/c1-requirement-quality/src'
packages\c1-requirement-quality\.venv\Scripts\python.exe -m c1_requirement_quality.pair_evaluation `
  --v2-diagnostics <v2-diagnostics.json> --v3-diagnostics <frozen-run-directory>\c1\consistency_diagnostics.json `
  --source-manifest <frozen-run-directory>\c1\internal\source_manifest.json `
  --validated-requirements <frozen-run-directory>\c1\validated_requirements.json `
  --dataset-id <dataset-id> --labels <policy-blind-n3-annotations.csv> --out <fresh-comparison.json>
```

The runner replays v2 from pinned repository commit `43cdc260d0e6fbc573153196fe80a323f90afcd9` and checks its source SHA-256, then replays current v3. Both outputs must exactly match their analyzer on the same manifest-bound requirement artifact, including the complete unordered pair frame. Use `evaluation-templates/n3-policy-independent-pair-review-v1.csv`; set `policy_version` to the annotation protocol identifier (for example `n3-policy-independent-human-v1`), not v2 or v3. Annotation policy is not forced to equal either analyzer policy. Human outcomes such as `insufficient_evidence` remain unknown. `potential_conflict` and `unassessed` are alerts/abstentions, never confirmed conflict predictions. The comparison does not modify v3 policy.

## Boundaries and current blockers

The scorer checks source bytes/hash, the candidate sidecar input hash against the source manifest's validated-requirements hash, source-document identity, dataset/version/split, exact requirement presence, stable candidate identity, candidate SHA-256, exact claim offsets, duplicate annotation keys, declared annotator provenance, and cited source quote presence. It accepts the experimental proposal contract only when its non-publication flags are present and verifies that the annotation condition matches the artifact. It cannot independently authenticate annotator identity or verify that a claimed locator is truthful; the review protocol and audit remain responsible. The baseline requires the pinned v2 git object to be present locally. The code does not include or invent real data, labels, model outputs, or results.
