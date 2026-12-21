import { describe, expect, test } from 'vitest';
import { normalCdf, wilcoxonSignedRank } from '../src/stats.js';

const zeros = (n: number) => new Array<number>(n).fill(0);

describe('c4 Wilcoxon signed-rank test', () => {
  test('5 pairs that all go up: exact p = 2/32', () => {
    const r = wilcoxonSignedRank(zeros(5), [1, 2, 3, 4, 5]);
    expect(r).toEqual({
      n: 5,
      nonzero: 5,
      w_plus: 15,
      w_minus: 0,
      p_value: 0.0625,
      method: 'exact',
    });
  });

  test('8 pairs, only the smallest goes down: exact p = 4/256', () => {
    const r = wilcoxonSignedRank(zeros(8), [-1, 2, 3, 4, 5, 6, 7, 8]);
    expect(r.w_minus).toBe(1);
    expect(r.p_value).toBe(0.0156);
  });

  test('zero differences are dropped, and no change gives p = 1', () => {
    expect(wilcoxonSignedRank([0.5, 0.7], [0.5, 0.7])).toMatchObject({
      nonzero: 0,
      p_value: 1,
      method: 'none',
    });
    expect(wilcoxonSignedRank([0, 0, 0], [0, 0.2, 0.3]).nonzero).toBe(2);
  });

  test('tied ranks share the mean rank', () => {
    // |d| = 1, 1, 1: each rank is 2. W+ = 4, and P(W+ >= 4) = 1/2, so p = 1.
    expect(wilcoxonSignedRank(zeros(3), [1, 1, -1])).toMatchObject({
      w_plus: 4,
      w_minus: 2,
      p_value: 1,
    });
  });

  test('more than 25 pairs use the normal approximation', () => {
    const after = Array.from({ length: 30 }, (_, i) => i + 1);
    const r = wilcoxonSignedRank(zeros(30), after);
    expect(r.method).toBe('normal');
    expect(r.p_value).toBeLessThan(0.001);
  });

  test('normalCdf gives the known values', () => {
    expect(normalCdf(0)).toBeCloseTo(0.5, 6);
    expect(normalCdf(1.96)).toBeCloseTo(0.975, 3);
    expect(normalCdf(-1.96)).toBeCloseTo(0.025, 3);
  });

  test('pairs of different length are an error', () => {
    expect(() => wilcoxonSignedRank([1], [1, 2])).toThrow(/same length/);
  });
});
