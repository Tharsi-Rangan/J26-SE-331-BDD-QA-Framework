# C1 Unified Research Evaluation Plan — Stage F.1 Draft

**Status: DRAFT FOR RESEARCH-LEAD AND DATA-OWNER REVIEW. No source selected, downloaded, or annotated.**
**Prepared:** 2026-12-03

## 1. Purpose and current readiness

This plan covers N1 grounded refinement, C1-internal N2 candidate validation, and N3 cross-requirement consistency. It does not evaluate C2 scenario outcomes. Existing C1 code, blank forms, and internal validator outputs are not independent correctness evidence.

Current relevant paths inspected: `refinement.py`, `rewrite_generator.py`, `rag/candidate_validation.py`, `grounding_analyser.py`, `analysis/quality_analyser.py`, `analysis/consistency_analyser.py`, `analysis/bdd_readiness.py`, `evaluation.py`, and `pair_evaluation.py`.

| Pillar | Current evaluation support | Key readiness gap |
|---|---|---|
| N1 | `evaluation.py` compares selected requirement-level labels to a C1 report; claim-level support, unsupported additions, attribution, meaning, and readiness-change labels exist only as draft fields/instructions. The supported candidate CLI is lexical-only; the authenticated RAG candidate review route is in `DemoSession`. | No evaluator-only ungrounded proposal runner or N1 claim-level prediction/annotation joiner is implemented. Need approved schema and a scorer joining blinded human claim judgments to frozen, separately retained validator outputs. Do not bypass production guards to create the ungrounded control. |
| N2 | Candidate sidecar records generated, ranked, rejected, reasons, and heuristic ranking; validators do not establish correctness. | Public API hard-coded 3 proposals, preventing a matched single-candidate control. Fixed below with bounded `--max-candidates 1..3`. No candidate-review scorer yet. |
| N3 | `pair_evaluation.py` scores human labels, selective conflict metrics, abstentions, applicability, and review ranking; it verifies v3 diagnostics against source-bound requirements. | It is single-document and current-policy-bound. A v2-versus-v3 comparison runner using shared frozen gold labels is still needed before reporting comparative N3 metrics. |

The N3 baseline is available in the parent commit as `deterministic-consistency-policy-definitions-v2`; current uncommitted analyzer changes identify v3. Stage C.2 diagnostic artifacts are synthetic and demonstrate changed outputs only, not accuracy.

## 2. Dataset shortlist and rights status

No reviewed source is cleared here as a complete real-SRS research corpus. A dataset-level license does not prove that a depositor held rights to every source document. Use the source-specific ledger in `n3-dataset-provenance-and-licensing-checklist-v1.md` before copying, annotating, or publishing quotations.

