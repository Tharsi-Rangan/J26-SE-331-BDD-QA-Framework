# C1 real SRS dataset and pilot preparation (Stage F.4)

**Stop at the rights-approved data boundary.** No external dataset was downloaded, no credentials were printed, and no hosted call or model inference was made during this preparation. Repository-local historical artifacts are not evidence of research permission.

## Local readiness observed

Environment checks used `packages/c1-requirement-quality/.venv/Scripts/python.exe`, imported package metadata, inspected model files/configuration, and ran C1's offline checkpoint-provenance checks. No inference was run.

| Component | Observed state | Pilot consequence |
|---|---|---|
| Python | 3.12.10, satisfying `>=3.12,<3.13` | Ready |
| Base/development/TUI/privacy/RAG dependencies | Present: jsonschema 4.26.0, referencing 0.37.0, python-dotenv 1.2.4, markdown-it-py 4.2.0, pdfplumber 0.11.10, pypdf 6.20.1, python-docx 1.2.0, pytest 9.1.1, textual 8.2.8, Presidio 2.2.364, spaCy 3.8.16, sentence-transformers 6.1.0, Transformers 5.19.0, torch 2.14.1 | Imports verified; no model inference compatibility claim |
| MiniLM `sentence-transformers/all-MiniLM-L6-v2` | Expected revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` exists in the user Hugging Face cache; required files and architecture passed C1 provenance checks (90,868,376-byte `model.safetensors`) | Assets present. Similarity diagnostics currently refuse to start below 3 GiB free RAM; measured free RAM was 2,444,300,288 bytes |
| DeBERTa `cross-encoder/nli-deberta-v3-small` | Expected revision `fa2804872c3b4bd748f38c0185cc85775361e735` passed C1 configuration/file checks; 567,605,820-byte `model.safetensors` | Current path is `packages/c1-requirement-quality/.pytest-tmp/hf-cache/...`, an ignored scratch cache. Do not use it as the only real-study copy. Runtime inference was not verified |
| Optional DistilBERT defect model | Local checkpoint directory and weights exist | Advisory model only; not required for the three experiment conditions and not run |
| Candidate generation | Deterministic C1 backend is available locally and is the default | Ready for local proposals, subject to source-format and RAG constraints below |
| Generative providers | Configuration status reports Groq Qwen model `qwen/qwen3.8-27b` and HF route `Qwen/Qwen2.5-Coder-7B-Instruct:nscale`; credential-presence booleans are set. No token values are displayed. The optional `groq` Python package is absent, but current provider transport uses Python's standard-library HTTP client | Providers are hosted, not local. Availability was not checked, no calls were made, and `external_processing_authorized` is false. Do not use until separate privacy, consent, and authorization approval |

**Execution readiness:** deterministic/lexical generation is locally ready for an approved UTF-8 text SRS. MiniLM assets are complete, but MiniLM diagnostics are blocked by the present RAM preflight. RAG assets pass static checks, but the DeBERTa location is scratch storage and runtime inference is unverified; move/restore an already-authorized checkpoint into a durable configured cache and recheck memory before a real RAG run. No local generative LLM backend is present; the LLM routes are hosted.

## Dataset workspace created

Workspace: `packages/c1-requirement-quality/local-inference/research-pilot/`

```text
research-pilot/
  raw-srs/                         # approved originals only
  provenance-permissions/          # acceptance records, licenses, registry
  frozen-pilot/
    source/                         # byte-identical approved inputs
    extracted/                      # C1 ingestion products and source maps
    n1/ n2/ n3/                     # condition sidecars and manifests
  reviewer-packets/                 # blinded copies only
  annotations/
    independent/                   # untouched reviewer submissions
    adjudicated/                   # separate adjudication records
  results/pilot/                   # scorer/aggregator outputs
  held-out/
    raw-srs/ provenance-permissions/ frozen/
    reviewer-packets/ annotations/ results/
