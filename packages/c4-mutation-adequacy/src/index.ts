import fs from 'node:fs';
import path from 'node:path';
import type { RunOptions } from './args.js';
import {
  compareReports,
  comparisonMarkdown,
  readRaw,
  readReport,
  writeComparison,
} from './compare.js';
import { embedderFromEnv } from './embedding.js';
import { emit } from './events.js';
import { findEquivalentMutants } from './equivalent.js';
import { classifyGaps } from './gap.js';
import { writeHtml } from './html.js';
import { loadInputs, loadMockDecisions, loadScenarioMetadata } from './loader.js';
import { buildReport, writeReport, type AdequacyReport } from './report.js';
import { aggregateScores, type Scores } from './scores.js';
import { applyTraceSignal, traceTexts } from './signal.js';
import { preflightProblems, runPreflight } from './preflight.js';
import { writeSources } from './sources.js';
import { prepareWorkDir, runStryker } from './stryker.js';
import {
  buildSurvivors,
  nearestRequirements,
  testsByStrykerId,
  unmatchedTestNames,
  type Survivor,
} from './trace.js';

export type { RunOptions } from './args.js';
export { compareReports, comparisonMarkdown, mutantKey } from './compare.js';
export { emit, EVENTS_FILE } from './events.js';
export { wilcoxonSignedRank } from './stats.js';
export { findEquivalentMutants } from './equivalent.js';
export { classifyGap, classifyGaps } from './gap.js';
export { renderHtml, writeHtml } from './html.js';
export { buildRecommendations, routeFor } from './recommend.js';
export { loadInputs, loadMockDecisions, loadScenarioMetadata } from './loader.js';
export { buildReport, writeReport } from './report.js';
export { aggregateScores } from './scores.js';
export { applyTraceSignal, traceTexts } from './signal.js';
export { preflightProblems, runPreflight, summarizePreflight } from './preflight.js';
export { writeSources } from './sources.js';
export { runStryker } from './stryker.js';
export { buildSurvivors, nearestRequirements, testsByStrykerId, traceMutant } from './trace.js';

/**
 * `c4 preflight`: load the inputs and run the C3 tests once with Jest on the original code.
 * Returns true when the preflight passes.
 */
export function preflight(options: RunOptions): boolean {
  if (!options.in) throw new Error('Missing --in <run folder>');
  const inputs = loadInputs(options.in, options.subjectRoot);
  console.log(`[c4] ${inputs.manifest.tests.length} tests for ${inputs.subject.subject_id}`);
  const work = prepareWorkDir(inputs);
  const result = runPreflight(inputs, work, options.out);
  for (const line of preflightProblems(result)) console.error(`[c4]   ${line}`);
  fs.rmSync(work, { recursive: true, force: true });
  return result.status === 'pass';
}

/** `c4 compare`: show which recommendations of the before run the after run fixed. */
export function compare(options: RunOptions): void {
  const rawBefore = readRaw(options.before!);
  const rawAfter = readRaw(options.after!);
  const c = compareReports(
    readReport(options.before!),
    readReport(options.after!),
    rawBefore && rawAfter ? { before: rawBefore, after: rawAfter } : undefined,
  );
  console.log(comparisonMarkdown(c));
  for (const f of writeComparison(c, options.out)) console.log(`[c4] wrote ${f}`);
}

/**
 * Requirement-Traceable Mutation Adequacy Attribution.
 * Done so far: loader (C4-03), preflight of the C3 tests, StrykerJS run (C4-02), scores (C4-04), equivalent filter (C4-05)
 * traces (C4-06), trace-signal modes (C4-07), gap classifier (C4-09), recommendations (C4-10) and HTML view (C4-11).
 */
