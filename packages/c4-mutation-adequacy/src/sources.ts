import fs from 'node:fs';
import path from 'node:path';
import type { MutationReport } from './types.js';

/**
 * Write the source of each mutated file to `c4/sources/<file>`, from mutation.json.
 * The TUI reads these copies when the subject is not inside the run folder.
 */
export function writeSources(report: MutationReport, outDir: string): string[] {
  const root = path.join(outDir, 'c4', 'sources');
  const written: string[] = [];
  for (const [file, { source }] of Object.entries(report.files)) {
    const target = path.resolve(root, file);
    if (source === undefined || !target.startsWith(root + path.sep)) continue;
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, source);
    written.push(target);
  }
  return written;
}
