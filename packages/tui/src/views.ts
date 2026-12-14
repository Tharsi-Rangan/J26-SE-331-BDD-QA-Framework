// What each tab shows, as plain lines (no drawing here, so it is easy to test).
// A tab = some heading lines + a list of items; each item opens a "why" panel with Enter.
import { join } from 'node:path';
import { costByStage, stageStatus, STAGES, type RunEvent, type StageStatus } from './events.js';
import {
  mutatedLine,
  pct,
  snippet,
  sourceLine,
  FILES,
  type Loaded,
  type RunSummary,
  type Test,
} from './runFolder.js';

export interface Seg {
  t: string;
  color?: string;
  bold?: boolean;
  dim?: boolean;
  bg?: string;
}
export type Line = Seg[];
export interface Item {
  row: Line;
  title: string;
  detail: () => Line[];
}
export interface TabView {
  head: Line[];
  items: Item[];
  /** Lines shown under the items, newest last; cut from the top when they do not fit (the Run log). */
  tail?: Line[];
}

export const ACCENT = 'cyan';
const s = (t: string, style: Omit<Seg, 't'> = {}): Seg => ({ t, ...style });
const plain = (t: string): Line => [s(t)];
const dim = (t: string): Line => [s(t, { dim: true })];
const gap: Line = [s('')];
const heading = (t: string): Line => [s(t, { bold: true, color: ACCENT })];
const pad = (t: string, n: number) => (t.length >= n ? t + ' ' : t + ' '.repeat(n - t.length));
const kv = (k: string, v: string, color?: string): Line => [
  s(pad(k, 16), { dim: true }),
  s(v, { color }),
];

export function bar(percent: number, width = 20): string {
  const filled = Math.max(0, Math.min(width, Math.round((percent / 100) * width)));
  return '█'.repeat(filled) + '░'.repeat(width - filled);
}

const passColor = (v: string) =>
  v === 'pass' || v === 'passed' || v === 'true'
    ? 'green'
    : v === 'skipped' || v === '-'
      ? 'yellow'
      : 'red';
const OUTCOME_COLOR: Record<string, string> = {
  bug_detected: 'green',
  false_alarm: 'red',
  no_signal: 'gray',
};

function waiting(l: Loaded<unknown>, who: string): Line[] {
  return l.ok ? [] : [[s(`Waiting for ${who}: ${l.file} is ${l.problem}.`, { color: 'yellow' })]];
}

// ---------------------------------------------------------------- Run

export const SPINNER = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏'];
const STATE_COLOR = { waiting: 'gray', running: 'yellow', done: 'green', failed: 'red' } as const;

/** Stage states from the events; with no event log, from which stage files are in the folder. */
export function stages(
  run: RunSummary,
  events: RunEvent[],
): { list: StageStatus[]; fromFiles: boolean } {
  if (events.length) return { list: stageStatus(events), fromFiles: false };
  const done = {
    C1: run.requirements.ok,
    C2: run.scenarios.ok,
    C3: run.tests.ok,
    C4: run.mutation.ok,
    LOOP: false,
  };
  return {
    fromFiles: true,
    list: STAGES.map((stage) => ({
      stage,
      state: done[stage] ? 'done' : 'waiting',
      pct: done[stage] ? 100 : 0,
      last: done[stage] ? 'output file found' : undefined,
    })),
  };
}

