# @j26/tui: the ReqLoop terminal app (skeleton)

Owner: Tharsiga R. (shared parts); each tab has its own owner, see [Your tab](#your-tab-what-you-may-change).
This is the screen of the whole pipeline: one terminal window with 8 tabs that show a
run folder while C1 → C2 → C3 → C4 → loop work on it.

The TUI only **reads** files. It never runs a stage, calls a model or changes a file. So it can be built
and used before the components are joined: each tab shows "waiting for …" until its file appears.

## Try it (no pipeline needed)

```
pnpm install
pnpm tui --demo
```

The demo plays a pretend run of the golden example (`packages/contracts/fixtures/golden/example-registration`):
every second one event is written, and each stage's files appear when that stage "finishes", so you can
watch the tabs fill up. Nothing is generated; the files are the golden fixture's.

Show a real run folder:

```
pnpm tui --run runs/RUN-20261213-0001
```

Keys: `1`-`8` or `←`/`→` switch tab · `↑`/`↓` select a row · `g`/`G` first/last row · `PgUp`/`PgDn` page ·
`Enter` open its "why" panel · `Esc` back · `?` help · `r` reload now · `q` quit. The folder is reloaded every second, so the screen follows a run.

What the screen shows:

- **Header**: run id and the key numbers (requirements, verified scenarios, tests, mutation score, bugs
  found / false alarms from the C3 pilot, model cost).
- **Tab badges**: counts and warnings, e.g. `Scenarios ⚠2` when 2 scenarios are not fully verified.
- **"Why" panels** (Enter), with a live preview under each list:
  - requirement: defects with the words that caused them, grounding evidence, candidate scores, checks,
    questions for the product owner
  - scenario: the Gherkin, ranges, equivalence partitions, boundary values, each verification layer
  - test: its code, assertion types, rule-based mock decisions, confidence signals, pilot outcome
  - surviving mutant: the source line before and after the change, C4's explanation, where the loop sends it
- **Run tab**: a spinner on running stages; a run folder without `events.ndjson` (e.g. an older C3 run)
  still shows which stages are done, from the files that are there.

Open a real C3 run (e.g. from `scripts/run-bugsjs.ps1`) to see real pilot results:

```
pnpm tui --run C:\J26-SE-331-BDD-QA-Framework\runs\bugsjs-eslint-22
```

## The tabs and the file each one reads

| Key | Tab | Reads | Owner of that file |
|---|---|---|---|
| 1 | Run | `events.ndjson` (stage progress + activity log) | every stage |
| 2 | Requirements | `c1/validated_requirements.json` | C1 |
| 3 | Scenarios | `c2/scenario_metadata.json` | C2 |
| 4 | Tests | `c3/test_manifest.json`, `c3/generation_confidence_report.json`, `c3/mock_decisions.json`, `c3/work/pilot_results.json` | C3 |
| 5 | Mutation | `c4/adequacy_report.json` | C4 |
| 6 | Loop | `c4/adequacy_report.json` (recommendations + `route_to`) and LOOP events | C4, loop |
| 7 | Cost | `cost_usd` / `tokens` in `events.ndjson` | every stage that calls a model |
| 8 | Settings | the run folder paths | - |

The JSON files are the existing contracts (`packages/contracts/schemas`), so no component has to change
for its tab to work.

## Your tab: what you may change

This TUI is a **skeleton**: the frame (header, tab bar, keys, reloading, full screen) is shared, and
each tab's content lives in its own file, owned by one person. Change your own file as much as you like.

| Tab | File | Owner |
|---|---|---|
| 1 Run | `src/tabs/run.ts` | Tharsiga |
| 2 Requirements | `src/tabs/requirements.ts` | Jathusan (C1) |
| 3 Scenarios | `src/tabs/scenarios.ts` | Shanchika (C2) |
| 4 Tests | `src/tabs/tests.ts` | Tharsiga (C3) |
| 5 Mutation | `src/tabs/mutation.ts` | Shajana (C4) |
| 6 Loop | `src/tabs/loop.ts` | Tharsiga, with Shajana for the C4 routing text |
| 7 Cost | `src/tabs/cost.ts` | Tharsiga |
| 8 Settings | `src/tabs/settings.ts` | Tharsiga |

In your tab file you may:

- change every line, colour, row and "why" panel (helpers: `s`, `kv`, `heading`, `bar`, ... in `src/ui.ts`);
- add new rows or panels from **your own** component's output files;
- use your own Ink UI elements: return `element: <Box>…</Box>` in your `TabView` and it replaces the
  standard list (see `TabView` in `src/ui.ts`); keep it within the body's height;
- add tests for your tab to `test/` (one file per tab is best, e.g. `test/scenarios-tab.test.tsx`).

Please ask Tharsiga first before changing the shared files: `src/app.tsx`, `src/ui.ts`, `src/views.ts`,
`src/runFolder.ts`, `src/events.ts`, `src/cli.tsx`. If your tab needs a new field read from your JSON file,
add it in `runFolder.ts` in a small separate PR, or ask.

Check before a PR: `pnpm --filter @j26/tui typecheck` and `pnpm --filter @j26/tui test`, then look at it with
`pnpm tui --demo`.

## events.ndjson: what each stage should append

One JSON object per line, appended to `<run folder>/events.ndjson`:

```
{"ts":"2026-12-13T10:21:04Z","stage":"C1","type":"start","msg":"reading the SRS: 6 requirements"}
{"ts":"2026-12-13T10:21:30Z","stage":"C1","type":"progress","pct":60,"msg":"PAY-12: asked the PO for a time limit","tokens":820,"cost_usd":0.0004}
{"ts":"2026-12-13T10:22:01Z","stage":"C1","type":"done","msg":"4 refined, 2 waiting for the PO"}
```

| Field | Values |
|---|---|
| `ts` | ISO time |
| `stage` | `C1` `C2` `C3` `C4` `LOOP` `PIPELINE` |
| `type` | `start` `progress` `done` `info` `warn` `error` |
| `msg` | one short line in plain English |
| `pct` | optional, 0-100: progress of the stage |
| `tokens`, `cost_usd` | optional: model cost of this step (feeds the Cost tab) |

A line that is not valid is skipped, never a crash. Stage state on the Run tab: no event = waiting,
`start`/`progress` = running, `done` = done, `error` = failed. (Python: `json.dumps(event)` + `"\n"`,
opened in append mode.)

## Next steps (after the skeleton)

- Each component appends its events to `events.ndjson` (a few lines each).
- The orchestrator runs C1 → C4 in one command and writes the `PIPELINE` events.
- Loop tab: rounds and stop rules once the loop exists; Settings: model, budget and Jira.
