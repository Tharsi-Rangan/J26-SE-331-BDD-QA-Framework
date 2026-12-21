import type { TruthLabel } from './accuracy.js';
import type { AdequacyReport } from './report.js';

export type Method = 'raw_score' | 'ach_style' | 'c4';
export const METHODS: Method[] = ['raw_score', 'ach_style', 'c4'];

/** What one method tells the developer about one survivor. `none` means the method gives nothing. */
interface Answer {
  requirement: string;
  gap_type: string;
  route: string;
}

export interface BaselineRow {
  method: Method;
  /** Items the developer must handle: survivors for raw score and ACH, recommendations for C4. */
  tasks: number;
  /** Labelled survivors compared. */
  n: number;
  requirement_correct: number;
  gap_correct: number;
  /** Survivors with a true route (not equivalent). */
  route_n: number;
  route_correct: number;
  per_requirement_scores: boolean;
}

/**
 * The stage that must fix a labelled survivor, from the ground truth and the C4 routing rules.
 * Undefined for an equivalent mutant, which needs no fix.
 */
export function truthRoute(t: TruthLabel): string | undefined {
  if (t.gap_type === 'equivalent') return undefined;
  if (t.gap_type === 'missing_test') {
    if (t.requirement_id === 'none') return 'C1';
    return t.scenario_id === 'none' ? 'C2' : 'C3';
  }
  return t.gap_type === 'weak_assertion' || t.gap_type === 'incomplete_mock' ? 'C3' : 'C2';
}

function answers(method: Method, report: AdequacyReport): Map<string, Answer> {
  const routeOf = new Map(
    report.recommendations.flatMap((r) => r.mutant_ids.map((id) => [id, r.route_to] as const)),
  );
  return new Map(
    report.survivors.map((s) => {
      if (method === 'raw_score')
        return [s.mutant_id, { requirement: 'none', gap_type: 'none', route: 'none' }];
      // ACH-style: one "write a test that kills this mutant" task per survivor, always for test generation.
      if (method === 'ach_style')
        return [s.mutant_id, { requirement: 'none', gap_type: 'none', route: 'C3' }];
      return [
        s.mutant_id,
        {
          requirement: s.trace.requirement_ids[0] ?? 'none',
          gap_type: s.equivalent ? 'equivalent' : (s.gap?.type ?? 'none'),
          route: routeOf.get(s.mutant_id) ?? 'none',
        },
      ];
    }),
  );
}

/** Compare C4 with the raw-score and ACH-style baselines on the labelled survivors of one report. */
export function compareBaselines(report: AdequacyReport, truth: TruthLabel[]): BaselineRow[] {
  const labelled = truth.filter((t) => report.survivors.some((s) => s.mutant_id === t.mutant_id));
  return METHODS.map((method) => {
    const a = answers(method, report);
    const routed = labelled.filter((t) => truthRoute(t) !== undefined);
    return {
      method,
      tasks: method === 'c4' ? report.recommendations.length : report.survivors.length,
      n: labelled.length,
      requirement_correct: labelled.filter(
        (t) => a.get(t.mutant_id)!.requirement === t.requirement_id,
      ).length,
      gap_correct: labelled.filter((t) => a.get(t.mutant_id)!.gap_type === t.gap_type).length,
      route_n: routed.length,
      route_correct: routed.filter((t) => a.get(t.mutant_id)!.route === truthRoute(t)).length,
      per_requirement_scores: method === 'c4',
    };
  });
}

const NAMES: Record<Method, string> = {
  raw_score: 'Raw score (StrykerJS only)',
  ach_style: 'ACH-style (one kill task per mutant)',
  c4: 'C4',
};

const frac = (k: number, n: number) =>
  `${k} / ${n} (${n ? (Math.round((k / n) * 1000) / 1000).toFixed(3) : '-'})`;

export function baselinesMarkdown(rows: BaselineRow[], title: string): string {
  return [
    `# ${title}`,
    '',
    '| Method | Tasks for the developer | Requirement correct | Gap type correct | Route correct | Score per requirement |',
    '|---|---|---|---|---|---|',
    ...rows.map(
      (r) =>
        `| ${NAMES[r.method]} | ${r.tasks} | ${frac(r.requirement_correct, r.n)} | ${frac(r.gap_correct, r.n)} | ${frac(r.route_correct, r.route_n)} | ${r.per_requirement_scores ? 'yes' : 'no'} |`,
    ),
    '',
  ].join('\n');
}
