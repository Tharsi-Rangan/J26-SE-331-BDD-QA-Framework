# Guided review implementation checkpoint — 21 October 2026

Later UI follow-up: [tier-guided review, contextual buttons and export error diagnosis](tier-guided-review-ui-20261021.md).

22 October follow-up: [review responsiveness and the saved CampusCare Tier 2 diagnosis](review-responsiveness-20261022.md).

Expanded workflow, provider privacy, standalone reporting and independent evaluation:
[production workflow verification, 22 October](production-workflow-20261022.md).

Baseline: `bc23a78` (`feat(c1): checkpoint guided refinement and Windows path fixes`).
These additions are uncommitted. Existing import, seven-stage analysis, journal,
source sealing, local models, candidate receipts, approval, publication and C2
export services remain authoritative. No new dependency or C2 schema is added.

Later P0 diagnosis and successful real-model rerun of the existing single-row
`test_clear.txt`: [clear-requirement verification](clear-requirement-verification-20261021.md).
That correction does not clear the Library fixture's remaining unknown peer pairs.

## Changes by phase

| Phase | User-visible behavior | Integration |
| --- | --- | --- |
| A | Separate extracted totals, quality findings, tier counts, unanswered questions, consistency tasks, eligible candidates, blocked and published requirements. Queues filter the table and Next actionable. | Existing session and validation state; overlapping blockers count each requirement once. Tier 2 alone never creates a question. |
| B | Check available source evidence before requesting missing information. A unique replacement span is preselected; answers still require an explicit question, reviewer and confirmation. Time questions reject non-time units. | Existing local generation, independent validation and attributed human-answer journal. A grounded suggestion can still fail meaning or consistency checks. |
| C | Present related consistency cases first, including differing permission ceilings such as five versus three books. Advanced review retains every pair. | Advisory case ordering only. Potential disagreement is separate from a confirmed contradiction; all unassessed gate coverage remains blocking. |
| D | Prepare local candidates, retain clear originals for independent checking, inspect eligible recommendations together, then explicitly select and approve chosen items. | Sequential bounded batches (up to 100), existing validators, existing per-item approval gates. Approval checklist starts empty. No implicit retry of incomplete evidence. |
| E | Show final workflow states and reasons; offer separate publication confirmation or mixed-status export. | Existing controlled publication and export. Approved unpublished wording remains non-ready; C2 is copied unchanged from the authenticated current artifact. |
| F | Real local CLI analysis completed for all ten Library requirements after the RAM-ready retry. The confirmed synthetic search answer produced an independently checked candidate. | Quality and attributed human grounding passed; nine unassessed consistency pairs keep the candidate ineligible. No selection, approval or publication. |

Local preparation records progress sidecars, which confer no validation or approval
authority. Resume reads persisted state; it does not silently repeat a previously
started preparation batch. Continue workflow and Advanced remain available.

## Real-service evidence and current blocker

The first real attempt used the existing local adapters, with Hugging Face and
Transformers offline mode enabled. It extracted all ten requirements, then stopped
at the unchanged RAM guard (2.83 GiB available; 3 GiB required). Later stages did
not finish in that attempt. No stakeholder answer, candidate approval or publication
was recorded there. The source remained unchanged.

Retained diagnostic:
`C:\Users\HP\AppData\Local\Temp\c1-real-63fa8eb9\acceptance.json`

Retained actual UI capture:
`C:\Users\HP\AppData\Local\Temp\c1-real-63fa8eb9\actual-analysis.svg`

After the user's readiness message, available RAM was 4.46 GiB at the initial
recheck and 4.22 GiB when the fresh acceptance harness started. The retry used
the actual Textual import/review flow, existing services and real local MiniLM,
DeBERTa and DistilBERT assets with offline mode enabled. All seven analysis stages
completed, all ten requirements were extracted, and local preparation completed
for all ten. No RAM guards were changed. No mock inference, API calls or model
downloads were used.

Retry diagnostic and actual UI captures:
`C:\Users\HP\AppData\Local\Temp\c1r-31on5x81\acceptance.json`,
`actual-analysis.svg`, `actual-review.svg` (same directory).

