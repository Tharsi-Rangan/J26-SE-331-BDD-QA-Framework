// Reads the contract files of one run folder into plain objects for the tabs.
// The TUI only READS these files (written by C1-C4); it never runs a stage itself.
// A missing or broken file is not an error: the tab shows "waiting for <file>".
import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

export const FILES = {
  c1: 'c1/validated_requirements.json',
  c2: 'c2/scenario_metadata.json',
  c3Tests: 'c3/test_manifest.json',
  c3Confidence: 'c3/generation_confidence_report.json',
  c3Mocks: 'c3/mock_decisions.json',
  c3Pilot: 'c3/work/pilot_results.json',
  c4: 'c4/adequacy_report.json',
  subject: 'subject-manifest.json',
} as const;

type Json = Record<string, unknown>;

export type Loaded<T> = { ok: true; data: T } | { ok: false; file: string; problem: string };

function readJson(runDir: string, rel: string): Loaded<Json> {
  const path = join(runDir, rel);
  if (!existsSync(path)) return { ok: false, file: rel, problem: 'not written yet' };
  try {
    const data = JSON.parse(readFileSync(path, 'utf8')) as unknown;
    if (!data || typeof data !== 'object' || Array.isArray(data)) {
      return { ok: false, file: rel, problem: 'not a JSON object' };
    }
    return { ok: true, data: data as Json };
  } catch {
    return { ok: false, file: rel, problem: 'not valid JSON' };
  }
}

const arr = (v: unknown): Json[] =>
  Array.isArray(v) ? v.filter((x): x is Json => !!x && typeof x === 'object') : [];
const strs = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === 'string') : [];
const str = (v: unknown, dflt = ''): string =>
  typeof v === 'string' ? v : typeof v === 'number' || typeof v === 'boolean' ? String(v) : dflt;
const num = (v: unknown): number | undefined =>
  typeof v === 'number' && Number.isFinite(v) ? v : undefined;
const obj = (v: unknown): Json =>
  v && typeof v === 'object' && !Array.isArray(v) ? (v as Json) : {};

function map<T>(l: Loaded<Json>, f: (d: Json) => T): Loaded<T> {
  return l.ok ? { ok: true, data: f(l.data) } : l;
}

export interface Defect {
  type: string;
  span: string;
  explanation: string;
  confidence?: number;
}
export interface Candidate {
  id: string;
  text: string;
  scores: Record<string, number>;
  selected: boolean;
}
export interface Requirement {
  id: string;
  original: string;
  final: string;
  defects: Defect[];
  tier: string;
  grounding: string;
  evidence: { section: string; text: string; similarity?: number }[];
  consistency: string;
  candidates: Candidate[];
  checks: Record<string, string>;
  validation: string;
  questions: string[];
  decision: string;
}

export interface Scenario {
  id: string;
  requirementId: string;
  name: string;
  type: string;
  outline: boolean;
  featureFile: string;
  line?: number;
  constraints: string[];
  partitions: string[];
  boundaries: string[];
  layers: Record<string, string>;
  fullyVerified: boolean;
  mode: string;
}

export interface MockDecision {
  id: string;
  dependency: string;
  sideEffect: string;
  decision: string;
  rule: string;
  reason: string;
}

export interface Test {
  id: string;
  scenarioId: string;
  requirementId: string;
  file: string;
  jestName: string;
  strategy: string;
  categories: string[];
  checks: Record<string, string>;
  semantic?: number;
  repairRounds?: number;
  mockIds: string[];
}

export interface Confidence {
  scenarioId: string;
  confidence?: number;
  route: string;
  reason: string;
  signals: Record<string, string>;
}

export interface PilotRow {
  testId: string;
  buggy: string;
  fixed: string;
  outcome: string;
  message: string;
}

export interface Pilot {
  label: string;
  bugsDetected: number;
  falseAlarms: number;
  noSignal: number;
  rows: PilotRow[];
}

