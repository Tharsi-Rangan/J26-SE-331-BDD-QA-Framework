import React from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import { render } from 'ink-testing-library';
import {
  cpSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { App, TABS, bar } from '../src/app.js';
import { parseArgs, resolveRunDir } from '../src/args.js';
import { DEMO_STEPS, GOLDEN_RUN, createDemoRun } from '../src/demo.js';
import {
  EVENTS_FILE,
  costByStage,
  parseEventLine,
  parseEvents,
  stageStatus,
} from '../src/events.js';
import { loadRun, snippet, sourceLine } from '../src/runFolder.js';
import { badges, metrics, mutationView, requirementsView, testsView } from '../src/views.js';

const tick = (ms = 40) => new Promise((r) => setTimeout(r, ms));
const ev = (o: object) => JSON.stringify({ ts: '2026-12-13T10:00:00Z', ...o });
const DOWN = '\u001B[B';
const RIGHT = '\u001B[C';
const ESC = '\u001B';
const ENTER = '\r';

/** A copy of the golden run plus a C3 pilot result, as `c3 pilot` writes it. */
function goldenWithPilot(): string {
  const dir = mkdtempSync(join(tmpdir(), 'tui-pilot-'));
  cpSync(GOLDEN_RUN, dir, { recursive: true });
  mkdirSync(join(dir, 'c3/work'), { recursive: true });
  writeFileSync(
    join(dir, 'c3/work/pilot_results.json'),
    JSON.stringify({
      summary: {
        label: 'Example',
        bugs_detected_tests: 1,
        false_alarm_tests: 0,
        no_signal_tests: 6,
      },
      tests: [
        {
          test_id: 'TST-EX-001-02-01',
          scenario_id: 'SCN-EX-001-02',
          buggy: 'assertion_failed',
          fixed: 'passed',
          outcome: 'bug_detected',
          buggy_message: 'expected ValidationError',
        },
        {
          test_id: 'TST-EX-001-01-01',
          scenario_id: 'SCN-EX-001-01',
          buggy: 'passed',
          fixed: 'passed',
          outcome: 'no_signal',
        },
      ],
      stubs: [],
    }),
  );
  return dir;
}

describe('events.ndjson', () => {
  it('parses valid lines and skips empty, broken and unknown ones', () => {
    const text = [
      ev({ stage: 'C1', type: 'start', msg: 'go' }),
      '',
      '{not json',
      ev({ stage: 'C9', type: 'start', msg: 'bad stage' }),
      ev({ stage: 'C2', type: 'shout', msg: 'bad type' }),
      ev({ stage: 'C2', type: 'progress', msg: 'half', pct: 50, cost_usd: 0.01, tokens: 100 }),
    ].join('\n');
    const events = parseEvents(text);
    expect(events.map((e) => e.msg)).toEqual(['go', 'half']);
    expect(events[1]).toMatchObject({ pct: 50, cost_usd: 0.01, tokens: 100 });
  });

  it('drops out-of-range numbers instead of failing', () => {
    const e = parseEventLine(
      ev({ stage: 'C3', type: 'progress', msg: 'x', pct: 140, cost_usd: -1 }),
    );
    expect(e!.pct).toBeUndefined();
    expect(e!.cost_usd).toBeUndefined();
  });

  it('works out each stage state from its events', () => {
    const events = parseEvents(
      [
        ev({ stage: 'C1', type: 'start', msg: 'a' }),
        ev({ stage: 'C1', type: 'done', msg: 'b' }),
        ev({ stage: 'C2', type: 'progress', msg: 'c', pct: 40 }),
        ev({ stage: 'C3', type: 'start', msg: 'd' }),
        ev({ stage: 'C3', type: 'error', msg: 'e' }),
      ].join('\n'),
    );
    const s = Object.fromEntries(stageStatus(events).map((x) => [x.stage, x]));
    expect(s.C1).toMatchObject({ state: 'done', pct: 100, last: 'b' });
    expect(s.C2).toMatchObject({ state: 'running', pct: 40 });
    expect(s.C3!.state).toBe('failed');
    expect(s.C4!.state).toBe('waiting');
  });

  it('sums model cost per stage', () => {
    const rows = costByStage(
      parseEvents(
        [
          ev({ stage: 'C1', type: 'info', msg: 'a', cost_usd: 0.01, tokens: 100 }),
          ev({ stage: 'C1', type: 'info', msg: 'b', cost_usd: 0.02, tokens: 50 }),
          ev({ stage: 'C3', type: 'info', msg: 'no cost' }),
        ].join('\n'),
      ),
    );
    expect(rows).toHaveLength(1);
    expect(rows[0]).toMatchObject({ stage: 'C1', steps: 2, tokens: 150 });
    expect(rows[0]!.cost_usd).toBeCloseTo(0.03);
  });
});

describe('run folder', () => {
  it('reads every contract file of the golden run, with the details the panels need', () => {
    const run = loadRun(GOLDEN_RUN);
    expect(run.runId).toBe('RUN-FIXTURE-EX-1');
    const req = run.requirements.ok ? run.requirements.data[0]! : undefined;
    expect(req).toMatchObject({ id: 'REQ-EX-001', grounding: 'supported', decision: 'approved' });
    expect(req!.evidence[0]!.text).toContain('between 18 and 65');
    expect(req!.candidates[0]!.selected).toBe(true);
    const sc = run.scenarios.ok ? run.scenarios.data[1]! : undefined;
    expect(sc!.constraints[0]).toBe('age: [18 .. 65] years');
    expect(sc!.boundaries[0]).toBe('17 (below_min) → reject');
    expect(run.tests.ok && run.tests.data.tests.length).toBe(7);
    expect(run.mocks.ok && run.mocks.data[0]).toMatchObject({ rule: 'R-03', decision: 'mock' });
    const m = run.mutation.ok ? run.mutation.data : undefined;
    expect(m!.killed).toBe(13);
    expect(m!.survivors[0]).toMatchObject({ id: '12', line: 8, gapType: 'weak_assertion' });
    expect(m!.recommendations[0]!.routeTo).toBe('C3');
    expect(run.pilot.ok).toBe(false);
  });

  it('reports missing and broken files instead of throwing', () => {
    const dir = mkdtempSync(join(tmpdir(), 'tui-test-'));
    mkdirSync(join(dir, 'c1'));
    writeFileSync(join(dir, 'c1/validated_requirements.json'), '{');
    const run = loadRun(dir);
    expect(run.runId).toBe('no run id yet');
    expect(run.requirements).toEqual({
      ok: false,
      file: 'c1/validated_requirements.json',
      problem: 'not valid JSON',
    });
    expect(run.scenarios).toMatchObject({ ok: false, problem: 'not written yet' });
  });

  it('shows the code of a test and a line of the source', () => {
    const code = snippet(GOLDEN_RUN, 'c3/runnable_tests/REQ-EX-001.test.js', 'TST-EX-001-02-01');
    expect(code[1]).toContain('test.each');
    expect(code.join('\n')).toContain('toThrow(ValidationError)');
    expect(sourceLine(GOLDEN_RUN, 'subject-src/src/registration.js', 8)).toContain(
      'age out of range',
    );
    expect(snippet(GOLDEN_RUN, 'missing.js', 'x')).toEqual([]);
  });

  it('reads C3 pilot results (bug detected / false alarm / no signal)', () => {
    const run = loadRun(goldenWithPilot());
    expect(run.pilot.ok && run.pilot.data).toMatchObject({
      bugsDetected: 1,
      falseAlarms: 0,
      noSignal: 6,
    });
  });
});

describe('views', () => {
  it('header numbers and tab badges come from the files', () => {
    const run = loadRun(goldenWithPilot());
    const m = Object.fromEntries(metrics(run, []).map((x) => [x.label, x.value]));
    expect(m).toMatchObject({
      requirement: '1',
      'scenarios verified': '2/2',
      tests: '7',
      mutation: '92.9%',
      'bug found': '1',
      'false alarms': '0',
    });
    const b = badges(run, []);
    expect(b.Mutation).toEqual({ text: '92.9%', warn: false });
    expect(b.Loop!.text).toBe('1');
  });

  it('each list item opens a "why" panel', () => {
    const run = loadRun(goldenWithPilot());
    const flat = (lines: { t: string }[][]) =>
      lines.map((l) => l.map((g) => g.t).join('')).join('\n');
    expect(flat(requirementsView(run).items[0]!.detail())).toContain(
      'Members must be between 18 and 65',
    );
    const testPanel = flat(
      testsView(run)
        .items.find((i) => i.title === 'TST-EX-001-02-01')!
        .detail(),
    );
    expect(testPanel).toContain('BUG DETECTED');
    expect(testPanel).toContain('toThrow(ValidationError)');
    const mutant = flat(mutationView(run).items[0]!.detail());
    expect(mutant).toContain("throw new ValidationError('age out of range')");
    expect(mutant).toContain('emptying the message is not detected');
    expect(mutant).toContain('Loop sends this to C3');
  });
});

describe('mutation tab source', () => {
  it('reads c4/sources when the subject is not in the run folder', () => {
    const dir = mkdtempSync(join(tmpdir(), 'tui-src-'));
    cpSync(GOLDEN_RUN, dir, { recursive: true });
    const rel = 'subject-src/src/registration.js';
    mkdirSync(join(dir, 'c4/sources/subject-src/src'), { recursive: true });
    cpSync(join(dir, rel), join(dir, 'c4/sources', rel));
    rmSync(join(dir, 'subject-src'), { recursive: true, force: true });
    const mutant = mutationView(loadRun(dir))
      .items[0]!.detail()
      .map((l) => l.map((g) => g.t).join(''))
      .join('\n');
    expect(mutant).toContain("throw new ValidationError('age out of range')");
    rmSync(dir, { recursive: true, force: true });
  });
});

describe('args', () => {
  it('reads --run and --demo, rejects unknown options', () => {
    expect(parseArgs(['--run', 'runs/RUN-1'])).toMatchObject({ runDir: 'runs/RUN-1', demo: false });
    expect(parseArgs(['--demo']).demo).toBe(true);
    expect(() => parseArgs(['--run'])).toThrow(/needs a folder/);
    expect(() => parseArgs(['--fast'])).toThrow(/unknown option/);
  });

  it('resolves a relative run folder from where the command was typed (pnpm INIT_CWD)', () => {
    const root = join(tmpdir(), 'repo');
    const pkg = join(root, 'packages', 'tui');
    expect(resolveRunDir(join('runs', 'RUN-1'), { INIT_CWD: root }, pkg)).toBe(
      join(root, 'runs', 'RUN-1'),
    );
    expect(resolveRunDir(join('runs', 'RUN-1'), {}, pkg)).toBe(join(pkg, 'runs', 'RUN-1'));
    const abs = join(tmpdir(), 'elsewhere');
    expect(resolveRunDir(abs, { INIT_CWD: root }, pkg)).toBe(abs);
  });
});

describe('demo run', () => {
  it('writes every step and copies the stage files as it goes', async () => {
    const demo = createDemoRun();
    expect(existsSync(join(demo.runDir, 'c1/validated_requirements.json'))).toBe(false);
    await new Promise<void>((done) => demo.start(1, done));
    const events = parseEvents(readFileSync(join(demo.runDir, EVENTS_FILE), 'utf8'));
    expect(events).toHaveLength(DEMO_STEPS.length);
    expect(stageStatus(events).every((s) => s.state === 'done')).toBe(true);
    for (const f of [
      'c1/validated_requirements.json',
      'c2/scenario_metadata.json',
      'c3/test_manifest.json',
      'c4/adequacy_report.json',
    ]) {
      expect(existsSync(join(demo.runDir, f))).toBe(true);
    }
  });
});

describe('App', () => {
  let cleanup: (() => void) | undefined;
  afterEach(() => cleanup?.());

  async function start(runDir: string) {
    const r = render(<App runDir={runDir} pollMs={60_000} />);
    cleanup = r.unmount;
    await tick(); // let the app attach its key listener
    return r;
  }

  it('shows the header numbers, the 8 tabs with badges, and the Run tab first', async () => {
    const { lastFrame } = await start(GOLDEN_RUN);
    const frame = lastFrame()!;
    TABS.forEach((t, i) => expect(frame).toContain(`${i + 1} ${t}`));
    expect(frame).toContain('RUN-FIXTURE-EX-1');
    expect(frame).toContain('92.9% mutation');
    expect(frame).toContain('2/2 scenarios verified');
    expect(frame).toContain('No event log in this folder');
  });

  it('switches tabs with number and arrow keys', async () => {
    const { lastFrame, stdin } = await start(GOLDEN_RUN);
    stdin.write('2');
    await tick();
    expect(lastFrame()).toContain('REQ-EX-001');
    stdin.write(RIGHT);
    await tick();
    expect(lastFrame()).toContain('SCN-EX-001-02');
    stdin.write('6');
    await tick();
    expect(lastFrame()).toContain('weak or missing test → generate the test');
  });

  it('Enter opens the "why" panel, ↓ scrolls it, Esc goes back to the list', async () => {
    const { lastFrame, stdin } = await start(GOLDEN_RUN);
    stdin.write('4');
    await tick();
    stdin.write(DOWN);
    await tick();
    expect(lastFrame()).toContain('› TST-EX-001-02-01');
    stdin.write(ENTER);
    await tick();
    expect(lastFrame()).toContain('TST-EX-001-02-01: why this test looks like this');
    expect(lastFrame()).toContain('test.each');
    stdin.write(ESC);
    await tick();
    expect(lastFrame()).toContain('› TST-EX-001-02-01');
    expect(lastFrame()).not.toContain('why this test looks like this');
  });

  it('shows a mutant and the exact code change', async () => {
    const { lastFrame, stdin } = await start(GOLDEN_RUN);
    stdin.write('5');
    await tick();
    expect(lastFrame()).toContain('Surviving mutants (1)');
    expect(lastFrame()).toContain('Recommendations 1');
    expect(lastFrame()).toMatch(/#12 .*weak assertion\s+→ C3/);
    stdin.write(ENTER);
    await tick();
    expect(lastFrame()).toContain('Mutant #12: why no test caught it');
    expect(lastFrame()).toContain("- throw new ValidationError('age out of range');");
  });

  it('? opens the help screen and Esc closes it', async () => {
    const { lastFrame, stdin } = await start(GOLDEN_RUN);
    stdin.write('?');
    await tick();
    expect(lastFrame()).toContain('open the "why" panel for the selected row');
    stdin.write(ESC);
    await tick();
    expect(lastFrame()).not.toContain('open the "why" panel');
  });

  it('shows pilot outcomes on the Tests tab', async () => {
    const { lastFrame, stdin } = await start(goldenWithPilot());
    expect(lastFrame()).toContain('1 bug found');
    stdin.write('4');
    await tick();
    expect(lastFrame()).toContain('1 bug detected');
    expect(lastFrame()).toContain('0 false alarms');
    expect(lastFrame()).toContain('bug detected');
  });

  it('says which file it is waiting for when a stage has not run', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'tui-empty-'));
    const { lastFrame, stdin } = await start(dir);
    expect(lastFrame()).toContain('no results yet');
    stdin.write('3');
    await tick();
    expect(lastFrame()).toContain('Waiting for C2: c2/scenario_metadata.json is not written yet');
    stdin.write('7');
    await tick();
    expect(lastFrame()).toContain('No cost data yet');
  });

  it('shows live events and stage progress from events.ndjson', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'tui-live-'));
    writeFileSync(
      join(dir, EVENTS_FILE),
      [
        ev({ stage: 'C1', type: 'done', msg: 'refined 6 stories' }),
        ev({ stage: 'C2', type: 'progress', pct: 50, msg: 'writing scenarios' }),
      ].join('\n'),
    );
    const { lastFrame } = await start(dir);
    expect(lastFrame()).toContain('refined 6 stories');
    expect(lastFrame()).toContain('writing scenarios');
    expect(lastFrame()).toContain(bar(50));
    expect(lastFrame()).toContain('running');
  });

  it('never draws more rows than the terminal has', async () => {
    const dir = mkdtempSync(join(tmpdir(), 'tui-rows-'));
    const many = Array.from({ length: 60 }, (_, i) =>
      ev({ stage: 'C3', type: 'info', msg: `event number ${i}` }),
    );
    writeFileSync(join(dir, EVENTS_FILE), many.join('\n'));
    const { lastFrame } = await start(dir);
    const lines = lastFrame()!.split('\n');
    // ink-testing-library reports no terminal size, so the app falls back to 30 rows
    expect(lines.length).toBeLessThanOrEqual(30);
    expect(lines.join('\n')).toContain('event number 59');
    expect(lines.join('\n')).not.toContain('event number 30');
  });
});

