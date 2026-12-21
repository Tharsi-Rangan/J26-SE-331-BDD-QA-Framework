// Tests tab · owner: Tharsiga (C3) · reads c3/test_manifest.json, confidence, mock decisions, pilot results
// You may change anything in this file, including using your own Ink components (TabView.element).
import { snippet, type RunSummary, type Test } from '../runFolder.js';
import {
  ACCENT,
  OUTCOME_COLOR,
  dim,
  gap,
  heading,
  kv,
  pad,
  passColor,
  plain,
  s,
  waiting,
  type Item,
  type Line,
  type TabView,
} from '../ui.js';

function testDetail(run: RunSummary, t: Test): Line[] {
  const out: Line[] = [heading(`${t.id}: why this test looks like this`), gap];
  const pilot = run.pilot.ok ? run.pilot.data.rows.find((r) => r.testId === t.id) : undefined;
  if (pilot) {
    const label =
      pilot.outcome === 'bug_detected'
        ? 'BUG DETECTED'
        : pilot.outcome === 'false_alarm'
          ? 'FALSE ALARM'
          : pilot.outcome.replace('_', ' ').toUpperCase();
    out.push([
      s(` ${label} `, { bold: true, color: 'black', bg: OUTCOME_COLOR[pilot.outcome] ?? 'gray' }),
      s(`  buggy version: ${pilot.buggy} · fixed version: ${pilot.fixed}`, { dim: true }),
    ]);
    if (pilot.message) out.push(dim(`  ${pilot.message.split('\n')[0]}`));
    out.push(gap);
  }
  out.push(
    kv('Scenario', t.scenarioId),
    kv('Requirement', t.requirementId),
    kv('Strategy', t.strategy),
  );
  out.push(
    kv('Assertions', t.categories.join(', ') || '-'),
    kv('Repair rounds', String(t.repairRounds ?? 0)),
  );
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
