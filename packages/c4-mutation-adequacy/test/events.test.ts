import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, describe, expect, test } from 'vitest';
import { emit, EVENTS_FILE } from '../src/events.js';
import { run } from '../src/index.js';

const temps: string[] = [];
afterEach(() => {
  for (const d of temps.splice(0)) fs.rmSync(d, { recursive: true, force: true });
});
const tmp = () => {
  const d = fs.mkdtempSync(path.join(os.tmpdir(), 'c4-ev-'));
  temps.push(d);
  return d;
};
const lines = (dir: string) =>
  fs
    .readFileSync(path.join(dir, EVENTS_FILE), 'utf8')
    .trim()
    .split('\n')
    .map((l) => JSON.parse(l) as Record<string, unknown>);

describe('c4 events', () => {
  test('appends one C4 line per event in the TUI format', () => {
    const dir = tmp();
    const now = () => new Date('2026-12-21T10:00:00Z');
    emit(dir, 'start', 'loading', undefined, now);
    emit(dir, 'progress', 'StrykerJS', 20, now);
    expect(lines(dir)).toEqual([
      { ts: '2026-12-21T10:00:00.000Z', stage: 'C4', type: 'start', msg: 'loading' },
      { ts: '2026-12-21T10:00:00.000Z', stage: 'C4', type: 'progress', msg: 'StrykerJS', pct: 20 },
    ]);
  });

  test('a folder that cannot be written does not throw', () => {
    const file = path.join(tmp(), 'a-file');
    fs.writeFileSync(file, '');
    expect(() => emit(file, 'info', 'x')).not.toThrow();
  });

  test('a failed run writes start, then error', async () => {
    const dir = tmp();
    await expect(
      run({
        command: 'run',
        in: path.join(dir, 'missing'),
        out: dir,
        traceSignal: 'coverage_only',
      }),
    ).rejects.toThrow();
    expect(lines(dir).map((e) => e.type)).toEqual(['start', 'error']);
  });
});