describe('bar', () => {
  it('fills by percent and clamps', () => {
    expect(bar(0, 10)).toBe('░'.repeat(10));
    expect(bar(50, 10)).toBe('█'.repeat(5) + '░'.repeat(5));
    expect(bar(150, 10)).toBe('█'.repeat(10));
  });
});

describe('polish', () => {
  it('applies a mutant to its source line', async () => {
    const { mutatedLine } = await import('../src/runFolder.js');
    const src = "    throw new ValidationError('age out of range');";
    expect(
      mutatedLine(src, { line: 8, column: 31, endLine: 8, endColumn: 49, replacement: '""' }),
    ).toBe('    throw new ValidationError("");');
    expect(
      mutatedLine(src, { line: 8, column: 31, endLine: 9, endColumn: 2, replacement: 'x' }),
    ).toBeUndefined();
  });

  it('previews the selected row under the list when there is room', async () => {
    const r = render(<App runDir={GOLDEN_RUN} pollMs={60_000} initialTab="Requirements" />);
    await tick();
    const frame = r.lastFrame()!;
    r.unmount();
    expect(frame).toContain('preview · Enter to open');
    expect(frame).toContain('Original');
  });

  it('says "results loaded" for a finished run folder without an event log', async () => {
    const r = render(<App runDir={GOLDEN_RUN} pollMs={60_000} />);
    await tick();
    const frame = r.lastFrame()!;
    r.unmount();
    expect(frame).toContain('results loaded');
  });
});

