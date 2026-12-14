// ReqLoop TUI: header with key numbers, a tab bar with badges, and one tab body.
// Keys: 1-8 / ←→ tabs · ↑↓ select · Enter "why" panel · Esc back · ? help · r reload · q quit.
// Every tab reads the same run folder (runFolder.ts, events.ts), reloaded every second.
import React, { useEffect, useState } from 'react';
import { Box, Text, useApp, useInput, useStdout } from 'ink';
import { join } from 'node:path';
import { EVENTS_FILE, readEvents, type RunEvent } from './events.js';
import { loadRun, type RunSummary } from './runFolder.js';
import {
  ACCENT,
  HELP,
  badges,
  costView,
  loopView,
  metrics,
  mutationView,
  requirementsView,
  runView,
  scenariosView,
  settingsView,
  stages,
  testsView,
  type Line,
  type TabView,
} from './views.js';

export { bar } from './views.js';

export const TABS = [
  'Run',
  'Requirements',
  'Scenarios',
  'Tests',
  'Mutation',
  'Loop',
  'Cost',
  'Settings',
] as const;
export type TabName = (typeof TABS)[number];

export interface AppProps {
  runDir: string;
  pollMs?: number;
  initialTab?: TabName;
}

interface Snapshot {
  run: RunSummary;
  events: RunEvent[];
}

function snapshot(runDir: string): Snapshot {
  return { run: loadRun(runDir), events: readEvents(join(runDir, EVENTS_FILE)) };
}

/** The terminal's height in rows, kept up to date when the window is resized (30 when unknown). */
function useRows(): number {
  const { stdout } = useStdout();
  const read = () => (stdout && stdout.rows > 0 ? stdout.rows : 30);
  const [rows, setRows] = useState(read);
  useEffect(() => {
    if (!stdout || typeof stdout.on !== 'function') return;
    const onResize = () => setRows(read());
    stdout.on('resize', onResize);
    return () => {
      stdout.off('resize', onResize);
    };
  }, [stdout]);
  return rows;
}

// Rows used outside the tab body: header 2, tab bar 3 (with margins), body border 2, footer 1.
const CHROME_ROWS = 8;

function view(tab: TabName, snap: Snapshot, frame: number, pollMs: number): TabView {
  switch (tab) {
    case 'Run':
      return runView(snap.run, snap.events, frame);
    case 'Requirements':
      return requirementsView(snap.run);
    case 'Scenarios':
      return scenariosView(snap.run);
    case 'Tests':
      return testsView(snap.run);
    case 'Mutation':
      return mutationView(snap.run);
    case 'Loop':
      return loopView(snap.run, snap.events);
    case 'Cost':
      return costView(snap.events);
    case 'Settings':
      return settingsView(snap.run, pollMs);
  }
}

