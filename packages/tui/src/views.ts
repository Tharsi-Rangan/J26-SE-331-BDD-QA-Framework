// The shared parts of the screen: help text, header numbers and tab badges.
// Each tab's own content lives in src/tabs/<tab>.ts, owned by one person (see README).
import { costByStage, type RunEvent } from './events.js';
import { pct, type RunSummary } from './runFolder.js';
import { dim, gap, heading, kv, type Line } from './ui.js';
import { stages } from './tabs/run.js';

export * from './ui.js';
export { runView, stages, SPINNER } from './tabs/run.js';
export { requirementsView } from './tabs/requirements.js';
export { scenariosView } from './tabs/scenarios.js';
export { testsView } from './tabs/tests.js';
export { mutationView } from './tabs/mutation.js';
export { loopView, ROUTE_MEANING } from './tabs/loop.js';
export { costView } from './tabs/cost.js';
export { settingsView } from './tabs/settings.js';

export const HELP: Line[] = [
  heading('Keys'),
  gap,
  kv('1 - 8', 'jump to a tab'),
  kv('← →', 'previous / next tab'),
  kv('↑ ↓  (k j)', 'move in a list · scroll a details panel'),
  kv('g / G', 'first / last row (or top / bottom of a panel)'),
  kv('PgUp PgDn', 'one page up / down'),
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
    out.push({
      label: run.requirements.data.length === 1 ? 'requirement' : 'requirements',
      value: String(run.requirements.data.length),
    });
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
