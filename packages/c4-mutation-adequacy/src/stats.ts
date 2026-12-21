export interface WilcoxonResult {
  /** Pairs given. */
  n: number;
  /** Pairs with a difference that is not 0. Only these are ranked. */
  nonzero: number;
  w_plus: number;
  w_minus: number;
  /** Two-sided p-value. Exact for up to 25 nonzero pairs, else the normal approximation. */
  p_value: number;
  method: 'exact' | 'normal' | 'none';
}

const round4 = (n: number) => Math.round(n * 10000) / 10000;

/** Average ranks of the absolute differences, 1-based. Ties share the mean rank. */
function ranks(values: number[]): number[] {
  const order = values.map((v, i) => [v, i] as const).sort((a, b) => a[0] - b[0]);
  const out = new Array<number>(values.length);
  for (let i = 0; i < order.length;) {
    let j = i;
    while (j + 1 < order.length && order[j + 1]![0] === order[i]![0]) j++;
    for (let k = i; k <= j; k++) out[order[k]![1]] = (i + j + 2) / 2;
    i = j + 1;
  }
  return out;
}

/** Wilcoxon signed-rank test on paired values (after - before). Zero differences are dropped. */
export function wilcoxonSignedRank(before: number[], after: number[]): WilcoxonResult {
  if (before.length !== after.length) throw new Error('Wilcoxon needs pairs of the same length');
  const d = after.map((a, i) => round4(a - before[i]!)).filter((x) => x !== 0);
  const r = ranks(d.map(Math.abs));
  const wPlus = r.reduce((sum, x, i) => (d[i]! > 0 ? sum + x : sum), 0);
  const total = (d.length * (d.length + 1)) / 2;
  const base = { n: before.length, nonzero: d.length, w_plus: wPlus, w_minus: total - wPlus };
  if (d.length === 0) return { ...base, p_value: 1, method: 'none' };

  if (d.length <= 25) {
    // Ranks are whole or half numbers, so doubled ranks are integers. Count sign patterns per doubled W+.
    const twice = r.map((x) => Math.round(x * 2));
    const max = twice.reduce((a, b) => a + b, 0);
    let dist = new Array<number>(max + 1).fill(0);
    dist[0] = 1;
    for (const t of twice) {
      const next = dist.slice();
      for (let w = 0; w + t <= max; w++) next[w + t]! += dist[w]!;
      dist = next;
    }
    const all = 2 ** d.length;
    const w2 = Math.round(wPlus * 2);
    const low = dist.slice(0, w2 + 1).reduce((a, b) => a + b, 0) / all;
    const high = dist.slice(w2).reduce((a, b) => a + b, 0) / all;
    return { ...base, p_value: round4(Math.min(1, 2 * Math.min(low, high))), method: 'exact' };
  }

  const mean = total / 2;
  const ties = new Map<number, number>();
  for (const x of r) ties.set(x, (ties.get(x) ?? 0) + 1);
  const tieFix = [...ties.values()].reduce((s, t) => s + (t ** 3 - t), 0) / 48;
  const sd = Math.sqrt((d.length * (d.length + 1) * (2 * d.length + 1)) / 24 - tieFix);
  const z = (Math.abs(wPlus - mean) - 0.5) / sd;
  return { ...base, p_value: round4(Math.min(1, 2 * (1 - normalCdf(z)))), method: 'normal' };
}

/** Standard normal CDF (Abramowitz and Stegun 26.2.17, error below 1e-7). */
export function normalCdf(z: number): number {
  const t = 1 / (1 + 0.2316419 * Math.abs(z));
  const poly =
    t *
    (0.31938153 + t * (-0.356563782 + t * (1.781477937 + t * (-1.821255978 + t * 1.330274429))));
  const tail = (Math.exp((-z * z) / 2) / Math.sqrt(2 * Math.PI)) * poly;
  return z >= 0 ? 1 - tail : tail;
}
