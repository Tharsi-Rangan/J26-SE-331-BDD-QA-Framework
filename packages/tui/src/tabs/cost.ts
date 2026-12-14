// Cost tab · owner: Tharsiga (leader) · cost_usd / tokens from events.ndjson
// You may change anything in this file, including using your own Ink components (TabView.element).
import { costByStage, type RunEvent } from '../events.js';
import { ACCENT, bar, dim, gap, pad, s, type Line, type TabView } from '../ui.js';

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