describe('tab owners', () => {
  it('a tab can draw itself with its own Ink components (TabView.element)', async () => {
    const { Text } = await import('ink');
    const { TabBodyForTest } = await import('../src/app.js');
    const r = render(
      <TabBodyForTest
        view={{ head: [], items: [], element: <Text>my own tab UI</Text> }}
        selected={0}
        maxRows={10}
      />,
    );
    await tick();
    const frame = r.lastFrame()!;
    r.unmount();
    expect(frame).toContain('my own tab UI');
  });

  it('every tab has its own file with its owner written at the top', () => {
    const owners: Record<string, string> = {
      run: 'Tharsiga',
      requirements: 'Jathusan',
      scenarios: 'Shanchika',
      tests: 'Tharsiga',
      mutation: 'Shajana',
      loop: 'Tharsiga',
      cost: 'Tharsiga',
      settings: 'Tharsiga',
    };
    for (const [tab, owner] of Object.entries(owners)) {
      const first = readFileSync(join(__dirname, '..', 'src', 'tabs', `${tab}.ts`), 'utf8').split(
        '\n',
      )[0]!;
      expect(first).toContain(owner);
    }
  });
});

describe('jump keys and the pilot banner', () => {
  it('G jumps to the last row and g back to the first', async () => {
    const r = render(<App runDir={GOLDEN_RUN} pollMs={60_000} initialTab="Tests" />);
    await tick();
    r.stdin.write('G');
    await tick();
    expect(r.lastFrame()).toContain('› TST-EX-001-02-06');
    r.stdin.write('g');
    await tick();
    expect(r.lastFrame()).toContain('› TST-EX-001-01-01');
    r.unmount();
  });

  it('the test panel starts with the pilot result', async () => {
    const run = loadRun(goldenWithPilot());
    const panel = testsView(run)
      .items.find((i) => i.title === 'TST-EX-001-02-01')!
      .detail();
    const third = panel[2]!.map((g) => g.t).join('');
    expect(third).toContain('BUG DETECTED');
    expect(third).toContain('buggy version: assertion_failed · fixed version: passed');
  });
});
