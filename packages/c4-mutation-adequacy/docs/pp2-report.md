# C4 PP2 work report

Owner: Shajana G. (IT23164208). Date: 21 Dec 2026.
PRs: #42 (preflight), #43 (`c4/feat/pp2-loop`), and `c4/feat/events-eval` (SH-25, C4-18, C4-19).
Task IDs are from the PP2 MS Planner plan (to 1 Jan).

## Status of the C4 tasks

| ID | Task | Status |
|---|---|---|
| C4-14 | Open and merge the preflight PR | **Done, waiting for merge.** PR #42 is open. CI passes. |
| C4-15 | Every survivor has a gap type and a route | **Done.** Express-5: 31 survivors with no route before, 0 after. |
| C4-16 | Run C4 on C3's real BugsJS output (3 runs) | **Blocked.** C3 needs a model to write runnable tests. Waiting for C3 run folders. |
| C4-17 | Mutation tab and Loop routing text | **Done for the "done when" rule.** Score, survivors with code change, gap and route. |
| C4-18 | Second round, no regressions, Wilcoxon | **Done.** `c4 compare` checks the mutant set, regressions and a Wilcoxon test. Express-5: 0 regressions. |
| SH-25 | C4 progress lines in `events.ndjson` | **Done.** The TUI Run tab shows C4 from start to done. |
| C4-19 | Baselines, trace/gap accuracy with 2nd annotator | **Done for Express-5.** Baselines compared. The 2nd-annotator question is still open. |

## C4-15: every survivor has a gap type and a route

Details: `docs/c4-15-routes.md`, `docs/pp2-gap-rules.md`.

**Routes.** C4 skipped survivors that no test runs when the subject had more than 1 requirement.
Now C4 links them to the requirement of the nearest tested code and routes them to C1.
C1 adds the code to that requirement or marks it out of scope.

| Express-5 | Before | After |
|---|---|---|
| Survivors with a gap but no route | 31 of 58 | **0** |
| Linked requirement correct (7 survivors with a labelled requirement) | - | 7 of 7 |
| Survivors labelled "no requirement" (C1 marks them out of scope) | - | 24 |

**Gap types.** 2 new rules follow the annotation guideline:

| Rule | When | Gap type |
|---|---|---|
| Existence check | A test only checks that a value exists (`toBeDefined()`) | `weak_assertion` |
| Condition literal | A literal change on an `if (...)` or `case` line | `untested_branch` |

| Express-5 | Before | After |
|---|---|---|
| Gap type correct | 44 / 58 (0.759) | **54 / 58 (0.931)** |

Limit: the rules were made from the same 58 labels. So 0.931 is not a result on unseen data.

## C4-17: Mutation tab

- Each survivor row shows its route, for example `→ C1`. The top shows the recommendations per route.
- The detail panel shows the code change also for a subject outside the run folder. `c4 run` writes `c4/sources/`.
- The Loop tab route text now matches C4 routing. Tharsiga owns `loop.ts` and must approve it.

## C4-18: `c4 compare`

`pnpm c4 compare --before <run> --after <run> --out <run>` writes `c4/loop_comparison.json` and `.md`.
Details: `docs/pp2-loop-compare.md`.

| Express-5, parameter-loop recommendation applied | Before | After | Change |
|---|---|---|---|
| Mutation score | 0.5766 | 0.6569 | +0.0803 |
| Survived | 29 | 19 | -10 |
| REQ-EXPRESS-002 | 0.6071 | 0.9655 | +0.3584 |

The recommendation fixed 10 of its 11 mutants. The re-run has no new survivors.

## SH-25: progress lines for the Run tab

`c4 run` appends lines to `events.ndjson`: start, preflight, StrykerJS, traces, done, or error.
On the golden example the TUI reads all 6 lines and shows C4 as done, 100%.

## C4-18: regressions and Wilcoxon test

