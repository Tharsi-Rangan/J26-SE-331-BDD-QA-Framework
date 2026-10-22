# C1 review responsiveness and CampusCare tier diagnosis — 22 October 2026

## Findings from the saved CampusCare analysis

Read-only inspection of session `session-1d683e48435242d3b2547bf4d8017c92`
confirmed the screenshot's 25 Tier 2 requirements. The analysis contains:

| Saved result | Count |
| --- | ---: |
| Requirements | 25 |
| Quality findings | 4 |
| Tier 1 / Tier 2 / Tier 3 | 0 / 25 / 0 |
| Grounding supported | 8 |
| Grounding unsupported under the current policy | 17 |
| Requirements with conservative `potential_conflict` aggregate status | 25 |
| Confirmed conflicts shown in the review | 0 |
| Unassessed / unresolved pair coverage shown in the review | 300 |

This is not a tier-filter failure. The current classifier requires established
source support **and** completed consistency coverage for Tier 1. It requires a
supported contradiction for Tier 3. Incomplete coverage places requirements in
Tier 2 even when no lexical quality rule matched. Changing colors or distributing
requirements among tiers cannot correct incomplete analysis.

For the first requirement, the retained evidence includes an explicit matching
SRS obligation marked SUPPORTED. Another retrieved context passage has a raw NLI
contradiction with uncertain applicability. The verifier conservatively retains
an INCONCLUSIVE outcome rather than establishing complete grounding. This is an
analysis-policy limitation to investigate separately; this change does not
discard that evidence, reinterpret it as a confirmed contradiction, or bypass it.

The saved session, original document, classifications, model outputs and decisions
were not modified. No new real-model inference or provider requests were made.

## Interaction defects and corrections

1. **Preparation disabled every review button.** The screenshots show preparation
   still processing item 15/25 or 23/25. Evidence, consistency inspection,
   requirement navigation and filters now remain available during processing.
   Decision actions clearly say `Checks running…` while they must wait.
2. **Consistency navigation rebuilt verified pairs synchronously.** Opening a
   case now uses the requirement screen's verified display snapshot. It does not
   reconstruct all 300 pairs on a click. The service still verifies current state
   and evidence when a human records a decision.
3. **Refresh after an operation ran verification on the UI thread.** The operation
   worker now prepares the refreshed display snapshot before handing it to the UI.
4. **Pair categorization repeated the same analysis per requirement.** The existing
   `assess_all` service now supplies the same per-requirement results from one
   operation-local analysis. The already computed pair views are also reused.
   No consistency classifications, thresholds or coverage rules changed.
5. **Queued row highlights could show an earlier requirement.** Events that no
   longer match the actual table cursor are ignored, as are superseded filter
   events. Next actionable keeps focus from scrolling the whole review back to
   the table unexpectedly.
6. **Tier 2 lacked a visible explanation.** The overview and selected requirement
   now show the saved source-support and consistency reasons. Analysis tier and
   the current independently checked candidate tier are distinguished. Unsupported
   source support is inspected before merely related unverified pairs; genuine
   conflict cases retain priority.
7. **The evidence action opened a JSON dump.** It now shows the requirement,
   verification state and retained SRS quotations first. The full diagnostics
   remain under Technical details.

During processing, consistency cases open in inspection-only mode. They do not
offer an enabled decision form. After processing, return to the requirement list
and reopen the case to decide. A view whose saved-state basis changed must be
reopened before a decision. Cached display data cannot confer approval authority.

## Verification

`tests/test_review_responsiveness.py` builds 25 disposable requirements and 300
pair views with injected offline models. A controlled background worker remains
blocked while actual Textual mouse and keyboard events open consistency evidence,
navigate requirements, inspect source evidence, and change search/tier filters.
Thread assertions fail if consistency navigation or post-operation snapshot reads
perform service verification on the UI thread. The test runs at 120×40, 100×30 and
80×24 and verifies unchanged saved state and no human decisions.

This checks responsiveness independently of model speed. Model inference,
initial session verification and journal replay can still take time. The original
safety, memory and offline-model guards remain in force. No new real-model run
or native desktop-dialog test was attempted.

Completed regression invocations:

| Scope | Result |
| --- | --- |
| Tier UI, queues, focus ordering and effective consistency | 35 passed in 34.92 seconds |
| Responsiveness, tier UI, batch review and Wizard regressions | 137 passed in 172.61 seconds |
| Final display and responsiveness checks plus results export | 14 passed in 157.75 seconds |
| Final navigation, tier UI, queues and guided-review rerun | 28 passed, 1 deselected in 107.12 seconds |
| Final source-review labels, responsiveness, queues and tier UI | 18 passed in 71.77 seconds |
| Existing TUI, clarification, guided review, queues, recovery, consistency/policy and Library regression suites | 114 passed in 806.69 seconds |

Invocations overlap and must not be summed. The deselected full publication
journey is included in the separate existing UI/recovery/policy invocation.
The responsiveness suite also verifies that an independently checked Tier 1
candidate can be displayed separately from its unchanged Tier 2 analysis,
without selection or approval. The 114-test invocation includes the complete
selection, approval, publication, export and saved-session reopening journeys.
Python compilation and `git diff --check` passed. All these tests use disposable
sessions with injected models; they are not a new real-model inference run.

Implementation changes are in `tui.py` and the display categorization helper in
`wizard.py`. New interaction regressions are in
`tests/test_review_responsiveness.py`. The preceding tier-UI report and research
checkpoint link to this diagnosis. Classification, grounding, consistency
decision policy, approval/publication services, schemas and saved-session data
remain unchanged.

## Inspect the update

Restart the CLI so it loads the updated Python code:

```powershell
.\packages\c1-requirement-quality\.venv\Scripts\c1.exe
```

Resume the existing session. During local preparation, Review consistency opens
the retained cases immediately for inspection. Decisions become available by
reopening the case after preparation finishes. The CampusCare analysis will
still correctly display its saved 25 Tier 2 classifications until the underlying
checks establish a different result; the UI now explains those reasons.