```

The `local-inference/` tree is already ignored by the repository `.gitignore`; `git check-ignore` confirmed the new raw-SRS and independent-annotation paths are ignored. Existing `runs/`, `.c1-state/`, local-inference outputs, model files, and prior worktree edits were left in place. Keep credentials in the ignored package `.env` or process environment, never in this workspace's experiment JSON or annotations.

## Per-document acceptance checklist

Complete one copy per document, before placing it in `raw-srs/`:

```text
[ ] Document title:
[ ] Original author / owning organization / rights contact:
[ ] Source URL or authorized transfer/archive reference:
[ ] Exact source license URL/text OR written permission record ID:
[ ] Document version, publication date, and native format:
[ ] Permission covers research storage, processing, independent reviewer access,
    quoted evidence in annotations, derived labels, and any planned publication:
[ ] Restrictions, retention/deletion obligations, and redistribution limits:
[ ] Privacy/confidentiality/security-sensitive content reviewed; disposition recorded:
[ ] SHA-256 of untouched original and byte size recorded:
[ ] Requirement extraction suitability checked (language, structure, tables, scans/OCR):
[ ] Requirement IDs and source page/section/paragraph locators appear traceable:
[ ] Full document context is available for all sampled requirements/pairs:
[ ] Dataset/project/document split and duplicate/derivative-source checks recorded:
[ ] Research lead and rights/privacy approver, decision, date, and restrictions:
Decision: pending / approved with restrictions / rejected
```

Reuse the fuller [N3 provenance and licensing worksheet](n3-dataset-provenance-and-licensing-checklist-v1.md) for dataset-level and pair-level records. The current draft manifest marks CampusCare as synthetic and PURE/PROMISE variants as unapproved or unresolved; do not treat those entries or the existing local C1 runs as approved real data.

## PowerShell pilot sequence after approval

Use a licensed **UTF-8 `.txt` original** for the complete CLI N1 evaluation path. C1 ingestion itself accepts PDF/DOCX, but the current N1 file scorer decodes `--source` as UTF-8 and verifies those exact bytes against the source manifest. Therefore its CLI cannot currently score a binary PDF/DOCX original while preserving the original-byte hash. Do not pass a converted text file while claiming the PDF/DOCX hash. If the approved dataset contains binary-only SRS documents, N1 scoring is blocked until the evaluator supports C1's manifest-bound normalized extraction. N2 generation and N3 analysis can consume C1's extracted artifact, but use the exact archived source and preserve source locators.

Set paths and verify the document hash. Substitute real approved values; do not reuse the illustrative ID below.

```powershell
$repo = 'D:\Research\J26-SE-331-BDD-QA-Framework'
$pkg = Join-Path $repo 'packages\c1-requirement-quality'
$py = Join-Path $pkg '.venv\Scripts\python.exe'
$pilot = Join-Path $pkg 'local-inference\research-pilot'
$datasetId = '<approved-dataset-id>'
$version = '<exact-version>'
$docId = '<stable-document-id>'
$source = Join-Path $pilot 'raw-srs\<approved-original>.txt'
$rawHash = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash.ToLowerInvariant()
$rawHash
```

1. **Import/extract and freeze.** `c1 run` archives original bytes, extracts requirements, creates persistent IDs through the document registry, and writes the source manifest and diagnostics. Record permission evidence before this step.

```powershell
$runId = 'RUN-20261203-120000-a1b2'   # use a fresh valid run ID for each execution
$docRoot = Join-Path $pilot "frozen-pilot\$datasetId\$version\pilot\$docId"
$runDir = Join-Path $docRoot 'c1-run'
$registry = Join-Path $pilot "provenance-permissions\$datasetId-registry.json"
foreach ($name in @('source','extracted','n1','n2','n3','private','results')) {
  New-Item -ItemType Directory -Force -Path (Join-Path $docRoot $name) | Out-Null
}
& $py -m c1_requirement_quality.cli run --srs $source --out $runDir `
  --run-id $runId --grounding-mode lexical --document-id $docId --registry $registry
Copy-Item -LiteralPath $source -Destination (Join-Path $docRoot 'source\<approved-original>.txt')
Get-FileHash -LiteralPath (Join-Path $docRoot 'source\<approved-original>.txt') -Algorithm SHA256
Get-FileHash -LiteralPath (Join-Path $runDir 'c1\validated_requirements.json') -Algorithm SHA256
Get-FileHash -LiteralPath (Join-Path $runDir 'c1\internal\source_manifest.json') -Algorithm SHA256
```

