# CampusCare N3 Human Adjudication Packet v1

**Status: DRAFT PACKET — NO HUMAN LABELS / NO ADJUDICATION DECISIONS**  
**Evidence class:** synthetic diagnostic only; not real-world research evidence.  
**Source:** `CampusCare_SRS_Test_Document.docx`  
**Source document ID:** `DOC-ef0de88c0242f1fab2a0459aefd2d2f2696d7f8892de9575d4f0099683cfba54`  
**Source SHA-256:** `203c2b8fd18db7e31beda432f3a6f7fb3aa99e8215579c39b5055023b7045805`  
**Analysis run:** `RUN-20261123-121000-sc02` (preserved Stage C.2 diagnostic)  
**Analyzer policy:** `deterministic-consistency-policy-definitions-v3`  
**Annotation protocol:** `n3-pair-adjudication-v1-draft`  
**Dataset manifest status:** source redistribution/licensing terms not established; these packets are restricted to the repository’s synthetic diagnostic use pending owner approval.

The analyzer findings below are shown so reviewers can examine their evidence and limitations; they are **not answers**. Annotators should label independently using the approved protocol. The exact requirement text is from `parsed_requirements.json`; source locators and nearby paragraphs are from the archived DOCX’s normalized ingestion record. Offsets below are zero-based half-open character spans in the exact requirement text, as emitted by policy v3.

## Pair PAIR-12221a92d4ddbfa422ed0197a94189b34325ef76b22a25688d6fb66537b8f4d8 — REQ-EX-011 / REQ-EX-025

**Analyzer outcome:** `potential_conflict`; `comparison_kind=exclusive_notification_channel`; applicability signal `potentially_related`. This is not a confirmed conflict.

### Original requirements

- **REQ-EX-011** — source locator: `3. Functional Requirements`, line 35, DOCX paragraph 35, item FR-11.
  > The system shall send SMS reminders to every student 24 hours before an appointment.
- **REQ-EX-025** — source locator: `5. External Interfaces and Constraints`, line 51, DOCX paragraph 51.
  > The service is accessed through a modern desktop or mobile web browser. University identity authentication is provided by an existing institutional sign-in service; its technical protocol and endpoint details are not yet specified. University email is the only approved outbound notification channel for the pilot. The pilot does not include a mobile application.

### Analyzer evidence spans

- REQ-EX-011 `[22,25)`: `SMS`
- REQ-EX-025 `[243,299)`: `email is the only approved outbound notification channel`

### Nearby source context

- `2. Operational Context and Business Rules`, paragraph 18, BR-04 heading: `BR-04. Notification channels`
- Paragraph 19: `The pilot uses university email addresses for appointment confirmations and cancellations. SMS delivery is not funded in the pilot.`
- Paragraph 57, assumptions/open questions: `Conflicting cancellation, notification, retention and security statements in this baseline require stakeholder review before authorization.`

### Observable comparison dimensions and uncertainties

- **Actor/action/object:** system sends a reminder to every student; source constraint governs outbound notification channels during the pilot.
- **Condition/scope:** appointment reminder 24 hours before appointment versus pilot channel policy; the pair’s direct text does not state whether the reminder requirement is in the pilot scope.
- **Uncertain:** whether reminder is included in “appointment confirmations and cancellations”; whether “only approved” is an exclusive prohibition for reminders too; whether a non-pilot scope exists for REQ-EX-011.
- **Neutral question:** Based only on the supplied source and its stated scope, do the two obligations apply to the same notification event and deployment scope? If so, can both be satisfied under the documented channel and exception rules? Cite the evidence and any missing fact.

## Pair PAIR-fa86b0b241b327a7ca454b6147f8ec62ec770806581b8c2146853c032aad67bf — REQ-EX-003 / REQ-EX-015

**Analyzer outcome:** `potential_conflict`; `comparison_kind=reservation_cardinality_scope`; applicability signal `potentially_related`. The analyzer explicitly does not infer incompatibility.

### Original requirements

- **REQ-EX-003** — source locator: `3. Functional Requirements`, line 27, DOCX paragraph 27, item FR-03.
  > The system shall allow an authenticated student to reserve one available appointment slot.
- **REQ-EX-015** — source locator: `3. Functional Requirements`, line 39, DOCX paragraph 39, item FR-15.
  > The system shall permit a student to reserve up to three future appointments at once.

### Analyzer evidence spans

