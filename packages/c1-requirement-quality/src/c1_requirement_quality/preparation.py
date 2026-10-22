"""Creation planning only. Existing receipts and decision services own eligibility."""
from __future__ import annotations

import re

from .validation_lifecycle import clarification_resolution


def wording_proposal(text):
    """A small, auditable proposal vocabulary; never proof of equivalence."""
    if re.search(r"\b(?:and|or|when|if|unless)\b|[;:]", text, re.I):
        return None
    forms = {"displays": "display", "shows": "show", "provides": "provide", "allows": "allow",
             "stores": "store", "records": "record", "sends": "send", "returns": "return"}
    pattern = re.compile(r"\bshall(\s+not)?\s+(" + "|".join(forms) + r")\b", re.I)
    if pattern.search(text):
        return {"text": pattern.sub(lambda m: "shall" + (m[1] or "") + " " + forms[m[2].lower()], text),
                "strategy": "grammar_proposal", "source_evidence": {"source": "original_srs",
                "text": text, "notice": "Proposed grammar correction; independent meaning validation required"}}
    passive = re.fullmatch(r"([A-Za-z][\w -]*?) shall be (displayed|stored|recorded|sent|returned) by the system\.?", text)
    if passive:
        verbs = {"displayed": "display", "stored": "store", "recorded": "record", "sent": "send", "returned": "return"}
        target = passive[1][0].lower() + passive[1][1:]
        return {"text": f"The system shall {verbs[passive[2]]} {target}.", "strategy": "structural_proposal",
                "source_evidence": {"source": "original_srs", "text": text,
                "notice": "Proposed structure change; independent meaning validation required"}}
    return None


def preparation_plan(row, record, pairs=()):
    """Do not derive questions or authority merely from the persisted tier."""
    rid, text = row["requirement_id"], row["original_text"]
    if record["escalation_active"]:
        return {"mode": "conflict", "reason": "Active escalation requires an authenticated resolution and revalidation"}
    from .consistency_review import review_focus
    if any(rid in p["requirement_ids"] and review_focus(p)[0] <= 1
           and p.get("decision", "unresolved") in {"unresolved", "conflict_confirmed"} for p in pairs):
        return {"mode": "conflict", "reason": "Review conflict evidence and applicability before preparing a correction"}
    if record["clarification_requested"] or clarification_resolution(record, text, [])["unresolved_questions"]:
        return {"mode": "await_answer", "reason": "A specific clarification remains unresolved; no speculative rewrite"}
    if record["candidates"]:
        return {"mode": "validate_retained", "reason": "Reuse retained proposals; interrupted validation needs explicit retry"}
    if record["answers"]:
        return {"mode": "local", "reason": "Use current confirmed answers through existing generation and validation"}
    proposal = wording_proposal(text)
    if proposal:
        return {"mode": "wording", "reason": proposal["source_evidence"]["notice"], "proposal": proposal}
    if row["defects"] or re.search(r"\bmanage\s+(?:the\s+)?\w+", text, re.I):
        return {"mode": "evidence_first", "reason": "Check SRS facts before asking for missing stakeholder information"}
    return {"mode": "preserve_original", "reason": "No justified rewrite; register the original for independent validation"}