Saved retry session:
`C:\Users\HP\AppData\Local\Temp\c1r-31on5x81\session-a649d85475ed4beb92a76a74e174325b`.

For the synthetic acceptance fixture only, the user supplied REQ-EX-002's answer
"within 2 seconds", attributed to `C1 Synthetic QA Test Reviewer`. This is an
explicit human test decision, not an existing source fact or real business policy.
The retry recorded that answer through the clarification form, replacing only
`quickly`. The actual candidate is:

> The system shall display catalogue search results within 2 seconds.

| Actual check | Result |
| --- | --- |
| Clarification | Persisted as ANSWERED and resolved; reviewer `C1 Synthetic QA Test Reviewer` |
| Quality | Pass; no remaining deterministic quality findings |
| Source-only RAG receipt | Completed, INCONCLUSIVE; retained without relabelling |
| Grounding with attributed human answer | Pass through existing exact SRS scaffold replacement; the answer is not an original SRS fact |
| Meaning support | Traceable to explicit human clarification under the existing policy |
| Consistency | Skipped/not passed; all nine peer comparisons involving REQ-EX-002 remain unassessed |
| Tier | TIER_2_CLARIFY; unchanged policy also requires human review for changed content |
| BDD readiness / overall validation | Fail / failed |
| Eligible recommendation | None (`recommended_candidate_id: null`); candidate retained as a diagnostic suggestion |

The candidate ID is
`CAND-d32edadb7db54acfbf872f2ca10fc2a122fb85d8f3f96649ff24376ecca7e84c`.
The underlying generation/check record is in the saved session under
`sidecars/review-generation-b20b53772e4c496ba3e4804b1749ca64.json`.

Read-only session reopening verified exactly one answer, belonging to REQ-EX-002,
no answers for any other requirement, all 45 consistency decisions still unresolved,
no candidate selection, no approval intents and no published requirements. The
original DOCX SHA-256 remained
`38ca677b9b465f4ccec84dfa0aa206b9b92f059ee5fec0d51295554f11cec1fa`.
The authorized run stopped before approval/publication. There is no eligible
recommendation to approve; unassessed coverage was not silently cleared.

## Demonstration steps

1. From the repository root, launch
   `.\packages\c1-requirement-quality\.venv\Scripts\c1.exe`.
2. Choose Start, select the synthetic Library DOCX, preview its ten requirements,
   and explicitly confirm analysis. Wait for actual stage completion; failure
   leaves later stages incomplete.
3. Open review. Local preparation runs through existing services. Inspect the
   separate tier totals, workflow counts and any per-item preparation errors.
4. Select Clarification and use Next actionable. Inspect the recorded question
   and source evidence. Enter only a genuinely confirmed answer; verify its span,
   reviewer and confirmation. For this synthetic fixture use only the test
   decision above, and verify REQ-EX-002 maps to search before recording it.
5. Inspect consistency cases, with both obligations and evidence visible. The
   five/three-book discrepancy is a potential policy case, not an automatic
   contradiction verdict. Do not invent a decision. Advanced consistency can
   show all retained pairs, including incomplete coverage that still blocks gates.
6. Use Prepare local when intentionally resuming work after a blocker is fixed.
   Inspect Eligible review and each actual recommendation, wording difference,
   provenance and check result. Select wording explicitly in the candidate view.
   **The authorized acceptance run stopped here. Its actual candidate and
   eligibility blockers are recorded above; no selection or approval was made.**
7. For a later user-authorized demonstration, Approve selected requires exact
   checklist choices, a reviewer and confirmation. Results/export keeps publication
   separate. Publication reruns existing safety checks and requires its own human
   confirmation; incomplete requirements are never made ready to finish a demo.
8. Export the complete bundle to a new destination. Published wording can be
   ready; unresolved and approved-unpublished items retain non-ready original
   wording. Inspect DOCX, reports and `c1/validated_requirements.json` together.
   Resume the session and verify recorded decisions and the untouched source.

