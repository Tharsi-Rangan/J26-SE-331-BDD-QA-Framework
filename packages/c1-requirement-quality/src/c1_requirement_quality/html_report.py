"""Standalone, script-free HTML presentation of the authenticated export report."""
from __future__ import annotations

import hashlib
import re
from difflib import SequenceMatcher
from html import escape
from pathlib import PurePosixPath


def safe_text(value):
    text = str(value if value is not None else "Not recorded")
    # Source text is displayed as text, never markup, links or executable content.
    text = re.sub(r"\b(?:gsk_[A-Za-z0-9_-]{12,}|hf_[A-Za-z0-9_-]{12,}|sk-[A-Za-z0-9_-]{16,})\b", "[credential redacted]", text)
    text = re.sub(r"(?<![A-Za-z0-9])(?:[A-Za-z]:[\\/]|\\\\)[^\s<>\"']+", "[local path redacted]", text)
    return escape(text, quote=True)


def anchor(rid):
    return "req-" + hashlib.sha256(str(rid).encode()).hexdigest()[:24]


def block(value):
    return '<p class="prose">' + safe_text(value) + '</p>'


def table(headers, rows):
    return ('<div class="table-wrap"><table><thead><tr>' + ''.join('<th scope="col">' + safe_text(h) + '</th>' for h in headers)
            + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join('<td>' + cell + '</td>' for cell in row) + '</tr>' for row in rows)
            + '</tbody></table></div>')


def diff(before, after):
    if before == after:
        return block("Original preserved — no rewrite published.")
    a, b = before.split(), after.split()
    result = []
    for kind, start, end, new_start, new_end in SequenceMatcher(None, a, b).get_opcodes():
        if kind == "equal":
            result.append(safe_text(' '.join(a[start:end])))
        if kind in {"delete", "replace"}:
            result.append('<del>' + safe_text(' '.join(a[start:end])) + '</del>')
        if kind in {"insert", "replace"}:
            result.append('<ins>' + safe_text(' '.join(b[new_start:new_end])) + '</ins>')
    return '<p class="prose diff">' + ' '.join(result) + '</p>'


def fields(mapping, names):
    mapping = mapping if isinstance(mapping, dict) else {}
    return table(["Check", "Recorded result"], [(safe_text(name.replace('_', ' ')), safe_text(mapping.get(name, "Not assessed"))) for name in names])


def section(identifier, title, content):
    return '<section id="' + identifier + '"><h2>' + safe_text(title) + '</h2>' + content + '</section>'


