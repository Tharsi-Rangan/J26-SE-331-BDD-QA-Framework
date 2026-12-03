# N3 Pair Sampling Plan v1 — Pilot Proposal

**Status: DRAFT. No source documents or pairs selected.** This pilot begins only after dataset rights and protocol approval. Its goal is to test annotation usability, evidence sufficiency, and disagreement handling—not to estimate population performance.

## Proposed pilot frame

- **24 distinct unordered pairs** from at least **4 independently identified source documents/projects**, if the approved corpus supports this. Keep every pair within one source document unless an explicit cross-document relation is part of the research question.
- Two blinded annotators label every pair independently: 48 raw annotations. A third adjudicator handles disagreements after both raw forms are locked.
- Reserve a small set of synthetic training examples for annotator onboarding; exclude them from the real-data pilot, agreement statistics, and model metrics.
- Preserve each document as the split unit. The pilot is not a train/test benchmark and must not be used to tune policy v3.

## Target strata (sampling labels only, never gold labels)

| Stratum | Target pairs | Selection procedure | Purpose / limitation |
|---|---:|---|---|
| Analyzer `potential_conflict` alerts | Up to 6 | Take all if ≤6; if more, sample across documents using a recorded random seed. | Deliberate alert enrichment; not population-prevalence sampling. |
| Semantically related, non-alerted pairs | Up to 6 | From analyzer non-alerts, shortlist with a frozen lexical/embedding similarity procedure; sample without using human labels. Hide scores and selection reason from annotators. | Hard-negative and missed-alert discovery; similarity is only a sampling aid. |
| Uniform random pairs | Up to 6 | Sample uniformly from the remaining eligible unordered pairs, with a recorded seed and per-document counts. | Supports a limited probability-sample description if frame and inclusion probabilities are preserved; small n gives wide uncertainty. |
| Candidate distinct-scope pairs | Up to 3 | Select from explicit source sections/conditions that appear to distinguish scopes; do not call them non-applicable before annotation. | Tests applicability judgments; candidate stratum is not a label. |
| Conditional or context-ambiguous pairs | Up to 3 | Sample from source text containing explicit conditions, exceptions, phases, or unclear relation. Record the cue used for sampling. | Tests insufficient-evidence and context treatment. |

If a stratum has too few eligible pairs, take what exists and reallocate to the **uniform random** stratum. Do not fabricate, plant, or rewrite pairs to meet quotas. Record the actual inclusion probability and stratum for every pair. If the corpus contains only one eligible project or lacks context, reduce scope or pause; do not describe it as a multi-project pilot.

## Anti-bias and analysis rules

- Freeze the dataset version, source manifest, project-level frame, analyzer policy v3 output, sampling code/version, random seed, pair universe, and strata before annotation.
- Remove analyzer predictions, scores, rationales, priority, and sample stratum from reviewer-facing packets. Maintain a separate key held by the evaluation custodian.
- Keep natural pairs separate from deliberately planted stress pairs and synthetic tests. No planted conflicts are proposed for this natural-SRS pilot.
- The alert-enriched set can describe precision among sampled alerts only, subject to label adjudication. It cannot estimate overall recall or false-positive prevalence.
- Only the uniform random stratum can support design-based prevalence estimates, and only if the full pair frame and inclusion probabilities are preserved. Do not pool the enriched strata as if randomly sampled.
- Report raw counts, missingness, class counts, per-stratum outcomes, pair-selection probability, and confidence intervals appropriate to the design. For 24 pairs, intervals will be wide; treat the pilot as workflow/feasibility evidence.
- Keep all source documents from a project in one eventual split. No policy tuning on the held-out source projects.

## Workload estimate

At an assumed 8–12 minutes per pair per annotator, 24 pairs × 2 annotators requires about **6.4–9.6 annotator-hours**, plus onboarding and roughly 1–2 hours for adjudication. This is a planning estimate, not observed timing; time the first approved batch and revise future workload estimates without changing locked labels.

## Pair sampling record fields

Dataset/version; source document ID/hash; project split; canonical pair ID; left/right requirement IDs; source locators; exact source text and frozen context; stratum; sampling frame size; inclusion probability; seed; method/code version; eligibility and exclusion reason; sample-generation timestamp; prediction-artifact identity stored separately; protocol version.
