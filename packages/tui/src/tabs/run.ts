// Run tab · owner: Tharsiga (leader) · stage progress and the live activity log
// You may change anything in this file, including using your own Ink components (TabView.element).
import { stageStatus, STAGES, type RunEvent, type StageStatus } from '../events.js';
import type { RunSummary } from '../runFolder.js';
import { ACCENT, bar, dim, gap, pad, s, type Line, type TabView } from '../ui.js';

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