export function runView(run: RunSummary, events: RunEvent[], frame: number): TabView {
  const st = stages(run, events);
  const head: Line[] = [dim('Pipeline')];
  for (const x of st.list) {
    const icon =
      x.state === 'running'
        ? SPINNER[frame % SPINNER.length]!
        : x.state === 'done'
          ? '✓'
          : x.state === 'failed'
            ? '✗'
            : '·';
    head.push([
      s(`${icon} `, { color: STATE_COLOR[x.state] }),
      s(pad(x.stage, 5), { bold: true }),
      s(bar(x.pct) + ' ', { color: STATE_COLOR[x.state] }),
      s(pad(x.state, 8), { color: STATE_COLOR[x.state] }),
      s(x.last ?? '', { dim: true }),
    ]);
  }
  head.push(gap);
  if (st.fromFiles) {
    head.push([
      s('No event log in this folder: stages are worked out from the files that are there.', {
        color: 'yellow',
      }),
    ]);
    return { head, items: [] };
  }
  head.push(dim(`Activity log (${events.length} events)`));
  const tail = events.map((e) => [
    s(pad(e.ts.slice(11, 19), 10), { dim: true }),
    s(pad(e.stage, 10), { color: ACCENT }),
    s(e.msg, {
      color:
        e.type === 'warn'
          ? 'yellow'
          : e.type === 'error'
            ? 'red'
            : e.type === 'done'
              ? 'green'
              : undefined,
    }),
  ]);
  return { head, items: [], tail };
}

// ---------------------------------------------------------------- Requirements

export function requirementsView(run: RunSummary): TabView {
  const r = run.requirements;
  if (!r.ok) return { head: waiting(r, 'C1'), items: [] };
  return {
    head: [dim(`${r.data.length} requirement(s) from C1 · Enter: why it was refined`)],
    items: r.data.map((q) => ({
      title: q.id,
      row: [
        s(pad(q.id, 14), { color: ACCENT, bold: true }),
        s(pad(q.defects.map((d) => d.type).join(', ') || 'no defects', 22), {
          color: q.defects.length ? 'yellow' : 'green',
        }),
        s(pad(q.validation, 9), { color: passColor(q.validation) }),
        s(q.final, { dim: true }),
      ],
      detail: () => {
        const out: Line[] = [heading(`${q.id}: what C1 did and why`), gap];
        out.push(kv('Original', q.original, 'gray'), kv('Refined', q.final), gap);
        out.push(heading('Defects found'));
        if (!q.defects.length) out.push(dim('  none'));
        for (const d of q.defects) {
          out.push([
            s(`  ${d.type}`, { color: 'yellow', bold: true }),
            s(d.span ? `  "${d.span}"` : ''),
            s(d.confidence !== undefined ? `  (${d.confidence.toFixed(2)})` : '', { dim: true }),
          ]);
          if (d.explanation) out.push(dim(`    ${d.explanation}`));
        }
        out.push(gap, heading('Evidence (grounding: ' + q.grounding + ')'));
        if (!q.evidence.length) out.push(dim('  no evidence recorded'));
        for (const e of q.evidence) {
          out.push([
            s(`  ${e.section}`, { color: ACCENT }),
            s(e.similarity !== undefined ? `  similarity ${e.similarity.toFixed(2)}` : '', {
              dim: true,
            }),
          ]);
          out.push(plain(`    "${e.text}"`));
        }
        if (q.candidates.length) {
          out.push(gap, heading('Candidates'));
          for (const c of q.candidates) {
            const scores = Object.entries(c.scores)
              .map(([k, v]) => `${k} ${v.toFixed(2)}`)
              .join(' · ');
            out.push([
              s(c.selected ? '  ● ' : '  ○ ', { color: c.selected ? 'green' : 'gray' }),
              s(c.id, { bold: true }),
              s(`  ${scores}`, { dim: true }),
            ]);
          }
        }
        out.push(gap, heading('Checks'));
        for (const [k, v] of Object.entries(q.checks)) out.push(kv(`  ${k}`, v, passColor(v)));
        out.push(
          kv(
            '  consistency',
            q.consistency,
            passColor(q.consistency === 'consistent' ? 'pass' : q.consistency),
          ),
        );
        if (q.questions.length) {
          out.push(gap, heading('Questions for the product owner'));
          for (const x of q.questions) out.push(plain(`  ? ${x}`));
        }
        out.push(
          gap,
          kv('Tier', q.tier),
          kv('Human decision', q.decision, q.decision === 'approved' ? 'green' : 'yellow'),
        );
        return out;
      },
    })),
  };
}

