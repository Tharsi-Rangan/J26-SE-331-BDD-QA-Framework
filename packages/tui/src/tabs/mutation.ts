// Mutation tab · owner: Shajana (C4) · reads c4/adequacy_report.json and the subject source
// You may change anything in this file, including using your own Ink components (TabView.element).
import { mutatedLine, pct, sourceLine, type RunSummary } from '../runFolder.js';
import {
  ACCENT,
  bar,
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

export function mutationView(run: RunSummary): TabView {
  const m = run.mutation;
  if (!m.ok) return { head: waiting(m, 'C4'), items: [] };
  const d = m.data;
  const routeOf = new Map(
    d.recommendations.flatMap((r) => r.mutantIds.map((id) => [id, r.routeTo])),
  );
  const routes = ['C1', 'C2', 'C3']
    .map((r) => `${r} ${d.recommendations.filter((x) => x.routeTo === r).length}`)
    .join(' · ');
  const head: Line[] = [
    [
      s('Mutation score '),
      s(pct(d.score), { bold: true }),
      s(
        `   ${d.killed ?? '—'} killed · ${d.survived ?? '—'} survived · ${d.total ?? '—'} mutants`,
        { dim: true },
      ),
    ],
    [s(`Recommendations ${d.recommendations.length}`), s(`   sent to ${routes}`, { dim: true })],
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
        s(pad(x.gapType.replace(/_/g, ' '), 18), { dim: true }),
        s(routeOf.has(x.id) ? `→ ${routeOf.get(x.id)}` : '', { bold: true, color: ACCENT }),
      ],
      detail: () => {
        const out: Line[] = [heading(`Mutant #${x.id}: why no test caught it`), gap];
        out.push(
          kv('Where', `${x.file}:${x.line ?? '?'}${x.column !== undefined ? `:${x.column}` : ''}`),
          kv('Mutator', x.mutator),
        );
        // C4 writes c4/sources/<file> for a subject outside the run folder.
        const src =
          sourceLine(run.runDir, x.file, x.line) ??
          sourceLine(run.runDir, `c4/sources/${x.file}`, x.line);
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
