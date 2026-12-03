# CampusCare consistency baseline diagnostic — 2026-11-23

**Evidence class:** synthetic software-behavior diagnostic; not independent research data.  
**C1 mode:** deterministic all-pairs consistency, lexical grounding.  
**Fixture:** `test-documents/CampusCare_SRS_Test_Document.docx`  
**SHA-256:** `203c2b8fd18db7e31beda432f3a6f7fb3aa99e8215579c39b5055023b7045805`

## Result

The local CLI extracted 25 items and enumerated all `25 × 24 / 2 = 300` unordered pairs. Every pair received `classification=unassessed`, `analysis_state=unassessed`, and the same explanation: **“No supported comparison rule matched both requirements; no consistency conclusion is inferred.”** The analyzer reported `pairs_analyzed=0`, `pairs_unassessed=300`. This means the all-pairs loop ran; it does not mean that pair comparison was skipped or that pairs were shown to be unrelated.

For this report, a readable pair key is derived as `smaller_requirement_id::larger_requirement_id` (for example `REQ-EX-011::REQ-EX-025`). This key is for audit reference only; the current diagnostic JSON stores the two requirement IDs, not a separate `pair_id` field. The generated baseline artifacts are in the ignored directory `.pytest-tmp/stage-a-baseline/run/c1/`.

## Same-fixture lexical/RAG diagnostic

The actual checked-in synthetic DOCX was run in both supported initial-analysis modes with fresh ignored output directories and explicit registries. The timed CLI invocations measured 1.25 seconds for lexical mode and 45.77 seconds for RAG mode on this machine; the RAG measurement includes loading local CPU weights and should not be generalized as a benchmark. Reproduction commands (use fresh output and registry paths on each run):

```powershell
packages/c1-requirement-quality/.venv/Scripts/python.exe -m c1_requirement_quality.cli run --srs test-documents/CampusCare_SRS_Test_Document.docx --out .pytest-tmp/stage-a-lexical-timed/run --run-id RUN-FIXTURE-STAGE-A-CAMPUSCARE-LEXICAL-TIMED --registry .pytest-tmp/stage-a-lexical-timed/registry.json
packages/c1-requirement-quality/.venv/Scripts/python.exe -m c1_requirement_quality.cli run --srs test-documents/CampusCare_SRS_Test_Document.docx --out .pytest-tmp/stage-a-rag/run --run-id RUN-FIXTURE-STAGE-A-CAMPUSCARE-RAG --registry .pytest-tmp/stage-a-rag/registry.json --grounding-mode rag
```

| Measure | Lexical mode | RAG mode |
|---|---:|---:|
| Extracted items | 25 | 25 |
| Grounding requirement statuses | supported: 25 | supported: 8; unsupported: 17 |
| Quality findings | 4 | 4 |
| Tier 2 | 25 | 25 |
| Pair results | 300 unassessed | 300 unassessed |
| Grounding runtime | 1.25 s whole CLI run | 45.77 s whole CLI run |