def render_html(report, filenames):
    """Use allowlisted display fields; never dump receipts, paths or private maps."""
    rows, summary = report["requirements"], report["summary"]
    links = lambda row: '<a href="#' + anchor(row['requirement_id']) + '">' + safe_text(row['requirement_id']) + '</a>'
    sections = [("overview", "Overview"), ("evaluation", "Evaluation"), ("requirements", "All requirements"), ("tier-1", "Tier 1"),
        ("tier-2", "Tier 2"), ("tier-3", "Tier 3"), ("quality", "Quality findings"),
        ("clarifications", "Clarifications"), ("consistency", "Consistency"), ("candidates", "Candidates"),
        ("validation", "Validation"), ("approvals", "Approval & publication"), ("traceability", "Traceability"), ("files", "Export files")]
    cards = ''.join('<div class="card"><strong>' + safe_text(summary.get(key, 0)) + '</strong><span>' + label + '</span></div>'
        for key, label in [("total_requirements", "requirements"), ("bdd_ready", "published BDD-ready"),
                          ("approved", "published decisions accepted"), ("unresolved", "unresolved"), ("rejected", "rejected")])
    overview = (block("Source: " + report["source"]["filename"]) + '<div class="cards">' + cards + '</div>'
        + block("Only authenticated published wording appears as final. Proposals, selections and approval intents are shown separately. Unknown evidence remains unverified.")
        + block(report.get("evaluation_notice", "Accuracy metrics not available — no independent ground truth supplied.")))
    content = [section("overview", "Review overview", overview)]
    evaluation = report.get("evaluation", {})
    metrics = evaluation.get("metrics")
    measured = block(evaluation.get("notice", "Accuracy metrics not available — no independent ground truth supplied."))
    measured += fields(report.get("observations", {}), ["runtime_seconds", "runtime_status", "human_review_events", "confirmed_answers", "approval_intents", "published_requirements"])
    if metrics:
        measured += block("Original SRS detection labels are compared with independent labels. Coverage differs by dimension. Unassessed results are excluded and counted explicitly.")
        measured += fields(metrics["defects"]["micro"], ["tp", "fp", "fn", "tn", "precision", "recall", "f1"])
        measured += table(["Dimension", "Labelled", "Assessed", "Unassessed", "Agreement"], [
            (safe_text(key), *(safe_text(metrics[key][field]) for field in ("labelled", "assessed", "unassessed", "agreement")))
            for key in ("tier", "grounding", "consistency", "eligible")])
    content.append(section("evaluation", "Independent evaluation and observed activity", measured))
    columns = ["Requirement", "Tier", "Current workflow", "Grounding", "Consistency", "BDD-ready"]
    def row_summary(row):
        return (links(row), safe_text(row["tier"]), safe_text(row["workflow_status"]), safe_text(row["grounding"]["status"]),
                safe_text(row["consistency"]["status"]), safe_text(row["bdd_ready"]))
    content.append(section("requirements", "All requirements", table(columns, [row_summary(row) for row in rows])))
    for number in (1, 2, 3):
        subset = [row_summary(row) for row in rows if row["tier"].startswith(f"TIER_{number}_")]
        content.append(section(f"tier-{number}", f"Tier {number}", table(columns, subset) if subset else block("No requirements in this tier.")))
    findings = [(links(row), safe_text(d.get("type")), safe_text(d.get("evidence_span")), safe_text(d.get("explanation")))
                for row in rows for d in row["defects"]]
    content.append(section("quality", "Quality findings", block(f"Before: {summary['quality_issues_before']}; after published changes: {summary['quality_issues_after']}. No rule finding does not establish correctness.")
        + (table(["Requirement", "Finding", "Span", "Explanation"], findings) if findings else block("No implemented rule findings recorded."))))
    questions = [(links(row), safe_text(q.get("text")), safe_text(q.get("status"))) for row in rows for q in row["clarifications"]["questions"]]
    answers = [(links(row), safe_text(a.get("answer")), safe_text(a.get("actor_id")), safe_text(a.get("confirmed")))
               for row in rows for a in row["clarifications"]["answers"]]
    content.append(section("clarifications", "Clarifications", block("Human answers are attributed evidence, separate from original SRS facts.")
        + (table(["Requirement", "Question", "Status"], questions) if questions else block("No clarification questions recorded."))
        + (table(["Requirement", "Human answer", "Reviewer", "Confirmed"], answers) if answers else block("No human answers recorded."))))
    pair_rows = []
    for pair in report.get("consistency_pairs", []):
        pair_rows.append((' · '.join('<a href="#' + anchor(rid) + '">' + safe_text(rid) + '</a>' for rid in pair["requirement_ids"]),
            safe_text(pair.get("deterministic_result")), safe_text(pair.get("decision")), safe_text(pair.get("label")), safe_text(pair.get("rationale"))))
    content.append(section("consistency", "Cross-requirement consistency", block("Potential disagreement, confirmed conflict and unassessed coverage are distinct. An unresolved comparison is not proof of a contradiction.")
        + (table(["Requirements", "Deterministic check", "Human disposition", "Priority", "Reason"], pair_rows) if pair_rows else block("No peer pairs in this source."))))
    candidates, validations = [], []
    for row in rows:
        for candidate in row.get("candidate_review", []):
            candidates.append((links(row), safe_text(candidate["candidate_id"]), safe_text(candidate["text"]),
                safe_text(candidate["review_status"]), safe_text(candidate.get("approval_eligible")), safe_text(candidate.get("blocker"))))
            validations.append((links(row), safe_text(candidate["candidate_id"]), safe_text(candidate.get("validation_state")),
                safe_text(candidate.get("rule_check")), safe_text(candidate.get("grounding_check")), safe_text(candidate.get("meaning_status")),
                safe_text(candidate.get("consistency_check")), safe_text(candidate.get("bdd_check")), safe_text(candidate.get("blocker"))))
    content.append(section("candidates", "Candidate review", block("Creation, independent validation, selection and approval are separate. Preserved originals are not AI rewrites. Recommendation never authorizes publication.")
        + (table(["Requirement", "Candidate", "Proposed wording", "Review", "Eligible preview", "Blocker"], candidates) if candidates else block("No candidates retained."))))
    content.append(section("validation", "Independent validation", block("Receipts are checked from persisted state at export time. Not assessed is not a pass. Eligible previews remain conditional on explicit human review.")
        + (table(["Requirement", "Candidate", "Receipt", "Rule checks", "Source grounding", "Meaning", "Peer consistency", "BDD testability", "Blocker"], validations) if validations else block("Candidate validation has not been performed."))))
    approval_table = table(["Requirement", "Selected", "Approval intent", "Published decision", "BDD-ready"],
        [(links(row), safe_text(row.get("review_selected_candidate_id")), safe_text(row.get("active_approval")), safe_text(row["human_decision"]), safe_text(row["bdd_ready"])) for row in rows])
    history = report.get("approval_history", [])
    if history:
        approval_table += table(["Requirement", "Reviewer", "Time", "Intent digest", "State"], [(links(item), safe_text(item["reviewer"]),
            safe_text(item["recorded_at"]), safe_text(item["sha256"]), safe_text(item["state"])) for item in history])
    content.append(section("approvals", "Approval and publication", approval_table))
    trace = fields(report["source"], ["filename", "document_id", "sha256"]) + fields(report["artifact"], ["snapshot_id", "sha256", "workflow_sha256"])
    trace += table(["Requirement", "Original source item", "Section", "Line", "Page", "Paragraph", "Table"], [(links(row), safe_text(row.get("source_document_item")),
        safe_text((row.get("source_location") or {}).get("section")), safe_text((row.get("source_location") or {}).get("line")),
        safe_text((row.get("source_location") or {}).get("page")), safe_text((row.get("source_location") or {}).get("paragraph")),
        safe_text((row.get("source_location") or {}).get("table"))) for row in rows])
    content.append(section("traceability", "Source traceability", trace))
    for row in rows:
        evidence = row.get("original_rag_evidence") or {}
        diagnostics = evidence.get("diagnostics", [])
        snippets = [block("Source evidence: " + str(item.get("text", ""))) for item in row["grounding"].get("evidence", [])]
        # Known RAG evidence shapes only; local provenance paths are omitted.
        for item in diagnostics:
            snippets.append(fields(item, ["outcome", "method", "model", "diagnostic"]))
            snippets.append(block("Fact: " + str((item.get("fact") or {}).get("text", "Not recorded"))))
            for passage in item.get("retrieved_evidence", []):
                snippets.append(block("Retrieved source passage: " + str(passage.get("text", ""))))
                snippets.append(fields(passage, ["chunk_id", "section", "start_line", "end_line"]))
            for check in item.get("evidence_assessments", []):
                snippets.append(fields(check, ["chunk_id", "outcome", "applicability", "rationale"]))
        detail = (block("Original: " + row["original_text"]) + block("Published final: " + row["final_text"])
            + diff(row["original_text"], row["final_text"])
            + '<details><summary>Grounding, checks and evidence</summary>'
            + fields(row["grounding"], ["status", "explanation"]) + fields(row["consistency"], ["status", "explanation"])
            + fields(row["validation"], ["status"]) + fields(row["validation"].get("checks", {}), ["quality", "grounding", "consistency", "bdd_readiness"])
            + ''.join(snippets) + '</details>'
            + '<p><a href="#requirements">Return to requirement list</a></p>')
        content.append('<article id="' + anchor(row["requirement_id"]) + '"><h2>' + safe_text(row["requirement_id"]) + '</h2>' + detail + '</article>')
    # Only names for files actually staged by the exporter may become links.
    file_links = []
    for name in filenames:
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or not re.fullmatch(r"[A-Za-z0-9_./-]+", name):
            raise ValueError("Unsafe report artifact link")
        file_links.append('<li><a href="' + escape(name, quote=True) + '">' + safe_text(name) + '</a></li>')
    content.append(section("files", "Export files", '<ul>' + ''.join(file_links) + '</ul>' + block("The C2 JSON is copied byte for byte from the authenticated snapshot. Blocked and unpublished rows remain non-ready.")))
    nav = ''.join('<a href="#' + identifier + '">' + title + '</a>' for identifier, title in sections)
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src \'none\'; base-uri \'none\'; form-action \'none\'">'
        '<title>C1 requirement quality report</title><style>' + CSS + '</style></head><body>'
        '<a class="skip" href="#overview">Skip navigation</a><header><span>C1 / REQUIREMENT QUALITY</span><h1>Review &amp; traceability report</h1>'
        '<p>Local report · source-bound evidence · explicit human authorization</p></header><nav aria-label="Report sections">' + nav
        + '</nav><main>' + ''.join(content) + '</main><footer>Generated from verified persisted state. This report does not grant readiness.</footer></body></html>')


