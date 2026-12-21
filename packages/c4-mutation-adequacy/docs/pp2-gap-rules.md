# PP2: gap classifier rules for weak checks and conditions

Subject: BugsJS Express-5, `lib/utils.js`. Trace signal: `coverage_only`.
Ground truth: `docs/annotation/express-5/ground-truth.json` (C4-08).

## Problem

C4-12 showed that the gap classifier mixed up `untested_branch` and `weak_assertion` (11 of 14 gap errors).
The classifier decided from the mutator only. It did not look at what the tests check.

## New rules

The rules follow the definitions in `docs/trace-annotation-guideline.md`.

| Rule | When | Gap type | Why |
|---|---|---|---|
| Existence check | A covering test only checks that a value exists (`toBeDefined()`, `not.toBeUndefined()`, `not.toBeNull()`). Not for a `throw` line. | `weak_assertion` | The test runs the code but does not check the value. This is the first thing to fix. |
| Condition literal | A literal or method change on an `if (...)` or `case` line | `untested_branch` | The change can only change which side of the condition runs. |

The existence rule comes before the `missing_boundary` and branch rules. The condition rule comes before the general `weak_assertion` rule.

## Result

| | Before | After |
|---|---|---|
| Gap type correct | 44 / 58 (0.759) | **54 / 58 (0.931)** |
| Requirement, scenario, tests | 0.845, 0.759, 0.983 | Same |
| Mutation score | 0.5766 | Same |
| Recommendations | 14 | 10 |

Full table: `docs/annotation/express-5/accuracy-coverage_only-pp2.md`.

There are fewer recommendations because the loop mutants (49, 51, 53, 57, 58, 60) now share one gap type, so C4 groups them.
The new REC-001 holds 11 loop mutants, routed to C3, with a predicted gain of +0.0803.
In C4-12, the test added for this loop gave a real gain of +0.0803 and also killed 11 mutants.
The two sets differ by one mutant each: 47 is only in REC-001, and 61 is only in the C4-12 run.

## Errors that remain

- 47 and 124: the test input does not reach the changed regex. `decisions.md` says that these fit no gap type well.
- 56: the guideline label is `untested_branch`, but the same test has a `toBeDefined()` check, so C4 gives `weak_assertion`.
- 3: the label is `equivalent`, but no test covers it, so C4 gives `missing_test`.

## Limit

The rules were made from the same 58 labels that measure them. So 0.931 is not a result on unseen data.
The next step is a second BugsJS subject with new blind labels.

Since C4-15, C1 recommendations rank first. The parameter-loop recommendation is now REC-002 (`docs/c4-15-routes.md`).