Details: `docs/c4-18-loop-stats.md`.

| Express-5, second round | Result |
|---|---|
| Same mutants | Yes: 138 before, 138 after |
| Regressions | 0 of 79 killed mutants |
| Wilcoxon on 5 requirement scores | 1 changed, p = 1 |

p = 1 is correct for 1 changed pair. `scripts/loop-stats.ts` pools more runs when they exist.
Found and fixed: 2 mutants can start at the same place, so the mutant key now has the end too.

## C4-19: baselines

Details: `docs/c4-19-baselines.md`. Raw score is StrykerJS only. ACH-style is one "kill this mutant" task per survivor, always for C3.

| Method | Tasks | Requirement correct | Gap type correct | Route correct |
|---|---|---|---|---|
| Raw score | 58 | 0.448 | 0 | 0 |
| ACH-style | 58 | 0.448 | 0 | 0.298 |
| C4 | 15 | 0.845 | 0.931 | 0.842 |

The baselines get 0.448 only because they answer "none" and 26 labels are "none".

## C4-16: why it is blocked

`c3 run --no-model` on the Express-5 input wrote 12 stubs and 0 runnable tests ("no model configured").
C4 needs runnable tests. The next step is 3 run folders from the C3 BugsJS batch (C3-20).

## Tests and checks

- C4: 130 tests pass (28 new today). Type check passes.
- TUI: 31 tests pass (1 new, 2 updated). Type check passes.
- `validate.mjs` passes on the golden example and on the Express-5 reports.
- Prettier check passes on all changed files.

## Commits

| Commit | Subject |
|---|---|
| 8f0efe4 | feat(c4): write mutated source files to c4/sources [C4-17] |
| a9c9a30 | feat(tui): read c4/sources in the Mutation tab when the subject is outside the run folder [C4-17] |
| aa047f0 | feat(c4): classify existence-only checks and condition literals by the annotation guideline [C4-15] |
| f1feb24 | docs(c4): gap-type accuracy on Express-5 rises from 0.759 to 0.931 [C4-15] |
| 682e474 | feat(c4): add c4 compare to show which recommendations a re-run fixed [C4-18] |
| 4fea97a | docs(c4): loop comparison for REC-001 on Express-5 [C4-18] |
| b816d11 | docs(c4): PP2 work, c4 compare and how the orchestrator calls C4 [C4-18] |
| 2817392 | feat(c4): route survivors with no requirement link to C1 with the nearest requirement [C4-15] |
| 3911e5e | docs(c4): every Express-5 survivor now has a route [C4-15] |
| 4f35660 | docs(c4): the parameter-loop recommendation is REC-002 after C4-15 [C4-15] |
| 1d5a88e | feat(tui): show the route of each survivor and the recommendation count in the Mutation tab [C4-17] |
| 9a01652 | feat(tui): match the Loop tab route text to C4 routing [C4-17] |
| a5710e7 | feat(c4): write progress lines to events.ndjson for the TUI Run tab [SH-25] |
| 67f58c0 | feat(c4): add an exact Wilcoxon signed-rank test [C4-18] |
| 9a04f3e | feat(c4): c4 compare checks the mutant set, regressions and Wilcoxon [C4-18] |
| 22d2607 | feat(c4): add a script that pools loop comparisons into one test [C4-18] |
| 9ed9c10 | docs(c4): Express-5 second round has 0 regressions [C4-18] |
| 720def2 | feat(c4): compare C4 with raw-score and ACH-style baselines [C4-19] |
| f7ba33b | docs(c4): baseline results on Express-5 [C4-19] |

## Next

1. Merge #42, then #43, then the `c4/feat/events-eval` PR.
2. Get 3 C3 BugsJS run folders and run C4 on them (C4-16). Then re-run C4-18 and C4-19 on them.
3. Ask if 2 AI annotators count as the 2nd annotator (C4-19). If not, a teammate labels the blind packet.