export interface Survivor {
  id: string;
  file: string;
  line?: number;
  column?: number;
  endLine?: number;
  endColumn?: number;
  mutator: string;
  replacement: string;
  equivalent: boolean;
  testIds: string[];
  requirementIds: string[];
  gapType: string;
  gapExplanation: string;
  evidence: string;
}

export interface Recommendation {
  id: string;
  routeTo: string;
  gapType: string;
  action: string;
  target: string;
  mutantIds: string[];
  impact?: number;
}

export interface Mutation {
  total?: number;
  killed?: number;
  survived?: number;
  score?: number;
  requirements: {
    id: string;
    score?: number;
    killed?: number;
    survived?: number;
    status: string;
  }[];
  survivors: Survivor[];
  recommendations: Recommendation[];
}

export interface RunSummary {
  runDir: string;
  runId: string;
  project: string;
  requirements: Loaded<Requirement[]>;
  scenarios: Loaded<Scenario[]>;
  tests: Loaded<{ tests: Test[]; stubs: { scenarioId: string; reason: string }[] }>;
  confidence: Loaded<{ threshold?: number; calibrated: boolean; rows: Confidence[] }>;
  mocks: Loaded<MockDecision[]>;
  pilot: Loaded<Pilot>;
  mutation: Loaded<Mutation>;
}

const flatRecord = (o: Json): Record<string, string> =>
  Object.fromEntries(
    Object.entries(o).map(([k, v]) => [
      k,
      v && typeof v === 'object' && !Array.isArray(v)
        ? str((v as Json).status, JSON.stringify(v))
        : str(v, '-'),
    ]),
  );

function range(c: Json): string {
  const p = str(c.parameter, 'value');
  const lo = num(c.min);
  const hi = num(c.max);
  const unit = c.unit ? ` ${str(c.unit)}` : '';
  if (lo !== undefined && hi !== undefined) {
    return `${p}: ${c.min_inclusive === false ? '(' : '['}${lo} .. ${hi}${c.max_inclusive === false ? ')' : ']'}${unit}`;
  }
  return `${p}: ${str(c.kind, 'constraint')}${unit}`;
}

