// `reqloop --demo`: a pretend pipeline run, so the TUI can be seen before C1-C4 are joined.
// It copies the golden example run (packages/contracts/fixtures/golden/example-registration) into a
// new temp folder ONE STAGE AT A TIME and writes events.ndjson as it goes, so the tabs fill up live.
// Nothing here calls a model or runs a test: the files are the golden fixture's.
import { appendFileSync, cpSync, existsSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { EVENTS_FILE, type RunEvent } from './events.js';

export const GOLDEN_RUN = fileURLToPath(
  new URL('../../contracts/fixtures/golden/example-registration', import.meta.url),
);

type Step = Omit<RunEvent, 'ts'> & { copy?: string[] };

/** The pretend run: each step is one event; `copy` = files of the golden run that appear at that moment. */
export const DEMO_STEPS: Step[] = [
  {
    stage: 'PIPELINE',
    type: 'start',
    msg: 'run started (demo: golden example "user registration")',
    copy: ['subject-manifest.json'],
  },
  { stage: 'C1', type: 'start', msg: 'reading the SRS: 1 requirement' },
  { stage: 'C1', type: 'warn', msg: 'REQ-EX-001: "suitable age" is vague and cannot be tested' },
  {
    stage: 'C1',
    type: 'progress',
    pct: 60,
    msg: 'evidence found in section 2.3: members must be 18 to 65',
    tokens: 820,
    cost_usd: 0.0004,
  },
  {
    stage: 'C1',
    type: 'done',
    msg: 'REQ-EX-001 refined (18 to 65 inclusive) and approved',
    copy: ['c1'],
  },
  { stage: 'C2', type: 'start', msg: 'writing Gherkin scenarios for REQ-EX-001' },
  {
    stage: 'C2',
    type: 'progress',
    pct: 50,
    msg: 'age range 18-65: partitions and boundary values',
    tokens: 1150,
    cost_usd: 0.0006,
  },
  { stage: 'C2', type: 'done', msg: '2 scenarios, both fully verified', copy: ['c2'] },
  { stage: 'C3', type: 'start', msg: 'scanning registration.js for dependencies' },
  { stage: 'C3', type: 'progress', pct: 40, msg: 'mock decisions made by rules' },
  {
    stage: 'C3',
    type: 'progress',
    pct: 80,
    msg: 'assertions planned and Jest tests written',
    tokens: 2300,
    cost_usd: 0.0012,
  },
  {
    stage: 'C3',
    type: 'done',
    msg: '7 Jest tests, all checks passed',
    copy: ['c3', 'jest.config.js'],
  },
  { stage: 'C4', type: 'start', msg: 'mutation testing with StrykerJS (perTest coverage)' },
  { stage: 'C4', type: 'progress', pct: 70, msg: '14 mutants created' },
  {
    stage: 'C4',
    type: 'done',
    msg: '13 killed, 1 survived · mutation score 92.9%',
    copy: ['c4', 'stryker.config.json'],
  },
  { stage: 'LOOP', type: 'start', msg: 'reading C4 recommendations' },
  {
    stage: 'LOOP',
    type: 'info',
    msg: 'REC-001 → C3: weak assertion (the error message is never checked)',
  },
  {
    stage: 'LOOP',
    type: 'done',
    msg: 'demo only: the loop is not built yet, so nothing was changed',
  },
  { stage: 'PIPELINE', type: 'done', msg: 'run finished' },
];

export interface DemoRun {
  runDir: string;
  /** Plays the steps, one every `stepMs`; returns a function that stops it. */
  start(stepMs?: number, onDone?: () => void): () => void;
}

export function createDemoRun(golden = GOLDEN_RUN): DemoRun {
  if (!existsSync(golden)) throw new Error(`golden run not found: ${golden}`);
  const runDir = mkdtempSync(join(tmpdir(), 'reqloop-demo-'));
  writeFileSync(join(runDir, EVENTS_FILE), '');
  return {
    runDir,
    start(stepMs = 900, onDone) {
      let i = 0;
      const timer = setInterval(() => {
        const step = DEMO_STEPS[i++];
        if (!step) {
          clearInterval(timer);
          onDone?.();
          return;
        }
        const { copy, ...ev } = step;
        for (const rel of copy ?? []) {
          const from = join(golden, rel);
          if (existsSync(from)) cpSync(from, join(runDir, rel), { recursive: true });
        }
        const line: RunEvent = { ts: new Date().toISOString(), ...ev };
        appendFileSync(join(runDir, EVENTS_FILE), JSON.stringify(line) + '\n');
      }, stepMs);
      return () => clearInterval(timer);
    },
  };
}
