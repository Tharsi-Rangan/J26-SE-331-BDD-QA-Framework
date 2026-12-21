# C4-19: C4 against the raw-score and ACH-style baselines

## The baselines

C4 uses these 2 baselines. Each one removes a part of what C4 adds, so the table shows what that part gives:
the raw score has no trace and no diagnosis, and ACH-style has the mutants as targets but no requirement, no gap type and no routing.

| Method | What the developer gets |
|---|---|
| Raw score | StrykerJS only: one mutation score and a list of survivors. No requirement, no gap type, no route. |
| ACH-style | As in mutation-guided test generation (ACH, Meta): one "write a test that kills this mutant" task per survivor, always for test generation (C3). No requirement and no gap type. |
| C4 | Score per requirement, a trace and a gap type per survivor, and grouped recommendations routed to C1, C2 or C3. |

## How each field is scored

- Ground truth: `docs/annotation/express-5/ground-truth.json` (58 survivors).
- Requirement: the method's requirement equals the label. A method with no requirement answers `none`.
- Gap type: the method's gap type equals the label. The baselines give no gap type.
- Route: the true route comes from the label and the C4 routing rules (`truthRoute` in `src/baselines.ts`). The equivalent survivor has no route, so 57 survivors count.
- Tasks: survivors for the baselines, recommendations for C4.

```sh
npx tsx scripts/baselines.ts <out>/c4/adequacy_report.json docs/annotation/express-5/ground-truth.json
```

## Express-5 result

| Method | Tasks for the developer | Requirement correct | Gap type correct | Route correct | Score per requirement |
|---|---|---|---|---|---|
| Raw score (StrykerJS only) | 58 | 26 / 58 (0.448) | 0 / 58 (0.000) | 0 / 57 (0.000) | no |
| ACH-style (one kill task per mutant) | 58 | 26 / 58 (0.448) | 0 / 58 (0.000) | 17 / 57 (0.298) | no |
| C4 | 15 | 49 / 58 (0.845) | 54 / 58 (0.931) | 48 / 57 (0.842) | yes |

## Limits

- The baselines get 26 requirements right only because 26 labels are `none`, and they always answer `none`.
- The C4 gap rules (`docs/pp2-gap-rules.md`) were made from the same 58 labels. So the C4 gap and route numbers are not results on unseen data.
- The true route uses the C4 routing rules. So the route column checks the C4 diagnosis, not the rules themselves.
- This is 1 subject. C4-16 runs on more subjects are needed.

## Second annotator

The ground truth comes from 2 annotators who labelled on their own: Claude Haiku and Claude Sonnet.
A person (Shajana G.) decided where they did not agree (`docs/annotation/express-5/decisions.md`).

| Field | Agreement | Cohen kappa |
|---|---|---|
| `requirement_id` | 0.931 | 0.906 |
| `scenario_id` | 0.983 | 0.975 |
| `test_ids` | 0.983 | 0.974 |
| `gap_type` | 0.845 | 0.761 |

Open question for the team: can 2 AI models count as the "2nd annotator"?
If not, a teammate labels the same blind packet (`docs/annotation/express-5/packet.md`), and `scripts/annotation-agreement.mjs` gives the new kappa.
