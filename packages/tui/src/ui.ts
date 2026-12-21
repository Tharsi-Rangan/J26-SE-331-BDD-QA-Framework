// Shared building blocks for every tab: a line is a list of coloured text pieces.
// Tab owners use these helpers in their own file under src/tabs/ (see README: "Your tab").
import type { ReactNode } from 'react';
import type { Loaded } from './runFolder.js';

export interface Seg {
  t: string;
  color?: string;
  bold?: boolean;
  dim?: boolean;
  bg?: string;
}
export type Line = Seg[];
export interface Item {
  row: Line;
  title: string;
  detail: () => Line[];
}
export interface TabView {
  head: Line[];
  items: Item[];
  /** Lines shown under the items, newest last; cut from the top when they do not fit (the Run log). */
  tail?: Line[];
  /**
   * Optional: draw the whole tab body yourself with Ink components (<Box>, <Text>, ...).
   * When set, it replaces head/items/tail. Keep it within the body's height.
   */
  element?: ReactNode;
}

export const ACCENT = 'cyan';
export const s = (t: string, style: Omit<Seg, 't'> = {}): Seg => ({ t, ...style });
export const plain = (t: string): Line => [s(t)];
export const dim = (t: string): Line => [s(t, { dim: true })];
export const gap: Line = [s('')];
export const heading = (t: string): Line => [s(t, { bold: true, color: ACCENT })];
export const pad = (t: string, n: number) =>
  t.length >= n ? t + ' ' : t + ' '.repeat(n - t.length);
export const kv = (k: string, v: string, color?: string): Line => [
  s(pad(k, 16), { dim: true }),
  s(v, { color }),
];

export function bar(percent: number, width = 20): string {
  const filled = Math.max(0, Math.min(width, Math.round((percent / 100) * width)));
  return '█'.repeat(filled) + '░'.repeat(width - filled);
}

export const passColor = (v: string) =>
  v === 'pass' || v === 'passed' || v === 'true'
    ? 'green'
    : v === 'skipped' || v === '-'
      ? 'yellow'
      : 'red';

export const OUTCOME_COLOR: Record<string, string> = {
  bug_detected: 'green',
  false_alarm: 'red',
  no_signal: 'gray',
};

/** The yellow "Waiting for C2: c2/scenario_metadata.json is not written yet." line. */
export function waiting(l: Loaded<unknown>, who: string): Line[] {
  return l.ok ? [] : [[s(`Waiting for ${who}: ${l.file} is ${l.problem}.`, { color: 'yellow' })]];
}
