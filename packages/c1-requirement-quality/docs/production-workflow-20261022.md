# Production-oriented C1 workflow implementation — 22 October 2026

## Scope and baseline audit

The new request expands the existing Textual application; it does not authorize
external inference or stakeholder decisions. Existing uncommitted UI changes,
sessions, SRS documents, source seals, model weights and C2 contracts are retained.
The two pasted candidate-processing documents are identical; their repeated
diagram stylesheet is reference formatting, not executable instructions.

The existing workflow already has seven-stage analysis, journal-backed human
answers and approval intents, deterministic generation, independent candidate
receipts, fail-closed consistency gates, controlled publication, and staged
DOCX/JSON export. Groq exists as an explicit single-provider backend. HTML export,
HF fallback, a complete external privacy boundary and independent gold-file
evaluation are missing. Presidio and an English spaCy NER model are not installed
in the package environment. No credentials were displayed or submitted.

## Policy boundaries documented before implementation

- Preserve the current meaning, grounding, consistency, readiness and publication
  policies. Candidate creation and recommendation never select or approve.
- A clear original may be registered as `preserve_original` and independently
  validated. That is candidate bookkeeping, not an AI rewrite.
- The current automatic Tier 1 semantic policy accepts whitespace-only changes.
  Grammar correction and passive-to-active proposals can be prepared and checked,
  but must not be silently granted equivalence or eligibility. A future automatic
  grammar policy would need a versioned, narrow transformation proof covering
  actors, modality, polarity, conditions and obligations, negative tests, and
  receipt invalidation. This implementation does not lower that gate.
- Confirmed conflict history is sticky. Allowing adjudication to supersede it
  would require a new authenticated authority record bound to both obligations,
  source, scope, prior conflict IDs and independent revalidation of all affected
  peers. An ordinary resolution/applicability click cannot implement that policy.
  Those cases remain blocked while other phases proceed.
- Privacy detection is not guaranteed by regex alone. External generation is
  disabled unless local detection is available, masking/restoration checks pass,
  and the exact source and all configured recipients have explicit consent.
  CampusCare remains local-only. Credentials never constitute consent.

## Ordered phases

A. Verify existing navigation, receipts, source integrity and recovery.
B. Add an explicit creation/validation/authorization controller and nine-example
   coverage, preserving blocked or pending outcomes where policy requires them.
C. Add bounded Groq/Hugging Face Qwen routing, offline configuration inspection,
   separate recipient consent and fail-closed local privacy masking.
D. Add honest operation progress and a summary-to-guided-review entry point.
E. Export standalone escaped HTML from freshly authenticated persisted state,
   alongside existing artifacts; resolve Downloads safely and add open actions.
F. Add optional independent gold-file metrics, with descriptive-only output when
   no ground truth exists.
G. Run focused regressions per phase, real local smoke checks when RAM/models
   permit, source/session reopening, export checks and retained UI evidence.

No real provider call will be made before explicit approval. Public provider
documentation checks are separate from inference and contain no SRS content.

Phase results, exact commands, remaining blockers and export artifacts are
recorded below as verification completes.

## Implemented behavior

| Phase | Result |
| --- | --- |
| A | Baseline navigation, source binding, candidate receipts, queue counts and recovery checked. The saved CampusCare result legitimately remains 25 Tier 2 rows: 17 lack established source grounding, and peer coverage is unverified. No artificial tier distribution is introduced. |
| B | A preparation planner distinguishes preserved originals, narrow grammar/structure proposals, evidence-first missing facts, retained candidates, unanswered questions and conflict cases. Creation never grants equivalence or approval. Nine-example tests cover the routes and gate outcomes. |
| C | One Qwen backend routes to explicit Groq and, only for recoverable failure and separate recipient consent, an explicitly configured HF model/host. There are at most two content attempts per operation, finite timeouts, strict response/model checks, no redirect or silent model substitution. Raw legacy POST calls fail closed. Local Presidio plus regex masks all transmitted values; mappings stay in memory and are cleared after dispatch. Missing detection, consent or source integrity prevents content requests. |
| D | New analysis opens an accurate quality summary with Start Guided Review. Local preparation, validation and ranking run through existing services. Contextual primary actions and collapsed tools avoid presenting the entire action list. Busy operations show an indeterminate progress bar and real per-item counts where supplied. Browsing and read-only consistency inspection remain responsive during preparation. |
| E | Verified exports include standalone, script-free HTML with responsive CSS, internal anchors and actual bundle links. Original and published wording, diffs, source evidence, clarification attribution, peer coverage, candidate receipts and authorization states are separate. Windows Downloads is resolved by Known Folder API; unavailable Downloads falls back to a suggested session export folder. Open Report, Open Folder and Export Again require a button click. Existing destinations are refused. C2 bytes remain unchanged. |
| F | Optional independent human labels produce defect precision/recall/F1 and per-class confusion counts, tier/grounding/consistency agreement and candidate-eligibility agreement, with dimension-specific coverage. Original detection is evaluated against original labels, not repaired text. Blank templates contain no predictions. Missing runtime stays unrecorded; recorded human events and confirmed answers are counted separately. |
| G | Actual MiniLM retrieval and DistilBERT inference completed a disposable one-requirement source analysis, preserved-original validation, export and verified reopening. Grounding used the symbolic exact-obligation path. A separate actual DeBERTa NLI probe completed. No fake production adapter, external request, download, selection, approval or publication was used. Broad regression results follow below. |

