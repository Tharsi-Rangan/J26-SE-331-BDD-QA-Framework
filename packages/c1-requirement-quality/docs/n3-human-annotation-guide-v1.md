# N3 Human Annotation Guide v1 — Draft

**Status: DRAFT — use only after protocol, dataset rights, privacy, and annotator roles are approved.**  
**Reviewer materials:** source-bound blind packets only. Never show analyzer labels, alert rank, score, explanation, model output, or the other annotator’s labels before independent forms are locked.

## Before you start

Confirm that the packet’s dataset version, source-document ID, SHA-256, requirement IDs, locators, and protocol version match the approved manifest. Read the whole provided context. If the source is incomplete, corrupted, or hash-mismatched, stop on that pair and mark the supplied context unavailable; do not infer missing words or use outside information unless the protocol explicitly permits it.

## Annotate in this order

### 1. Applicability

Choose one:

- `applicable` — source evidence supports a shared actor/behavior/object or property and overlapping conditions/scope.
- `not_applicable` — source evidence establishes distinct conditions/scopes so the obligations are not a meaningful comparison in this evaluation scope.
- `insufficient_evidence` — the context cannot establish whether scopes overlap.

Record the evidence and exact scope distinction. Similarity or different wording alone does not establish applicability or non-applicability.

### 2. Pair class

Choose one final class, following the decision order in the approved protocol:

- `conflict` — both apply in an established shared scope and cannot jointly be met.
- `consistent_within_scope` — shared scope is established and both obligations can jointly be met. You must cite evidence of compatibility, not just a lack of detected contradiction.
- `not_applicable` — applicability was explicitly judged not applicable based on source evidence. This is not a consistency claim.
- `insufficient_evidence` — source/context cannot safely resolve applicability or compatibility. Record what is missing; this is not a negative label.

### 3. Evidence and explanation

For decisive outcomes, cite a locator and exact quote from **both** requirements and any controlling context. Identify actor, action, object/attribute, modality, value/unit/bound, condition, temporal and organizational scope, exception, and precedence only when the source supports them. Explain why the obligations can or cannot jointly hold. For insufficient evidence, name the missing fact, context, or scope relation. Never invent numbers, scope, actors, policy, or stakeholder intent.

### 4. Review relevance (separate judgment)

- `yes`: another reviewer should inspect this pair under the predeclared study scope.
- `no`: it does not merit review under that scope, based on supplied evidence.
- `insufficient_evidence`: you cannot decide whether review is warranted.

This label evaluates review utility for ranking analysis. It does not change applicability or conflict class.

## Conditional/contextual cases

Treat conditional obligations as conflicting only where their documented conditions overlap and jointly produce unsatisfiable obligations. Different phases, actors, environments, units, or deployment scope may make statements compatible or not applicable only when source evidence establishes that distinction. Do not infer precedence from document order. If an exception might resolve the conflict but its reach is unclear, use insufficient evidence and say why.

## Examples of reasoning (abstract; not answers to any study pair)

- **Conflict:** two obligations impose opposite channel requirements on the same notification event for the same rollout, and an explicit source policy makes the permitted channels exclusive with no exception.
- **Consistent within scope:** one obligation sets a permitted upper bound and another a lower bound in the same unit whose intersection is nonempty, under the same conditions; record the bounds and shared scope.
- **Not applicable:** one rule explicitly applies to a pilot and another explicitly applies only after pilot closure, with no cross-phase operation specified.
- **Insufficient evidence:** a qualitative performance term appears beside a quantitative threshold, but the document does not say whether they address the same operation or load condition.

These examples define decision mechanics only. They must not be copied as labels for real pairs.

## Independence and disagreements

Complete one raw record independently per pair. Do not discuss cases with the other annotator until both records are submitted and locked. Record your own uncertainty and missing evidence. After locking, an adjudicator reviews disagreements using the disagreement form, cites evidence, and records a separate final row; neither raw record is overwritten. Agreement statistics and missing/uncertain rates are reported separately from analyzer metrics. If the source cannot resolve a dispute, preserve `insufficient_evidence` rather than forcing consensus.

## Stop conditions

Pause a pair if source identity/hash is wrong, text is truncated, a quote cannot be located, privacy restrictions are unclear, the answer depends on external policy unavailable in the approved context, or the protocol has no category for the case. Escalate the reason without supplying a guessed label. Do not publish requirement text or quotes outside the approved handling plan.