// ---------------------------------------------------------------- Scenarios

export function scenariosView(run: RunSummary): TabView {
  const sc = run.scenarios;
  if (!sc.ok) return { head: waiting(sc, 'C2'), items: [] };
  const verified = sc.data.filter((x) => x.fullyVerified).length;
  const head: Line[] = [
    dim(
      `${sc.data.length} scenario(s) from C2 · ${verified} fully verified · Enter: values and checks`,
    ),
  ];
  if (verified < sc.data.length)
    head.push([s('C3 skips scenarios that C2 has not fully verified.', { color: 'yellow' })]);
  return {
    head,
    items: sc.data.map((x) => ({
      title: x.id,
      row: [
        s(x.fullyVerified ? '✓ ' : '✗ ', { color: x.fullyVerified ? 'green' : 'red' }),
        s(pad(x.id, 18), { color: ACCENT }),
        s(pad(x.type, 10), { dim: true }),
        s(x.name + (x.outline ? '  (outline)' : '')),
      ],
      detail: () => {
        const out: Line[] = [heading(`${x.id}: ${x.name}`), gap];
        out.push(
          kv('Requirement', x.requirementId),
          kv('Type', `${x.type}${x.outline ? ' · Scenario Outline' : ''}`),
          kv('Mode', x.mode),
        );
        if (x.featureFile)
          out.push(kv('Feature file', `${x.featureFile}${x.line ? `:${x.line}` : ''}`));
        const gherkin = x.featureFile ? snippet(run.runDir, x.featureFile, x.name, 0, 12) : [];
        if (gherkin.length) {
          out.push(gap, heading('Gherkin'));
          for (const g of gherkin)
            out.push([
              s(`  ${g}`, {
                color: /^\s*(Given|When|Then|And|But)\b/.test(g) ? undefined : 'gray',
              }),
            ]);
        }
        out.push(gap, heading('Ranges found in the requirement'));
        out.push(
          ...(x.constraints.length ? x.constraints.map((c) => plain(`  ${c}`)) : [dim('  none')]),
        );
        out.push(gap, heading('Equivalence partitions'));
        out.push(
          ...(x.partitions.length ? x.partitions.map((p) => plain(`  ${p}`)) : [dim('  none')]),
        );
        out.push(gap, heading('Boundary values'));
        out.push(
          ...(x.boundaries.length ? x.boundaries.map((b) => plain(`  ${b}`)) : [dim('  none')]),
        );
        out.push(gap, heading('Verification'));
        for (const [k, v] of Object.entries(x.layers)) out.push(kv(`  ${k}`, v, passColor(v)));
        out.push(
          kv('  fully verified', x.fullyVerified ? 'yes' : 'no', x.fullyVerified ? 'green' : 'red'),
        );
        return out;
      },
    })),
  };
}

// ---------------------------------------------------------------- Tests