export function App({ runDir, pollMs = 1000, initialTab = 'Run' }: AppProps) {
  const { exit } = useApp();
  const [tab, setTab] = useState<TabName>(initialTab);
  const [snap, setSnap] = useState<Snapshot>(() => snapshot(runDir));
  const [cursor, setCursor] = useState<Partial<Record<TabName, number>>>({});
  const [detail, setDetail] = useState<{ title: string; lines: Line[] } | null>(null);
  const [scroll, setScroll] = useState(0);
  const [help, setHelp] = useState(false);
  const [frame, setFrame] = useState(0);
  const rows = useRows();
  // The whole screen fits the window: a frame taller than the window cannot be redrawn in place.
  const bodyRows = Math.max(8, rows - CHROME_ROWS - 1);

  useEffect(() => {
    const timer = setInterval(() => setSnap(snapshot(runDir)), pollMs);
    return () => clearInterval(timer);
  }, [runDir, pollMs]);

  const running = stages(snap.run, snap.events).list.some((x) => x.state === 'running');
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => setFrame((f) => f + 1), 120);
    return () => clearInterval(timer);
  }, [running]);

  const current = view(tab, snap, frame, pollMs);
  const sel = Math.min(cursor[tab] ?? 0, Math.max(0, current.items.length - 1));
  const goTab = (t: TabName) => {
    setTab(t);
    setDetail(null);
    setHelp(false);
  };

  useInput((input, key) => {
    if (input === 'q') return exit();
    if (input === '?') return setHelp((h) => !h);
    if (key.escape || key.backspace || key.delete) {
      if (help) return setHelp(false);
      if (detail) return setDetail(null);
      return;
    }
    const n = Number(input);
    if (input && Number.isInteger(n) && n >= 1 && n <= TABS.length) return goTab(TABS[n - 1]!);
    const i = TABS.indexOf(tab);
    if (key.rightArrow) return goTab(TABS[(i + 1) % TABS.length]!);
    if (key.leftArrow) return goTab(TABS[(i - 1 + TABS.length) % TABS.length]!);
    if (input === 'r') return setSnap(snapshot(runDir));
    const up = key.upArrow || input === 'k';
    const down = key.downArrow || input === 'j';
    if (detail) {
      const max = Math.max(0, detail.lines.length - (bodyRows - 1));
      const page = Math.max(1, bodyRows - 2);
      if (up) setScroll((v) => Math.max(0, v - 1));
      if (down) setScroll((v) => Math.min(max, v + 1));
      if (key.pageUp) setScroll((v) => Math.max(0, v - page));
      if (key.pageDown) setScroll((v) => Math.min(max, v + page));
      if (input === 'g') setScroll(0);
      if (input === 'G') setScroll(max);
      return;
    }
    const last = Math.max(0, current.items.length - 1);
    const page = Math.max(1, bodyRows - 4);
    const move = (to: number) =>
      setCursor((c) => ({ ...c, [tab]: Math.max(0, Math.min(last, to)) }));
    if (up) move(sel - 1);
    if (down) move(sel + 1);
    if (key.pageUp) move(sel - page);
    if (key.pageDown) move(sel + page);
    if (input === 'g') move(0);
    if (input === 'G') move(last);
    if (key.return && current.items[sel]) {
      const item = current.items[sel]!;
      setDetail({ title: item.title, lines: item.detail() });
      setScroll(0);
    }
  });

  let body: React.ReactNode;
  let hint = '1-8 / ←→ tabs · ? help · q quit';
  if (help) {
    body = <Lines lines={HELP} />;
    hint = 'Esc or ? close help';
  } else if (detail) {
    const visible = detail.lines.slice(scroll, scroll + bodyRows - 1);
    const more = detail.lines.length > scroll + bodyRows - 1;
    body = (
      <>
        <Lines lines={visible} />
        {more && <Text dimColor>↓ more</Text>}
      </>
    );
    hint = `${detail.title} · ↑↓ scroll · Esc back`;
  } else {
    body = <TabBody view={current} selected={sel} maxRows={bodyRows} />;
    if (current.items.length) hint = '↑↓ select · Enter why · ' + hint;
  }

  return (
    <Box flexDirection="column" paddingX={1}>
      <Header run={snap.run} events={snap.events} />
      <TabBar active={tab} snap={snap} />
      <Box
        flexDirection="column"
        borderStyle="round"
        borderColor={detail || help ? ACCENT : 'gray'}
        paddingX={1}
        height={bodyRows + 2}
        overflow="hidden"
      >
        {body}
      </Box>
      <Text dimColor wrap="truncate-end">
        {hint}
      </Text>
    </Box>
  );
}

function Lines({ lines }: { lines: Line[] }) {
  return (
    <>
      {lines.map((line, i) => (
        <Text key={i} wrap="truncate-end">
          {line.length === 0 || (line.length === 1 && line[0]!.t === '') ? ' ' : null}
          {line.map((g, j) => (
            <Text key={j} color={g.color} bold={g.bold} dimColor={g.dim} backgroundColor={g.bg}>
              {g.t}
            </Text>
          ))}
        </Text>
      ))}
    </>
  );
}

