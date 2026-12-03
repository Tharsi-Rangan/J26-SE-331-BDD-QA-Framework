# C1 Research Implementation Contract — Codex Instructions

> **Scope:** This `AGENTS.md` governs work inside `packages/c1-requirement-quality/` of the J26-SE-331 repository. It does not authorize changes to C2/C3/C4 without a separately reviewed integration plan.
>
> **Project:** Requirement-Driven BDD Test Generation and Mutation-Guided QA Evaluation (J26-SE-331).
>
> **Component:** C1 — Grounded Requirement Quality Analysis and Refinement.
>
> **Document role:** Research intent + engineering constraints + verification protocol. **Not evidence that a feature is already implemented or effective.** The checked-out code, tests, and reproducible experiment outputs establish current behavior.

## 1. Mission and research question

Build a trustworthy, explainable, human-controlled C1 workflow that transforms a natural-language Software Requirements Specification (SRS) into traceable, validated, BDD-ready requirements **without silently inventing facts**. Check each requirement against its source and other requirements. Publish only requirements satisfying the current evidence, quality, consistency, meaning, readiness, and human-authorization policies.

Research question from the updated C1 plan:

> Can an LLM-assisted requirement refinement system that separates grounded fixes from fabricated guesses, validates suggestions against downstream testability, and checks requirements against the rest of the document produce measurably better refinement outcomes than existing single-pass requirement-quality checkers?

**Boundary:** C1 is the upstream quality gate. C2 generates BDD/Gherkin scenarios. C3 handles executable test skeletons and mocking decisions. C4 handles mutation-based adequacy evaluation. Do not implement the other components inside C1 merely to make a demo appear complete.

## 2. Evidence hierarchy and anti-hallucination rules

1. **Current repository source and contracts** determine what is implemented; trace actual imports and function calls. Historical reports are supporting evidence only.
2. **TAF-J26-SE-331.pdf** defines the approved group scope and C1-to-C2 boundary. **Latest UPDATED Component 1.pdf** defines the more ambitious three-pillar C1 research plan. If these conflict, flag the difference rather than silently choosing one.
3. The Codex audits dated 2026-11-23 identify implementation boundaries. Reconfirm them in the current checkout before modifying code.
4. Uploaded papers support literature claims, not claims about what our code currently does. Never invent citations, results, datasets, functions, files, thresholds, model outputs, or implementation status.
5. Distinguish **IMPLEMENTED**, **TESTED WITH MOCKS**, **TESTED WITH REAL LOCAL MODEL**, **TESTED WITH REAL HOSTED MODEL**, **EVALUATED ON INDEPENDENT LABELS**, **PLANNED**, and **NOT VERIFIED**.
6. Never call an unassessed requirement pair 'consistent'; never call a source-similar passage 'entailed' without verification; never call a proposed rewrite 'approved'; never call a published artifact 'BDD outcome validated' without real C2 output.
7. Never fabricate human annotations, stakeholder answers, reviewer identities, execution results, citations, or benchmark scores. Synthetic fixtures are allowed for software tests but must be labeled **synthetic** and excluded from claims about real-world effectiveness.
8. Before making a change, inspect relevant code and report the current path, intended behavior, failure mode, and test plan. Prefer minimal, reversible changes.
9. Do not bypass source integrity, consent, candidate receipts, human review, approval, or publication controls to make a test/demo pass.
10. Never modify or delete user data, committed source archives, experiment results, or original SRS documents without explicit authorization.

## 3. Three novelty pillars — REQUIRED outcomes

### N1 — Grounded Requirement Refinement

**Goal:** Differentiate safe structural edits from factual additions requiring source evidence or human clarification. Each candidate must be linked to original requirement ID, source coordinates/quotes, relevant retrieved evidence, active clarification answers, and a reproducible validation decision.

**Required behaviors:**
- Parse and archive SRS; preserve original text and stable traceable IDs.
- Detect wording defects and missing actor/action/constraint/testability signals.
- Retrieve evidence from the archived SRS where the selected grounding mode supports it.
- Verify claims, identify unsupported additions, and keep uncertainty explicit.
- Ask narrow clarification questions only when evidence does not establish a necessary fact.
- Record whether support came from **original SRS**, **authenticated human clarification**, or **other explicitly approved context**; never relabel human answers as original-source evidence.
- Revalidate the exact candidate and current peer set after changes.
- Keep unresolved or semantically unproven candidates blocked or requiring a defined human resolution; never silently fill missing values.