The RAG path ran local `sentence-transformers/all-MiniLM-L6-v2` at pinned revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` and `cross-encoder/nli-deberta-v3-small` at pinned revision `fa2804872c3b4bd748f38c0185cc85775361e735`; both were loaded from existing local caches with local-only loading. Rule-based fact extraction produced 29 facts; top-5 retrieval returned 145 evidence candidates. DeBERTa ran conditionally on 21 facts; those facts remained `INCONCLUSIVE` under uncertain applicability, while 8 were supported by symbolic explicit-obligation matching. The diagnostic artifact contains 24 accepted/attributed evidence entries and no inference errors. A raw NLI “contradiction” under uncertain applicability was retained as inconclusive rather than promoted to a contradiction. No hosted service or download was used.

These outputs compare behavior, coverage/abstention, evidence attribution, and local runtime only. They do not establish which mode is more accurate: there are no independent labels. RAG does not participate in the pair-consistency analyzer, so the 300 pair results are identical in both runs.

## Root cause in current rules

`analysis/consistency_analyser.py::_pair_result()` has a narrow set of positive comparison paths:

1. Explicit authoritative policy-definition templates match on literal subject, predicate/action, unit, condition, and definition form; identical values are consistent and differing values are policy conflicts.
2. Identical normalized obligation tokens are consistent.
3. Numeric constraints are compared when the rest of the obligation core matches. Different condition scopes remain unassessed; missing/different units can be potential conflicts; disjoint intervals conflict and overlapping intervals are consistent.
4. Explicit opposite negation or selected opposing verbs (`allow/deny`, `enable/disable`, `accept/reject`, `include/exclude`) are compared when the normalized polarity cores match and conditions match.
5. Any pair not matching those structures falls through to the generic unassessed result.

There is no general semantic relatedness, actor/object equivalence, paraphrase, exception/precedence, cross-cutting-policy, or contextual scope resolver in this pair analyzer. It does not use the RAG retriever or NLI model. Therefore its generic result cannot distinguish genuinely independent obligations from semantically overlapping obligations whose wording does not fit a supported rule. The “reason” is the unsupported comparison pattern, not a human-verified account of why a pair is unrelated.

## Categories for human triage

The following are **review candidates**, not labels or analyzer-detected conflicts. Each was selected by reading the original fixture text. No pair is being reclassified by this report.

| Candidate category | Pair key | Source-grounded example | Why the deterministic analyzer abstains / what a reviewer would need |
|---|---|---|---|
| Cross-cutting channel policy | `REQ-EX-011::REQ-EX-025` | FR-11: “send SMS reminders to every student 24 hours before an appointment.” Paragraph-51: “University email is the only approved outbound notification channel for the pilot.” | Different action and object tokens, and the second item was extracted as a requirement despite being an interface/constraint paragraph. A reviewer must confirm the same pilot/time scope, whether “only approved” excludes SMS, and whether the paragraph is authoritative. This is a plausible policy interaction, not a confirmed contradiction in this report. |
| Overlapping appointment-count constraints | `REQ-EX-003::REQ-EX-015` | FR-03: “reserve one available appointment slot.” FR-15: “reserve up to three future appointments at once.” | Different numeric expressions and lexical cores; the rule does not normalize “one slot per operation” against “maximum simultaneous future bookings.” A reviewer needs the meaning of “one,” “at once,” and whether these are compatible limits. |
| Availability lifecycle wording | `REQ-EX-002::REQ-EX-007` | FR-02 displays “available appointment slots”; FR-07 lets an adviser “create, modify and remove their future available slots.” | Shared adviser/available-slot language, but display and authoring are distinct actions. This may be unrelated or may require state/visibility consistency; the analyzer does not establish either. |
| Role and account-state policy | `REQ-EX-007::REQ-EX-016` | FR-07 permits an adviser to manage future slots; FR-16 lets an administrator deactivate an adviser account, “preventing new slots from being published by that account.” | No shared normalized obligation core. Review would need lifecycle semantics, whether deactivation blocks only new publication, and whether modification/removal remain allowed. |
| Measured versus vague performance | `REQ-EX-017::REQ-EX-018` | NFR-01 specifies 3 seconds for at least 95% of requests with 100 active users; NFR-02 says “fast and reliable during busy periods.” | The rule does not bind “fast” or “busy periods” to the numeric load/latency scope. A reviewer must not infer that the vague statement means the NFR-01 threshold. |

These examples show that “all 300 genuinely unrelated” is not supported. Some appear separate; some share terms but likely describe different operations; some have plausible scope or policy interactions. The current implementation leaves all of those distinctions unresolved. It also does not prove any listed example is a conflict.

## Is Tier 2 expected?

Yes, under the current policy. `analysis/tier_classifier.py::classify_tier()` requires all peer pairs to be analyzed and consistent, no peer pairs for a one-requirement document, or complete current adopted review coverage. For each of these 25 items, 24 peer pairs are unassessed, so the consistency uncertainty criterion prevents Tier 1. The RAG diagnostics also show only 8/25 requirements supported and 17/25 unsupported under the stricter RAG grounding path. The lexical path reported grounding support for all 25, but it still classified all 25 Tier 2. There are also 4 quality findings in the baseline. Tier 2 is thus expected, not evidence by itself of a tier-classifier defect.

## Defect, missing feature, or limitation?

- **Expected conservative behavior:** unmatched pairs remain unassessed rather than being mislabeled consistent.
- **Current capability limitation:** the analyzer’s rule set is deliberately narrow and cannot assess semantic overlap, role/condition relationships, or policy interactions outside its exact templates.
- **Possible data/ingestion issue:** extracted item `REQ-EX-025` is a paragraph combining interface context, an authentication integration note, an outbound-channel policy, and a product exclusion; it is not formatted as a requirement. It inflates pair count and combines separate obligations. This should be reviewed as an extraction/classification problem, not “fixed” by treating the text as one ordinary requirement.
- **No demonstrated general bug:** the observed all-unassessed result follows the explicit fallback branch. The output alone cannot establish that every one of the 300 pair outcomes is a bug.

## Minimal follow-up

1. Human adjudicators triage the five sample pairs above against the full source and record applicability, scope, evidence, and uncertainty in the draft pair template.
2. Review extraction of Paragraph-51 and any cross-cutting context before treating extracted item counts as requirement counts.
3. Expand the consistency test matrix with real, independently labeled examples for paraphrased actors/actions, scope/conditions, channel restrictions, and numeric constraints expressed differently.
4. Only then design bounded semantic candidate-pairing or structured comparison; preserve unassessed/abstention and do not let similarity or NLI alone clear a deterministic conflict.

No production code or consistency labels were changed to produce this report.
