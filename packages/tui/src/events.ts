// The run's event log: <run folder>/events.ndjson, one JSON object per line.
// Each pipeline stage appends a line when something happens; the Run tab shows them live.
//
//   {"ts":"2026-12-13T10:21:04Z","stage":"C1","type":"info","msg":"PAY-12: asked the PO for a time limit"}
//
// stage: C1 | C2 | C3 | C4 | LOOP | PIPELINE
// type:  start | progress | done | info | warn | error
// optional: pct (0-100, stage progress), cost_usd and tokens (model cost of this step)
import { existsSync, readFileSync } from 'node:fs';

export const STAGES = ['C1', 'C2', 'C3', 'C4', 'LOOP'] as const;
export type Stage = (typeof STAGES)[number] | 'PIPELINE';
export const EVENT_TYPES = ['start', 'progress', 'done', 'info', 'warn', 'error'] as const;
export type EventType = (typeof EVENT_TYPES)[number];

export interface RunEvent {
  ts: string;
  stage: Stage;
  type: EventType;
  msg: string;
  pct?: number;
  cost_usd?: number;
  tokens?: number;
}

export const EVENTS_FILE = 'events.ndjson';

/** One line → an event, or null when the line is empty or not a valid event (never throws). */
export function parseEventLine(line: string): RunEvent | null {
  const text = line.trim();
  if (!text) return null;
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    return null;
  }
  if (!raw || typeof raw !== 'object') return null;
  const o = raw as Record<string, unknown>;
  const stage = o.stage;
  const type = o.type;
  if (typeof o.msg !== 'string' || typeof o.ts !== 'string') return null;
  if (stage !== 'PIPELINE' && !(STAGES as readonly unknown[]).includes(stage)) return null;
  if (!(EVENT_TYPES as readonly unknown[]).includes(type)) return null;
  const ev: RunEvent = { ts: o.ts, stage: stage as Stage, type: type as EventType, msg: o.msg };
  if (typeof o.pct === 'number' && o.pct >= 0 && o.pct <= 100) ev.pct = o.pct;
  if (typeof o.cost_usd === 'number' && o.cost_usd >= 0) ev.cost_usd = o.cost_usd;
  if (typeof o.tokens === 'number' && o.tokens >= 0) ev.tokens = o.tokens;
  return ev;
}

export function parseEvents(text: string): RunEvent[] {
  return text
    .split(/\r?\n/)
    .map(parseEventLine)
    .filter((e): e is RunEvent => e !== null);
}

export function readEvents(file: string): RunEvent[] {
  if (!existsSync(file)) return [];
  return parseEvents(readFileSync(file, 'utf8'));
}

export type StageState = 'waiting' | 'running' | 'done' | 'failed';

export interface StageStatus {
  stage: (typeof STAGES)[number];
  state: StageState;
  pct: number;
  last?: string;
}

/** Where each stage is, from its events: no event = waiting, start/progress = running, done, error = failed. */
export function stageStatus(events: RunEvent[]): StageStatus[] {
  return STAGES.map((stage) => {
    const mine = events.filter((e) => e.stage === stage);
    const status: StageStatus = { stage, state: 'waiting', pct: 0 };
    for (const e of mine) {
      if (e.type === 'start') status.state = 'running';
      if (e.type === 'progress') {
        status.state = 'running';
        if (e.pct !== undefined) status.pct = e.pct;
      }
      if (e.type === 'done') {
        status.state = 'done';
        status.pct = 100;
      }
      if (e.type === 'error') status.state = 'failed';
      status.last = e.msg;
    }
    return status;
  });
}

export interface CostRow {
  stage: Stage;
  steps: number;
  tokens: number;
  cost_usd: number;
}

/** Model cost per stage, summed from the events that carry cost_usd or tokens. */
export function costByStage(events: RunEvent[]): CostRow[] {
  const rows = new Map<Stage, CostRow>();
  for (const e of events) {
    if (e.cost_usd === undefined && e.tokens === undefined) continue;
    const row = rows.get(e.stage) ?? { stage: e.stage, steps: 0, tokens: 0, cost_usd: 0 };
    row.steps += 1;
    row.tokens += e.tokens ?? 0;
    row.cost_usd += e.cost_usd ?? 0;
    rows.set(e.stage, row);
  }
  return [...rows.values()];
}