All routine automatic processing remains local-first within the same review
screen. Qwen assistance uses the same proposal/validation services and is offered
through contextual tools with an explicit disclosure form. It cannot resolve
missing stakeholder facts, incomplete verification or a confirmed contradiction.
No separate provider-selection journey is required; the consent form identifies
recipients, and routing chooses primary/fallback within that consent.

## Real local verification and artifacts

The final actual-adapter run completed in **18.162 seconds**, with **5.83 GiB**
available at entry. All seven stages completed; one original was independently
eligible and left unselected. The source SHA-256 remained
`019cc1a6dfbe4e8bb84fa9935831e86eaf446d141f7866f924bfcd927d291045`.
The run is a smoke check, not an accuracy benchmark or a 25-requirement claim.
Its exact-obligation grounding was symbolic; DeBERTa assets were verified but
NLI inference was not needed for that source. The separate guarded, offline NLI
probe executed `cross-encoder/nli-deberta-v3-small` in **11.024 seconds** on
synthetic premise/hypothesis text. Its entailment label and raw model score are
execution evidence, not independent accuracy or a readiness decision. The model
library emitted a torch JIT deprecation FutureWarning; the operation succeeded.

Artifacts relative to this package:

- `.c1-state/verification/production-20261022-final/smoke-results.json`
- `.c1-state/verification/production-20261022-final/bundle/index.html`
- `.c1-state/verification/production-20261022-final/bundle/refined_srs.docx`
- `.c1-state/verification/production-20261022-final/bundle/c1/validated_requirements.json`
- `.c1-state/verification/production-20261022-final/review-bundle/index.html`
  (final report presentation with every candidate gate and approval metadata)
- `.c1-state/verification/production-20261022-final/nli-smoke.json`
- `.c1-state/verification/production-20261022-final/descriptive-evaluation.json`
- `.c1-state/verification/production-20261022-final/blank-human-gold.json`
- `.c1-state/verification/production-20261022-final/ui/actual-review-120x40.svg`
- `.c1-state/verification/production-20261022-final/ui/actual-summary-120x40.svg`
- Corresponding actual review/summary captures at 100×30 and 80×24.

Final UI captures after the explicit pending-preview count follow-up are in
`.c1-state/verification/production-20261022-final/ui-final/`. The review summary
labels previews not checked in that view as pending; it does not claim those
retained candidates failed. The separate quality summary verifies eligibility
from saved receipts without inference. The live Windows Downloads Known Folder
lookup was also checked read-only: it resolved an existing absolute directory.

The final UI captures inspect the final actual-model run, without replaying
inference or writing decisions. The original smoke harness mistakenly counted
the ML result dictionary's 15 keys as predictions. The final harness was fixed
to count the actual `requirements` list and rerun in a fresh folder: **one** ML
record. Both runs and their original evidence are retained.

## Launch and use (Windows PowerShell)

From the repository root:

```powershell
Set-Location D:\Research\J26-SE-331-BDD-QA-Framework\packages\c1-requirement-quality
.\.venv\Scripts\python.exe -m c1_requirement_quality.cli tui
```

Import and preview the source, run analysis, view the quality summary, then choose
Start Guided Review. Answer only focused unanswered questions, or inspect
consistency applicability when requested. Clear originals are prepared without
asking for a rewrite. Review eligible results, select exact wording, explicitly
approve it, then use the separate publication confirmation. Partial results can
be exported at any time; unresolved and approved-unpublished rows stay non-ready.

