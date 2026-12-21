// Loop tab · owner: Tharsiga (loop), with Shajana (C4 gap routing) · reads c4 recommendations and LOOP events
// You may change anything in this file, including using your own Ink components (TabView.element).
import type { RunEvent } from '../events.js';
import { pct, type RunSummary } from '../runFolder.js';
import {
  ACCENT,
  dim,
  gap,
  heading,
  kv,
  pad,
  plain,
  s,
  waiting,
  type Line,
  type TabView,
} from '../ui.js';

// Route text from C4 (Shajana). It must match routeFor() in c4-mutation-adequacy/src/recommend.ts.
export const ROUTE_MEANING: Record<string, string> = {
  C1: 'no requirement covers the code → add it to a requirement or mark it out of scope',
  C2: 'missing scenario → add one for the untested branch, boundary or code',
  C3: 'weak or missing test → generate the test or make its check stronger',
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
