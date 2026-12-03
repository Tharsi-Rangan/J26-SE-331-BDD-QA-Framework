# C1 end-to-end experiment guide (Stage F.3)

**Readiness guide only.** No SRS permissions, genuine annotations, or research outcomes are supplied by this repository. Keep every unapproved or synthetic result marked **Not Evaluated**. C1 software tests do not show that any condition is more effective.

## 1. Freeze rights, source, and protocol first

1. Obtain written permission or a clear license that covers research use, local processing, reviewer access, and any redistribution needed for annotation. Record the source URL, exact release/version, license/permission evidence, retrieval date, restrictions, and responsible contact in the dataset provenance ledger. Do not use PURE or another corpus while its document-level rights remain unresolved.
2. Store approved originals outside Git in a restricted dataset directory, for example `D:\ResearchData\c1-pilot\raw\`. Keep a read-only copy. Extract text through the supported C1 ingestion path and retain the exact archived source bytes and source locator mapping.
3. Freeze inclusion/exclusion rules, document/project split, requirement IDs, pair frame, random seed, model/prompt/configuration hashes, C1 Git revision, and annotation protocol. Hash every source and run artifact. Keep pilot documents separate from the later held-out set; do not tune on held-out annotations.
4. Use separate reviewer copies. Do not send protected content to a hosted model. The commands below use the deterministic local backend by default. A configured local model must be pinned and recorded. Hosted backends require separate privacy review, source-bound consent, and explicit authorization; no hosted request is implied here.

Suggested folder layout (keep it outside the source tree):

```text
c1-pilot/
  raw/                 # licensed original SRS documents, read-only
  frozen/<dataset>/<version>/<split>/<document-id>/
    source/            # exact archived bytes and extracted text
    c1-run/             # manifest, validated requirements, diagnostics
    n1/ n2/ n3/          # immutable condition artifacts and annotations
    packets/             # reviewer copies; no private condition crosswalk
    private/              # restricted crosswalk, provenance, adjudication
    reports/              # aggregate JSON/CSV tables
```

## 2. Run N1 and prepare blinded candidate reviews

Use the same frozen source requirements for all conditions. Generate the isolated ungrounded proposal artifact and the lexical artifact from the exact same validated input and source. Use a fresh output path for each run.

```powershell
$env:PYTHONPATH = 'D:\Research\J26-SE-331-BDD-QA-Framework\packages\c1-requirement-quality\src'
$py = 'D:\Research\J26-SE-331-BDD-QA-Framework\packages\c1-requirement-quality\.venv\Scripts\python.exe'
& $py -m c1_requirement_quality.cli experimental-ungrounded-proposals `
  --in <validated_requirements.json> --srs <archived-source.txt> `
  --out <n1\ungrounded-proposals.json> --max-candidates 3
& $py -m c1_requirement_quality.cli generate-candidates `
  --in <validated_requirements.json> --srs <archived-source.txt> `
  --out <n1\lexical-candidates.json> --max-candidates 3
```

For the deterministic software rehearsal, omit the provider options from both commands and from the RAG UI action. For a separately authorized hosted N1 run, pass the same configured provider/model and recipient-consent options to both CLI arms (for example, `--backend groq --consent-to groq`), and select that same Groq model in the RAG UI. Keep budget 3 and all other generation settings identical. Do not enter clarification answers in any N1 arm. The source-bound consent is required for each hosted operation; the packet preparer checks recorded configuration, prompt, requirement frame, clarification state, and actual provider/model used for generated candidates. If an explicitly authorized fallback supplies candidates in only some arms, the comparison packet is rejected until the arms use a matched provider/model or are redesigned as a separate comparison.

For an authenticated RAG run, create the initial C1 RAG artifact, then use a journal-backed review workspace. Proposal generation is performed inside the C1 DemoSession workflow; do not convert a lexical sidecar into a RAG artifact.

Before starting, verify that the configured local MiniLM embedding checkpoint and DeBERTa NLI snapshot already exist and that the existing Python environment can load them. C1 RAG runs with local files only and does not download missing weights; a missing/incomplete checkpoint blocks the run. The cache locations can be inspected without loading models:

```powershell
& $py -c "from c1_requirement_quality.model_paths import get_minilm_cache_dir, get_deberta_nli_cache_dir; print(get_minilm_cache_dir()); print(get_deberta_nli_cache_dir())"
```

```powershell
& $py -m c1_requirement_quality.cli run --srs <archived-source> --out <c1-rag-run> `
  --run-id <valid-run-id> --grounding-mode rag --document-id <frozen-document-id>
& $py -m c1_requirement_quality.cli demo --workspace <n1\rag-review-session> `
  --in <c1-rag-run\c1\validated_requirements.json> --srs <archived-source> `
  --run-id <valid-run-id> --document-id <frozen-document-id>
```