- REQ-EX-003 `[51,89)`: `reserve one available appointment slot`
- REQ-EX-015 `[37,84)`: `reserve up to three future appointments at once`

### Nearby source context

- `1.2 Scope`, paragraph 9: `The pilot supports students, advisers, support staff and system administrators. Students authenticate, search available appointments, book or cancel a slot and receive notices. Advisers manage their availability. Administrators maintain staff profiles and inspect operational reports. Payment, video consultation and integration with external hospital systems are outside the pilot scope.`
- `1.3 Definitions`, Table-1: `Slot` — `A dated start time and end time assigned to one adviser.` `Booking` — `Confirmed reservation of one slot by one student.`
- `2. Operational Context and Business Rules`, paragraph 14, BR-02 heading: `BR-02. Appointment duration`; paragraph 15: `A standard appointment lasts 30 minutes. Each adviser publishes available slots in the university local time zone.`
- Paragraph 13, BR-01: `Only students with active university accounts may book appointments.`

### Observable comparison dimensions and uncertainties

- **Actor/action/object:** student reserves appointment slot(s); glossary defines a booking as one slot by one student.
- **Condition/scope:** one slot per reservation operation versus up to three future appointments at once; it is not explicit whether one action can create multiple bookings or whether “one” is per booking.
- **Uncertain:** unit of the limit, whether the requirements refer to separate transaction and aggregate scopes, and whether the authenticated-student restriction carries to FR-15.
- **Neutral question:** Do the definitions and surrounding requirements establish a shared counting scope for these limits? Can the one-slot booking definition and the up-to-three-at-once obligation both hold? Cite the source and state any missing fact.

## Pair PAIR-ff66b7ae7e8155eee23046465f4d3cc82b714de6319800349c42156dadcb17b6 — REQ-EX-017 / REQ-EX-018

**Analyzer outcome:** `potential_conflict`; `comparison_kind=measured_qualitative_performance_scope`; applicability signal `potentially_related`. No equivalence between the qualitative and quantitative statements is inferred.

### Original requirements

- **REQ-EX-017** — source locator: `4. Non-Functional Requirements`, line 42, DOCX paragraph 42, item NFR-01.
  > The system shall respond to appointment searches within 3 seconds for at least 95% of requests when 100 users are active concurrently.
- **REQ-EX-018** — source locator: `4. Non-Functional Requirements`, line 43, DOCX paragraph 43, item NFR-02.
  > The system shall be fast and reliable during busy periods.

### Analyzer evidence spans

- REQ-EX-017 `[17,65)`: `respond to appointment searches within 3 seconds`
- REQ-EX-018 `[20,57)`: `fast and reliable during busy periods`

### Nearby source context

- `1.2 Scope`, paragraph 7: `CampusCare is a proposed web-based service through which enrolled university students request appointments with academic advisers and campus support staff. This document defines the baseline functional and non-functional requirements for a pilot deployment.`
- `2. Operational Context and Business Rules`, BR-06 heading paragraph 22; paragraph 23: `The service is intended for approximately 2,000 enrolled students and 40 advisers. The university operates in a single local time zone.`
- NFR-03, paragraph 44, immediately following: `The system shall be available 99.5% of the time during each calendar month, excluding announced maintenance windows.`
- Open question paragraph 56: `The peak concurrent-user target for the production rollout beyond the pilot is unknown.`

### Observable comparison dimensions and uncertainties

- **Actor/action/object:** system performance; NFR-01 specifically appointment-search response; NFR-02 speaks generally of speed and reliability.
- **Condition/scope:** NFR-01 sets 3 seconds for at least 95% of requests at 100 concurrent active users; NFR-02 invokes undefined “busy periods”.
- **Uncertain:** whether busy periods mean the same load and search operation; what “reliable” means; whether NFR-02 adds a separate target, conflicts with NFR-01, or is merely underspecified.
- **Neutral question:** Does the source establish that “busy periods” refers to the same search workload and scope as NFR-01, and can the two obligations jointly hold? Identify what “fast” or “reliable” means only if the source defines it; otherwise record the missing information.

## Blank human record

For each pair, annotators separately record applicability, final pair class, review relevance, evidence quotes/locators, missing facts, rationale, pseudonymous annotator ID, protocol version, independence declaration, and timestamp in the blank v2 annotation form. Do not fill any field from the analyzer explanation. Preserve separate raw annotations and adjudication records. No human answers are included in this packet.
