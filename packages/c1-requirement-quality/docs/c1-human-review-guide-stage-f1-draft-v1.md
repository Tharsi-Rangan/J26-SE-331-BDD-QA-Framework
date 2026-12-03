# C1 Human Review Guide — N1 and N2 Draft

**DRAFT. Use only after source rights, protocol, privacy, and reviewer roles are approved.** This guide does not supply labels or authorize publication. N3 reviewers use `n3-human-annotation-guide-v1.md` and its separate approved protocol.

## Reviewer setup

Review only a frozen, source-bound packet. Confirm dataset/release, document ID and SHA-256, requirement ID, source locator, packet ID, and protocol version. Read the requirement and supplied relevant context before judging. Stop and report a hash mismatch, missing/truncated context, unlocatable quote, or a decision that depends on unavailable material.

Use opaque candidate IDs. Do not see or infer method names, validator verdicts, candidate rank/score, rejection reason, other annotator’s labels, or treatment/sample stratum. Randomize order. Do not consult external sources unless the approved protocol names them. Use `unassessed` when evidence is insufficient; never force a negative label.

## N1: claim grounding and candidate review

### Claim-level judgments

Review one candidate claim at a time. Split claims only where needed to judge distinct factual propositions; preserve an explanation of the split. Judge support against the exact approved source scope:

- `supported`: the cited original SRS or separately authenticated clarification supports the complete factual proposition.
- `contradicted`: supplied evidence explicitly conflicts with the proposition.
- `not_found`: the proposition is not established in the reviewed source scope. This does not mean it is false.
- `unassessed`: the source/context cannot safely decide.

Select the provenance class separately: `original_srs`, `authenticated_human_clarification`, `approved_external_context`, `unsupported`, or `unassessed`. A clarification does not become original-SRS evidence. Mark `unsupported_factual_addition=yes` only when the candidate adds a factual/behavioral proposition not established by the approved evidence; do not count a style-only edit as a fact. If source search was incomplete, use `unassessed` and state what is missing.

For evidence attribution, verify that the claimed source identity, locator, and quoted span point to the supplied material and support the claim. Text similarity alone does not establish support. Record `correct`, `incorrect`, or `unassessed`; missing citations are not attributed correctly.

### Candidate-level judgments

Compare original and candidate obligations by actor, action, object, modality/polarity, quantity/unit, condition, scope, exception, and timing. Mark meaning `preserved`, `changed`, or `unassessed`; list every material delta. Support and meaning are separate: a supported new fact may still change the original obligation.

Independently label the original and candidate defects using the approved defect guide; labels can co-occur. Mark quality improved only when the candidate has fewer material defects under that rubric, not merely because it is longer or more specific. Assess BDD readiness using an observable actor/trigger, expected action/outcome, stated conditions/bounds where applicable, and a checkable oracle. Mark `ready`, `not_ready`, or `unassessed`, with a reason. Do not use a C1 tier, heuristic score, or C2 scenario output as a human readiness label.

## N2: candidate set and treatment preference

Apply the same N1 source support, meaning, quality, and readiness judgments to every shown candidate. Also judge compatibility with the visible peer requirements; mark `conflict`, `consistent_within_scope`, `not_applicable`, or `insufficient_evidence` only under the approved N3 definitions. Preserve evidence and rationale for a conflict or compatibility judgment.

After individual candidate forms are complete, compare the two anonymized treatment sets shown in the separate preference packet. Choose treatment A, treatment B, tie/no preference, or neither set acceptable. State whether each set contains an acceptable candidate and why. Do not treat a larger set as automatically better; a rejected candidate still counts toward reviewer workload. Candidate-generation counts, eligibility gates, rejection reasons, rankings, and elapsed time are system run observations stored separately, not reviewer inputs.

## Recording and disagreement

Use the blank N1 candidate and claim forms or N2 candidate and preference forms. Cite source locators and exact quotes for decisive grounding and meaning claims; do not write hypothetical stakeholder intent as evidence. Add confidence and rationale. Preserve each annotator’s raw file unchanged and hashed. Only after both independent files are locked may the adjudicator see them and create a separate record with evidence and rationale. If the source cannot resolve a disagreement, preserve `unassessed` rather than forcing consensus.

These judgments are the independent reference only after the protocol defines them and reviewers complete them. Software validators, model outputs, synthetic fixtures, and post-hoc agreement with the system are not ground truth.
