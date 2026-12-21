import { describe, expect, test } from 'vitest';
import type { TruthLabel } from '../src/accuracy.js';
import { baselinesMarkdown, compareBaselines, truthRoute } from '../src/baselines.js';
import type { AdequacyReport } from '../src/report.js';

const label = (id: string, gap: string, req = 'REQ-A-001', scn = 'SCN-A-001-01'): TruthLabel => ({
  mutant_id: id,
  requirement_id: req,
  scenario_id: scn,
  test_ids: [],
  gap_type: gap,
});

describe('c4 truthRoute', () => {
  test('follows the C4 routing rules on the true labels', () => {
    expect(truthRoute(label('1', 'missing_test', 'none', 'none'))).toBe('C1');
    expect(truthRoute(label('1', 'missing_test', 'REQ-A-001', 'none'))).toBe('C2');
    expect(truthRoute(label('1', 'missing_test'))).toBe('C3');
    expect(truthRoute(label('1', 'weak_assertion'))).toBe('C3');
    expect(truthRoute(label('1', 'incomplete_mock'))).toBe('C3');
    expect(truthRoute(label('1', 'untested_branch'))).toBe('C2');
    expect(truthRoute(label('1', 'missing_boundary'))).toBe('C2');
    expect(truthRoute(label('1', 'equivalent'))).toBeUndefined();
  });
});

describe('c4 compareBaselines', () => {
  const survivor = (
    id: string,
    req: string | undefined,
    gap: string | null,
    equivalent = false,
  ) => ({
    mutant_id: id,
    equivalent,
    gap: gap ? { type: gap } : null,
    trace: { requirement_ids: req ? [req] : [] },
  });
  const report = {
    survivors: [
      survivor('1', 'REQ-A-001', 'weak_assertion'),
      survivor('2', undefined, 'missing_test'),
      survivor('3', 'REQ-A-001', null, true),
    ],
    recommendations: [
      { route_to: 'C3', mutant_ids: ['1'] },
      { route_to: 'C1', mutant_ids: ['2'] },
    ],
  } as unknown as AdequacyReport;
  const truth = [
    label('1', 'weak_assertion'),
    label('2', 'missing_test', 'none', 'none'),
    label('3', 'equivalent'),
    label('99', 'weak_assertion'),
  ];

  test('scores each method on the labelled survivors', () => {
    const rows = compareBaselines(report, truth);
    expect(
      rows.map((r) => [
        r.method,
        r.tasks,
        r.n,
        r.requirement_correct,
        r.gap_correct,
        r.route_n,
        r.route_correct,
      ]),
    ).toEqual([
      ['raw_score', 3, 3, 1, 0, 2, 0],
      ['ach_style', 3, 3, 1, 0, 2, 1],
      ['c4', 2, 3, 3, 3, 2, 2],
    ]);
    expect(baselinesMarkdown(rows, 'T')).toContain('| C4 | 2 | 3 / 3 (1.000) |');
  });
});
