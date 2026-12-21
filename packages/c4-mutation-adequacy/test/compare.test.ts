import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, describe, expect, test } from 'vitest';
import { parseRunArgs } from '../src/args.js';
import { compareReports, comparisonMarkdown, writeComparison } from '../src/compare.js';
import type { AdequacyReport } from '../src/report.js';
import type { Survivor } from '../src/trace.js';

const temps: string[] = [];
afterEach(() => {
  for (const d of temps.splice(0)) fs.rmSync(d, { recursive: true, force: true });
});

const survivor = (id: string, line: number): Survivor => ({
  mutant_id: id,
  file: 'src/m.js',
  location: { start: { line, column: 1 }, end: { line, column: 9 } },
  mutator: 'StringLiteral',
  replacement: '""',
  status: 'Survived',
  equivalent: false,
  trace: { test_ids: [], scenario_ids: [], requirement_ids: [], signal: 'none' },
});

function report(
  runId: string,
  score: number,
  survivors: Survivor[],
  reqScore: number,
): AdequacyReport {
  return {
    run_id: runId,
    subject_id: 'SUB-A',
    summary: { mutation_score: score, survived: survivors.length, no_coverage: 0 },
    requirements: [{ requirement_id: 'REQ-A-001', score: reqScore }],
    survivors,
    recommendations: [
      {
        rec_id: 'REC-001',
        route_to: 'C3',
        gap_type: 'weak_assertion',
        predicted_impact: 0.2,
        mutant_ids: ['1', '2'],
      },
      {
        rec_id: 'REC-002',
        route_to: 'C2',
        gap_type: 'untested_branch',
        predicted_impact: 0.1,
        mutant_ids: ['3'],
      },
      {
        rec_id: 'REC-003',
        route_to: 'C2',
        gap_type: 'untested_branch',
        predicted_impact: 0.1,
        mutant_ids: ['4', '5'],
      },
    ],
  } as unknown as AdequacyReport;
}

const before = report(
  'RUN-A',
  0.5,
  [1, 2, 3, 4, 5].map((n) => survivor(String(n), n)),
  0.5,
);
// After: mutants 1, 2 and 4 are killed. Mutant 3 has a new id. Mutant 9 is new.
const after = report('RUN-B', 0.7, [survivor('30', 3), survivor('5', 5), survivor('9', 9)], 0.75);

describe('c4 compare', () => {
  test('gives the outcome of each recommendation, matched by location and not by id', () => {
    const c = compareReports(before, after);
    expect(c.recommendations.map((r) => [r.rec_id, r.outcome, r.fixed_mutant_ids])).toEqual([
      ['REC-001', 'resolved', ['1', '2']],
      ['REC-002', 'open', []],
      ['REC-003', 'partial', ['4']],
    ]);
    expect(c.new_survivors).toEqual(['9']);
  });

  test('gives the score change overall and per requirement', () => {
    const c = compareReports(before, after);
    expect(c.score).toEqual({ before: 0.5, after: 0.7, change: 0.2 });
    expect(c.requirements).toEqual([
      { requirement_id: 'REQ-A-001', before: 0.5, after: 0.75, change: 0.25 },
    ]);
    expect(comparisonMarkdown(c)).toContain('| Mutation score | 0.5 | 0.7 | **+0.2** |');
  });

  test('rejects reports of different subjects', () => {
    expect(() => compareReports(before, { ...after, subject_id: 'SUB-B' })).toThrow(
      /different subjects/,
    );
  });

  test('writes loop_comparison.json and .md', () => {
    const out = fs.mkdtempSync(path.join(os.tmpdir(), 'c4-cmp-'));
    temps.push(out);
    const files = writeComparison(compareReports(before, after), out);
    expect(files.map((f) => path.basename(f))).toEqual([
      'loop_comparison.json',
      'loop_comparison.md',
    ]);
  });

  test('the compare command needs --before and --after', () => {
    expect(parseRunArgs(['compare', '--before', 'a', '--after', 'b', '--out', 'b']).command).toBe(
      'compare',
    );
    expect(() => parseRunArgs(['compare', '--before', 'a', '--out', 'b'])).toThrow(
      /--before <run folder> and --after/,
    );
  });
});