Keep those outputs and hashes immutable. `run` already performs extraction; retain C1's normalized ingestion/source mapping under `c1\internal\` rather than generating a second, unbound extraction.

2. **N1 ungrounded, lexical, RAG.** All arms use the same eligible requirement IDs and generation configuration. Use fresh paths. Start with deterministic generation; changing to a hosted model requires separate authorization and then identical pinned model/prompt settings across the comparable arms.

```powershell
$input = Join-Path $runDir 'c1\validated_requirements.json'
$n1 = Join-Path $docRoot 'n1'
& $py -m c1_requirement_quality.cli experimental-ungrounded-proposals `
  --in $input --srs $source --out (Join-Path $n1 'ungrounded.json') --max-candidates 1
& $py -m c1_requirement_quality.cli generate-candidates `
  --in $input --srs $source --out (Join-Path $n1 'lexical.json') --max-candidates 1
```

For RAG, first verify durable model paths and available RAM. Run a separate RAG initial analysis and enter the journal-backed review UI. **Manual UI action required:** start/resume the DemoSession, inspect eligible requirement IDs, and invoke its normal local candidate-generation action. Preserve the entire session directory and its `sidecars\review-generation-*.json` artifact. Do not use the standalone lexical candidate command as a RAG substitute.

```powershell
$ragRun = Join-Path $docRoot 'rag-initial-run'
$ragSession = Join-Path $n1 'rag-review-session'
& $py -m c1_requirement_quality.cli run --srs $source --out $ragRun `
  --run-id 'RUN-20261203-120500-a1b2' --grounding-mode rag --document-id $docId --registry $registry
& $py -m c1_requirement_quality.cli demo --workspace $ragSession `
  --in (Join-Path $ragRun 'c1\validated_requirements.json') --srs $source `
  --run-id 'RUN-20261203-120500-a1b2' --document-id $docId
Get-ChildItem (Join-Path $ragSession 'sidecars') -Filter 'review-generation-*.json'
```

Create blinded N1 packets; keep each condition mapping private until reviewers lock their files:

```powershell
& $py -m c1_requirement_quality.experiment_evaluation blind-n1 `
  --sidecar (Join-Path $n1 'ungrounded.json') --sidecar (Join-Path $n1 'lexical.json') `
  --sidecar '<path-to-authenticated-RAG-review-generation-sidecar.json>' `
  --out (Join-Path $pilot 'reviewer-packets\n1-display.csv') `
  --crosswalk (Join-Path $docRoot 'private\n1-crosswalk.csv') --seed <frozen-seed>
```

Reviewers complete `n1-claim-review-v2.csv` and `n1-candidate-review-v3.csv`. After return, preserve/hash the raw forms, join opaque candidate labels to stable IDs and conditions using the private crosswalk, and score each condition separately. For RAG, supply `--rag-session $ragSession`.

```powershell
$conditionManifest = Join-Path $runDir 'c1\internal\source_manifest.json'
$conditionSidecar = '<one-condition-sidecar.json>'
$ragEvalArgs = @()
if ($conditionSidecar -like '*review-generation-*.json') {
  $conditionManifest = Join-Path $ragRun 'c1\internal\source_manifest.json'
  $ragEvalArgs = @('--rag-session', $ragSession)
}
& $py -m c1_requirement_quality.n1_evaluation `
  --candidate-artifact $conditionSidecar `
  --source-manifest $conditionManifest --source $source `
  --dataset-id $datasetId --dataset-version $version --split pilot `
  --claims '<unblinded-n1-claim-review-v2.csv>' `
  --candidate-reviews '<unblinded-n1-candidate-review-v3.csv>' @ragEvalArgs `
  --out '<fresh-condition-evaluation.json>'