## Verification scope and limitations

Focused phase checks completed before the final regression run:

| Check | Result |
| --- | --- |
| A: work queues and guided review, excluding the full publication journey | 15 passed, 1 deselected |
| B: evidence-first review, TUI clarification, human spans and quality questions | 38 passed |
| C: case focus, consistency review/policy/effective state, queues and guided review | 103 passed, 1 deselected |
| D: batch review, queues and guided review, excluding the full publication journey | 19 passed, 1 deselected |
| E: mixed-status results and source-ID export | 3 passed |
| Library queue journey and consolidated approval UI | 2 passed |
| Final evidence-first review including malformed-answer rejection | 12 passed |
| All-pairs navigation and explicit evidence confirmation regression | 1 passed |

The first broader run passed 15 tests including the original clarification,
selection, approval, publication, export and resume journey, then failed because
the consistency UI test expected an unrelated pair in the default priority view.
The test now opens all retained pairs; empty-list highlighting was also fixed.
The focused rerun passed. Counts above overlap and must not be summed.

The final regression command uses the package virtual environment, `-x -q
-p no:cacheprovider`, and a fresh `--basetemp` beneath the OS temporary directory:

Final result: **358 passed in 894.30 seconds (14m 54s)**. No tests failed or
were skipped in that final invocation. `git diff --check` passed. The temporary
base was `C:\Users\HP\AppData\Local\Temp\c1f-9b321284`.

```powershell
.\.venv\Scripts\python.exe -m pytest -x -q -p no:cacheprovider --basetemp <fresh-short-base> `
  tests/test_tui.py tests/test_tui_clarifications.py tests/test_guided_review.py `
  tests/test_work_queues.py tests/test_evidence_first_review.py tests/test_consistency_focus.py `
  tests/test_batch_review.py tests/test_library_review_flow.py tests/test_results_flow.py `
  tests/test_candidate_recovery.py tests/test_candidate_receipt_persistence.py `
  tests/test_authenticated_candidate_eligibility.py tests/test_candidate_validation.py `
  tests/test_clarification_proposals.py tests/test_human_span_candidates.py `
  tests/test_review_quality_questions.py tests/test_consistency_review.py `
  tests/test_policy_consistency.py tests/test_effective_consistency.py `
  tests/test_refined_export_source_ids.py tests/test_bdd_readiness.py
git diff --check
```

Changed implementation files under `src/c1_requirement_quality/`:
`tui.py`, `tui.tcss`, `demo_workflow.py`, `validation_lifecycle.py`,
`consistency_review.py`, `refined_export.py`.

Changed existing tests: `test_tui.py`, `test_tui_clarifications.py`,
`test_guided_review.py`. Added tests: `test_work_queues.py`,
`test_evidence_first_review.py`, `test_consistency_focus.py`,
`test_batch_review.py`, `test_library_review_flow.py`, `test_results_flow.py`.
Documentation changes: this file and `selectable-cli.md`.

Automated tests may inject synthetic local test models. They are not evidence of
a successful real-model run. Mixed-status DOCX and unchanged C2 copy behavior are
tested using such fixtures; real-model export from the Library retry session is
not verified and was not attempted in this approval-free run. Published multi-generation ancestry remains governed by the existing
implementation; the full slow ancestry suite has not been rerun for this change.

Retained mixed-status export from the final **automated synthetic-model test**:
`C:\Users\HP\AppData\Local\Temp\c1f-9b321284\test_mixed_published_and_unres0\mixed-export`.
It contains `refined_srs.docx`, reports and `c1/validated_requirements.json`.
The test verifies one ready and one non-ready requirement, unchanged unresolved
wording, valid C2 schema, resumed state and unchanged synthetic source bytes.

Related case prioritization does not clear low-similarity or unassessed pairs.
Confirmed contradictions retain their existing sticky policy. Source grounding
does not guarantee semantic equivalence. There is no new privacy masking, Qwen
fallback, measured downstream C2 effectiveness or benchmark for a hundred real
requirements. Native desktop dialogs still need a manual desktop check.
