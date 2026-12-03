# C1 Evaluation Manual Checklist — Stage F.1 Draft

**Do not begin acquisition or annotation until dataset terms, protocol, privacy, and annotator roles are approved.** Refer to `c1-unified-research-evaluation-stage-f1-draft-v1.md` for the full design.

## Before acquiring data

- [ ] Select the exact dataset/release with the research lead and data owner.
- [ ] For every source document, verify its original publisher/owner, license or written permission, storage/annotation permission, quote/publication permission, and restrictions. Exclude unclear items.
- [ ] Record official URL/DOI, release/version, author, archive checksum, retrieval date, source-project identity, and per-document license in the provenance checklist.
- [ ] Store approved source files outside the source-code repository. Preserve originals unchanged and record SHA-256.
- [ ] Freeze project-level inclusion/exclusion, duplicates, split, requirement IDs/locators, and a source manifest before running methods.

## Before generating outputs

- [ ] Approve annotation protocol, defect ontology, label values, missing/uncertain handling, agreement statistic, workload ceiling, and adjudication rules.
- [ ] Assign annotator pseudonyms and a separate adjudicator. Confirm independent labeling, privacy, retention, access, and identity-map storage.
- [ ] Select pilot documents/requirements/pairs before viewing analyzer predictions. Record random seeds, selection probabilities, strata, and exclusions.
- [ ] Freeze C1 code revision, v2/v3 policy versions, generator/model IDs and revisions, prompt/config hashes, grounding mode, candidate limits, retrieval settings, seeds, and output paths.
- [ ] If using any hosted service, separately authorize the exact provider, payload, source, recipient, and privacy controls. Otherwise use only approved offline paths.
- [ ] Generate N1 conditions as separate runs; generate N2 with `--max-candidates 1` and `--max-candidates 3`; preserve all blocked, rejected, and incomplete records. Do not approve or publish research candidates.
- [ ] Run the N3 v2 and v3 analyzers on the same immutable source and pair frame; preserve source-bound manifests and diagnostics. Do not score v2/v3 comparisons until the policy-independent comparison evaluator exists and passes tests.

## Prepare blind reviewer packets

- [ ] Create randomized opaque IDs and a private method/prediction crosswalk held by the evaluation custodian.
- [ ] N1: include the full requirement and permitted context, candidate text, and candidate-cited evidence. Hide method, validator result, scores, and ranking. Use `n1-candidate-review-v1.csv` and `n1-claim-review-v1.csv`.
- [ ] N2: randomize candidate order, show original requirement/context and candidate text only, and hide candidate count strategy, eligibility/rejection, rank, score, and method. Use `n2-candidate-review-v1.csv` and `n2-treatment-preference-v1.csv`.
- [ ] N3: provide both full requirements, locators, and needed context only; hide conflict/alert/similarity labels and sampling stratum. Use `n3-blinded-pair-packet-v1.csv` and `n3-pair-annotations-v2.csv`.
- [ ] Independently verify each packet’s exact source text, quote, locator, document ID, hash, and absence of method cues. Hash and freeze packet files.

## Collect and analyze labels

- [ ] Have both annotators label independently; lock and hash both raw files before discussion or adjudication.
- [ ] Calculate agreement and missing/uncertain rates before adjudication. Preserve the statistic, denominator, prevalence, and confusion by label family.
- [ ] Resolve disagreements in the separate form; keep both original labels immutable. Retain unresolved outcomes as uncertain/insufficient evidence.
- [ ] Validate every label row’s document ID, source hash, requirement/pair ID, protocol version, annotator, and evidence locator. Do not copy C1 labels into the human forms.
- [ ] Join the hidden method/prediction crosswalk only after label lock and adjudication. Check joins and denominators; report unassessed/abstained cases explicitly.
- [ ] For N3, keep alert-enriched strata separate from random pairs and do not claim population recall from a selective sample.
- [ ] Write metrics to new, hashed result files; do not overwrite raw labels, source files, prior artifacts, or run outputs.
- [ ] Report software tests separately from real local-model runs, hosted-model runs, independent-label evaluations, and any downstream evaluation. No C2 outcomes are part of this C1 plan.
