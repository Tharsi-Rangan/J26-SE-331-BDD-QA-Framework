"""Deletion is confined to synthetic owned sessions inside each pytest directory."""
import json
import uuid
import socket
import hashlib
import os
import stat
from pathlib import Path

import pytest

from c1_requirement_quality.demo_workflow import delete_saved_session, _session_lock
from test_candidate_validation import context
from test_grounded_review_intents import review

_SYSTEM_CONNECT = socket.socket.connect


@pytest.fixture
def saved_sessions(tmp_path):
    root = tmp_path / "sessions"
    root.mkdir()
    source = tmp_path / "original.md"
    source.write_text("Original research SRS: must remain unchanged", encoding="utf-8")
    paths = []
    for _ in range(2):
        path = root / ("session-" + uuid.uuid4().hex)
        (path / "artifacts").mkdir(parents=True)
        (path / "artifacts/result.json").write_text("synthetic result")
        (path / "session.json").write_text(json.dumps({"version": 1, "source": str(source),
            "base_artifact": str(path / "initial/c1/validated_requirements.json"),
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest()}))
        paths.append(path)
    return root, source, paths


def test_confirmation_required_and_only_selected_owned_tree_is_deleted(saved_sessions):
    root, source, (selected, other) = saved_sessions
    original = source.read_bytes()
    with pytest.raises(ValueError, match="confirmation"):
        delete_saved_session(root, selected.name)
    assert selected.exists()
    delete_saved_session(root, selected.name, confirmed=True)
    assert not selected.exists()
    assert (other / "artifacts/result.json").read_text() == "synthetic result"
    assert source.read_bytes() == original


@pytest.mark.skipif(os.name != "nt", reason="Windows read-only unlink regression")
@pytest.mark.parametrize("relative", [
    ".c1-run-pending-test/c1/internal/source/synthetic.docx", "synthetic.docx",
])
def test_windows_readonly_owned_file_is_deleted_without_changing_external_files(saved_sessions, relative):
    root, source, (selected, other) = saved_sessions
    archived = selected / relative
    archived.parent.mkdir(parents=True, exist_ok=True)
    archived.write_bytes(b"synthetic archived DOCX")
    peer_file = other / "artifacts/result.json"
    preserved = {path: path.read_bytes() for path in (source, peer_file)}
    for path in (archived, source, peer_file):
        path.chmod(stat.S_IREAD)
    attributes = {path: path.stat().st_file_attributes for path in preserved}
    try:
        assert archived.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY
        delete_saved_session(root, selected.name, confirmed=True)
        assert not selected.exists()
        for path, raw in preserved.items():
            assert path.read_bytes() == raw
            assert path.stat().st_file_attributes == attributes[path]
    finally:
        for path in (archived, source, peer_file):
            if path.exists():
                path.chmod(stat.S_IWRITE)


@pytest.mark.skipif(os.name != "nt", reason="Windows read-only hard-link protection")
def test_windows_readonly_shared_file_is_not_made_writable(saved_sessions):
    root, source, (selected, other) = saved_sessions
    archived = selected / "artifacts/shared.docx"
    os.link(source, archived)
    original = source.read_bytes()
    source.chmod(stat.S_IREAD)
    attributes = source.stat().st_file_attributes
    try:
        with pytest.raises(PermissionError):
            delete_saved_session(root, selected.name, confirmed=True)
        assert source.read_bytes() == original
        assert source.stat().st_file_attributes == attributes
        assert archived.exists() and other.exists()
        assert (selected / "session.json").exists() and (selected / ".deleting").exists()
    finally:
        source.chmod(stat.S_IWRITE)


@pytest.mark.parametrize("identifier", ["", "..", "session-x", "../session-" + "a" * 32,
                                       "session-" + "a" * 32 + "/../other"])
def test_unsafe_identifiers_never_touch_data(saved_sessions, identifier):
    root, source, paths = saved_sessions
    with pytest.raises(ValueError, match="identifier"):
        delete_saved_session(root, identifier, confirmed=True)
    assert source.exists() and all(p.exists() for p in paths)


@pytest.mark.parametrize("lock", [".demo.lock", ".validate-synthetic.lock", ".view-synthetic.lock"])
def test_running_and_open_sessions_cannot_be_deleted(saved_sessions, lock):
    root, source, (selected, other) = saved_sessions
    with _session_lock(selected, name=lock):
        with pytest.raises(RuntimeError, match="Another terminal"):
            delete_saved_session(root, selected.name, confirmed=True)
    assert not (selected / ".deleting").exists()
    assert source.exists() and other.exists() and selected.exists()
    with pytest.raises(ValueError, match="active"):
        delete_saved_session(root, selected.name, confirmed=True, active_workspaces=[selected])


def test_outside_session_is_not_deleted(saved_sessions, tmp_path):
    root, source, paths = saved_sessions
    outside = tmp_path / ("session-" + uuid.uuid4().hex)
    outside.mkdir()
    with pytest.raises(ValueError, match="inside"):
        delete_saved_session(root, outside.name, confirmed=True)
    assert outside.exists() and all(p.exists() for p in paths) and source.exists()


def test_artifacts_still_used_by_another_saved_session_are_preserved(saved_sessions):
    root, source, (selected, other) = saved_sessions
    meta = json.loads((other / "session.json").read_bytes())
    meta["base_artifact"] = str(selected / "artifacts/result.json")
    (other / "session.json").write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="Another saved session depends"):
        delete_saved_session(root, selected.name, confirmed=True)
    assert selected.exists() and other.exists() and source.exists()


