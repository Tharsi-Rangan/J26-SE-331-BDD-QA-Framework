# C4-18: regressions and Wilcoxon test for the second round

## What `c4 compare` checks

| Check | How |
|---|---|
| Same mutants | Both runs must have the same mutants in `c4/raw/mutation.json`. A mutant is the same when file, start, end, mutator and replacement are the same. |
| Regressions | A mutant that is `Killed` or `Timeout` before and `Survived` or `NoCoverage` after. The rate is regressions / killed before. |
| Wilcoxon signed-rank | Paired requirement scores, before against after. Zero differences are dropped. Exact two-sided p for up to 25 changed pairs, else the normal approximation. |

`scripts/loop-stats.ts` pools the requirement pairs and regressions of several `loop_comparison.json` files into one test:

```sh
npx tsx scripts/loop-stats.ts <run A>/c4/loop_comparison.json <run B>/c4/loop_comparison.json ... --md loop-stats.md
```

## Express-5 result (parameter-loop recommendation applied)

| Check | Result |
|---|---|
| Same mutants | Yes: 138 before, 138 after |
| Regressions | 0 of 79 killed mutants |
| Mutation score | 0.5766 to 0.6569 (+0.0803) |
| Wilcoxon on 5 requirement scores | 1 changed, p = 1 (exact) |

p = 1 is correct here: 1 changed pair can never be significant.
The test needs more pairs: more subjects (C4-16) and more applied recommendations.

## Found while building this

Mutants 15 and 18 start at the same place on line 70, but end at different places.
The first key used only the start, so it mixed them up and showed 1 false regression and 137 mutants.
The key now has the end too. A unit test keeps this case.
