import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { afterEach, expect, test } from 'vitest';
import { writeSources } from '../src/sources.js';
import type { MutationReport } from '../src/types.js';

const temps: string[] = [];
afterEach(() => {
  for (const d of temps.splice(0)) fs.rmSync(d, { recursive: true, force: true });
});

function report(files: MutationReport['files']): MutationReport {
  return { files } as MutationReport;
}

test('writes each mutated file under c4/sources with the same relative path', () => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'c4-src-'));
  temps.push(out);
  const written = writeSources(
    report({ 'subject-src/lib/utils.js': { source: 'a\nb\n', mutants: [] } }),
    out,
  );
  const file = path.join(out, 'c4', 'sources', 'subject-src', 'lib', 'utils.js');
  expect(written).toEqual([file]);
  expect(fs.readFileSync(file, 'utf8')).toBe('a\nb\n');
});

test('skips a file with no source and a path outside c4/sources', () => {
  const out = fs.mkdtempSync(path.join(os.tmpdir(), 'c4-src-'));
  temps.push(out);
  const written = writeSources(
    report({
      'lib/no-source.js': { mutants: [] },
      '../../escape.js': { source: 'x', mutants: [] },
    }),
    out,
  );
  expect(written).toEqual([]);
  expect(fs.existsSync(path.join(out, 'escape.js'))).toBe(false);
});
