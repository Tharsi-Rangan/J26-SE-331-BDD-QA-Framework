# N3 Pair Adjudication Protocol v1 â€” Draft

**Status: DRAFT â€” requires research-lead and data-owner approval before labeling.**  
**Purpose:** independent human labels for C1 cross-requirement consistency evaluation.  
**Current baseline:** `deterministic-consistency-policy-definitions-v3`.

This protocol defines pair judgments. It does not turn a pair label into a workflow decision, clear a C1 conflict, authorize a rewrite, or permit publication. Analyzer output must be hidden from annotators until their independent labels are locked. Use the source document and context bound by its document ID and SHA-256, not a rewritten or normalized-only copy.

## 1. Label applicability separately from consistency

First label `applicability_label`:

- `applicable`: evidence establishes the requirements govern a shared actor/behavior/object or attribute in an overlapping condition and scope.
- `not_applicable`: source evidence establishes that the pair governs distinct scopes such that the comparison does not apply. State the exact scope distinction and cite both sides or the controlling context.
- `insufficient_evidence`: overlap cannot be established or ruled out from supplied context.

Then assign exactly one `final_pair_class`:

| Class | Operational rule |
|---|---|
| `conflict` | Shared applicable scope is established and the obligations cannot jointly hold; cite both obligations and explain why no stated exception or precedence resolves them. |
| `consistent_within_scope` | Shared scope is established and both obligations can jointly hold; cite evidence supporting compatibility. Mere absence of detected contradiction is not enough. |
| `not_applicable` | Evidence establishes distinct scopes; must agree with `applicability_label=not_applicable`. |
| `insufficient_evidence` | Source/context does not support a safe decision, including unresolved overlap, condition, actor, object, value, or precedence. This is not a negative label. |

`final_pair_class` is a flat reporting field, not four interchangeable consistency judgments. Apply decisions in this order: (1) if applicability is established as `not_applicable`, set the final class to `not_applicable`; (2) if applicability cannot be determined, set the final class to `insufficient_evidence`; (3) only when applicability is `applicable`, assess whether obligations conflict, are consistent within scope, or remain insufficiently evidenced. Thus `not_applicable` is a scoped applicability disposition, not a claim that the obligations are consistent. `review_relevance` is a separate tri-state label and never changes either decision.

Examples below are abstract decision rules, not CampusCare answers:

- **Conflict positive:** two applicable requirements require mutually exclusive values for the same actor, operation, unit, and condition, with no exception or precedence rule.
- **Conflict negative / consistent:** two applicable requirements set compatible constraints, such as minimum and maximum bounds whose intersection is nonempty, with the same unit and scope. Record the actual values and scope.
- **Not applicable:** one rule explicitly governs the pilot and the other explicitly governs a separate post-pilot deployment; both scope statements must be evidenced.
- **Insufficient:** one requirement says â€œfastâ€ while another gives a response-time threshold, but the source does not establish that â€œfastâ€ refers to the same operation or load condition.

## 2. Evidence and annotation procedure

1. Freeze dataset/version, source document ID/hash, policy version, pair IDs, context window, protocol version, and split before annotation. Do not select pairs based on unseen human answers.
2. Two annotators independently review each pair where feasible. Hide analyzer predictions, ranking, and the other annotatorâ€™s answers. Do not use model outputs as ground truth.
3. Read both complete original requirements and the provided source context. Record actor, action, object/attribute, modality, values/units/bounds, conditions, temporal and organizational scope, exceptions, and precedence only when the text supports them.
4. Quote evidence for each side with source locator. For decisive `conflict`, `consistent_within_scope`, or `not_applicable` labels, include both evidence quotes and rationale. For insufficient evidence, state the specific missing fact or unavailable context; do not fabricate a quote.
5. Mark `review_relevance=yes` only if a reviewer should inspect the pair to resolve a meaningful question or potential defect; `no` only if the pair does not merit review under the predeclared study scope; otherwise use `insufficient_evidence`. This is a separate ranking-relevance label, not a conflict label.
6. Keep each annotatorâ€™s original row immutable. After independent labeling is locked, an identified adjudicator may create a separate final row with `label_source=human_adjudication`, `independence_confirmed=false`, a unique adjudication record ID, both original annotation record IDs, adjudicator ID, and adjudication rationale. Never overwrite raw labels. The pair-evaluation input accepts one final row per pair; do not combine duplicate raw annotator rows into model-performance metrics.
7. Compute and report inter-annotator agreement and missing/uncertain rates before adjudication. Agreement is not model performance. Choose a statistic appropriate to the final schema and prevalence before unblinding predictions.

