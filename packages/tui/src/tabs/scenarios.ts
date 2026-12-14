// Scenarios tab · owner: Shanchika (C2) · reads c2/scenario_metadata.json and the .feature files
// You may change anything in this file, including using your own Ink components (TabView.element).
import { snippet, type RunSummary } from '../runFolder.js';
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
