# CampusCare consistency update — Stage C.2

**Evidence class:** synthetic software behavior diagnostic; not independently labeled research data.  
**Fixture:** `test-documents/CampusCare_SRS_Test_Document.docx`  
**Source SHA-256:** `203c2b8fd18db7e31beda432f3a6f7fb3aa99e8215579c39b5055023b7045805`  
**Analysis mode:** lexical grounding with deterministic all-pairs consistency. No hosted service or model participated in the CLI runs.

## Before and after

The baseline is the preserved Stage C run (`RUN-20261123-120000-sc01`) with deterministic policy `deterministic-consistency-policy-definitions-v2`. The updated run is `RUN-20261123-121000-sc02`, using policy `deterministic-consistency-policy-definitions-v3`.

| Measure | Before | After |
|---|---:|---:|
| Extracted requirements | 25 | 25 |
| Enumerated pairs | 300 | 300 |
| Confirmed conflicts | 0 | 0 |
| Verified consistent pairs | 0 | 0 |
| Verified not-applicable pairs | 0 | 0 |
| Potential conflicts requiring review | 0 | 3 |
| Insufficient-evidence / unassessed pairs | 300 | 297 |
| Structured applicability: potentially related | not emitted | 14 |
| Structured applicability: insufficient evidence | not emitted | 286 |
| Prioritized review pairs | 67 | 74 |
| Tier distribution | Tier 2: 25 | Tier 2: 25 |
| CLI wall time observed | about 0.96 s | about 1.26 s |

All 300 pairs still require human disposition before pair coverage is complete. The 74 prioritized cases are a queueing aid; the remaining 226 pairs are retained and viewable. Zero automatically verified non-applicable pairs is intentional: absence of a detected conflict does not establish non-applicability.

Observed wall times are single local invocations, not a benchmark. Run outputs are under the ignored `.pytest-tmp/c1cc-stagec/` directory; the baseline and after artifacts were preserved separately.

## Evidence-linked changed cases

The updated deterministic analyzer labels three pairs `potential_conflict`, not `conflict`. Each result includes exact source spans and requires human review:

| Pair | Evidence | Result and limitation |
|---|---|---|
| `REQ-EX-011` / `REQ-EX-025` | “SMS” versus “email is the only approved outbound notification channel” | Potential channel-policy interaction. Whether the SMS requirement shares the pilot-only scope is not established. |
| `REQ-EX-003` / `REQ-EX-015` | “reserve one available appointment slot” versus “reserve up to three future appointments at once” | Potentially related numeric scope. A per-reservation slot count may coexist with a simultaneous future-appointment maximum; compatibility is not inferred. |
| `REQ-EX-017` / `REQ-EX-018` | “respond to appointment searches within 3 seconds” versus “fast and reliable during busy periods” | Potentially related performance statements. The qualitative statement is not equated to the measured threshold or request scope. |

Other 297 pair outcomes remain unassessed. The applicability diagnostic marks 14 pairs potentially related based on explicit actor/action/object-or-feature/condition/numeric signals and 286 as insufficient evidence. These are relevance diagnostics, not consistency verdicts. No automatic `not_applicable` classification is produced.

## Semantic diagnostic

An in-memory, local-only `sentence-transformers/all-MiniLM-L6-v2` run embedded all 25 original requirements and produced 300 pair scores. The three investigation pairs scored 0.755016 (reservation), 0.321461 (channel policy), and 0.462698 (performance). The highest-scoring pair was `REQ-EX-012` / `REQ-EX-013` at 0.861043.

The scores can help order review, but the low channel-policy score alongside direct textual evidence shows why a low score cannot exclude a meaningful interaction. No threshold was selected and no similarity score affected a deterministic outcome. The cached DeBERTa NLI component was inspected but not applied as a pair classifier: its current evidence-verification path is directional and does not define an independently validated pair-applicability or contradiction policy.

## Reproduction

Run from `packages/c1-requirement-quality` using fresh output and registry paths:

```powershell
& '.venv/Scripts/python.exe' -m c1_requirement_quality.cli run --srs '../../test-documents/CampusCare_SRS_Test_Document.docx' --out '.pytest-tmp/c1cc-stagec/run-before' --run-id 'RUN-20261123-120000-sc01' --registry '.pytest-tmp/c1cc-stagec/registry-before.json'
& '.venv/Scripts/python.exe' -m c1_requirement_quality.cli run --srs '../../test-documents/CampusCare_SRS_Test_Document.docx' --out '.pytest-tmp/c1cc-stagec/run-after' --run-id 'RUN-20261123-121000-sc02' --registry '.pytest-tmp/c1cc-stagec/registry-after.json'
```

No accuracy, precision, recall, F1, or real-world effectiveness claim follows from these synthetic diagnostics. Independent labeled pair data is still required.