def test_link_and_protected_tree_are_rejected(saved_sessions, monkeypatch):
    root, source, (selected, _) = saved_sessions
    original = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda p: p == selected / "artifacts" or original(p))
    with pytest.raises(ValueError, match="reparse|symlink"):
        delete_saved_session(root, selected.name, confirmed=True)
    monkeypatch.setattr(Path, "is_symlink", original)
    (selected / "models").mkdir()
    with pytest.raises(ValueError, match="Protected"):
        delete_saved_session(root, selected.name, confirmed=True)
    assert source.exists() and (selected / "session.json").exists()


def test_malformed_metadata_and_unowned_source_are_rejected(saved_sessions):
    root, _, (selected, _) = saved_sessions
    meta = selected / "session.json"
    meta.write_text('{}')
    with pytest.raises(ValueError, match="Malformed"):
        delete_saved_session(root, selected.name, confirmed=True)
    original = selected / "unowned-original.md"
    original.write_text("Do not delete")
    meta.write_text(json.dumps({"version": 1, "source": str(original),
        "base_artifact": str(selected / "initial/c1/validated_requirements.json"),
        "source_sha256": hashlib.sha256(original.read_bytes()).hexdigest()}))
    with pytest.raises(ValueError, match="source"):
        delete_saved_session(root, selected.name, confirmed=True)
    assert original.read_text() == "Do not delete"


@pytest.mark.parametrize("name", ["models", ".git", ".venv", "node_modules"])
def test_protected_storage_roots_are_rejected(tmp_path, name):
    root = tmp_path / name
    root.mkdir()
    with pytest.raises(ValueError, match="Protected"):
        delete_saved_session(root, "session-" + "a" * 32, confirmed=True)


def test_partial_failure_retains_picker_metadata_and_allows_explicit_retry(saved_sessions, monkeypatch):
    import shutil
    root, source, (selected, other) = saved_sessions
    remove = shutil.rmtree
    def failed(path, **kwargs):
        raise PermissionError("synthetic locked artifact")
    monkeypatch.setattr(shutil, "rmtree", failed)
    with pytest.raises(PermissionError, match="synthetic"):
        delete_saved_session(root, selected.name, confirmed=True)
    assert (selected / "session.json").is_file() and (selected / ".deleting").is_file()
    monkeypatch.setattr(shutil, "rmtree", remove)
    delete_saved_session(root, selected.name, confirmed=True)
    assert not selected.exists() and other.exists() and source.exists()


@pytest.mark.parametrize("readonly", [False, pytest.param(True, marks=pytest.mark.skipif(
    os.name != "nt", reason="Windows read-only confirmed deletion"))])
def test_saved_session_picker_cancel_and_confirmation_capture_selected_session(saved_sessions, readonly):
    from test_tui import run_journey
    from textual.widgets import OptionList
    from c1_requirement_quality.tui import C1App, SessionsScreen, DeleteSessionConfirmation
    root, source, _ = saved_sessions
    async def journey():
        app = C1App(root=root)
        async with app.run_test(size=(120, 42)) as pilot:
            await pilot.press("down", "enter")
            picker = app.screen
            assert isinstance(picker, SessionsScreen)
            selected, other = picker.paths
            archived = selected / "artifacts/synthetic.docx"
            if readonly:
                archived.write_bytes(b"synthetic archived DOCX")
                archived.chmod(stat.S_IREAD)
            assert await pilot.click("#delete-session")
            await pilot.pause()
            await pilot.wait_for_scheduled_animations()
            assert isinstance(app.screen, DeleteSessionConfirmation)
            assert await pilot.click("#cancel")
            await pilot.pause()
            assert selected.exists() and other.exists()
            if readonly:
                assert archived.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY
            assert await pilot.click("#delete-session")
            await pilot.pause()
            await pilot.wait_for_scheduled_animations()
            assert app.screen.selected == selected
            picker.query_one(OptionList).highlighted = 1
            assert await pilot.click("#confirm-delete")
            await pilot.pause()
            assert not selected.exists() and other.exists() and source.exists()
            assert picker.paths == [other]
    run_journey(journey(), connect=_SYSTEM_CONNECT)


def test_saved_session_picker_exposes_read_only_history(review, tmp_path):
    from test_tui import run_journey
    from c1_requirement_quality.demo_workflow import DemoSession
    from c1_requirement_quality.tui import C1App, Details
    session, _, _, _, factory = review
    root = tmp_path / "saved"
    saved = DemoSession.create(root / ("session-" + uuid.uuid4().hex),
                               artifact=session.current, source=session.source)
    retained = {p: p.read_bytes() for p in saved.workspace.rglob("*.json")}
    async def journey():
        app = C1App(root=root, analyser_factory=factory)
        async with app.run_test(size=(120, 42)) as pilot:
            await pilot.press("down", "enter")
            assert await pilot.click("#inspect-session")
            await pilot.pause()
            assert isinstance(app.screen, Details)
            assert "HISTORY INSPECTION ONLY" in app.screen.content
            assert str(saved.source) in app.screen.content
    run_journey(journey(), connect=_SYSTEM_CONNECT)
    assert all(p.read_bytes() == raw for p, raw in retained.items())