export function loadRun(runDir: string): RunSummary {
  const c1 = readJson(runDir, FILES.c1);
  const c2 = readJson(runDir, FILES.c2);
  const c3t = readJson(runDir, FILES.c3Tests);
  const c3c = readJson(runDir, FILES.c3Confidence);
  const c3m = readJson(runDir, FILES.c3Mocks);
  const c3p = readJson(runDir, FILES.c3Pilot);
  const c4 = readJson(runDir, FILES.c4);
  const subject = readJson(runDir, FILES.subject);

  const withId = [c1, c2, c3t, c4].find((l) => l.ok && typeof l.data.run_id === 'string');
  const runId = withId && withId.ok ? str(withId.data.run_id) : 'no run id yet';
  const firstSubject = subject.ok ? arr(subject.data.subjects)[0] : undefined;
  const project = firstSubject
    ? str(firstSubject.project, '?')
    : c1.ok
      ? str(obj(c1.data.source_document).name, '?')
      : '?';

  return {
    runDir,
    runId,
    project,
    requirements: map(c1, (d) =>
      arr(d.requirements).map((r) => {
        const selected = str(r.selected_candidate_id);
        return {
          id: str(r.requirement_id, '?'),
          original: str(r.original_text),
          final: str(r.final_text, str(r.original_text)),
          defects: arr(r.defects).map((x) => ({
            type: str(x.type, '?'),
            span: str(x.evidence_span),
            explanation: str(x.explanation),
            confidence: num(x.confidence),
          })),
          tier: str(r.tier, '-'),
          grounding: str(obj(r.grounding).status, '-'),
          evidence: arr(obj(r.grounding).evidence).map((e) => ({
            section: str(e.section, str(e.chunk_id, '?')),
            text: str(e.text),
            similarity: num(e.similarity),
          })),
          consistency: str(obj(r.consistency).status, '-'),
          candidates: arr(r.candidates).map((c) => ({
            id: str(c.candidate_id, '?'),
            text: str(c.text),
            scores: Object.fromEntries(
              Object.entries(obj(c.scores)).filter(
                (e): e is [string, number] => typeof e[1] === 'number',
              ),
            ),
            selected: str(c.candidate_id) === selected,
          })),
          checks: flatRecord(obj(obj(r.validation).checks)),
          validation: str(obj(r.validation).status, '-'),
          questions: arr(r.clarification_questions)
            .map((q) => str(q.question, str(q.text)))
            .concat(strs(r.clarification_questions))
            .filter(Boolean),
          decision: str(r.human_decision, '-'),
        };
      }),
    ),
    scenarios: map(c2, (d) =>
      arr(d.scenarios).map((s) => {
        const v = obj(s.verification);
        const { fully_verified: _fv, ...layers } = v;
        return {
          id: str(s.scenario_id, '?'),
          requirementId: str(s.requirement_id, '?'),
          name: str(s.scenario_name),
          type: str(s.scenario_type, '-'),
          outline: s.is_outline === true,
          featureFile: str(s.feature_file),
          line: num(s.line),
          constraints: arr(s.constraints).map(range),
          partitions: arr(s.equivalence_partitions).map(
            (p) =>
              `${str(p.validity, '?')}: ${str(p.description)}${p.representative !== undefined ? ` (e.g. ${str(p.representative)})` : ''}`,
          ),
          boundaries: arr(s.boundary_values).map(
            (b) => `${str(b.value)} (${str(b.position, '?')}) → ${str(b.expected, '?')}`,
          ),
          layers: flatRecord(layers),
          fullyVerified: v.fully_verified === true,
          mode: str(obj(s.generation).mode, '-'),
        };
      }),
    ),
    tests: map(c3t, (d) => ({
      tests: arr(d.tests).map((t) => {
        const v = obj(t.verification);
        return {
          id: str(t.test_id, '?'),
          scenarioId: str(t.scenario_id, '?'),
          requirementId: str(t.requirement_id, '?'),
          file: str(t.file),
          jestName: str(t.jest_full_name),
          strategy: str(t.strategy, '-'),
          categories: strs(t.assertion_categories),
          checks: flatRecord({
            syntactic: v.syntactic,
            referential: v.referential,
            traceability: v.traceability,
            semantic: obj(v.semantic).status,
          }),
          semantic: num(obj(v.semantic).score),
          repairRounds: num(t.repair_rounds),
          mockIds: strs(t.mock_decision_ids),
        };
      }),
      stubs: arr(d.stubs).map((s) => ({
        scenarioId: str(s.scenario_id, '?'),
        reason: str(s.reason, str(s.route_reason)),
      })),
    })),
    confidence: map(c3c, (d) => ({
      threshold: num(obj(d.formula).threshold),
      calibrated: obj(d.formula).calibrated === true,
      rows: arr(d.scenarios).map((s) => ({
        scenarioId: str(s.scenario_id, '?'),
        confidence: num(s.confidence),
        route: str(s.route, '-'),
        reason: str(s.reason),
        signals: flatRecord(obj(s.signals)),
      })),
    })),
    mocks: map(c3m, (d) =>
      arr(d.decisions).map((m) => {
        const dep = obj(m.dependency);
        const sym = str(dep.symbol);
        return {
          id: str(m.decision_id, '?'),
          dependency: `${str(dep.import_specifier, '?')}${sym ? `.${sym}` : ''}`,
          sideEffect: str(dep.side_effect, '-'),
          decision: str(m.decision, '-'),
          rule: str(m.rule_id, '-'),
          reason: str(m.reason),
        };
      }),
    ),
    pilot: map(c3p, (d) => {
      const s = obj(d.summary);
      const rows = arr(d.tests).map((t) => ({
        testId: str(t.test_id, '?'),
        buggy: str(t.buggy, '-'),
        fixed: str(t.fixed, '-'),
        outcome: str(t.outcome, '-'),
        message: str(t.outcome === 'false_alarm' ? t.fixed_message : t.buggy_message),
      }));
      const count = (o: string) => rows.filter((r) => r.outcome === o).length;
      return {
        label: str(s.label, 'pilot'),
        bugsDetected: num(s.bugs_detected_tests) ?? count('bug_detected'),
        falseAlarms: num(s.false_alarm_tests) ?? count('false_alarm'),
        noSignal: num(s.no_signal_tests) ?? count('no_signal'),
        rows,
      };
    }),
    mutation: map(c4, (d) => {
      const s = obj(d.summary);
      return {
        total: num(s.mutants_total),
        killed: num(s.killed),
        survived: num(s.survived),
        score: num(s.mutation_score),
        requirements: arr(d.requirements).map((r) => ({
          id: str(r.requirement_id, '?'),
          score: num(r.score),
          killed: num(r.killed),
          survived: num(r.survived),
          status: str(r.status, '-'),
        })),
        survivors: arr(d.survivors).map((m) => {
          const start = obj(obj(m.location).start);
          const end = obj(obj(m.location).end);
          const trace = obj(m.trace);
          const gap = obj(m.gap);
          return {
            id: str(m.mutant_id, '?'),
            file: str(m.file),
            line: num(start.line),
            column: num(start.column),
            endLine: num(end.line),
            endColumn: num(end.column),
            mutator: str(m.mutator, '?'),
            replacement: str(m.replacement),
            equivalent: m.equivalent === true,
            testIds: strs(trace.test_ids),
            requirementIds: strs(trace.requirement_ids),
            gapType: str(gap.type, '-'),
            gapExplanation: str(gap.explanation),
            evidence: str(gap.evidence),
          };
        }),
        recommendations: arr(d.recommendations).map((r) => {
          const t = obj(r.target);
          return {
            id: str(r.rec_id, '?'),
            routeTo: str(r.route_to, '?'),
            gapType: str(r.gap_type, '?'),
            action: str(r.action),
            target: [t.requirement_id, t.scenario_id, t.test_id]
              .map((x) => str(x))
              .filter(Boolean)
              .join(' › '),
            mutantIds: strs(r.mutant_ids),
            impact: num(r.predicted_impact),
          };
        }),
      };
    }),
  };
}

