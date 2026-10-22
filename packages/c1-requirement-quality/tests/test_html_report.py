"""Local report security, real staged export, and user-initiated open actions."""
import asyncio
import copy
import json
from html.parser import HTMLParser
from pathlib import Path

import pytest

from c1_requirement_quality.html_report import render_html, anchor
from c1_requirement_quality.refined_export import export_refined_srs
from c1_requirement_quality import report_destination
from c1_requirement_quality.tui import C1App, ExportComplete
from test_candidate_validation import context
from test_grounded_review_intents import review


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids, self.hrefs, self.tags = [], [], []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "href" in attrs:
            self.hrefs.append(attrs["href"])


def test_full_bundle_links_and_unpublished_approval(review, tmp_path):
    session, rid, _, _, _ = review
    result = session.prepare_review_batch([rid])
    cid = result["requirements"][0]["recommendation"]["recommended_candidate_id"]
    session.review_action({"requirement_id": rid, "selected_candidate_id": cid}, "synthetic-reviewer", True)
    session.approve_review_batch({rid: cid}, "synthetic-reviewer", True)
    before = session.current.read_bytes(), session.source.read_bytes()
    paths = export_refined_srs(session, tmp_path / "complete", include_handoff=True)
    report = json.loads(paths["quality_report.json"].read_bytes())
    html = paths["index.html"].read_text(encoding="utf-8")
    links = Links(html)
    assert len(links.ids) == len(set(links.ids))
    for href in links.hrefs:
        if href.startswith("#"):
            assert href[1:] in links.ids
        else:
            assert href in paths and (paths["index.html"].parent / href).is_file()
    assert not {"script", "iframe", "img", "form"} & set(links.tags)
    assert "approved_unpublished" in html and "COMPLETED" in html
    assert str(session.current) not in html and "Accuracy metrics not available" in html
    assert report["requirements"][0]["active_approval"] is True
    assert report["approval_history"][0]["reviewer"] == "synthetic-reviewer"
    assert report["approval_history"][0]["state"] == "active unpublished"
    assert report["requirements"][0]["candidate_review"][0]["approval_eligible"] is True
    assert report["requirements"][0]["candidate_review"][0]["rule_check"] == "pass"
    assert report["requirements"][0]["candidate_review"][0]["bdd_check"] == "pass"
    assert paths["c1/validated_requirements.json"].read_bytes() == before[0]
    assert (session.current.read_bytes(), session.source.read_bytes()) == before
    assert not session.read()[0]["requirements"][0]["bdd_ready"]
    with pytest.raises(FileExistsError):
        export_refined_srs(session, paths["index.html"].parent, include_handoff=True)


def test_hostile_source_values_are_text_and_paths_and_keys_are_omitted(review, tmp_path):
    paths = export_refined_srs(review[0], tmp_path / "safe")
    report = json.loads(paths["quality_report.json"].read_bytes())
    attack = '<script>alert("source")</script><a href="https://evil.example">x</a>'
    report["requirements"][0]["original_text"] = attack + r" C:\private\source.txt gsk_abcdefghijklmnop"
    report["requirements"][0]["final_text"] = attack
    report["source"]["filename"] = attack
    html = render_html(report, ["index.html"])
    parsed = Links(html)
    assert "script" not in parsed.tags and "https://evil.example" not in parsed.hrefs
    assert "&lt;script&gt;" in html and 'C:\\private\\source.txt' not in html
    assert "https://evil.example" in html  # Source URLs remain escaped text, never links.
    assert 'gsk_abcdefghijklmnop' not in html
    assert anchor(report["requirements"][0]["requirement_id"]) in parsed.ids


def test_independent_gold_is_embedded_without_changing_readiness(review, tmp_path):
    session, rid, _, _, _ = review
    gold = {"schema_version": 1, "label_source": "independent_human", "annotator_id": "synthetic-independent-reviewer",
        "independence_confirmed": True, "source_sha256": session.read()[2]["sha256"],
        "requirements": [{"requirement_id": rid, "defects": [], "tier": "TIER_1_AUTO_REFINE"}]}
    gold_file = tmp_path / "synthetic-human-labels.json"
    gold_file.write_text(json.dumps(gold))
    before = session.current.read_bytes(), session.source.read_bytes()
    paths = export_refined_srs(session, tmp_path / "evaluated-bundle", include_handoff=True, gold_path=gold_file)
    evaluation = json.loads(paths["evaluation_report.json"].read_bytes())
    from hashlib import sha256
    assert evaluation["gold_sha256"] == sha256(gold_file.read_bytes()).hexdigest()
    assert evaluation["metrics"]["tier"]["labelled"] == 1
    assert 'evaluation_report.json' in Links(paths["index.html"].read_text(encoding="utf-8")).hrefs
    assert (session.current.read_bytes(), session.source.read_bytes()) == before
    assert not session.read()[0]["requirements"][0]["bdd_ready"]


@pytest.mark.parametrize("name", ["../private.json", "https://evil.example", "C:/private", 'x\"onclick=\"bad', "a\\b"])
def test_artifact_links_are_bundle_relative_only(review, tmp_path, name):
    paths = export_refined_srs(review[0], tmp_path / "report", formats={"quality"})
    report = json.loads(paths["quality_report.json"].read_bytes())
    with pytest.raises(ValueError, match="artifact link"):
        render_html(report, [name])


def test_downloads_resolution_and_no_early_write(tmp_path, monkeypatch):
    downloads = tmp_path / "Relocated Downloads"
    downloads.mkdir()
    monkeypatch.setattr(report_destination, "downloads_known_folder", lambda: downloads)
    first, note = report_destination.suggested_destination(tmp_path / "session")
    second, _ = report_destination.suggested_destination(tmp_path / "session")
    assert first.parent == downloads and first != second and not first.exists()
    assert "Windows Downloads" in note
    monkeypatch.setattr(report_destination, "downloads_known_folder", lambda: None)
    fallback, note = report_destination.suggested_destination(tmp_path / "session")
    assert fallback.parent == tmp_path / "session/exports" and "unavailable" in note
    assert not fallback.exists()


@pytest.mark.parametrize("size", [(120, 40), (80, 30), (40, 18)])
def test_open_buttons_use_actual_export_files_only(tmp_path, monkeypatch, size):
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    html = bundle / "index.html"
    html.write_text("synthetic report")
    opened, again = [], []
    monkeypatch.setattr(report_destination, "open_export_path", lambda path: opened.append(Path(path)))
    async def journey():
        app = C1App(root=tmp_path / "empty")
        async with app.run_test(size=size) as pilot:
            app.push_screen(ExportComplete({"index.html": html}, lambda: again.append(True)))
            await pilot.pause()
            assert opened == []
            for button in app.screen.query("Button"):
                assert 0 <= button.region.x < button.region.right <= size[0]
                assert 0 <= button.region.y < button.region.bottom <= size[1]
            await pilot.click("#open-report")
            await pilot.click("#open-folder")
            assert opened == [html, bundle]
            await pilot.click("#export-again")
            assert again == [True]
    asyncio.run(journey())