CSS = """
:root{color-scheme:light;--ink:#17263a;--muted:#526278;--line:#d9e1ea;--accent:#145d92}
*{box-sizing:border-box}body{margin:0;background:#f3f6fa;color:var(--ink);font:16px/1.6 system-ui,Segoe UI,sans-serif}
header{background:#142b43;color:#fff;padding:3rem max(5vw,1rem)}header span{letter-spacing:.15em;color:#9bd1f8;font-size:.8rem}h1{font-size:clamp(1.7rem,4vw,2.7rem);line-height:1.2;margin:.8rem 0}header p{color:#c1d3e3}
nav{position:sticky;top:0;background:#fff;border-bottom:1px solid var(--line);padding:.7rem 5vw;display:flex;gap:.6rem 1rem;flex-wrap:wrap;z-index:1}a{color:var(--accent);text-underline-offset:.2em}nav a{font-size:.85rem}
main{max-width:1440px;margin:auto;padding:1rem 3vw}section,article{background:#fff;border:1px solid var(--line);border-radius:12px;padding:1.5rem;margin:1.3rem 0;scroll-margin-top:9rem}h2{font-size:1.3rem;margin:0 0 1rem}p{margin:.7rem 0}.prose{white-space:pre-wrap;overflow-wrap:anywhere}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:1rem;margin:1.2rem 0}.card{border:1px solid var(--line);padding:1rem;border-radius:8px}.card strong{display:block;font-size:2rem;color:var(--accent)}.card span{font-size:.85rem;color:var(--muted)}
.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;text-align:left;font-size:.88rem}th,td{padding:.75rem;border-bottom:1px solid var(--line);vertical-align:top;white-space:pre-wrap;overflow-wrap:anywhere;min-width:110px}th{background:#edf3f8}tr:hover td{background:#f7faff}details{margin:1rem 0;border:1px solid var(--line);padding:1rem;border-radius:6px}summary{cursor:pointer;font-weight:600}del{color:#972337;background:#ffeded}ins{color:#155d3d;background:#e7f7ed;text-decoration:underline}footer{padding:2rem;text-align:center;color:var(--muted);font-size:.8rem}.skip{position:absolute;left:-9999px}.skip:focus{left:1rem;top:1rem;background:white;padding:1rem;z-index:3}:focus-visible{outline:3px solid #de8a1f;outline-offset:3px}
@media(max-width:600px){nav{position:static}section,article{padding:1rem}main{padding:0 .5rem}}
@media print{nav,.skip{display:none}body{background:white;font-size:10pt}section,article{break-inside:avoid;border-radius:0}details{display:block}a{color:inherit}.table-wrap{overflow:visible}}
"""