## 3. Conditional and contextual obligations

Treat two obligations as overlapping only when the evidence supports a shared condition and scope. Different actors, environments, times, deployment phases, units, or exception conditions can make obligations compatible or non-applicable; do not infer those distinctions from intuition. A conditional conflict exists only in the condition intersection where both obligations apply and cannot jointly hold. If the condition relationship is unclear, label insufficient evidence and record the missing relation. Explicit source precedence or exception may resolve an apparent interaction; cite it. Do not infer precedence from document order.

## 4. Evaluation mapping and safeguards

- Applicability-signal evaluation compares human applicability labels with analyzer applicability signals. `potentially_related` is a review signal, not proof of applicability; analyzer `insufficient_evidence` is treated as an abstention, not as not-applicable.
- Conflict metrics use only human `conflict` and `consistent_within_scope` labels. Human `not_applicable` and `insufficient_evidence` are reported separately, not recoded as consistent.
- Analyzer `potential_conflict` is never counted as a confirmed conflict. It is eligible only for the separately reported review-ranking analysis against `review_relevance` labels.
- The evaluator's `n3-evaluation-review-ranking-v1` is a transparent ordering over analyzer classes for ranking experiments; it is not the interactive UI queue. Report its rule and sampled evaluation universe. Do not describe those workload counts as the UI queue workload.
- Report coverage and abstentions beside selective metrics. If there are no valid independent human labels, report **Not Evaluated**. A zero-positive labeled sample has undefined positive-class recall; report it as null/undefined and show the denominator, not as zero performance.
- Software tests may use `label_source=synthetic_test_fixture`, `independence_confirmed=false`, and `natural_or_planted=synthetic`. The evaluator keeps those values under `synthetic_metrics`, leaves research `metrics` empty, and reports research status **Not Evaluated**. Such fixtures are not human labels.
- Keep synthetic regression fixtures and deliberately planted stress pairs separate from naturally occurring real-data estimates. Split by source document/project where possible. Freeze predictions and policy before unblinding labels; do not tune on the same held-out pairs used for final reported metrics.

## 5. Approval and data handling

The current CampusCare examples are fictional synthetic material and have no established redistribution license in the repository manifest. The packets are for software diagnostics and protocol review only. Before real annotation, approve source terms, privacy/retention, annotator roles, context visibility, pair sampling, document-level split, and adjudication plan. Annotator identity should be pseudonymous in the research file; any identity mapping is held separately under the approved data plan.

The blank source-bound reviewer packet uses [`evaluation-templates/n3-blinded-pair-packet-v1.csv`](evaluation-templates/n3-blinded-pair-packet-v1.csv); it contains source texts and locators but no analyzer predictions or selection strata. The blank label form is [`evaluation-templates/n3-pair-annotations-v2.csv`](evaluation-templates/n3-pair-annotations-v2.csv) and should be stored separately from the packet and prediction key. The blinded reviewer instructions are [`n3-human-annotation-guide-v1.md`](n3-human-annotation-guide-v1.md), and the separate disagreement form is [`evaluation-templates/n3-disagreement-resolution-v1.csv`](evaluation-templates/n3-disagreement-resolution-v1.csv). The label-driven evaluator is `src/c1_requirement_quality/pair_evaluation.py`; its `independence_confirmed` field is a declared provenance claim, not authentication. Agreement must be calculated from the two immutable independent records and reported separately; the current evaluator does not calculate inter-annotator agreement. The sampling proposal and runbook are [`n3-pair-sampling-plan-v1.md`](n3-pair-sampling-plan-v1.md) and [`n3-evaluation-runbook-v1.md`](n3-evaluation-runbook-v1.md). Dataset rights must be recorded with [`n3-dataset-provenance-and-licensing-checklist-v1.md`](n3-dataset-provenance-and-licensing-checklist-v1.md).
