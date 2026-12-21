// Compare C4 with the raw-score and ACH-style baselines against a ground truth (C4-19).
// Usage: tsx scripts/baselines.ts <adequacy_report.json> <ground-truth.json> [--md <out.md>]
import fs from 'node:fs';
import { parseArgs } from 'node:util';
import type { TruthLabel } from '../src/accuracy.js';
import { baselinesMarkdown, compareBaselines } from '../src/baselines.js';
import type { AdequacyReport } from '../src/report.js';

const { positionals, values } = parseArgs({
  allowPositionals: true,
  options: { md: { type: 'string' } },
});
const [reportFile, truthFile] = positionals;
if (!reportFile || !truthFile) {
  console.error('Usage: baselines.ts <adequacy_report.json> <ground-truth.json> [--md <out.md>]');
  process.exit(1);
}
const read = <T>(f: string) => JSON.parse(fs.readFileSync(f, 'utf8')) as T;
const report = read<AdequacyReport>(reportFile);
const md = baselinesMarkdown(
  compareBaselines(report, read<TruthLabel[]>(truthFile)),
  `C4 against the baselines (${report.subject_id}, ${report.config.trace_signal})`,
);
console.log(md);
if (values.md) fs.writeFileSync(values.md, md);