Resume the disposable actual-model example:

```powershell
.\.venv\Scripts\python.exe -m c1_requirement_quality.cli tui --session .c1-state/verification/production-20261022-final/session
```

Create another real local smoke test in a **fresh** destination; models are
offline-only and RAM guards remain active:

```powershell
.\.venv\Scripts\python.exe scripts/verify_production_workflow.py --out .c1-state/verification/my-fresh-smoke
.\.venv\Scripts\python.exe scripts/capture_verified_review.py --session .c1-state/verification/my-fresh-smoke/session --out .c1-state/verification/my-fresh-smoke/ui
.\.venv\Scripts\python.exe scripts/verify_local_nli.py --out .c1-state/verification/my-fresh-smoke/nli-smoke.json
```

## Provider configuration and boundaries

Keep credentials in this package's ignored `.env` or the process environment.
Never put them in SRS files, CLI arguments, screenshots or reports. See
[.env.example](../.env.example). `GROQ_MODEL` must name an explicit supported
Qwen model. `HF_QWEN_MODEL` must name an actual live structured-output route in
`Qwen/model:provider` form; no arbitrary default HF route is presumed available.
`HF_TOKEN` requires appropriate Inference Providers access. `C1_PRIVACY_MODEL`
must identify an already installed English spaCy pipeline with NER.

An optional `privacy` dependency extra is declared (`presidio-analyzer`, `spacy`).
Neither Presidio nor an English NER model is currently installed. This work did
not install packages or download models. Configure and verify those local
dependencies before enabling external processing; there is no regex-only bypass
or blank-NLP fallback. Detection is conservative, not a guarantee that arbitrary
business secrets can be recognized automatically.

Safe offline inspection:

```powershell
.\.venv\Scripts\python.exe -m c1_requirement_quality.cli provider-config
```

`provider-config --check` explicitly performs remote **metadata-only** model
checks, without SRS content. It was **not** run in this task. Qwen generation
requires a source-bound, purpose-bound confirmation and explicit recipient
selection in the UI, or `--backend qwen --consent-to groq` (plus a separately
consented `--consent-to hf:HOST`) for the existing generation CLI. Consent for
questions does not authorize rewrites. Reopening never reuses an audit sidecar
as a permission grant. CampusCare remains local-only regardless of credentials.

Current offline status: Groq credentials configured; explicit primary model
`qwen/qwen3.8-27b`; HF route/token and privacy model unconfigured. No real
provider inference or remote authenticated model check was performed. Transport,
routing, refusal and privacy tests use synthetic clients only. Real hosted
generation and restoration with the optional NER engine remain unverified here.

Official references checked during implementation:

- [Groq models](https://console.groq.com/docs/models)
- [Groq error handling](https://console.groq.com/docs/errors)
- [HF chat completion](https://huggingface.co/docs/inference-providers/tasks/chat-completion)
- [HF live model/provider catalog](https://huggingface.co/docs/inference-providers/hub-api)
- [Microsoft Presidio installation](https://microsoft.github.io/presidio/installation/)
- [Microsoft Presidio analyzer](https://microsoft.github.io/presidio/analyzer/)

## Independent 25-requirement evaluation

Keep the archived SRS and source hash fixed. Have a human label the original
requirements independently **before** reviewing system predictions. The tool
cannot prove annotator independence and reports that limitation. Model outputs
and the included synthetic test cases are not ground truth.

First export a complete bundle to a new folder, then create a blank template:

```powershell
.\.venv\Scripts\python.exe -m c1_requirement_quality.cli export-refined --session YOUR_SESSION --out YOUR_NEW_BUNDLE
.\.venv\Scripts\python.exe -m c1_requirement_quality.cli evaluate-report --report YOUR_NEW_BUNDLE/quality_report.json --template --out human-gold.json
```

Supply `annotator_id`, set `independence_confirmed` only if true, retain the
source hash and IDs, and fill independently assessed fields. `null` means
unlabelled; `defects: []` is an explicit independently judged absence of those
defects. Shared-contract labels are `vague`, `ambiguous`, `incomplete`,
`non_measurable`, `non_verifiable`. Tier labels use the three existing `TIER_*`
values. Grounding labels are `supported`, `partially_supported`, `unsupported`,
`not_applicable`. Consistency labels are `consistent`, `potential_conflict`,
`conflict`. Eligibility is boolean and refers to any retained candidate at the
evaluated snapshot; an unprepared requirement is counted as unassessed.

```powershell
.\.venv\Scripts\python.exe -m c1_requirement_quality.cli evaluate-report --report YOUR_NEW_BUNDLE/quality_report.json --gold human-gold.json --out independent-metrics.json
.\.venv\Scripts\python.exe -m c1_requirement_quality.cli export-refined --session YOUR_SESSION --out ANOTHER_NEW_BUNDLE --gold human-gold.json
```

The second export embeds evaluation in HTML and adds `evaluation_report.json`.
Metrics record coverage per dimension; the program does not assume that a file
with 25 IDs contains 25 labels for every dimension. Undefined denominators stay
null. Defect metrics evaluate per-requirement original rule labels, not spans or
the advisory DistilBERT score vector. Agreement matrices state their axes.
For reproducible comparisons retain the same source, annotated IDs, candidate
snapshot, report hash and independent gold hash. Runtime for a complete old
session is not reconstructed from timestamps; it stays explicitly unrecorded.

Without gold, the exact report notice is:
“Accuracy metrics not available — no independent ground truth supplied.”

## Focused phase checks

Commands use the package virtualenv, `-x -q -p no:cacheprovider` and a fresh short
Windows temp `--basetemp`. No actual provider sockets are permitted in provider
tests. `git diff --check` passed after the phases (line-ending notices only).

| Check | Result |
| --- | --- |
| A: responsiveness, tier UI, clear verification, evidence-first, batch | 49 passed |
| B: preparation controller, batch, Library flow, evidence-first, clarification UI | 34 passed |
| C: privacy, Groq, proposal transport, UI excluding the long publication journey | 94 passed, 1 deselected |
| D: UI, responsiveness and batch, same journey excluded | 25 passed, 1 deselected |
| E: existing export/source/report checks | 16 passed, 21 deselected |
| E: complete HTML + results + source IDs | 12 passed |
| F: evaluation + HTML + results + source IDs | 24 passed |
| G follow-up: provider/privacy transport, evaluation, HTML, results and proposal checks | 105 passed |
| G follow-up: provider privacy, approval metadata, quality summary and results | 30 passed |
| G summary/import check: verified candidate counts without inference replay | 3 passed, 15 deselected |
| G evaluation input hashes, gold-to-HTML integration, summary | 24 passed |
| G full candidate gate reporting + controller + guided review + batch | 37 passed |
| G pending-preview counts + preparation responsiveness at three sizes | 7 passed |
| G final UI/wizard/provider/report/evaluation selection, including full publication/export/resume | **307 passed in 410.32 seconds** |
| G final provider recipient/model provenance | 81 passed |
| G final escaped HTML, source URL display and proposal audit metadata | 36 passed |
| G export Open actions at 120×40, 80×30 and 40×18 | 3 passed, 9 deselected |
| Original broad run | **Incomplete**: interrupted during `test_second_generation_publication_reverifies_ancestry`; no final pytest summary. The preceding 173 cases completed without a reported failure. Remaining files were exercised in the separate 307-pass run. |

Earlier attempts exposed a missing imported fixture in the new controller tests
(10 passed, 1 error), outdated transport-test factory seams after the privacy
boundary (40 passed, 1 failed, 1 deselected in the recorded expanded attempt),
and an inherited Details handler closing the Open Report dialog (8 passed,
1 failed). A new summary test initially failed because Windows asyncio's IPC
socketpair encountered the fixture's network prohibition (1 failed, 15
deselected); it now uses the existing test loop constructor, which creates only
the internal IPC pair before restoring the network ban. These were corrected
before accepting their checks. No failing run is
being represented as passing. The broad final run and follow-up checks are
recorded below after completion.

Reproduce the broad regression selection (with the final quality-summary tests
also included) from the package directory:

```powershell
$c1Cases = @(
  'test_guided_review', 'test_work_queues', 'test_batch_review',
  'test_consistency_focus', 'test_policy_consistency', 'test_candidate_validation',
  'test_authenticated_candidate_eligibility', 'test_controlled_publication',
  'test_tui', 'test_tier_review_ui', 'test_review_responsiveness',
  'test_preparation_controller', 'test_qwen_privacy', 'test_groq_generator',
  'test_clarification_proposals', 'test_evaluation', 'test_html_report',
  'test_quality_summary', 'test_refined_export_source_ids', 'test_results_flow',
  'test_evidence_first_review', 'test_clear_verification',
  'test_library_review_flow', 'test_tui_clarifications', 'test_wizard'
)
$c1Files = $c1Cases | ForEach-Object { "tests/$_.py" }
$c1Temp = Join-Path $env:TEMP ('c1-check-' + [guid]::NewGuid().ToString('N').Substring(0,6))
.\.venv\Scripts\python.exe -m pytest -x -q -p no:cacheprovider --basetemp $c1Temp @c1Files
```

The original run began at 00:54:49 local time. The second-generation publication
fixture began around 01:05 and remained CPU-active after 01:35. Its disposable
journal reached a second completed publication, but the test's final reopening
and repeated-read assertions had not returned. It was interrupted after roughly
30 minutes in that one case (about 41 minutes for the partial run). The tool
returned exit code 1 on interruption without a final pytest summary. This is
**not a completed full-suite pass**, and no skipped/passed count is invented for
the unfinished case. Retained fixture:
`C:\Users\HP\AppData\Local\Temp\c1g-60839f\test_second_generation_publica0`.

The separate final selection was:

```powershell
$c1Remaining = @(
  'test_tui', 'test_tier_review_ui', 'test_review_responsiveness',
  'test_preparation_controller', 'test_qwen_privacy', 'test_groq_generator',
  'test_clarification_proposals', 'test_evaluation', 'test_html_report',
  'test_quality_summary', 'test_refined_export_source_ids', 'test_results_flow',
  'test_evidence_first_review', 'test_clear_verification',
  'test_library_review_flow', 'test_tui_clarifications', 'test_wizard'
) | ForEach-Object { "tests/$_.py" }
$c1Temp = Join-Path $env:TEMP ('c1-tail-' + [guid]::NewGuid().ToString('N').Substring(0,6))
.\.venv\Scripts\python.exe -m pytest -x -q -p no:cacheprovider --basetemp $c1Temp @c1Remaining
```

The long run started before final display/hash follow-ups were added. Focused
follow-up runs above cover those changes; counts overlap and must not be added
as if they represented distinct tests. The broad run includes the full
answer→generation→approval→publication→export→resume UI journey, rather than the
earlier phase selections that explicitly deselected it.

## Remaining limits

- Automatic grammar/active-voice eligibility and superseding a confirmed
  contradiction would require the research-policy work described above. The
  proposal machinery is present, but those gates were not weakened.
- Deep multi-round ancestry verification remains a serious performance and
  verification limitation. The two-publication regression did not finish in
  the validation window; it must not be represented as passing. The source of
  that cost was not proven or optimized by weakening integrity checks. This
  prevents a claim of full production readiness for repeated publications.
- Qwen assistance is explicitly consented, bounded and privacy-gated. Real
  external calls are unverified; HF hosting is not configured and the optional
  privacy engine is absent. Credentials alone enable no transmission.
- The actual-model smoke covers one clear source requirement, not all research
  branches or an independently labelled 25-requirement benchmark. Synthetic
  tests cover missing facts, duration units, conflicts, incomplete coverage,
  interruption, approval and publication boundaries.
- The HTML is checked for escaping, anchors, bundle links and status provenance.
  Automatic Open actions are tested with a local injected opener; the task did
  not launch a visible browser or change system defaults.
- Full-run runtime is absent for old sessions. The smoke harness measures actual
  elapsed time separately; no timestamps are converted into an invented runtime.
- No commit, push, C2 schema change, SRS edit, model download or existing-session
  mutation was performed.

## Files changed

New service modules: `preparation.py`, `privacy.py`, `qwen_provider.py`,
`html_report.py`, `report_destination.py`, `evaluation.py`.

Existing integration: `demo_workflow.py`, `groq_generator.py`,
`clarification_proposals.py`, `wizard.py`, `tui.py`, `tui.tcss`, `cli.py`,
`refined_export.py`, `pyproject.toml`, `.env.example`.

Tests: new preparation, privacy, HTML and evaluation suites; prior tier and
responsiveness suites and updated UI/proposal transport integration tests.
Reproducible actual-adapter scripts: `scripts/verify_production_workflow.py` and
`scripts/capture_verified_review.py`, plus `scripts/verify_local_nli.py`. Research workflow/UI documentation links
point to this checkpoint. Generated example artifacts remain in ignored local
verification storage and are not source changes.