```

Use the aggregation JSON schema and command in the [Stage F.3 guide](c1-research-experiment-stage-f3-guide.md). N1 aggregation requires each condition's attempt ledger to explicitly mark every frozen requirement `generated`, `failed`, or `no_candidate`.

```powershell
& $py -m c1_requirement_quality.experiment_evaluation aggregate-n1 `
  --input (Join-Path $pilot 'provenance-permissions\n1-aggregation-input.json') `
  --out (Join-Path $pilot 'results\n1-comparison.json')
```

3. **N2 single versus up-to-three candidates.** Run both budgets against the same `validated_requirements.json` and source using one backend/configuration. Only the generation cap changes.

```powershell
$n2 = Join-Path $docRoot 'n2'
& $py -m c1_requirement_quality.cli generate-candidates --in $input --srs $source `
  --out (Join-Path $n2 'single.json') --max-candidates 1
& $py -m c1_requirement_quality.cli generate-candidates --in $input --srs $source `
  --out (Join-Path $n2 'multi.json') --max-candidates 3
& $py -m c1_requirement_quality.experiment_evaluation blind-n2 `
  --single (Join-Path $n2 'single.json') --multi (Join-Path $n2 'multi.json') `
  --out (Join-Path $pilot 'reviewer-packets\n2-display.csv') `
  --crosswalk (Join-Path $docRoot 'private\n2-crosswalk.csv') --seed <frozen-seed>
```

Record one row per requirement/arm in `n2-run-observation-v1.csv` from the actual sidecars: generated, eligible, rejected and diagnostic IDs; runtime; generation status/failure; sidecar SHA-256; and the shared `base_config_sha256` (configuration excluding the intentional candidate cap). Reviewers complete `n2-candidate-review-v2.csv` and `n2-treatment-preference-v2.csv`. After forms are locked, join the private crosswalk, assemble the N2 aggregation JSON (`runs`, `reviews`, `preferences`, `treatment_map`), then run:

Compute the shared model/prompt configuration hash from each sidecar; the outputs must match. This hashes the sidecar's captured configuration after removing the intentionally different candidate cap:

```powershell
& $py -c "import hashlib,json,sys; d=json.load(open(sys.argv[1],encoding='utf-8')); c=dict(d['generator']['generation_configuration']); c.pop('max_candidates',None); b=json.dumps(c,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode(); print(hashlib.sha256(b).hexdigest())" (Join-Path $n2 'single.json')
& $py -c "import hashlib,json,sys; d=json.load(open(sys.argv[1],encoding='utf-8')); c=dict(d['generator']['generation_configuration']); c.pop('max_candidates',None); b=json.dumps(c,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode(); print(hashlib.sha256(b).hexdigest())" (Join-Path $n2 'multi.json')
```

In run observations, `candidate_ids` is the union of the sidecar's three candidate lists; put `ranked_candidates` in `eligible_candidate_ids`, `diagnostic_suggestions` in `diagnostic_candidate_ids`, and `rejected_candidates` in `rejected_candidate_ids`. These three sets must be disjoint. If generation failed or produced no candidate, record its observed status and failure code rather than an invented candidate.

```powershell
& $py -m c1_requirement_quality.experiment_evaluation aggregate-n2 `
  --input (Join-Path $docRoot 'private\n2-aggregation-input.json') `
  --out (Join-Path $docRoot 'results\n2-comparison.json')
```

4. **N3 v2 versus v3.** Use the exact same frozen requirements, manifest, complete pair frame, and independently prepared annotation file. No live v3 policy change is needed.

