# Tier-guided C1 review UI — 21 October 2026

Follow-up: [22 October responsiveness fixes and CampusCare tier diagnosis](review-responsiveness-20261022.md).

This follow-up changes the existing Textual presentation in `tui.py` and
`tui.tcss`. Classification, generation, evidence validation, consistency policy,
approval, publication, persistence and C2 export services remain unchanged.

## What the reviewer sees

| Before | After |
| --- | --- |
| Four batch buttons always visible | One applicable batch action plus Results / export |
| A generic Continue button | Answer question, Review consistency, Review recommendation, Approve requirement, Confirm publication or another specific next step |
| All 17 commands in Advanced | A collapsed menu of supporting tools for the current step; the primary action is not repeated |
| Workflow queue only | Independent tier and workflow filters, with search preserved |
| Tier appears mainly as a number | The selected requirement shows its tier path and current workflow status |
| Expanded tools consume space reserved for the requirement | Tools scroll with the requirement; the next-step controls remain outside that inner scroll area |
| Long generic confirmation sentence | A shorter unchecked confirmation; approval and publication use explicit, distinct wording |
| Duplicate validation text in candidate decisions | One current assessment, alongside the wording comparison and retained technical details |

The tier paths are handling guidance, not new decision policy:

- **Tier 1:** keep the original or prepare a safe refinement, validate, select,
  explicitly approve, then explicitly publish.
- **Tier 2:** check SRS evidence, ask a focused question only when needed,
  validate, select, explicitly approve, then explicitly publish. Tier 2 alone
  creates no question. An already eligible Tier 2 candidate goes directly to
  recommendation review.
- **Tier 3:** inspect conflict and applicability, resolve with human evidence,
  and recheck before candidate approval. Active escalations with a relevant
  conflict open that conflict review first. Unresolved checks remain blocking.

Only current actions are exposed. Adding a human question, revising answers,
manual correction and explicit validation retry remain available where relevant.
External generation still uses its existing separate consent form and safety
checks; no external provider was called for this work. Export remains available
through Results, including partial exports. Save / dashboard remains Ctrl+S.

## Export-folder / apparent Blocked diagnosis

`export_refined_srs` refuses an existing destination before writing an export or
changing decisions. No backend eligibility defect was found in that path.

There was a reproducible presentation defect: `workflow_overview` treated a
missing recommendation cache entry as a failed recommendation whenever a
candidate existed. Refreshing the view can temporarily clear that cache. The
UI could therefore display Blocked while candidate checks were still pending.
Absence of a preview now means **Checks pending**. It grants neither eligibility
nor approval; a failed preview or another actual blocker still displays Blocked.

The export form now keeps an existing-destination error in the form so the
reviewer can change the folder. Worker export errors also preserve the current
recommendation display and show an export-specific message, without suggesting
candidate revalidation. This explains a reproducible UI failure mode; the exact
historical user session was not modified or reproduced.

## Verification

Automated journeys use disposable sessions and explicitly injected offline test
models. They do not demonstrate real-model inference. Production adapters and
guards were not changed, and no models were downloaded.

The new `tests/test_tier_review_ui.py` covers:

- Tier 1 and Tier 2 at **120×40**, **100×30** and **80×24**.
- Real keyboard tier filtering, next-step activation, candidate inspection,
  confirmation focus/toggle/cancel and technical-detail navigation.
- On-screen button and checkbox bounds and no outer horizontal overflow.
- Tier 3 conflict routing without offering approval or generation as a shortcut.
- Existing-folder refusal through the actual export service and form, retained
  eligibility display, unchanged existing files, and saved-session reopening.
- A missing preview remaining pending rather than falsely blocked or eligible.

At 80 columns the queue and requirement details stack in a vertically scrollable
review area. Tab / Shift+Tab bring controls into view; the full queue and details
cannot both fit in 24 rows. Required confirmations and cancellation remain
accessible. SVG terminal captures are saved in each layout test's temporary
directory. Native desktop dialogs and a new real-model run were not exercised.

Regression results:

| Invocation | Result |
| --- | --- |
| Existing TUI, clarification, guided-review, batch-review and work-queue tests | **42 passed** in 576.04 seconds |
| New tier UI suite, including all three terminal sizes | **8 passed** in 29.97 seconds |
| Final tier UI, candidate recovery, results export, Library review and queue tests | **25 passed** in 197.00 seconds |

The 42-test and 25-test invocations share five queue tests: **62 distinct tests
passed**. The standalone eight-test suite is included in the final invocation.
`git diff --check` and Python compilation checks passed. The earlier 358-test checkpoint in the research workflow document
describes the previous implementation, not a new full-suite run for this UI change.

## Files changed

- `src/c1_requirement_quality/tui.py`: tier navigation, contextual controls,
  confirmation wording, candidate presentation and export-specific errors.
- `src/c1_requirement_quality/tui.tcss`: stacked scrolling layout, compact
  filters, dynamic toolbar and narrow confirmation controls.
- `tests/test_tui.py`: keyboard command helper resolves stable command IDs or
  the current primary action instead of assuming fixed menu positions.
- `tests/test_tui_clarifications.py`: verifies that results-only views omit
  decision tools.
- `tests/test_tier_review_ui.py`: new tier, responsive navigation and export
  state regressions.
- This report and a link from `research-aligned-workflow-20261021.md`.

## Run and inspect

From the repository root:

```powershell
.\packages\c1-requirement-quality\.venv\Scripts\c1.exe
```

Resume a saved session. Choose a tier and queue, select a requirement, and follow
the named primary action. Open Tools for this step / technical details only for
supporting operations. Selection, approval and publication remain separate
explicit human decisions. Existing sessions require no migration.

For regression checks, use a fresh short OS temporary path as `--basetemp` to
avoid the existing Windows path-length limit on nested publication artifacts:

```powershell
Set-Location packages/c1-requirement-quality
.\.venv\Scripts\python.exe -m pytest -x -q -p no:cacheprovider `
  --basetemp "$env:TEMP/c1ui-$([guid]::NewGuid().ToString('N').Substring(0,6))" `
  tests/test_tui.py tests/test_tui_clarifications.py tests/test_guided_review.py `
  tests/test_batch_review.py tests/test_work_queues.py tests/test_tier_review_ui.py `
  tests/test_candidate_recovery.py tests/test_results_flow.py tests/test_library_review_flow.py
git diff --check
```
