# N3 Dataset Provenance and Licensing Checklist v1

**Status: blank review worksheet. Complete and approve before acquisition, annotation, or redistribution.**

## A. Dataset-level record

- Dataset title / persistent ID / exact version:
- Official landing page and source of release:
- Dataset authors / data curator / contact:
- Publication / DOI / archived publication version:
- Retrieval date (only after acquisition is authorized):
- Archive filename, byte size, SHA-256, and internal storage location:
- Declared dataset license and link to exact terms:
- Dataset owner’s written permission or rights clarification:
- Does this license cover only the compilation, or also each underlying SRS? Evidence:
- Permitted storage, two-annotator review, quotes in papers, derived labels, and redistribution:
- Language(s), format(s), archive integrity, and toolchain needed to read it:
- Declared documents/projects, requirement count, and counting method:
- Existing annotations, label definitions, annotator provenance, and adjudication:
- Existing IDs and source mapping: document ID, requirement ID, source locator:
- Known duplicates, derivative sources, train/test overlap, or prior exposure:
- Privacy, confidentiality, personal data, security-sensitive material, retention plan:
- Inclusion / exclusion decision, responsible approver, date, and rationale:

## B. Per-document rights and provenance ledger

Use one row per original source document; do not inherit permission from the dataset record without evidence.

| Field | Entry |
|---|---|
| Dataset/document ID and original filename | |
| Original source URL / archive locator | |
| Original author, owner, project, and date/version | |
| SHA-256 of unmodified original | |
| Declared source license / permission evidence | |
| Dataset curator transformation / extraction version | |
| Native format and verified rendering/extraction method | |
| Context preserved (whole document, sections, excerpts, text only) | |
| Requirement IDs and source-coordinate reliability | |
| Sensitive/confidential content review and disposition | |
| Allowed annotation / excerpt / publication use | |
| Approved by / date / restrictions | |

## C. N3 pair provenance ledger

For every selected unordered pair, bind canonical pair ID, both document-bound requirement IDs, original source hash, left/right text and locators, context window/version, dataset version/split, analyzer policy version (stored separately from blind reviewer materials), sampling stratum and random seed, two immutable annotation record IDs, and any adjudication record ID. A label is not provenance evidence by itself.

## D. Approval gate

- [ ] Research lead approves exact dataset/version and planned research use.
- [ ] Data owner / rights authority confirms underlying document use.
- [ ] Privacy and retention review is complete.
- [ ] Annotation guide/version and independent-review plan are approved.
- [ ] Blinded packet generation has been checked against analyzer metadata.
- [ ] Document/project split and sampling frame are frozen.
- [ ] Derived-label storage and quote-release policy are approved.

**Decision:** `pending` / `approved with restrictions` / `rejected`  
**Approver and date:**  
**Restrictions / evidence references:**