```powershell
$n3 = Join-Path $docRoot 'n3'
& $py -m c1_requirement_quality.experiment_evaluation blind-n3 `
  --validated-requirements $input --source-manifest (Join-Path $runDir 'c1\internal\source_manifest.json') `
  --dataset-id $datasetId --dataset-version $version --split pilot --seed <frozen-seed> `
  --out (Join-Path $pilot 'reviewer-packets\n3-pairs.csv')
& $py -m c1_requirement_quality.pair_evaluation --generate-v2 `
  --source-manifest (Join-Path $runDir 'c1\internal\source_manifest.json') `
  --validated-requirements $input --out (Join-Path $n3 'v2-diagnostics.json')
& $py -m c1_requirement_quality.pair_evaluation `
  --v2-diagnostics (Join-Path $n3 'v2-diagnostics.json') `
  --v3-diagnostics (Join-Path $runDir 'c1\consistency_diagnostics.json') `
  --source-manifest (Join-Path $runDir 'c1\internal\source_manifest.json') `
  --validated-requirements $input --dataset-id $datasetId `
  --labels (Join-Path $docRoot 'private\n3-adjudicated-policy-independent-pair-review.csv') `
  --out (Join-Path $docRoot 'results\n3-comparison.json')
```

5. **Import annotations, agreement, adjudicate, and report.** Preserve raw reviewer files separately. For agreement, make a combined copy with one row per annotator; use `blind_candidate_id` for candidate-level N1/N2 judgments and `pair_id` for N3. For claim-level N1 agreement, add a composite `agreement_item_id` from candidate ID plus claim ID before combining files. Never overwrite the returned originals.

```powershell
$combined = Join-Path $docRoot 'private\n3-two-reviewers.csv'
$rows = Import-Csv '<reviewer-a-n3.csv>'
$rows += Import-Csv '<reviewer-b-n3.csv>'
$rows | Export-Csv -LiteralPath $combined -NoTypeInformation -Encoding utf8
& $py -m c1_requirement_quality.experiment_evaluation agreement `
  --annotations $combined --item-key pair_id --label-key final_pair_class `
  --annotator-a '<reviewer-a-id>' --annotator-b '<reviewer-b-id>' `
  --out (Join-Path $docRoot 'results\n3-agreement.json')
```

After agreement, the adjudicator writes a separate, evidence-backed adjudication record. For N3 scoring, pass one adjudicated row per pair to `--labels`; do not pass two raw reviewer rows per pair to the current N3 scorer. Keep unknown/uncertain labels unknown. Run N1/N2/N3 scoring only after unblinding and source/provenance joins. Keep pilot and held-out outputs separate and report counts, denominators, uncertainty, abstentions, runtime, and artifact hashes. Synthetic fixtures stay **Not Evaluated**.

## Actual blockers before the pilot

1. No real SRS document is approved in the current research manifest. The local CampusCare file is explicitly synthetic; other historical run folders have no current document-level permission record attached here.
2. The current N1 evaluator CLI requires UTF-8 source bytes matching the C1 source hash. Binary-only PDF/DOCX originals cannot currently pass its file interface. For complete N1 comparison, select an approved UTF-8 text SRS or resolve this exact source-text/source-bytes boundary before sampling binary-only documents.
3. RAG is not runtime-certified: DeBERTa currently resolves from scratch `.pytest-tmp` storage and only 2.44 GB RAM was available. MiniLM pair diagnostics require at least 3 GiB free. Stabilize already-authorized local assets and ensure memory before the run; do not download as part of this preparation.
4. Provider credentials are present, but hosted availability and authorization were deliberately not tested. The provider configuration reports external processing unauthorized. Use deterministic generation unless a separate privacy/consent decision authorizes a hosted backend.
5. Independent reviewers, approved annotation protocol, rights/retention decisions, and frozen held-out projects remain human prerequisites.
