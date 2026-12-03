# C1 Research Annotation Protocol v1.0 — Draft

**Status: DRAFT — REQUIRES HUMAN APPROVAL**  
**Prepared:** 2026-11-23  
**Use:** protocol proposal only; it contains no annotations or gold answers.

## 1. Scope and evidence controls

This protocol covers N1 grounded refinement, C1-internal N2 multi-candidate validation, N3 cross-requirement consistency, and a separate downstream C2 scenario-outcome evaluation. C2 outcome collection is not a prerequisite for the C1-internal N2 methodology. It complements, and does not silently replace, [`defect_annotation_guideline.md`](defect_annotation_guideline.md) or [`cross_requirement_consistency_test_matrix.md`](cross_requirement_consistency_test_matrix.md). Those documents remain drafts/proposals. The current `evaluation.py` accepts only per-requirement defect, tier, grounding, consistency, and eligibility labels; it does not compute the pair-level, evidence-span, meaning-preservation, or scenario-coverage judgments specified here. These templates are therefore collection forms, not inputs that the current evaluator can yet score.

Annotators must see the frozen source document/context and exact requirement/candidate/scenario version. Preserve source coordinates and hashes. Do not infer missing facts, resolve source ambiguity by preference, copy model output as a label, or treat lexical/embedding similarity as entailment. Record uncertainty as `unassessed` with a reason. Keep synthetic examples and planted contradictions separate from naturally occurring real-data estimates.

Use two independent annotators for each research label where feasible. Annotators work without seeing system predictions or each other’s labels. Keep raw labels immutable. A separately identified adjudicator records disagreements and rationale after independent labeling is complete. Report agreement and missingness before adjudication; do not tune on held-out examples. Human approval of the protocol, data source, privacy handling, and license is required before labeling begins.

## 2. N1 — grounded refinement labels

### Requirement defects

For each defect independently record `present`, `absent`, or `uncertain`, evidence quote/span, and rationale. Use the approved defect ontology; the existing draft proposes `vague`, `ambiguous`, `incomplete`, `non_measurable`, and `non_verifiable`. Labels may co-occur. A defect is not automatically a tier or readiness decision.

### Candidate source support and additions

Judge each factual/behavioral claim in the candidate against its cited evidence. Record support source as `original_srs`, `authenticated_human_clarification`, `approved_external_context`, `unsupported`, or `unassessed`; cite the exact source span and source identity. A clarification is never relabeled as original-SRS evidence. For each claim, mark `supported`, `contradicted`, `not_found`, or `unassessed`. Mark an unsupported factual addition only when a factual proposition was added and the frozen permitted evidence does not support it; explain the evidence search scope. Missing evidence is not proof that a claim is false.

### Meaning preservation and BDD readiness

Compare original and candidate obligations by actor, action, object, modality/polarity, quantity/unit, condition, scope, exceptions, and timing. Label `preserved`, `changed`, or `unassessed`; enumerate material deltas and evidence. Meaning preservation is separate from source support: an added claim can be source-supported while still changing the obligation.

For readiness, annotate each predeclared observable criterion: actor/trigger, expected action/outcome, conditions, measurable bounds where applicable, and a checkable acceptance oracle. Label `ready`, `not_ready`, or `unassessed`, with reasons. Do not use human approval or tier as a substitute for this judgment.

## 3. N3 — pair consistency labels

First decide applicability/coverage, then consistency. For the complete pair obligation, record shared actor, action, object/attribute, units, conditions, temporal and organizational scope, exception/precedence, and evidence for both requirements.

Use exactly one final pair class:

- `conflict`: supplied evidence establishes overlapping scope and mutually unsatisfiable obligations; quote both sides and explain why no stated exception/precedence resolves them.
- `consistent_within_scope`: both obligations were assessed within an explicit scope and can jointly hold; cite the evidence for compatibility. Similarity or absence of a detected conflict is insufficient.
- `not_applicable`: the documented comparison scope does not apply to this pair; state the scope and evidence. Do not use this to dismiss an explicit contradiction.
- `unassessed`: evidence/context is incomplete, scope overlap is unknown, or the annotator cannot safely decide. State the missing fact. This is not a negative label.

Record conflict subtype (numeric interval, policy/permission, opposing action, lifecycle/state, channel restriction, or other), numeric values/units/bound inclusivity, scope and condition differences, and whether the label is natural-source or planted stress data. Keep original analyzer output separate from the human label. A human label must not erase a deterministic conflict or authorize publication; any future resolution requires a separate versioned policy, provenance, revalidation, and invalidation rules.

## 4. Separate downstream C2 scenario-outcome evaluation

Every row binds a candidate ID, candidate version/hash, source requirement ID, C1 artifact/run, C2 version/configuration, and actual scenario ID/version/hash. Mark scenario-generation status explicitly. If no actual C2 execution exists, record `not_run`; do not create a mock response or label it an outcome.

Annotate acceptance-criterion coverage by criterion ID and evidence in scenario text/metadata: `covered`, `not_covered`, `partial`, or `unassessed`. Separately record boundary-case coverage and negative-case coverage using the same states and cite the corresponding scenario IDs/steps. Annotate scenario correctness as `correct`, `incorrect`, or `unassessed`, with a concise rationale grounded in the frozen requirement and criterion. Record missing, duplicated, contradictory, or unsupported scenarios in notes. Coverage labels require a predeclared criterion inventory; annotators must not invent criteria after seeing generated scenarios.

## 5. Required metadata and adjudication

Every annotation batch must record dataset/version, source-document ID/hash, inclusion rationale, license/provenance record, split, protocol version, annotator pseudonymous ID, timestamp, annotation tool/version, and whether the sample is real, synthetic, or deliberately planted. These fields establish traceability; they do not themselves prove annotator independence. Store identifying information separately under the approved privacy plan.

Resolve disagreements only after independent labels are locked. Preserve both labels, adjudicator label, rationale, and protocol version. Never overwrite raw labels. Report agreement by label family and missing/uncertain rates; choose an appropriate statistic with the research lead before analysis. Freeze the analysis plan and denominators before unblinding system outputs.

## 6. Blank forms

- [`evaluation-templates/n1-requirement-annotations.csv`](evaluation-templates/n1-requirement-annotations.csv)
- [`evaluation-templates/n3-pair-annotations.csv`](evaluation-templates/n3-pair-annotations.csv)
- [`evaluation-templates/n2-scenario-outcomes.csv`](evaluation-templates/n2-scenario-outcomes.csv)

The headers define fields only; all annotation values are intentionally blank. Do not convert a blank to a negative or to `unassessed` without annotator review.

## 7. Approval checklist

Before labeling, the research lead and data owner must approve: ontology and decision boundaries; exact dataset versions and source terms; context shown to annotators; candidate/scenario sampling and document-level splits; independent-label and adjudication roles; privacy/retention; agreement analysis; and the predeclared metric/denominator plan. Until then, this draft is not an authorized gold-label protocol.
