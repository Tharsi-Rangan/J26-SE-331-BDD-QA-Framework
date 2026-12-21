# C4-15: every survivor has a gap type and a route

## Problem

On Express-5, 31 of 58 survivors had a gap type but no recommendation.
All 31 were `missing_test`: no C3 test runs the code, so C4 had no requirement to target.
C4 skipped them when the subject had more than 1 requirement.

## Change

- `nearestRequirements` (`src/trace.ts`): for code that no test runs, take the requirement of the nearest tested code in the same file.
- `buildRecommendations` (`src/recommend.ts`): a survivor with no requirement link targets that requirement and goes to **C1**.
  The action is: "No requirement clearly covers `<lines>`. Add this behaviour to `<REQ>` or mark the code as out of scope."
- When the file has no tested code, C4 uses the first requirement of the subject. C1 still decides.
- Equivalent mutants get no gap and no recommendation, because they are not a test gap.

## Result

| Run | Survivors | With a gap but no route, before | After |
|---|---|---|---|
| Express-5 | 58 | 31 | **0** |
| Golden example | 1 | 0 | 0 |

Both reports pass `validate.mjs`. Express-5 now has 15 recommendations: 5 go to C1, with 31 mutants.

Check of the C1 targets against the ground truth (`docs/annotation/express-5/ground-truth.json`):

| Ground-truth requirement | Mutants | C4 target |
|---|---|---|
| A requirement | 7 | 7 correct |
| `none` (no requirement describes the code) | 24 | C1 is asked to mark the code out of scope |