In the review UI, record the eligible requirement IDs and use the normal candidate-generation action. Preserve the full session workspace, journal, registered evidence receipts, and `sidecars\review-generation-*.json` file together. RAG annotation scoring requires that original sidecar and session; if current evidence or workflow bindings are stale, the evaluator refuses the run. This is a local workflow; do not provide hosted credentials or select an API backend for the software rehearsal.

Create blinded display packets and protect the condition crosswalk separately:

```powershell
& $py -m c1_requirement_quality.experiment_evaluation blind-n1 `
  --sidecar <n1\ungrounded-proposals.json> --sidecar <n1\lexical-candidates.json> `
  --sidecar <n1\rag-review-session\sidecars\review-generation-<id>.json> `
  --out <packets\n1-candidate-display.csv> --crosswalk <private\n1-condition-crosswalk.csv> --seed <frozen-seed>
```

The display file uses opaque candidate labels and omits condition and validator outcome. Keep the crosswalk private. Reviewers use `n1-claim-review-v2.csv` and `n1-candidate-review-v3.csv` in `docs/evaluation-templates/`. The v3 candidate form adds an independent defect-improvement judgment (`yes`, `no`, or `uncertain`). The data manager joins opaque packet labels back to stable candidate IDs, condition, and source provenance only after reviewer files are locked, then validates each condition with `python -m c1_requirement_quality.n1_evaluation`. The scorer also reads the earlier candidate-review-v2 schema, which has no quality-improvement label. For RAG, add `--rag-session <n1\rag-review-session>` to that command. Missing claims remain unassessed; do not infer support from C1 receipts.

The N1 aggregation input is JSON with `conditions`, each containing `condition_code` and `runs`; each run contains an `evaluation` JSON from the N1 scorer and an `attempts` list with one `{ "requirement_id": "...", "status": "generated|failed|no_candidate" }` per frozen input requirement. Aggregation rejects mismatched source hashes, document IDs, dataset splits, requirement frames, and attempts.

```powershell
& $py -m c1_requirement_quality.experiment_evaluation aggregate-n1 `
  --input <private\n1-aggregation-input.json> --out <reports\n1-comparison.json>
```

It reports raw proposal claim/meaning metrics separately from candidates in the ordinary `ranked_candidates` eligibility bucket. C1 validation status determines that descriptive bucket only; it is not treated as independent quality evidence. Candidate annotation rates preserve uncertain and missing denominators. Failed generation must be entered in the attempt ledger, not omitted.

## 3. Run and aggregate N2

For each matched requirement, use the same source, input artifact, backend, prompt/model revision, temperature, token settings, clarification snapshot, and ordinary validation path. Only change the candidate budget. A one-candidate run may return zero; a three-candidate run may return fewer than three. Keep each sidecar and timing record.

For hosted Qwen runs, budget one uses the single-proposal response schema; budgets two and three use the multi-proposal schema. These are prompt variants in the same `c1-qwen-rewrite-v1` prompt family. Each sidecar records the exact static system prompt, payload schema, prompt hash, provider/model identifiers, common settings, requested budget, actual per-requirement output count, and observed provider attempts/usage where supplied. The N2 packet preparer verifies that common settings match and that each budget's prompt matches the current implementation. Report the prompt-format difference as part of the treatment; do not claim an isolated candidate-count effect. Provider model identifiers are not immutable model revisions.

For the primary N1 grounding comparison, leave human clarification answers absent in all three arms. The ungrounded proposal route withholds both evidence and clarification context; the lexical and RAG arms vary evidence context only. The N1 blind-packet preparation checks source and requirement frames, model/settings, candidate budget, prompt provenance, and the absence of clarification context.

```powershell
& $py -m c1_requirement_quality.cli generate-candidates --in <validated_requirements.json> `
  --srs <archived-source.txt> --out <n2\single.json> --max-candidates 1
& $py -m c1_requirement_quality.cli generate-candidates --in <validated_requirements.json> `
  --srs <archived-source.txt> --out <n2\multi.json> --max-candidates 3
```

For hosted N2, add the same explicitly authorized `--backend groq --consent-to groq` options to both commands. The N2 candidate-count treatment uses budget 1 versus budget 3; the budget-specific prompt schemas are recorded and reported. Packet preparation rejects different actual providers or models for matched requirements.

Prepare a blinded N2 candidate display and keep the treatment/eligibility mapping private:

```powershell
& $py -m c1_requirement_quality.experiment_evaluation blind-n2 `
  --single <n2\single.json> --multi <n2\multi.json> `
  --out <packets\n2-candidate-display.csv> --crosswalk <private\n2-treatment-crosswalk.csv> --seed <frozen-seed>
```

Record per requirement in `n2-run-observation-v1.csv`: exact source identity, condition, candidate IDs, eligible/rejected IDs, generation budget, observed runtime, failure code, artifact SHA-256, and a `base_config_sha256` in the aggregation JSON. Candidate IDs must be unique within the run; eligible/rejected sets must be subsets of generated IDs. Fill `n2-candidate-review-v2.csv` and `n2-treatment-preference-v2.csv` only after independent blinded review. Preference files use opaque treatment names; retain their private treatment map separately.

