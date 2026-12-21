// Settings tab · owner: Tharsiga (leader)
// You may change anything in this file, including using your own Ink components (TabView.element).
import { join } from 'node:path';
import { FILES, type RunSummary } from '../runFolder.js';
import { dim, gap, heading, kv, plain, type TabView } from '../ui.js';

export function settingsView(run: RunSummary, pollMs: number): TabView {
  return {
    head: [
      kv('Run folder', run.runDir),
      kv('Event log', join(run.runDir, 'events.ndjson')),
      kv('Reload every', `${pollMs} ms`),
      gap,
      heading('Files read'),
      ...Object.values(FILES).map((f) => plain(`  ${f}`)),
      gap,
      dim('Model, budget and Jira settings come in a later step.'),
    ],
    items: [],
  };
}