export function pct(v: number | undefined): string {
  return v === undefined ? '—' : `${Math.round(v * 1000) / 10}%`;
}

/** A few lines of a file in the run folder around the first line containing `needle` (for "show me the code"). */
export function snippet(
  runDir: string,
  rel: string,
  needle: string,
  before = 1,
  after = 14,
): string[] {
  const path = join(runDir, rel);
  if (!rel || !existsSync(path)) return [];
  const lines = readFileSync(path, 'utf8').split(/\r?\n/);
  const hit = lines.findIndex((l) => l.includes(needle));
  if (hit < 0) return [];
  // start at the test(...) / test.each(...) call that owns the hit, when there is one just above it
  let start = hit;
  for (let i = hit; i >= Math.max(0, hit - 12); i--) {
    if (/\b(test|it)(\.each)?\s*\(/.test(lines[i]!)) {
      start = i;
      break;
    }
  }
  return lines.slice(Math.max(0, start - before), Math.min(lines.length, hit + after));
}

/** One line of a file in the run folder (1-based), or undefined. */
export function sourceLine(
  runDir: string,
  rel: string,
  line: number | undefined,
): string | undefined {
  if (!rel || line === undefined) return undefined;
  const path = join(runDir, rel);
  if (!existsSync(path)) return undefined;
  return readFileSync(path, 'utf8').split(/\r?\n/)[line - 1];
}

/**
 * The source line with the mutant applied (Stryker locations: 1-based line and column, end exclusive).
 * Only for a change inside one line; otherwise undefined.
 */
export function mutatedLine(
  src: string,
  m: { line?: number; column?: number; endLine?: number; endColumn?: number; replacement: string },
): string | undefined {
  if (m.column === undefined || m.endColumn === undefined || m.endLine !== m.line) return undefined;
  const a = m.column - 1;
  const b = m.endColumn - 1;
  if (a < 0 || b < a || b > src.length) return undefined;
  return src.slice(0, a) + m.replacement + src.slice(b);
}