export { TabBody as TabBodyForTest };

/**
 * Heading lines, then the list window around the selected row, then as much of the tail as fits.
 * A tab that sets `element` draws its own body with Ink components instead.
 */
function TabBody({
  view: v,
  selected,
  maxRows,
}: {
  view: TabView;
  selected: number;
  maxRows: number;
}) {
  if (v.element)
    return (
      <Box flexDirection="column" height={maxRows} overflow="hidden">
        {v.element}
      </Box>
    );
  const head = v.head.slice(0, maxRows);
  const left = maxRows - head.length;
  let list: Line[] = [];
  if (v.items.length && left > 0) {
    const size = Math.min(v.items.length, left);
    const start = Math.min(Math.max(0, selected - size + 1), Math.max(0, v.items.length - size));
    list = v.items.slice(start, start + size).map((it, k) => {
      const isSel = start + k === selected;
      return isSel
        ? [
            { t: '› ', color: ACCENT, bold: true },
            ...it.row.map((g) => ({ ...g, bold: true, dim: false })),
          ]
        : [{ t: '  ' }, ...it.row];
    });
  }
  const room = left - list.length;
  const tail = v.tail && room > 0 ? v.tail.slice(-room) : [];
  // Master-detail: with room to spare, preview the selected row's "why" panel under the list.
  let preview: Line[] = [];
  const spare = room - tail.length;
  if (v.items[selected] && spare >= 6) {
    const lines = v.items[selected]!.detail().slice(2); // skip its title + blank line
    preview = [
      [{ t: '' }],
      [{ t: `─ preview · Enter to open ${'─'.repeat(40)}`, dim: true }],
      ...lines.slice(0, spare - 2),
    ];
  }
  return <Lines lines={[...head, ...list, ...tail, ...preview]} />;
}

function Header({ run, events }: { run: RunSummary; events: RunEvent[] }) {
  const finished = events.some((e) => e.stage === 'PIPELINE' && e.type === 'done');
  const st = stages(run, events).list;
  const anyResult = st.some((x) => x.state === 'done');
  const state = finished
    ? 'run finished'
    : st.some((x) => x.state === 'running')
      ? 'running'
      : events.length
        ? 'paused'
        : anyResult
          ? 'results loaded'
          : 'waiting';
  const m = metrics(run, events);
  return (
    <Box flexDirection="column">
      <Box justifyContent="space-between">
        <Text wrap="truncate-end">
          <Text bold color={ACCENT}>
            reqloop
          </Text>
          <Text dimColor>
            {'  '}run {run.runId} · project {run.project}
          </Text>
        </Text>
        <Text color={finished || state === 'results loaded' ? 'green' : 'yellow'}>{state}</Text>
      </Box>
      <Text wrap="truncate-end">
        {m.length === 0 ? <Text dimColor>no results yet</Text> : null}
        {m.map((x, i) => (
          <Text key={x.label}>
            {i > 0 ? <Text dimColor> · </Text> : null}
            <Text bold color={x.color}>
              {x.value}
            </Text>
            <Text dimColor> {x.label}</Text>
          </Text>
        ))}
      </Text>
    </Box>
  );
}

function TabBar({ active, snap }: { active: TabName; snap: Snapshot }) {
  const b = badges(snap.run, snap.events);
  return (
    <Box marginY={1} flexWrap="wrap">
      {TABS.map((t, i) => {
        const badge = b[t];
        const label = ` ${i + 1} ${t} `;
        return (
          <Box key={t} marginRight={1}>
            {t === active ? (
              <Text backgroundColor={ACCENT} color="black" bold>
                {label}
              </Text>
            ) : (
              <Text>{label}</Text>
            )}
            {badge ? (
              <Text color={badge.warn ? 'yellow' : 'gray'}>
                {t === active ? ' ' : ''}
                {badge.text}
              </Text>
            ) : null}
          </Box>
        );
      })}
    </Box>
  );
}
