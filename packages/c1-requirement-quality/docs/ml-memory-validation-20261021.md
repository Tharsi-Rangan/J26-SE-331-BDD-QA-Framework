# DistilBERT available-memory guard validation, 2026-10-21

The mandatory DistilBERT diagnostics floor is now **2 GiB of available physical
RAM**, checked before checkpoint validation and before each requirement. RAG,
candidate validation, and standalone MiniLM similarity retain their **3 GiB**
floors. ML remains mandatory; memory failures do not publish partial diagnostics
or a completion receipt, and the existing incomplete-session recovery applies.

## Lifecycle inspected

- `cli.run` already releases initial RAG resources in `finally`, before
  `DemoSession.create` starts mandatory ML. `RAGGroundingAnalyser.release` clears
  the built-in MiniLM model, indexed vectors, and local DeBERTa pipeline, then
  calls `gc.collect`. References to these weights are not deliberately retained
  for classification. Python imports and allocator reservations may remain.
- DistilBERT already loads lazily from local files, calls `eval`, classifies one
  requirement at a time with `torch.no_grad`, and truncates inputs to 128 tokens.
  Its batch size is already 1. No lifecycle or batching change was needed.
- The existing `_require_memory` helper is also used by RAG and candidate
  validation. Its default remains 3 GiB; only diagnostics explicitly request the
  2 GiB floor. The error reports the actual applicable minimum.

## Real local measurements

Windows, Python 3.12.10, CPU PyTorch `2.14.1+cpu`, Transformers `5.19.0`, default
8 PyTorch threads. The local 267,841,796-byte `model.safetensors` and all four
Experiment 2 asset hashes passed existing validation. No models were downloaded,
no predictions were substituted, and outbound socket connections were prohibited
in both probes. Existing model and source files were only read.

The cold-process adapter probe performed 24 sequential classifications over three
synthetic inputs with 12, 162, and 396 tokens before truncation. The latter two
exercise the actual 128-token inference limit. Every result had five verified
named sigmoid scores. Inference completed at 8.61 seconds including cold imports
and loading. The model's parameter tensors occupied 255.42 MiB.

Memory readings use Windows `GetProcessMemoryInfo` (including process high-water
counters) and `GlobalMemoryStatusEx`. All table values are GiB (2^30 bytes).

| Observation | Available physical RAM | Process working set | Peak working set | Peak process commit |
| --- | ---: | ---: | ---: | ---: |
| Before checkpoint validation | 2.205 | 0.020 | 0.020 | 0.012 |
| After cold imports and model loading | 1.629 | 0.625 | 0.640 | 1.583 |
| After 24 classifications | 1.620 | 0.646 | 0.646 | 1.583 |
| After dropping classifier model/tokenizer references and collecting | 1.845 | 0.392 | 0.646 | 1.583 |

Minimum available RAM among these observations was 1.605 GiB. Overall peak working
set was 693,555,200 bytes; peak process commit was 1,699,213,312 bytes. The adapter
probe measured inference directly before changing the diagnostics guard; it did
not patch or run the guarded diagnostics loop.

A second fresh process exercised the real `DemoSession.create` mandatory-ML path
with one disposable synthetic requirement, the new guard, and no injected
classifier. Initial lexical analysis isolated ML from RAG; production RAG policy
was not altered. Mandatory classification completed successfully in 8.172 seconds,
with 2,588,913,664 bytes (2.411 GiB) available before ML. The source bytes stayed
unchanged, the C1 contract validated, and the requirement remained pending and
non-BDD-ready. No approval or contract defect was derived from the advisory scores.

Probe scripts, detailed readings, and real score outputs are retained locally in
`packages/c1-requirement-quality/.pytest-tmp/ml-memory-20261021/`
(`smoke.py`, `result.json`, `mandatory.py`, `mandatory-result.json`). They are
disposable investigation artifacts, excluded from version control, and are not
part of the automatic test suite. Their synthetic session was retained.

## Interpretation and limits

The measured CPU footprint supports reducing the ML preflight from 3 to 2 GiB
while retaining a conservative floor. This is not a test under a hard 2 GiB
memory cap, a guarantee on other hardware, or a measurement of the combined RAG
and ML workflow. Process commit is distinct from resident physical memory, and
system available RAM can change because of other applications. OS process peak
counters capture working-set/commit peaks; the available-RAM readings are only
snapshots, not a continuous system minimum.

Available RAM can fall below 2 GiB after model loading, as observed here. The
production loop still rechecks before every requirement and refuses the next
inference if that happens; starting with 2 GiB does not guarantee completion of a
multi-requirement run. Mandatory ML is never skipped, and no fallback model or
mock predictions are used. The 24-item direct adapter probe should not be read as
a 24-item success through the production guard.

## Focused regression verification

The focused tests cover rejection just below 2 GiB before checkpoint access,
acceptance at exactly 2 GiB, the unchanged 3 GiB shared RAG guard, memory falling
below the floor between requirements, and allocation failure both before and
after one successful classification. Initial-RAG tests check release before ML,
successful ML at 2 GiB after release, and retained incomplete state below the
floor. Mandatory-ML wizard tests check failure, pause, interruption, and resume
without silently replaying inference.

Results (all commands run from `packages/c1-requirement-quality` with the existing
`.venv/Scripts/python.exe`, no dependencies installed):

| Focused selection | Result |
| --- | --- |
| `tests/test_ml_diagnostics.py tests/test_ml_defect_classifier.py tests/test_initial_rag.py` | 112 passed, 1 skipped in 11.19 s |
| `tests/test_wizard.py -k 'mandatory_ml or failure_menu_pause_retains_incomplete_ml or stage4h2_low_memory_protection'` | 16 passed, 104 deselected in 1.88 s |
| `tests/test_candidate_validation.py -k 'memory_guard_precedes_resources or memory_failure_after_preflight_releases'` | 2 passed, 51 deselected in 0.30 s |

All pytest runs used `-q -p no:cacheprovider` and fresh disposable `--basetemp`
directories under the package's `.pytest-tmp`. The wizard run used a short
temporary directory name to avoid the existing Windows path-length limit during
snapshot copying. The single skipped checkpoint-presence test uses a repository-
relative model path, which is not found when invoked from the package directory;
the two independent real-model probes above validated and used the actual assets.
`git diff --check` passed. The full suite was not run.