export async function run(options: RunOptions): Promise<AdequacyReport> {
  if (!options.in) throw new Error('Missing --in <run folder>');
  emit(options.out, 'start', 'loading the C3 tests and the subject');
  try {
    const report = await runStages(options, options.in);
    const s = report.summary;
    emit(
      options.out,
      'done',
      `mutation score ${Math.round(s.mutation_score * 1000) / 10}%: ${count(report.survivors.length, 'survivor')}, ${count(report.recommendations.length, 'recommendation')}`,
      100,
    );
    return report;
  } catch (err) {
    emit(options.out, 'error', err instanceof Error ? err.message.split('\n')[0]! : String(err));
    throw err;
  }
}

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`;

async function runStages(options: RunOptions, inDir: string): Promise<AdequacyReport> {
  const ev = (msg: string, pct: number) => emit(options.out, 'progress', msg, pct);
  const inputs = loadInputs(inDir, options.subjectRoot);
  const embedding = options.traceSignal === 'coverage_only' ? undefined : embedderFromEnv();
  const texts = embedding ? traceTexts(loadScenarioMetadata(inDir)) : undefined;
  console.log(
    `[c4] ${inputs.manifest.tests.length} tests for ${inputs.subject.subject_id}; mutating ${inputs.mutate.join(', ')}`,
  );

  ev(
    `${inputs.manifest.tests.length} tests for ${inputs.subject.subject_id}: preflight with Jest`,
    10,
  );
  const work = prepareWorkDir(inputs);
  const preflight = runPreflight(inputs, work, options.out);
  if (preflight.status === 'fail')
    throw new Error(
      `Preflight failed, so C4 did not run StrykerJS. Work folder kept at ${work}\n  ` +
        preflightProblems(preflight).join('\n  '),
    );

  ev(`preflight passed; StrykerJS is mutating ${inputs.mutate.join(', ')}`, 20);
  const { report: mutation, strykerVersion } = runStryker(inputs, console.log, work);
  const rawFile = path.join(options.out, 'c4', 'raw', 'mutation.json');
  fs.mkdirSync(path.dirname(rawFile), { recursive: true });
  fs.writeFileSync(rawFile, JSON.stringify(mutation, null, 2));
  console.log(`[c4] wrote ${rawFile}`);
  const sources = writeSources(mutation, options.out);
  console.log(
    `[c4] wrote ${sources.length} source copies to ${path.join(options.out, 'c4', 'sources')}`,
  );

  const tests = inputs.manifest.tests;
  const all = Object.values(mutation.files).flatMap((f) => f.mutants);
  ev(
    `StrykerJS done: ${all.length} mutants, ${all.filter((m) => m.status === 'Killed').length} killed`,
    70,
  );
  for (const name of unmatchedTestNames(mutation, tests))
    console.warn(`[c4] warning: no manifest test has jest_full_name "${name}"`);

  const equivalent = findEquivalentMutants(mutation);
  const equivalentFile = path.join(options.out, 'c4', 'equivalent_mutants.json');
  fs.writeFileSync(equivalentFile, JSON.stringify(equivalent, null, 2) + '\n');
  for (const e of equivalent)
    console.log(`[c4]   equivalent: mutant ${e.mutant_id} (${e.rule}) ${e.reason}`);
  console.log(`[c4] ${equivalent.length} likely equivalent mutants; wrote ${equivalentFile}`);

  const equivalentIds = new Set(equivalent.map((e) => e.mutant_id));
  const scores = aggregateScores(mutation, tests, inputs.subject.requirement_ids, equivalentIds);
  const byStrykerId = testsByStrykerId(mutation, tests);
  const coverageSurvivors = buildSurvivors(mutation, byStrykerId, equivalentIds);
  const tracedSurvivors =
    embedding && texts
      ? await applyTraceSignal(
          coverageSurvivors,
          options.traceSignal,
          mutation,
          texts,
          embedding.embed,
        )
      : coverageSurvivors;
  console.log(`[c4] trace signal ${options.traceSignal}`);
  const survivors = classifyGaps(tracedSurvivors, {
    report: mutation,
    tests,
    testSource: (file) => {
      const f = path.join(inputs.inDir, file);
      return fs.existsSync(f) ? fs.readFileSync(f, 'utf8') : undefined;
    },
    mockDecisions: loadMockDecisions(inputs.inDir),
  });
  ev(
    `traced ${count(survivors.length, 'survivor')} to tests, scenarios and requirements; gaps classified`,
    90,
  );
  printScores(scores);
  printSurvivors(survivors);

  const report = buildReport(
    inputs,
    strykerVersion,
    scores,
    survivors,
    new Date(),
    {
      mode: options.traceSignal,
      embeddingModel: embedding?.model,
    },
    nearestRequirements(mutation, byStrykerId),
  );
  for (const r of report.recommendations)
    console.log(
      `[c4]   ${r.rec_id} -> ${r.route_to} ${r.gap_type} (+${r.predicted_impact}): ${r.action}`,
    );
  console.log(`[c4] wrote ${writeReport(report, options.out)}`);
  console.log(`[c4] wrote ${writeHtml(report, options.out)}`);
  return report;
}

function printScores({ summary: s, modules, requirements }: Scores): void {
  console.log(
    `[c4] mutants ${s.mutants_total}: killed ${s.killed}, survived ${s.survived}, no coverage ${s.no_coverage}, timeout ${s.timeout}`,
  );
  console.log(`[c4] mutation score ${s.mutation_score} (filtered ${s.mutation_score_filtered})`);
  for (const m of modules) console.log(`[c4]   module ${m.file}: ${m.mutation_score}`);
  for (const r of requirements)
    console.log(
      `[c4]   ${r.requirement_id}: ${r.killed}/${r.killed + r.survived} = ${r.score} (${r.status})`,
    );
}

function printSurvivors(survivors: Survivor[]): void {
  for (const s of survivors) {
    const t = s.trace;
    const chain =
      t.signal === 'none'
        ? 'no test covers it'
        : `${t.test_ids.join(', ')} -> ${t.scenario_ids.join(', ')} -> ${t.requirement_ids.join(', ')}`;
    console.log(
      `[c4]   mutant ${s.mutant_id} ${s.status} ${s.mutator} at ${s.file}:${s.location.start.line}: ${chain}`,
    );
    if (s.gap) console.log(`[c4]     gap ${s.gap.type}: ${s.gap.explanation}`);
  }
}