The N2 aggregation JSON contains `runs`, `reviews`, `preferences`, and `treatment_map`. `runs` uses one observation per requirement per arm; run keys must pair exactly across arms and `base_config_sha256` must match. Reviews must declare independent human provenance and exact source/candidate hash. Preference rows must declare independent annotator/protocol provenance. The aggregator reports generated/distinct/eligible/rejected counts, no-eligible rate, independent quality/meaning/BDD labels, preference, generation budgets, and observed runtimes. It never uses internal rank scores and does not require C2.

```powershell
& $py -m c1_requirement_quality.experiment_evaluation aggregate-n2 `
  --input <private\n2-aggregation-input.json> --out <reports\n2-comparison.json>
```

## 4. Run N3 on one frozen frame

Run C1 once and keep its `validated_requirements.json`, source manifest, and current v3 diagnostics immutable. Create the policy-blind reviewer packet from that same artifact before sharing labels. It contains the full unordered pair frame and no prediction or policy fields.

```powershell
& $py -m c1_requirement_quality.experiment_evaluation blind-n3 `
  --validated-requirements <c1-run\c1\validated_requirements.json> `
  --source-manifest <c1-run\c1\internal\source_manifest.json> `
  --dataset-id <dataset-id> --dataset-version <version> --split <pilot-or-heldout> `
  --seed <frozen-seed> --out <packets\n3-blinded-pair-packet.csv>
& $py -m c1_requirement_quality.pair_evaluation --generate-v2 `
  --source-manifest <c1-run\c1\internal\source_manifest.json> `
  --validated-requirements <c1-run\c1\validated_requirements.json> --out <n3\v2-diagnostics.json>
& $py -m c1_requirement_quality.pair_evaluation `
  --v2-diagnostics <n3\v2-diagnostics.json> `
  --v3-diagnostics <c1-run\c1\consistency_diagnostics.json> `
  --source-manifest <c1-run\c1\internal\source_manifest.json> `
  --validated-requirements <c1-run\c1\validated_requirements.json> `
  --dataset-id <dataset-id> --labels <private\n3-policy-independent-pair-review.csv> `
  --out <reports\n3-v2-v3-comparison.json>
```

Complete the policy-independent N3 annotation template without seeing either analyzer output. Keep `potential_conflict` distinct from confirmed conflict; adjudicate insufficient evidence as unknown. The runner replays pinned v2 and v3 from the exact same source artifact and rejects tampered or mismatched policies/sources. No live v3 policy change is part of evaluation.

## 5. Agreement, adjudication, and reporting

Use at least two independent annotators on the same sampled items. Lock and hash each raw annotation file before adjudication. Calculate Cohen's unweighted kappa separately for each categorical label dimension where the same two reviewers assessed the same items. Exclude uncertain/unassessed/missing pairs and report the excluded denominator and category prevalence. Kappa is undefined when there are no paired decisive labels or expected agreement is 1. For multi-label defects, calculate agreement separately for each binary defect; do not collapse them into one category. For more than two annotators or nominal data with substantial missingness, pre-specify an appropriate alternative such as Krippendorff's alpha before annotation.

```powershell
& $py -m c1_requirement_quality.experiment_evaluation agreement `
  --annotations <locked-two-reviewer-file.csv> --item-key <claim-or-candidate-or-pair-id> `
  --label-key <one-categorical-label-column> --annotator-a <reviewer-id-a> `
  --annotator-b <reviewer-id-b> --out <reports\agreement-<dimension>.json>
```

Only after agreement is calculated should a separate adjudicator inspect disagreements, source evidence, and rationale and write an adjudication record. Preserve both original labels and the adjudicated label; do not overwrite either reviewer file. Export the N1/N2/N3 aggregate JSON into report tables with counts and denominators, source split, artifact hashes, runtime, uncertainty/abstention, and explicit **Not Evaluated** status when independent labels are absent. Do not pool pilot and held-out results.

## 6. Current readiness and blockers

Software tooling is ready for a synthetic rehearsal: N1 scoring and aggregation, isolated ungrounded proposals, normal lexical generation, authenticated RAG sidecar-to-journal replay, N2 aggregation, deterministic blind packet generation for N1/N3, Cohen's kappa for two annotators, and pinned N3 v2/v3 comparison. Automated tests do not establish model or research effectiveness.

Real-data work remains blocked on written dataset/document permission, privacy and reviewer approval, a frozen licensed SRS set, approved prompt/model configuration (including any local checkpoint availability), completed independent annotation, and human adjudication. The N1 RAG evaluator verifies exact sidecar bytes, source/workflow bindings, the current review artifact, candidate text and IDs, and journal-registered current evidence receipts. Any published output still follows the existing human approval and `rag/publication.py` controls.
