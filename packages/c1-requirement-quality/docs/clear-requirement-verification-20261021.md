# Clear-requirement verification — 21 October 2026

Input: existing `C:\Users\HP\Downloads\test_clear.txt` (304 bytes).
SHA-256: `bf230963f7794da3424519040cabe15bc84e395041b9f2f39b0b2e19794c70a8`.
The original saved session was inspected read-only:
`.c1-sessions/session-bffee591cb56488394f34bfcbde0beca`.

## Confirmed causes from saved evidence

The overview was included in full-document RAG indexing and retrieved first:
`SRS-L0003-L0006`, similarity 0.8708. DeBERTa returned entailment, but the
existing literal applicability gate correctly retained UNCERTAIN/INCONCLUSIVE
for that paraphrase. Retrieval was not losing the overview. Raw NLI entailment
alone remains insufficient to assert applicability or factual support.

The matching requirement passage was also retrieved: `SRS-L0008-L0010`,
similarity 0.8515. Its plain `Functional Requirements:` heading, `FR-01:` label,
and wrapped condition preceding the subject prevented the existing source
comparison view from recognizing the literal obligation. Its NLI entailment was
therefore also held inconclusive. This structural comparison defect is fixed.
The source quote, identifier, newlines, chunk ID and offsets remain intact.

Separately, the fact extractor treated any `no` token, including quoted output,
as negation of the entire obligation. The quote now remains literal in the
fact/target while its words do not negate the display action. Negation in
conditions is kept separate when its scope can be recognized without dropping
a modal obligation. Actual `shall not` prohibitions remain negative.

Finally, zero comparisons were incorrectly mapped to the same conservative
sentinel used for unknown pairs. A verified one-requirement document now has
complete empty peer coverage, represented by the existing contract's
`consistent`/`pass` values and zero pairs. No unknown pair is made consistent.
Empty documents and real unassessed peer comparisons remain incomplete.

The saved candidate was not missing its validation attempt: its journal contains
a registered receipt with `completion_status=completed`, `verdict=INCONCLUSIVE`.
That historical result and its original Tier 2 snapshot remain untouched.

## Corrections and safety

Changed source files under `src/c1_requirement_quality/`:

- `source_comparison.py`: narrow structural heading/known-label views and
  leading conditional obligations; preserve every obligation token and quote.
- `rag/fact_extractor.py`: separate quoted output/recognizable conditions from
  obligation polarity without changing the text, target or condition evidence.
- `analysis/consistency_analyser.py`: distinguish a genuine one-row document
  with zero peers from incomplete peer assessment.
- `rag/candidate_validation.py`: version the corrected verification semantics;
  recognize previous fingerprints as historical only, requiring revalidation.
- `tui.py`: label Tier 2 as review required; show zero-peer coverage explicitly;
  route unsupported grounding without questions to evidence/validation blockers.

Added `tests/test_clear_verification.py`. The tier classifier, model guards,
publication rules and C2 schema were not changed. No tier-policy change is
needed for this input: the existing classifier already allows a defect-free,
traceably grounded single requirement to qualify for Tier 1.

## Actual local-model rerun

A fresh disposable session was used so the original saved observations and
receipt were preserved. The rerun used the same existing source bytes through
the actual Textual import, mandatory RAG, DistilBERT and local preparation
services. MiniLM and DeBERTa ran from local assets with offline mode enabled;
no inference was injected or mocked. Available RAM at harness start was
3.824 GiB; existing memory guards stayed enabled.

Actual recommendation, preserving the original wording:

> When a catalogue search returns zero matches, the system shall display "No results found".

| Outcome | Actual result |
| --- | --- |
| Extraction | One requirement; no deterministic quality findings |
| Grounding | SUPPORTED, attributed to the literal FR-01 passage, lines 8–10 |
| Overview | Still UNCERTAIN/INCONCLUSIVE; not fabricated into accepted evidence |
| Negation | `is_negated=false`; original output and condition retained |
| Consistency | `consistent`, check `pass`, zero peers/pairs/conflicts |
| Tier | `TIER_1_AUTO_REFINE` from the unchanged classifier |
| Independent candidate receipt | COMPLETED / SUPPORTED; meaning preserved |
| Candidate checks | Quality, grounding, consistency and BDD checks all pass |
| Eligible recommendation | Original-preserving candidate, rank 1; no blocked candidates |
| Overall review status | `needs_review`; human decision still pending |
| Published BDD readiness | `bdd_ready=false`; no selection, approval or publication |
| Reopening/source integrity | Verified; zero questions/answers; original source hash unchanged |

Machine-readable actual run evidence and UI captures:
`C:\Users\HP\AppData\Local\Temp\c1c-w59n7uw9\acceptance.json`,
`actual-analysis.svg`, `actual-review.svg` (same directory).

To inspect the corrected saved result from the repository root:

```powershell
.\packages\c1-requirement-quality\.venv\Scripts\c1.exe tui --session "C:\Users\HP\AppData\Local\Temp\c1c-w59n7uw9\session-3fd862520209420fb268bda4e83b42b7"
```

Opening the original session retains its historical observations; they are not
silently rewritten by a code fix. Old verification receipts are not promoted
under the corrected fingerprint. Neither session was approved or published by
this task. No commit or push was made.

## Focused checks

Commands run from `packages/c1-requirement-quality/`, using its virtual environment
and a fresh short OS temporary directory for each `--basetemp`:

```powershell
.\.venv\Scripts\python.exe -m pytest -x -q -p no:cacheprovider --basetemp <fresh-base> `
  tests/test_clear_verification.py tests/test_rag_fact_extractor.py `
  tests/test_grounding_verifier_safety.py tests/test_rag_verifier.py `
  tests/test_consistency_analyser.py tests/test_tier_classifier.py `
  tests/test_policy_consistency.py tests/test_effective_consistency.py `
  tests/test_candidate_receipt_persistence.py tests/test_work_queues.py `
  tests/test_guided_review.py -k 'not textual_answer_recommend_select_approve_publish_export'
```

Result: 311 passed, 1 deselected in 60.86 seconds. The deselected slow guided
publication journey was outside this focused invocation.

After adding empty-document and historical-receipt rejection coverage,
`tests/test_clear_verification.py` alone: 19 passed in 0.78 seconds. Counts overlap.

Additional UI/eligibility invocation:

```powershell
.\.venv\Scripts\python.exe -m pytest -x -q -p no:cacheprovider --basetemp <fresh-base> `
  tests/test_tui.py tests/test_tui_clarifications.py `
  tests/test_authenticated_candidate_eligibility.py tests/test_candidate_validation.py `
  tests/test_bdd_readiness.py
git diff --check
```

Result: **136 passed in 219.33 seconds**. This includes the full existing
clarification/selection/approval/publication/export/resume Textual journey, using
explicitly synthetic test reviewers and injected test models only in automated
tests. It is separate from the actual-model acceptance run above, which made
no human decisions. All invocations passed; `git diff --check` passed. No full
multi-generation ancestry suite was run for this focused bug fix.