**Research evidence needed:** independently labeled grounding/support and fabricated-addition judgments, traceability correctness, meaning-preservation judgments, precision/recall where applicable, fabrication rate, and error examples.

### N2 — Multi-Candidate Rewriting with Independent C1 Validation

**Goal:** Generate up to two or three useful candidate rewrites when feasible, independently validate each within C1, compare only eligible candidates transparently, recommend a best-supported option, and require explicit human approval before publication. Actual C2 scenario outcomes are a separate downstream evaluation; they are not required to complete this C1-internal methodology.

**Required behaviors:**
- Generate up to two or three candidate variants when useful; preserve the original as an eligible candidate when appropriate. Do not invent facts or force a minimum candidate count.
- Run independent C1 quality, grounding, meaning, consistency, and BDD-readiness gates for each candidate.
- Keep candidate identity/version, source provenance, and rejection reasons.
- Compare eligible candidates using explicit, reproducible C1 criteria; do not treat a heuristic score as verified correctness.
- Recommend a best-supported **eligible** candidate with an explanation; do not auto-approve or publish.
- Keep candidate selection, explicit human approval, controlled publication, and export to C2 separate.

**Research evidence needed:** independently judged grounding/support, unsupported additions, meaning preservation, quality, consistency, and readiness; reproducible baseline vs multi-candidate comparisons, failure analysis, and clear abstention/rejection accounting. Do not claim C2 outcomes without actual C2 execution and separately labeled scenario-quality judgments.

### N3 — Cross-Requirement Consistency

**Goal:** Detect contradictory obligations across requirements while preserving context, evidence, and uncertainty.

**Required behaviors:**
- Enumerate or shortlist relevant requirement pairs with explicit coverage accounting.
- Detect supported numeric/policy/permission conflicts and record requirement IDs, spans, actor, action, object, unit, scope, condition, and evidence.
- Distinguish `conflict`, `consistent_within_scope`, `not_applicable`, and `unassessed` according to the current contract; never infer consistency from a low similarity score.
- Use embeddings/NLI or structured extraction only as evaluated aids, not automatic authority to erase a deterministic conflict.
- Preserve raw analyzer findings and journaled reviewer decisions separately.
- Allow a confirmed conflict to become resolved **only** through a validated text correction or a new, explicit, evidence-backed, versioned resolution policy that preserves the original finding and invalidates on source/text/context changes.
- Recompute affected peer relationships and revoke stale approvals before publication.

**Research evidence needed:** labeled real requirement pairs and a separately labeled planted-conflict stress set, conflict precision/recall/F1, abstention/coverage, false-positive and false-negative analysis, runtime scaling.

### Supporting mechanism — Tiered human acceptance (not a fourth novelty pillar)

- **Tier 1:** Current quality, grounding, consistency, and readiness gates meet the policy; preservation or narrow safe refinement may be eligible for review.
- **Tier 2:** Missing/uncertain evidence, quality defects, open clarification, or incomplete verification; do not equate every Tier 2 with a required stakeholder question.
- **Tier 3:** Explicit supported serious conflict or applicable high-risk blocker under the current tier policy; human review and verified resolution are required.
- Tier assignment is deterministic policy, **not a trained ML classifier**. A tier is **not** authorization to publish. Preserve current separate candidate selection, approval intent, and explicit publication.

## 4. Current implementation facts to recheck before work

These are **2026-11-23 audit observations**, not permanent guarantees:

- CLI entry point: `c1_requirement_quality.cli:main`; Textual UI in `tui.py`, legacy Wizard in `wizard.py`, shared `DemoSession` in `demo_workflow.py`.
- Ingestion supports DOCX, PDF, Markdown, TXT, JSON through `ingest/dispatcher.py` and format loaders; persistent IDs via `requirement_registry.py` in current CLI path.
- Default initial analysis uses rule-based quality checks, **lexical grounding**, deterministic all-pairs consistency, and deterministic tier classification. RAG is an explicit alternate mode.
- DistilBERT defect scores are **optional advisory diagnostics**, not default authoritative tier labels; the local checkpoint's training/evaluation generalization is not established.
- In explicit RAG mode, MiniLM retrieves chunks and a symbolic verifier may use DeBERTa NLI conditionally; retrieval similarity alone is not factual support.
- `rag/candidate_validation.py` produces candidate-specific source-evidence receipts. A receipt **does not by itself** establish meaning preservation, BDD readiness, or approval.
- A **specialized journal-backed RAG review → approval-intent → publication** path exists (`demo_workflow.py`, `rag/publication.py`). The ordinary `refine`/standalone candidate command rejects RAG contexts **intentionally**; do not remove these guards or silently downgrade to lexical checks. Unify paths only by reusing authenticated receipt and publication checks.
- Standalone `consistency_review.py` / `pair_applicability.py` artifacts are audit-only (`decision_effect: none`). `effective_consistency.py` has a separate journal-adopted review route with **limited** workflow effect on uncertain pairs. Confirmed conflicts remain sticky; they cannot be dismissed with ordinary `not_applicable` review.
- Revalidation recomputes current peer consistency and can invalidate stale approvals. No automatic infinite candidate-regeneration loop was identified. Candidate retries require explicit action; bounded state convergence must remain bounded.
- C1 currently exports a C2-compatible JSON artifact but **does not call C2 or use real C2 scenario outcomes to rank rewrites**.
- Hosted Groq Qwen generation is opt-in; historical evidence includes a real Groq request, but current availability is not verified. HF fallback requires configuration. Local privacy prerequisites fail closed when unavailable.
- A 2026-11-23 audit collected 1,994 pytest cases; this was **collection**, not a current full passing run. Historical runs reported 1,274 passed plus a separate 40-case provider suite. Do not conflate historical counts with current validation.
- No independently labeled gold dataset or defensible current accuracy/F1/fabrication-rate results were established by the audits.

## 5. Models and techniques — explicit purposes

| Technique/model | Type | Role | Decision authority / constraints |
|---|---|---|---|
| Regex and deterministic rules | Symbolic NLP | Ingestion heuristics, obvious smells, numeric/permission patterns, clarification templates | Explainable baseline; incomplete language coverage |
| Local `distilbert-requirement-defects` | Fine-tuned encoder classifier (DL/ML) | Optional five-label requirement defect scores | Advisory unless a separately validated, versioned policy is approved; uncalibrated |
| `sentence-transformers/all-MiniLM-L6-v2` | Embedding encoder (DL) | Semantic retrieval and optional similarity | Retrieval ranking, **not** proof of entailment or contradiction |
| `cross-encoder/nli-deberta-v3-small` | NLI encoder/cross-encoder (DL) | Conditional entailment/contradiction verification for grounding | Verify thresholds and policy; NLI outputs not automatically calibrated |
| Qwen via Groq / optional HF Router | Generative LLM | Opt-in clarification and candidate proposals | Never approves, resolves conflicts, or publishes; consent and privacy boundary required |
| Presidio + spaCy / regex | Local PII/secret detection | Mask sensitive spans before authorized cloud dispatch | Fail closed when required dependencies are absent; never claim perfect anonymization |
| GLiNEREL 72m/128m/314m | **Proposed**, encoder entity/relation extractor | Possible actor/action/constraint, relation, or PII feature extraction | **Not integrated.** Benchmark against existing rules first; no automatic contradiction authority |

Do not casually call all compact encoders "SLMs". Distinguish encoder classifiers/embedders from generative small language models and LLMs. Do not download, install, fine-tune, or swap models without a documented baseline, resource budget, license review, and explicit authorization.

## 6. Canonical user workflow and loops