| Candidate / release | Evidence and possible use | Rights and provenance decision |
|---|---|---|
| **RE-E2E v1**, Zenodo DOI `10.5281/zenodo.22815961`, mirrored as `YJmlexpert/RE-E2E` | 47 human-written SRS records (29 normalized to IEEE 830-1998, 18 to IEEE 29148-2018); JSON sections and project IDs; 12–27 requirement entries per record in the dataset viewer. Provides useful whole-document context for all three internal C1 pilots; source requirement IDs are not consistently supplied, so assign traceable derived IDs without replacing source section locators. | Dataset card states CC BY 4.0. However, examples/source names include Studocu and the card does not establish source-author authority for every embedded SRS. **Best practical conditional candidate, not fully cleared until source lineage and licensor authority are reviewed.** [Dataset card and license](https://huggingface.co/datasets/YJmlexpert/RE-E2E), [Zenodo release](https://doi.org/10.5281/zenodo.22815961). |
| **PURE v2**, DOI `10.5281/zenodo.7118517` | 79 English SRS documents / 34,268 sentences, PDFs and XML for 19; original document context supports all three annotation tasks. No contradiction-pair labels. | Zenodo metadata shows CC BY 4.0 for the deposited dataset, but the description explicitly says curators are unaware of rights/IP in the requirements. **Not cleared for source text use based on the container license alone.** [Official record](https://zenodo.org/records/7118517). |
| **Software Requirements Data Set v1 (2023)**, DOI `10.5281/zenodo.7897601` | Mixed-source English corpus; preserves original files and text conversions in TXT/PDF/RTF/DOC/HTML; no document count stated. Context potential is useful for N1/N2/N3. | Record declares CC BY 4.0, but includes PURE, Hayes, Dalpiaz, and internet-sourced documents; source-level permissions and IDs need per-document review. **Conditional, not cleared as a whole.** [Official record](https://zenodo.org/records/7897601). |
| **ReqSeek ARID / SwaRD** (2026 replication release) | ARID reports 2,396 manually reviewed requirements from 23 SRS documents; SwaRD reports 10,201 automatically identified requirements. Strong item-level N1 defect/extraction context and potential document-level source leads, but not a ready three-pillar full-SRS corpus. | No single dataset-wide license: source-specific license/attribution metadata is retained; public release may exclude restricted or unclear sources. **Use only records whose metadata and original terms individually clear the planned use.** [Replication package and release notes](https://github.com/kasrahabib/ReqSeek), [paper](https://arxiv.org/abs/2611.29722). |
| **176-document SRS corpus described in Akhtar & Asif (2026)** | Paper reports 79 PURE and 97 added SRS documents; authors say they retained only sources with explicit open-use permissions. The associated Zenodo supplement is cited as DOI `10.5281/zenodo.20961207`; public record and file-level rights could not be verified in this review. | **Promising rights-cleared lead, not yet verified/acquired.** Confirm the deposit actually includes source documents or license ledger, and inspect its checksums and license before selecting. [Paper dataset description](https://www.mdpi.com/2078-2489/17/7/670), [paper data statement](https://www.mdpi.com/2078-2489/17/7/670#). |
| **FR_NFR_dataset v1 (2024)** | 6,118 requirement snippets with FR/NFR labels, from PURE and online SRS material. Useful only as an item-level classification supplement; no full source context or pair conflicts. | Mendeley says CC BY 4.0, but upstream document permissions are not itemized on the landing page. Not primary for any of the three full-context evaluations. [Official record](https://data.mendeley.com/datasets/4ysx9fyzv4/1). |
| **OpenSpec FRS repository v1.1.1** | A small authored requirements-specification document with explicit CC0 license and stable IDs. Useful for smoke testing intake, traceability, and annotation workflow, not a representative multi-project research corpus or population sample. | CC0 stated by its official repository. Use as a rights-clear workflow exercise only after pinning a commit; do not count it as representative real-SRS evidence. [Official repository](https://github.com/openspecs/frs). |

### Conditional recommendation and acquisition steps

Ask the data owner/research lead to choose between (a) per-document-cleared subset of RE-E2E, (b) the 2026 corpus after its deposited license ledger is verified, or (c) an explicitly licensed set of source projects acquired one document at a time. PURE remains a useful comparison corpus only after its rights uncertainty is resolved. Do not combine a CC BY compilation label with an assumption that every embedded work is redistributable.

After approval only: open the exact dataset release page; record release/commit, terms, attribution, source-project list, and retrieval date; download into a separately approved data directory (not this source repository); compute archive SHA-256; inspect archive integrity; make a document-level rights ledger and source hash for each document; exclude items whose rights or provenance are unclear; then freeze a source manifest before annotation. For RE-E2E, use the Hugging Face dataset card’s `dataset.jsonl` or the linked Zenodo v1 deposit and pin the exact release/checksum. No dataset has been downloaded in this stage.

## 3. Questions and hypotheses

- **N1 RQ:** Do lexical or RAG source-grounding conditions reduce independently judged unsupported factual additions while preserving the original obligation and improving requirement quality, compared with ungrounded rewriting?
- **N1 hypotheses:** grounding conditions reduce unsupported-addition rate and improve evidence-attribution correctness; meaning preservation is non-inferior under a predeclared margin. Treat each as separate outcomes; do not collapse to a single heuristic score.
- **N2 RQ:** Does validation-guided multi-candidate review increase the chance that a reviewer finds at least one acceptable, meaning-preserving candidate compared with one candidate, without increasing unsupported additions or workload beyond the agreed limit?
- **N2 hypotheses:** multi-candidate mode increases the proportion of requirements with at least one independently acceptable candidate and reviewer preference, with no material decline in meaning preservation; report candidate rejection and review time as costs.
- **N3 RQ:** Does deterministic v3 improve conflict detection and review prioritization over v2 while preserving or improving decision coverage on the same independently labeled source-bound pairs?
- **N3 hypotheses:** report v3-v2 deltas in conflict precision/recall/F1, coverage/abstention, applicability signal performance, and review workload. Do not assert a direction of improvement before labels.

## 4. Conditions, controls, and execution

### N1 — Grounded rewriting

Freeze source requirements and a candidate-generation protocol. Compare three proposal conditions: (A) ungrounded proposal sees the requirement only; (B) lexical proposal sees the same requirement and the supported lexical source context; (C) RAG proposal sees the same requirement plus retrieved source passages with provenance. Hold generator/model, prompt except evidence block, temperature/seed, token budget, and generation limits constant where technically possible. Log unavoidable differences. The ungrounded condition is an isolated research proposal generator only; never send it through approval/publication or weaken any production validation gate. Randomize opaque candidate IDs and order. Independent annotators see the full source context, requirement, candidate, and the candidate’s cited passages; they do not see method, validator verdict, score, or ranking.

For each candidate claim, annotate support (`supported`, `contradicted`, `not_found`, `unassessed`), support source (`original_srs`, `human_clarification`, `approved_external`, `unsupported`, `unassessed`), unsupported factual addition, evidence-attribution correctness, locator/quote, and rationale. At candidate level annotate meaning preservation/material delta, original and candidate defect sets, and BDD readiness before/after. Human clarifications must be kept in their own source stratum and never counted as original-SRS support.

Report by condition: claim support confusion/coverage only after separately joining frozen system predictions; unsupported additions / assessed factual claims; evidence-attribution correctness / claims with citations; meaning-preservation rate / assessed candidates; defect-count delta and proportion improved; BDD readiness transition. Keep `unassessed` denominators explicit. Never substitute C1 validators for annotator labels.

### N2 — Single vs multi-candidate

Use the same backend, source snapshot, prompt/configuration, requirement eligibility, and validation gates. Single mode requests one candidate; multi mode requests up to three (the generator may return fewer). Compare actual generated and distinct counts, eligible candidates, rejection rates and reasons, and runtime from frozen run sidecars. Opaque candidate IDs and randomized order blind reviewers to condition. Annotators judge grounding, quality defects, meaning preservation, consistency in source context, and BDD readiness for each candidate. A separate paired treatment form records preference, no preference, or neither acceptable. Do not automatically select, approve, or publish a highest-scoring candidate. Actual C2 execution is outside this experiment.

Report: unique candidates per eligible requirement; any-candidate eligibility rate; candidate rejection rate with reasons; independent defect delta; human meaning-preservation and readiness rates/changes; paired treatment preference with denominator/ties; runtime distribution and human review minutes. Heuristic scores are not outcomes.

### N3 — v2, v3, and similarity prioritization

Run v2 from its preserved repository revision and v3 from the current frozen code against identical source bytes and requirement IDs. Preserve both manifests, raw diagnostics, source hashes, code revisions, policy versions, and runtime. Freeze a pair frame independent of predictions where feasible; sample pairs once, annotate once blind to method, then evaluate both policies against the same labels. The current pair evaluator binds labels to one policy and verifies diagnostics by recomputing current v3; **a policy-independent multi-run evaluator is not implemented**, so comparative v2-v3 metrics require a reviewed evaluator extension before scoring.

Use confirmed `conflict` vs `consistent_within_scope` labels for conflict classification. `potential_conflict` is a review alert, not positive conflict prediction; count it as abstention for confirmed-decision metrics and separately evaluate alert prioritization against `review_relevance`. Evaluate `not_applicable` and `insufficient_evidence` separately. Compare similarity diagnostics only as an alternative review ordering on the same pair frame; never use cosine similarity as a conflict verdict. Report precision, recall, F1, decision coverage, abstention rate, false-positive/false-negative examples, alert precision, justified P@K/Recall@K, and pairs reviewed per adjudicated relevant pair. Preserve incomplete/untested pairs in the denominator frame.

## 5. Pilot design, sample sizes, and workload

First perform a non-outcome usability pilot using **12 rights-cleared documents from at least 4 projects** if the chosen release permits it. Use the same frozen source subset for each applicable novelty; keep pilot documents entirely outside the later held-out evaluation split.

| Pilot | Sample | Two-annotator workload estimate | Purpose |
|---|---:|---:|---|
| N1 | 12 requirements × 3 methods = up to 36 candidate outputs; claim-level rows only for actual claims. | At 6–8 minutes/candidate: 7.2–9.6 annotator-hours, plus claim adjudication. | Check evidence packet usability, claim granularity, and disagreement types. |
| N2 | Same 12 requirements; one single-mode candidate and up to 3 multi-mode candidates per requirement (up to 48 candidates), plus 12 treatment comparisons. | At 5–7 minutes/candidate: 8–11.2 annotator-hours plus about 1–2 hours for preference review. | Check candidate workload, rubric usability, and preference form. |
| N3 | 24 unordered natural pairs from at least 4 source documents/projects: up to 6 alerts, 6 semantically related non-alerts, 6 uniform random, 3 candidate distinct-scope, 3 condition/context ambiguous. | 6.4–9.6 annotator-hours at 8–12 min/pair, plus 1–2 adjudication hours. | Check protocol usability, evidence sufficiency, applicability and disagreement process. |

Total annotation time is approximately **22–31 person-hours across two annotators**, plus adjudication, if all maximum samples are reached. Timing assumptions are planning estimates. This pilot is for feasibility and rubric repair, not statistical confirmation or effectiveness claims. If source count, legal permission, or annotator capacity is insufficient, reduce/pause; do not synthesize records to meet quotas. A later held-out evaluation should use new projects/documents, approximately 100–150 real requirements for N1/N2 and a separately sampled pair frame for N3; finalize power/sample calculations after pilot prevalence and variance are known.

N3 alert/hard-negative strata are deliberately enriched and cannot estimate population prevalence, recall, or false-positive rate. Only a preserved probability sample with inclusion probabilities supports design-based population estimates. Keep natural SRS pairs separate from any planted stress pairs.

## 6. Annotation controls and reproducibility

- Two independent annotators; adjudicator sees both locked raw forms only after submission. Store pseudonymous IDs; identity mapping is separate.
- Freeze dataset version, source hashes, document/project split, requirement and pair IDs, sampling seed/frame, prompts/models/configs, generation artifacts, C1 code revision, policy versions, privacy approvals, and protocol version before annotation.
- Keep prediction and condition crosswalk encrypted/with evaluation custodian; reviewer packets contain only randomized IDs and source context. Remove method name, internal validator outputs, rank, quality score, selection reason, and treatment stratum.
- Lock output artifacts before annotation. Do not tune prompts, thresholds, or v3 rules after inspecting held-out labels. Keep every excluded item and reason in the manifest.
- Use synthetic fixtures only for tests/onboarding; exclude them from natural SRS estimates. No C2 outputs or outcomes are part of this plan.
- Report annotator agreement and uncertainty/missingness by label family before adjudication. Choose an agreement statistic and treatment of multiple annotators before unblinding; do not use agreement as system accuracy.
- Keep raw artifacts immutable; all evaluation outputs are new files with hashes and fail-if-exists behavior. Publish only excerpts whose individual source terms allow it.

## 7. Metrics and analysis boundaries

Use the exact independent-label numerator and denominator. Report undefined ratios as null, never zero. For paired methods, compare the same requirement/pair and source document; show paired counts/deltas and uncertainty intervals only when the pilot/evaluation design supports them. Do not pool percent metrics across documents with different sampling probabilities.

- **N1:** grounded claim precision/recall/F1 against human support labels (decisive labels only, with coverage); unsupported factual addition rate and count; evidence-attribution correctness; meaning-preservation rate; human-labeled defect reduction; readiness transitions; per-condition abstention and failure examples.
- **N2:** proposal diversity, candidate generation and eligibility rate; system-gate rejection rate by reason (descriptive system behavior); independent candidate acceptability/preference; meaning preservation; defect and readiness change; human and machine runtime/workload.
- **N3:** per-policy conflict precision/recall/F1, confusion matrix, coverage/abstention, false-positive/negative examples, applicability signal metrics, alert queue precision/recall@K where sampling supports it, and human review workload. Similarity ranking is an ablation, not a decision model.

Threats include source/license selection bias, document-style/domain shift, paraphrase leakage across project splits, imperfect requirement segmentation, annotator drift, method-blinding failures, small pilot denominators, analyzer-optimized sampling, source context omissions, mixed model versions, RAG retrieval truncation, and treating heuristic BDD readiness or tier as truth.

## 8. Required manual approvals

1. Select the dataset/release and approve per-document rights, storage, annotation, quotation, derived-label retention, and publication use.
2. Approve the N1/N2/N3 annotation schemas, reviewer roles, privacy plan, and adjudication procedure.
3. Approve the pilot frame, sample sizes, project split, and randomization/blinding plan.
4. Approve any local or hosted proposal-generation model/configuration separately. This plan does not authorize API calls or model installation.
5. Approve a policy-independent N3 comparison evaluator before comparing v2 and v3.

Until those approvals, the files are blank templates and this plan remains draft.
