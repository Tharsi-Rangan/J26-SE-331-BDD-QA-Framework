import fs from 'node:fs';
import path from 'node:path';
import type { AdequacyReport } from './report.js';
import type { Survivor } from './trace.js';

export type RecOutcome = 'resolved' | 'partial' | 'open';

export interface RecResult {
  rec_id: string;
  route_to: string;
  gap_type: string;
  predicted_impact: number;
  mutant_ids: string[];
  /** Mutants of the recommendation that are not survivors in the after run. */
  fixed_mutant_ids: string[];
  outcome: RecOutcome;
}

export interface LoopComparison {
  subject_id: string;
  before_run_id: string;
  after_run_id: string;
  score: { before: number; after: number; change: number };
  survived: { before: number; after: number };
  no_coverage: { before: number; after: number };
  requirements: { requirement_id: string; before?: number; after?: number; change?: number }[];
  recommendations: RecResult[];
  /** Survivors of the after run that were not survivors before. */
  new_survivors: string[];
}

const round4 = (n: number) => Math.round(n * 10000) / 10000;

/** Same mutant in 2 runs. StrykerJS ids depend on order, so they are not used. */
export const mutantKey = (s: Survivor) =>
  `${s.file}:${s.location.start.line}:${s.location.start.column}:${s.mutator}:${s.replacement ?? ''}`;

/** Compare the C4 report before a recommendation is applied with the report after the re-run. */
export function compareReports(before: AdequacyReport, after: AdequacyReport): LoopComparison {
  if (before.subject_id !== after.subject_id)
    throw new Error(
      `The reports are for different subjects: ${before.subject_id} and ${after.subject_id}`,
    );
  const afterKeys = new Set(after.survivors.map(mutantKey));
  const beforeKeys = new Set(before.survivors.map(mutantKey));
  const keyById = new Map(before.survivors.map((s) => [s.mutant_id, mutantKey(s)]));

  const recommendations = before.recommendations.map((r): RecResult => {
    const fixed = r.mutant_ids.filter((id) => {
      const key = keyById.get(id);
      return key !== undefined && !afterKeys.has(key);
    });
    return {
      rec_id: r.rec_id,
      route_to: r.route_to,
      gap_type: r.gap_type,
      predicted_impact: r.predicted_impact,
      mutant_ids: r.mutant_ids,
      fixed_mutant_ids: fixed,
      outcome:
        fixed.length === r.mutant_ids.length ? 'resolved' : fixed.length > 0 ? 'partial' : 'open',
    };
  });

  const ids = [
    ...new Set([...before.requirements, ...after.requirements].map((r) => r.requirement_id)),
  ];
  const scoreOf = (rep: AdequacyReport, id: string) =>
    rep.requirements.find((r) => r.requirement_id === id)?.score ?? undefined;
  const requirements = ids.map((id) => {
    const b = scoreOf(before, id);
    const a = scoreOf(after, id);
    return {
      requirement_id: id,
      before: b,
      after: a,
      change: a !== undefined && b !== undefined ? round4(a - b) : undefined,
    };
  });

  return {
    subject_id: after.subject_id,
    before_run_id: before.run_id,
    after_run_id: after.run_id,
    score: {
      before: before.summary.mutation_score,
      after: after.summary.mutation_score,
      change: round4(after.summary.mutation_score - before.summary.mutation_score),
    },
    survived: { before: before.summary.survived, after: after.summary.survived },
    no_coverage: { before: before.summary.no_coverage, after: after.summary.no_coverage },
    requirements,
    recommendations,
    new_survivors: after.survivors
      .filter((s) => !beforeKeys.has(mutantKey(s)))
      .map((s) => s.mutant_id),
  };
}

const sign = (n: number | undefined) => (n === undefined ? '-' : n > 0 ? `+${n}` : String(n));
const show = (n: number | undefined) => (n === undefined ? '-' : String(n));

export function comparisonMarkdown(c: LoopComparison): string {
  const lines = [
    `# C4 loop comparison (${c.subject_id})`,
    '',
    `Before: ${c.before_run_id}. After: ${c.after_run_id}.`,
    '',
    '| | Before | After | Change |',
    '|---|---|---|---|',
    `| Mutation score | ${c.score.before} | ${c.score.after} | **${sign(c.score.change)}** |`,
    `| Survived | ${c.survived.before} | ${c.survived.after} | ${sign(c.survived.after - c.survived.before)} |`,
    `| No coverage | ${c.no_coverage.before} | ${c.no_coverage.after} | ${sign(c.no_coverage.after - c.no_coverage.before)} |`,
    ...c.requirements.map(
      (r) => `| ${r.requirement_id} | ${show(r.before)} | ${show(r.after)} | ${sign(r.change)} |`,
    ),
    '',
    '## Recommendations of the before run',
    '',
    '| Rec | Route | Gap | Predicted | Mutants fixed | Outcome |',
    '|---|---|---|---|---|---|',
    ...c.recommendations.map(
      (r) =>
        `| ${r.rec_id} | ${r.route_to} | ${r.gap_type} | +${r.predicted_impact} | ${r.fixed_mutant_ids.length} / ${r.mutant_ids.length} | ${r.outcome} |`,
    ),
    '',
    `New survivors: ${c.new_survivors.join(', ') || 'none'}.`,
    '',
  ];
  return lines.join('\n');
}

/** `c4 compare`: write `c4/loop_comparison.json` and `.md` to the out folder. */
export function writeComparison(c: LoopComparison, outDir: string): string[] {
  const dir = path.join(outDir, 'c4');
  fs.mkdirSync(dir, { recursive: true });
  const json = path.join(dir, 'loop_comparison.json');
  const md = path.join(dir, 'loop_comparison.md');
  fs.writeFileSync(json, JSON.stringify(c, null, 2) + '\n');
  fs.writeFileSync(md, comparisonMarkdown(c));
  return [json, md];
}

export function readReport(runDir: string): AdequacyReport {
  const file = path.join(runDir, 'c4', 'adequacy_report.json');
  if (!fs.existsSync(file)) throw new Error(`No C4 report: ${file}`);
  return JSON.parse(fs.readFileSync(file, 'utf8')) as AdequacyReport;
}
