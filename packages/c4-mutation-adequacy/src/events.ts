import fs from 'node:fs';
import path from 'node:path';

/** Progress lines for the TUI Run tab. Format: packages/tui/README.md, "events.ndjson". */
export type EventType = 'start' | 'progress' | 'done' | 'info' | 'warn' | 'error';

export const EVENTS_FILE = 'events.ndjson';

/** Append one C4 event to `<runDir>/events.ndjson`. An event must never stop the run, so write errors are ignored. */
export function emit(
  runDir: string,
  type: EventType,
  msg: string,
  pct?: number,
  now: () => Date = () => new Date(),
): void {
  const event = {
    ts: now().toISOString(),
    stage: 'C4',
    type,
    msg,
    ...(pct !== undefined && { pct }),
  };
  try {
    fs.mkdirSync(runDir, { recursive: true });
    fs.appendFileSync(path.join(runDir, EVENTS_FILE), JSON.stringify(event) + '\n');
  } catch {
    // The run itself still works without the event log.
  }
}
