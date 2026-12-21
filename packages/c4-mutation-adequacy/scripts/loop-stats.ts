// Pool several `c4 compare` results into one Wilcoxon test and one regression rate (C4-18).
// Usage: tsx scripts/loop-stats.ts <loop_comparison.json>... [--md <out.md>]
import fs from 'node:fs';
import { parseArgs } from 'node:util';
import type { LoopComparison } from '../src/compare.js';
import { wilcoxonSignedRank } from '../src/stats.js';

const { positionals: files, values } = parseArgs({
  allowPositionals: true,
  options: { md: { type: 'string' } },
});
if (files.length === 0) {
  console.error('Usage: loop-stats.ts <loop_comparison.json>... [--md <out.md>]');
  process.exit(1);
}
const runs = files.map((f) => JSON.parse(fs.readFileSync(f, 'utf8')) as LoopComparison);
const pairs = runs.flatMap((c) =>
  c.requirements
    .filter((r) => r.before !== undefined && r.after !== undefined)
    .map((r) => ({ run: `${c.subject_id} ${c.after_run_id}`, ...r })),
);
const w = wilcoxonSignedRank(
  pairs.map((p) => p.before!),
  pairs.map((p) => p.after!),
);
const revived = runs.reduce((n, c) => n + (c.regressions?.mutant_ids.length ?? 0), 0);
const killed = runs.reduce((n, c) => n + (c.regressions?.killed_before ?? 0), 0);
const unchecked = runs.filter((c) => !c.regressions).length;

const md = [
  '# C4 loop statistics',
  '',
  '| Run | Score before | Score after | Change | Regressions |',
  '|---|---|---|---|---|',
  ...runs.map(
    (c) =>
      `| ${c.subject_id} ${c.after_run_id} | ${c.score.before} | ${c.score.after} | ${c.score.change} | ${c.regressions ? `${c.regressions.mutant_ids.length} / ${c.regressions.killed_before}` : 'not checked'} |`,
  ),
  '',
  `Requirement pairs: ${w.n}, changed: ${w.nonzero}. Wilcoxon signed-rank: W+ ${w.w_plus}, W- ${w.w_minus}, p = ${w.p_value} (${w.method}).`,
  `Regressions: ${revived} of ${killed} killed mutants${killed ? ` (rate ${Math.round((revived / killed) * 10000) / 10000})` : ''}.${unchecked ? ` ${unchecked} runs had no raw file.` : ''}`,
  '',
].join('\n');
console.log(md);
if (values.md) fs.writeFileSync(values.md, md);