function testDetail(run: RunSummary, t: Test): Line[] {
  const out: Line[] = [heading(`${t.id}: why this test looks like this`), gap];
  out.push(
    kv('Scenario', t.scenarioId),
    kv('Requirement', t.requirementId),
    kv('Strategy', t.strategy),
  );
  out.push(
    kv('Assertions', t.categories.join(', ') || '-'),
    kv('Repair rounds', String(t.repairRounds ?? 0)),
  );
  const pilot = run.pilot.ok ? run.pilot.data.rows.find((r) => r.testId === t.id) : undefined;
  if (pilot) {
    out.push([
      s(pad('Pilot', 16), { dim: true }),
      s(pilot.outcome, { color: OUTCOME_COLOR[pilot.outcome], bold: true }),
      s(`  buggy: ${pilot.buggy} · fixed: ${pilot.fixed}`, { dim: true }),
    ]);
    if (pilot.message) out.push(dim(`                ${pilot.message.split('\n')[0]}`));
  }
  const code = snippet(run.runDir, t.file, t.id);
  out.push(gap, heading(`Code  (${t.file})`));
  out.push(
    ...(code.length
      ? code.map((c) => [s(`  ${c}`, { color: /expect\(/.test(c) ? 'green' : undefined })])
      : [dim('  test file not found in the run folder')]),
  );
  out.push(gap, heading('Checks'));
  for (const [k, v] of Object.entries(t.checks)) out.push(kv(`  ${k}`, v, passColor(v)));
  if (t.semantic !== undefined) out.push(kv('  semantic score', t.semantic.toFixed(2)));
  const mocks = run.mocks.ok ? run.mocks.data.filter((m) => t.mockIds.includes(m.id)) : [];
  if (mocks.length) {
    out.push(gap, heading('Mock decisions (made by rules, not the model)'));
    for (const m of mocks) {
      out.push([
        s(`  ${m.dependency}`, { color: ACCENT }),
        s(`  ${m.decision}`, { bold: true, color: m.decision === 'mock' ? 'yellow' : 'green' }),
        s(`  ${m.rule} · ${m.sideEffect}`, { dim: true }),
      ]);
      if (m.reason) out.push(dim(`    ${m.reason}`));
    }
  }
  const conf = run.confidence.ok
    ? run.confidence.data.rows.find((c) => c.scenarioId === t.scenarioId)
    : undefined;
  if (conf) {
    const th = run.confidence.ok ? run.confidence.data.threshold : undefined;
    out.push(
      gap,
      heading(
        `Confidence ${conf.confidence?.toFixed(2) ?? '—'} → ${conf.route}${th !== undefined ? `  (threshold ${th})` : ''}`,
      ),
    );
    for (const [k, v] of Object.entries(conf.signals)) out.push(kv(`  ${k}`, v));
    if (conf.reason) out.push(dim(`  ${conf.reason}`));
  }
  return out;
}

export function testsView(run: RunSummary): TabView {
  const t = run.tests;
  if (!t.ok) return { head: waiting(t, 'C3'), items: [] };
  const head: Line[] = [];
  const conf = run.confidence;
  const runnable = conf.ok
    ? conf.data.rows.filter((r) => r.route === 'runnable').length
    : undefined;
  head.push(
    dim(
      `${t.data.tests.length} Jest test(s) · ${t.data.stubs.length} stub(s)${runnable !== undefined && conf.ok ? ` · ${runnable}/${conf.data.rows.length} scenarios runnable` : ''} · Enter: code, mocks, confidence`,
    ),
  );
  const p = run.pilot;
  if (p.ok) {
    head.push([
      s(`Pilot (${p.data.label}): `, { dim: true }),
      s(`${p.data.bugsDetected} bug detected`, { color: 'green', bold: true }),
      s('  ·  '),
      s(`${p.data.falseAlarms} false alarm${p.data.falseAlarms === 1 ? '' : 's'}`, {
        color: p.data.falseAlarms ? 'red' : 'green',
        bold: true,
      }),
      s('  ·  '),
      s(`${p.data.noSignal} no signal`, { dim: true }),
    ]);
  }
  const outcome = new Map(p.ok ? p.data.rows.map((r) => [r.testId, r.outcome]) : []);
  const items: Item[] = t.data.tests.map((x) => {
    const checks = ['syntactic', 'referential', 'traceability']
      .map((k) => (x.checks[k] === 'pass' ? '✓' : '✗'))
      .join('');
    const o = outcome.get(x.id);
    return {
      title: x.id,
      row: [
        s(pad(x.id, 22), { color: ACCENT }),
        s(pad(x.strategy, 14)),
        s(pad(checks, 5), { color: checks.includes('✗') ? 'red' : 'green' }),
        s(pad(x.semantic === undefined ? 'sem —' : `sem ${x.semantic.toFixed(2)}`, 10), {
          dim: true,
        }),
        s(o ? o.replace('_', ' ') : '', { color: o ? OUTCOME_COLOR[o] : undefined }),
      ],
      detail: () => testDetail(run, x),
    };
  });
  for (const st of t.data.stubs) {
    items.push({
      title: `stub ${st.scenarioId}`,
      row: [
        s(pad(`stub ${st.scenarioId}`, 22), { color: 'yellow' }),
        s(st.reason || 'left for a human', { dim: true }),
      ],
      detail: () => [
        heading(`Stub for ${st.scenarioId}`),
        gap,
        plain(
          'C3 was not confident enough, so it wrote a test.todo for a human instead of a weak test.',
        ),
        gap,
        kv('Reason', st.reason || '-'),
      ],
    });
  }
  return { head, items };
}

// ---------------------------------------------------------------- Mutation

export function mutationView(run: RunSummary): TabView {
  const m = run.mutation;
  if (!m.ok) return { head: waiting(m, 'C4'), items: [] };
  const d = m.data;
  const head: Line[] = [
    [
      s('Mutation score '),
      s(pct(d.score), { bold: true }),
      s(
        `   ${d.killed ?? '—'} killed · ${d.survived ?? '—'} survived · ${d.total ?? '—'} mutants`,
        { dim: true },
      ),
    ],
    gap,
    dim('Per requirement'),
  ];
  for (const r of d.requirements) {
    const ok = (r.score ?? 0) >= 0.75;
    head.push([
      s(pad(r.id, 14), { color: ACCENT }),
      s(bar((r.score ?? 0) * 100) + ' ', { color: ok ? 'green' : 'yellow' }),
      s(pad(pct(r.score), 7)),
      s(r.status, { dim: true }),
    ]);
  }
  head.push(
    gap,
    dim(
      `Surviving mutants (${d.survivors.length}) · Enter: the code change and why no test caught it`,
    ),
  );
  return {
    head,
    items: d.survivors.map((x) => ({
      title: `mutant ${x.id}`,
      row: [
        s(pad(`#${x.id}`, 6), { color: 'yellow' }),
        s(pad(`${x.file.split('/').pop()}:${x.line ?? '?'}`, 22), { color: ACCENT }),
        s(pad(x.mutator, 18)),
        s(x.gapType.replace(/_/g, ' '), { dim: true }),
      ],
      detail: () => {
        const out: Line[] = [heading(`Mutant #${x.id}: why no test caught it`), gap];
        out.push(
          kv('Where', `${x.file}:${x.line ?? '?'}${x.column !== undefined ? `:${x.column}` : ''}`),
          kv('Mutator', x.mutator),
        );
        const src = sourceLine(run.runDir, x.file, x.line);
        if (src !== undefined) {
          const after = mutatedLine(src, x);
          out.push(gap, heading('The change (no test failed with it)'));
          out.push([s('  - ', { color: 'red' }), s(src.trim())]);
          out.push(
            after !== undefined
              ? [s('  + ', { color: 'green' }), s(after.trim())]
              : [
                  s('  + ', { color: 'green' }),
                  s(`(part replaced by ${x.replacement || 'nothing'})`, { dim: true }),
                ],
          );
        } else {
          out.push(kv('Replaced by', x.replacement || '(nothing)'));
        }
        out.push(gap, heading(`Gap: ${x.gapType.replace(/_/g, ' ')}`));
        if (x.gapExplanation) out.push(plain(`  ${x.gapExplanation}`));
        if (x.evidence) out.push([s('  e.g. ', { dim: true }), s(x.evidence, { color: 'yellow' })]);
        out.push(
          gap,
          kv('Ran by tests', x.testIds.join(', ') || '-'),
          kv('Requirement', x.requirementIds.join(', ') || '-'),
        );
        if (x.equivalent)
          out.push([
            s('Marked equivalent: this change cannot alter behaviour.', { color: 'gray' }),
          ]);
        const recs = d.recommendations.filter((r) => r.mutantIds.includes(x.id));
        for (const r of recs)
          out.push(gap, [
            s('Loop sends this to ', { dim: true }),
            s(r.routeTo, { bold: true, color: ACCENT }),
            s(`: ${r.action}`),
          ]);
        return out;
      },
    })),
  };
}

// ---------------------------------------------------------------- Loop

export const ROUTE_MEANING: Record<string, string> = {
  C1: 'unclear requirement → ask the product owner',
  C2: 'missing scenario → add one (e.g. at a boundary)',
  C3: 'weak assertion → strengthen the test',
};

export function loopView(run: RunSummary, events: RunEvent[]): TabView {
  const m = run.mutation;
  const head: Line[] = [
    dim('What the feedback loop sends back, decided by the gap root cause (from C4)'),
  ];
  if (!m.ok) return { head: [...head, ...waiting(m, 'C4')], items: [] };
  const recs = m.data.recommendations;
  for (const route of ['C1', 'C2', 'C3']) {
    const n = recs.filter((r) => r.routeTo === route).length;
    head.push([
      s(`  ${route} `, { bold: true, color: ACCENT }),
      s(pad(`${n}`, 4), { bold: true }),
      s(ROUTE_MEANING[route]!, { dim: true }),
    ]);
  }
  const loopEvents = events.filter((e) => e.stage === 'LOOP');
  head.push(
    gap,
    dim(loopEvents.length ? `Loop: ${loopEvents.at(-1)!.msg}` : 'The loop has not run yet.'),
  );
  head.push(gap, dim(`Recommendations (${recs.length}) · Enter: details`));
  return {
    head,
    items: recs.map((r) => ({
      title: r.id,
      row: [
        s(pad(r.id, 9), { color: ACCENT }),
        s('→ '),
        s(pad(r.routeTo, 4), { bold: true }),
        s(pad(r.gapType.replace(/_/g, ' '), 18), { dim: true }),
        s(r.action),
      ],
      detail: () => [
        heading(`${r.id} → ${r.routeTo}`),
        gap,
        kv('Gap type', r.gapType.replace(/_/g, ' ')),
        kv('Means', ROUTE_MEANING[r.routeTo] ?? '-'),
        kv('Target', r.target || '-'),
        kv('Mutants', r.mutantIds.join(', ') || '-'),
        kv('Predicted gain', r.impact !== undefined ? `+${pct(r.impact)} mutation score` : '-'),
        gap,
        heading('Action'),
        plain(`  ${r.action}`),
      ],
    })),
  };
}

// ---------------------------------------------------------------- Cost, Settings, Help

export function costView(events: RunEvent[]): TabView {
  const rows = costByStage(events);
  if (!rows.length)
    return {
      head: [
        [
          s(
            'No cost data yet: stages add cost_usd and tokens to their events when they call a model.',
            { color: 'yellow' },
          ),
        ],
      ],
      items: [],
    };
  const total = rows.reduce((a, r) => a + r.cost_usd, 0);
  const tokens = rows.reduce((a, r) => a + r.tokens, 0);
  const head: Line[] = [
    [
      s('This run '),
      s(`$${total.toFixed(4)}`, { bold: true }),
      s(`   ${tokens} tokens`, { dim: true }),
    ],
    gap,
  ];
  for (const r of rows) {
    const share = total > 0 ? (r.cost_usd / total) * 100 : 0;
    head.push([
      s(pad(r.stage, 10), { color: ACCENT }),
      s(pad(`$${r.cost_usd.toFixed(4)}`, 11)),
      s(bar(share, 16) + ' ', { color: 'yellow' }),
      s(`${r.tokens} tokens · ${r.steps} model step(s)`, { dim: true }),
    ]);
  }
  head.push(gap, dim('Stages with no line here used no model (rules, ts-morph, Jest, StrykerJS).'));
  return { head, items: [] };
}

export function settingsView(run: RunSummary, pollMs: number): TabView {
  return {
    head: [
      kv('Run folder', run.runDir),
      kv('Event log', join(run.runDir, 'events.ndjson')),
      kv('Reload every', `${pollMs} ms`),
      gap,
      heading('Files read'),
      ...Object.values(FILES).map((f) => plain(`  ${f}`)),
      gap,
      dim('Model, budget and Jira settings come in a later step.'),
    ],
    items: [],
  };
}

export const HELP: Line[] = [
  heading('Keys'),
  gap,
  kv('1 - 8', 'jump to a tab'),
  kv('← →', 'previous / next tab'),
  kv('↑ ↓  (k j)', 'move in a list · scroll a details panel'),
  kv('Enter', 'open the "why" panel for the selected row'),
  kv('Esc', 'close the panel or this help'),
  kv('r', 'reload the run folder now'),
  kv('?', 'show / hide this help'),
  kv('q', 'quit'),
  gap,
  dim('The screen reloads the run folder every second, so it follows a run while it happens.'),
];

// ---------------------------------------------------------------- header numbers and tab badges

export interface Metric {
  label: string;
  value: string;
  color?: string;
}

export function metrics(run: RunSummary, events: RunEvent[]): Metric[] {
  const out: Metric[] = [];
  if (run.requirements.ok)
    out.push({ label: 'requirements', value: String(run.requirements.data.length) });
  if (run.scenarios.ok) {
    const v = run.scenarios.data.filter((x) => x.fullyVerified).length;
    out.push({
      label: 'scenarios verified',
      value: `${v}/${run.scenarios.data.length}`,
      color: v === run.scenarios.data.length ? 'green' : 'yellow',
    });
  }
  if (run.tests.ok)
    out.push({
      label: 'tests',
      value: `${run.tests.data.tests.length}${run.tests.data.stubs.length ? ` +${run.tests.data.stubs.length} stubs` : ''}`,
    });
  if (run.mutation.ok)
    out.push({
      label: 'mutation',
      value: pct(run.mutation.data.score),
      color: (run.mutation.data.score ?? 0) >= 0.75 ? 'green' : 'yellow',
    });
  if (run.pilot.ok) {
    const b = run.pilot.data.bugsDetected;
    const f = run.pilot.data.falseAlarms;
    out.push({ label: b === 1 ? 'bug found' : 'bugs found', value: String(b), color: 'green' });
    out.push({
      label: f === 1 ? 'false alarm' : 'false alarms',
      value: String(f),
      color: f ? 'red' : 'green',
    });
  }
  const cost = costByStage(events).reduce((a, r) => a + r.cost_usd, 0);
  if (cost > 0) out.push({ label: 'cost', value: `$${cost.toFixed(4)}` });
  return out;
}

export interface Badge {
  text: string;
  warn?: boolean;
}

export function badges(run: RunSummary, events: RunEvent[]): Record<string, Badge | undefined> {
  const st = stages(run, events).list;
  const running = st.some((x) => x.state === 'running');
  const failed = st.some((x) => x.state === 'failed');
  const sc = run.scenarios;
  const unverified = sc.ok ? sc.data.filter((x) => !x.fullyVerified).length : 0;
  const cost = costByStage(events).reduce((a, r) => a + r.cost_usd, 0);
  return {
    Run: failed ? { text: '✗', warn: true } : running ? { text: '…' } : undefined,
    Requirements: run.requirements.ok ? { text: String(run.requirements.data.length) } : undefined,
    Scenarios: sc.ok
      ? { text: unverified ? `⚠${unverified}` : String(sc.data.length), warn: unverified > 0 }
      : undefined,
    Tests: run.tests.ok
      ? {
          text: String(run.tests.data.tests.length),
          warn: run.pilot.ok && run.pilot.data.falseAlarms > 0,
        }
      : undefined,
    Mutation: run.mutation.ok
      ? { text: pct(run.mutation.data.score), warn: (run.mutation.data.score ?? 0) < 0.75 }
      : undefined,
    Loop:
      run.mutation.ok && run.mutation.data.recommendations.length
        ? { text: String(run.mutation.data.recommendations.length) }
        : undefined,
    Cost: cost > 0 ? { text: `$${cost.toFixed(2)}` } : undefined,
    Settings: undefined,
  };
}
