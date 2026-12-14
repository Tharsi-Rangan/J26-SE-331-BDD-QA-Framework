// Requirements tab · owner: Jathusan (C1) · reads c1/validated_requirements.json
// You may change anything in this file, including using your own Ink components (TabView.element).
import type { RunSummary } from '../runFolder.js';
import {
  ACCENT,
  dim,
  gap,
  heading,
  kv,
  pad,
  passColor,
  plain,
  s,
  waiting,
  type Line,
  type TabView,
} from '../ui.js';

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