1. User selects a local SRS; system archives and hashes source, parses it, and assigns traceable requirement IDs.
2. System runs selected initial quality, grounding, consistency, tier, and readiness analyses; records mode and model provenance.
3. User reviews grouped queues: eligible, missing information, unassessed evidence/pairs, and confirmed conflicts.
4. For each affected requirement, source evidence is consulted first. If needed, a human supplies a scoped clarification; candidate generation is deterministic by default and LLM-assisted only with explicit authorization.
5. Every candidate receives independent current validation: source support, meaning/obligation preservation, quality, peer consistency, and BDD readiness. Failures remain blocked; no auto-approval.
6. User selects, edits, rejects, defers, or reopens. A changed candidate/answer/source/peer/policy invalidates stale evidence or approval as required and triggers recomputation.
7. Eligible candidates require explicit human approval intent and controlled publication. Preserve journal, source integrity, receipt bindings, and final-peer-set rechecks.
8. Export versioned, traceable C1 artifacts for C2 and review reports. Do not claim C2 was executed unless actual C2 outputs are recorded.

**Loop rules:** Initial analysis runs per input/run; all-pairs consistency has up to `n(n-1)/2` unique pairs. Refinement is event-driven and repeats only on explicit change/review; no invented fixed iteration count. Bounded convergence and fail-closed rejection remain intact. A blocked requirement must not stop safe, authorized publication of independent eligible requirements where the existing policy permits selective publication.

## 7. Source/data and research evaluation protocol

**Planned sources from updated C1 plan (verify access, provenance, and licensing):** PURE SRS corpus; FR/NFR and NICE/Augmented PROMISE datasets; independently annotated subset of approximately 100–150 real requirements; approximately 15–25 before/after pairs; approximately 15–20 deliberately planted contradiction pairs. These are **targets**, not claims that datasets have been acquired or labeled. Do not treat synthetic or deliberately planted cases as independent real-world evidence.

Before making performance claims:

- Freeze dataset versions, document inclusion/exclusion criteria, source licenses, document/requirement split, and any leakage risks.
- Define annotation schema and guideline for requirement boundaries, defect labels, evidence support, fabrication, meaning preservation, readiness, conflict type, pair scope, and C2 scenario outcomes.
- Use independent human labels and report agreement (e.g., Cohen's kappa when applicable); adjudicate disagreements without altering predictions after seeing labels.
- Preserve train/validation/test separation at the **document/project** level where possible; never use evaluation examples to tune and then report them as untouched test data.
- Compare (A) rules-only baseline, (B) single-pass LLM checker where authorized and reproducible, (C) full grounded multi-candidate cross-checked C1; add ablations for retrieval, NLI, classifier, consistency, and C2 outcome selection.
- Report precision, recall, per-class and macro-F1, coverage/abstention, fabrication rate with explicit independent denominator and labeling rule, contradiction precision/recall, C2 scenario completeness/boundary coverage, latency and peak memory. Report confidence intervals when sample size permits; do not invent improvement.
- A test that exercises a model on synthetic input is an integration smoke test, **not** a measured accuracy result. `evaluation.py` only computes credible metrics after valid gold labels are supplied.
- Never create fake human review records or use LLM-generated labels as independent ground truth.

## 8. Engineering and privacy invariants

- **Source immutability:** never overwrite the original SRS. Maintain source hashes, coordinates, requirement IDs, and version ancestry.
- **Fail closed:** missing model, privacy detector, evidence receipt, invalid signature, changed source/policy, or incomplete peer review cannot silently become approval.
- **Human-in-the-loop:** separate candidate suggestion, selection, approval, and publication. Keep journaled reviewer identity, rationale, and confirmation.
- **Consistency safety:** preserve deterministic conflict findings even if a valid human resolution is later added. Never clear a confirmed conflict with a generic button or unbound rationale.
- **Meaning preservation:** source-supported is not automatically semantically equivalent; record explicit changes and authorized human clarification separately.
- **External processing:** no confidential SRS, secrets, API keys, or personal information sent to external providers without configured privacy controls and explicit source-bound recipient consent. Never log secret values or unmasked payloads.
- **Data access:** do not assume the uploaded PDFs are inside the repository. If necessary source documents are absent, request them or state what cannot be verified.
- **Compatibility:** preserve current public CLI, Textual UI, artifact contracts, and C2 consumers unless a migration is explicitly approved.
- **Model budgets:** do not automatically load every model for every requirement; prefer task-specific, lazy loading and measured runtime/memory.
- **Safe tests:** use existing virtual environment and cached models; no network, package installation, model downloads, destructive cleanup, or real provider calls without explicit authorization.

## 9. Execution plan — do work in reviewable stages

For each stage: (1) inspect current code; (2) write a short implementation plan with exact files and safety risks; (3) implement the smallest coherent change; (4) add positive, negative, stale-state, and regression tests; (5) run relevant tests to completion; (6) summarize actual outcomes and blockers. Do not start a new high-risk stage if the previous stage's safety regressions are unresolved.

**Stage A — Baseline and evidence:** Re-run focused tests and document exact active lexical/RAG paths; freeze dataset and annotation protocol; collect real baseline errors. Do not claim the current 1,994 discovered cases pass until run.

**Stage B — N1 complete functional path:** Preserve existing authenticated RAG review/publication route; unify other interfaces only if they can consume the same trusted candidate-specific receipt and replay checks. Test stale evidence, source changes, peer changes, semantic changes, interrupted publication, and resume.

**Stage C — N3 consistency:** Define a versioned, evidence-backed conflict-resolution policy for limited verifiable bases (or keep confirmed conflicts blocked). Preserve original findings, require reviewer identity, revalidate peers, and invalidate approvals on changes. Evaluate semantic pair-detection coverage against labeled pairs before adding models.

**Stage D — Separate downstream C2 outcome evaluation:** If pursued, agree on an actual C1→C2 evaluation contract; instrument candidate→scenario provenance; run real C2 outcomes and compare eligible candidates. This is a separate downstream evaluation and is not a prerequisite for the C1-internal N2 methodology above. If C2 is unavailable, report the dependency blocker; mocks do not establish downstream improvement.

**Stage E — Research evaluation and reporting:** Run independent baselines/ablations and record precision/recall/F1, fabrication, contradiction, BDD outcomes, latency, memory, and limitations. Produce reproducible scripts, data manifests, and factual report tables.

**Stage F — Optional model experiment:** Only after Stage E baselines, test GLiNEREL against actual extractor errors. Adopt it only if it improves independently measured outcomes within resource/privacy budgets.

**Time-box rule:** A request to finish "today" is a priority signal, not permission to skip evidence, tests, user approvals, or dependencies. Report what was completed today and what remains blocked. Never claim the entire research is finished when independent labels, actual C2 results, or necessary human review are missing.

## 10. Definition of done

A feature is **implemented** only if reachable from the supported UI/CLI path, documented, and protected by positive/negative tests. A novelty pillar is **research-validated** only when it has independently labeled data, a reproducible comparison against defined baselines, real outputs, and reported limitations.

Before reporting completion, provide:

1. Exact changed files and functions; no undocumented scope expansion.
2. Workflow proof from real supported entry point through final artifact, with actual command/config and provenance.
3. Full test command, pass/fail/skip counts, and any interrupted runs; separate mock/local/hosted inference.
4. Model IDs, mode, dependencies, consent/privacy status, and whether a real model executed.
5. Evidence-linked results for N1, C1-internal N2, and N3; if not demonstrated, mark **NOT VERIFIED / BLOCKED**, never "done". Report downstream C2 outcome validation separately and only when actual C2 outputs and independent scenario judgments exist.
6. Dataset manifests, annotation guidelines, metrics scripts, baseline/ablation results, and reproducibility notes.
7. Security/privacy and source-integrity checks; evidence of safe approval and publication.
8. A concise **Implemented / Tested / Evaluated / Remaining** status table.

## 11. Codex response format for every coding session

Return these headings:

- **Scope and inspected evidence** — actual paths, current behavior, assumptions and unresolved questions.
- **Plan** — smallest implementation and risks.
- **Changes** — exact files/functions and rationale.
- **Verification** — commands, outcomes, mocked vs real execution, safety negative tests.
- **Research evidence** — what the change does and does not establish for N1/N2/N3.
- **Remaining blockers** — including human labels, C2 dependencies, privacy prerequisites, model availability.
- **Next recommended step** — one bounded task, no unapproved model addition.

**Final rule:** Correct, reproducible, source-grounded work is more important than making the project appear complete. Do not trade safety, traceability, or research integrity for speed.
