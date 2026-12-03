"""Saved-sidecar terminal review; existing C1 services own all decision policy."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any, Callable
from contextlib import contextmanager

from c1_requirement_quality.source_integrity import verify_source, _verify_snapshot
from c1_requirement_quality.workflow_persistence import load_state
from c1_requirement_quality.refinement import stable_candidate_id, _evaluate_candidate, _consistency_with_candidate, _candidate_validation, clarification_questions_for
from c1_requirement_quality.tier_classifier import classify_tier
from c1_requirement_quality.validation_lifecycle import clarification_resolution
from c1_requirement_quality.clarification_proposals import _load_diagnostics, _context, validate_proposal


def _hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _verified_journal(workspace: Path, anchor=None) -> list[dict[str, Any]]:
    """Read the hash chain once, optionally through an exact retained prefix."""
    events = []
    previous = None
    for index, path in enumerate(sorted((workspace / "events").glob("*.json")), 1):
        if anchor is not None and index > anchor["sequence"]:
            break
        event = json.loads(path.read_bytes())
        if not isinstance(event, dict):
            raise ValueError("Invalid demo journal event")
        signature = event.get("sha256")
        body = {key: value for key, value in event.items() if key != "sha256"}
        if (event.get("sequence") != index or event.get("previous") != previous
                or _hash(json.dumps(body, sort_keys=True).encode()) != signature):
            raise ValueError("Invalid demo journal chain")
        events.append(event)
        previous = signature
    if anchor is not None and (len(events) != anchor["sequence"] or previous != anchor["sha256"]):
        raise ValueError("Registry journal prefix anchor mismatch")
    return events


def _write(path: Path, value: Any) -> None:
    """Atomically publish a new journal/action file, never replace existing content."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Reserve a short exclusive staging name beside the destination. A full
    # UUID can exceed Windows MAX_PATH even when reference.json itself fits.
    descriptor, name = tempfile.mkstemp(prefix=".p-", dir=path.parent)
    pending = Path(name)
    binary = isinstance(value, bytes)
    with os.fdopen(descriptor, "wb" if binary else "w", encoding=None if binary else "utf-8") as stream:
        if binary:
            stream.write(value)
        else:
            json.dump(value, stream, indent=2, ensure_ascii=False, allow_nan=False)
        stream.flush()
        os.fsync(stream.fileno())
    os.link(pending, path)
    pending.unlink()


@contextmanager
def _session_lock(workspace: Path, *, name=".demo.lock", conflict_error=RuntimeError,
                  _allow_deleting=False):
    """OS releases this lock even after a hard crash; no stale PID-file replay."""
    if not _allow_deleting and (workspace / ".deleting").exists():
        raise RuntimeError("Session deletion is in progress")
    with (workspace / name).open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise conflict_error("Another terminal owns this demo session; no changes made") from None
        try:
            if not _allow_deleting and (workspace / ".deleting").exists():
                raise RuntimeError("Session deletion is in progress")
            yield
        finally:
            if os.name == "nt":
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


def inspect_saved_history(workspace: Path):
    """Read retained local bytes and journal hashes, never authorize old lineage.

    Published policy-bound ancestry still needs current validation. This view
    intentionally supplies no workflow context, approvals, or export capability.
    """
    from c1_requirement_quality.source_integrity import _verify_source_local
    from c1_requirement_quality.workflow_persistence import _reject_ancestry_reparse
    workspace = workspace.resolve()
    _reject_ancestry_reparse(workspace)
    meta = json.loads((workspace / "session.json").read_bytes())
    if meta.get("version") != 1:
        raise ValueError("Unsupported session metadata")
    source = Path(meta["source"])
    if _hash(source.read_bytes()) != meta["source_sha256"]:
        raise ValueError("Session SRS changed")
    artifact = Path(meta["base_artifact"])
    if meta.get("base_sha256") and _hash(artifact.read_bytes()) != meta["base_sha256"]:
        raise ValueError("Session base artifact changed")
    _, _, data = _verify_source_local(artifact, source)
    events = _verified_journal(workspace)
    pending = None
    for event in events:
        if event["kind"] == "pending":
            if pending is not None or event["parent"] != str(artifact):
                raise ValueError("Invalid historical operation ordering")
            pending = event
        elif event["kind"] in {"completed", "cancelled"}:
            if pending is None or event["operation_id"] != pending["operation_id"]:
                raise ValueError("Orphan historical operation")
            if event["kind"] == "completed":
                artifact = Path(pending["out"]) / "c1/validated_requirements.json"
                if _hash(artifact.read_bytes()) != event["artifact_sha256"]:
                    raise ValueError("Historical artifact digest mismatch")
                _, _, data = _verify_source_local(artifact, source)
            pending = None
    return {"source": source, "artifact": data, "events": events,
            "current_policy_authorized": False}


def delete_saved_session(root: Path, session_id: str, *, confirmed=False, active_workspaces=()):
    import re
    from c1_requirement_quality.workflow_persistence import _reject_ancestry_reparse
    if confirmed is not True:
        raise ValueError("Explicit deletion confirmation required")
    if not isinstance(session_id, str) or not re.fullmatch(r"session-[0-9a-f]{32}", session_id):
        raise ValueError("Unsafe session identifier")
    _reject_ancestry_reparse(root)
    root = root.resolve(strict=True)
    if any(p.name.lower() in {".git", ".venv", "models", "node_modules"} for p in (root, *root.parents)):
        raise ValueError("Protected session storage root")
    with _session_lock(root, name=".delete-" + session_id + ".lock"):
        return _delete_saved_session(root, session_id, confirmed=confirmed, active_workspaces=active_workspaces)


def _delete_saved_session(root: Path, session_id: str, *, confirmed=False, active_workspaces=()):
    """Delete one confirmed, owned session; never follow metadata paths or links.

    There is no session index: the picker enumerates session.json files. Keep
    that metadata until all owned artifacts are removed, including on failure.
    The deletion marker blocks new session operations after locks are checked.
    """
    import re
    import shutil
    import stat
    from contextlib import ExitStack
    from c1_requirement_quality.workflow_persistence import _reject_ancestry_reparse
    if confirmed is not True:
        raise ValueError("Explicit deletion confirmation required")
    if not isinstance(session_id, str) or not re.fullmatch(r"session-[0-9a-f]{32}", session_id):
        raise ValueError("Unsafe session identifier")
    _reject_ancestry_reparse(root)
    root = root.resolve(strict=True)
    target = root / session_id
    _reject_ancestry_reparse(target)
    if not target.is_dir() or target.resolve().parent != root:
        raise ValueError("Deletion must stay inside the designated session root")
    if any(Path(path).resolve() == target for path in active_workspaces):
        raise ValueError("An active session cannot be deleted")
    meta_path = target / "session.json"
    meta = json.loads(meta_path.read_bytes())
    if (not isinstance(meta, dict) or type(meta.get("version")) is not int or meta["version"] != 1
            or not isinstance(meta.get("source"), str)
            or not Path(meta["source"]).is_absolute()
            or not isinstance(meta.get("base_artifact"), str)
            or not Path(meta["base_artifact"]).is_absolute()
            or not isinstance(meta.get("source_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", meta["source_sha256"])):
        raise ValueError("Malformed session metadata; deletion refused")
    original = Path(meta["source"]).resolve()
    archive = target / "initial/c1/internal/source"
    if original.is_relative_to(target) and not original.is_relative_to(archive):
        raise ValueError("Refusing to delete a source outside the owned source archive")
    # Imported sessions can retain another session's artifact/source rather
    # than owning a copy. Refuse deletion of data still used by a saved peer.
    for peer in root.glob("session-*/session.json"):
        if peer.parent == target:
            continue
        _reject_ancestry_reparse(peer)
        try:
            other = json.loads(peer.read_bytes())
            if not isinstance(other, dict):
                raise ValueError("Malformed peer session")
        except (ValueError, OSError) as error:
            raise ValueError("Cannot establish saved-session ownership; peer metadata is unreadable") from error
        if any(isinstance(other.get(key), str) and Path(other[key]).resolve().is_relative_to(target)
               for key in ("source", "base_artifact")):
            raise ValueError("Another saved session depends on this session's source or artifacts")
    for directory, dirs, files in os.walk(target, followlinks=False):
        for name in dirs + files:
            path = Path(directory) / name
            _reject_ancestry_reparse(path)
            if path.is_dir() and name.lower() in {".git", ".venv", "models", "node_modules"}:
                raise ValueError("Protected data found inside session; deletion refused")
    marker = target / ".deleting"
    # A previous partial deletion keeps metadata and can be explicitly retried.
    with ExitStack() as locks:
        locks.enter_context(_session_lock(target, _allow_deleting=True))
        marker.touch(exist_ok=True)
        try:
            for path in list(target.glob(".validate-*.lock")) + list(target.glob(".view-*.lock")):
                locks.enter_context(_session_lock(target, name=path.name, _allow_deleting=True))
        except Exception:
            marker.unlink()
            raise
    # The root and final resolved target were checked before recursive removal.
    # Python's rmtree does not traverse directory symlinks/junctions; preflight
    # above also rejects reparse points and protects external SRS/model paths.
    def remove_readonly_file(function, name, error):
        # Retry only Windows read-only file unlinks, never directory/ACL errors.
        if os.name != "nt" or function is not os.unlink or not isinstance(error, PermissionError):
            raise error
        path = Path(name)
        _reject_ancestry_reparse(path)
        if path == target or not path.resolve().is_relative_to(target):
            raise error
        info = path.lstat()
        # chmod affects all hard links to a file, including external originals.
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or not info.st_file_attributes & stat.FILE_ATTRIBUTE_READONLY):
            raise error
        path.chmod(info.st_mode | stat.S_IWRITE)
        function(path)

    def unlink_owned(path):
        try:
            path.unlink()
        except OSError as error:
            remove_readonly_file(os.unlink, path, error)

    for path in target.iterdir():
        if path.name in {"session.json", ".deleting"}:
            continue
        _reject_ancestry_reparse(path)
        if path.is_dir():
            shutil.rmtree(path, onexc=remove_readonly_file)
        else:
            unlink_owned(path)
    unlink_owned(meta_path)
    unlink_owned(marker)
    target.rmdir()


class DemoSession:
    """Append-only review intents alongside independently sealed C1 snapshots."""

    @classmethod
    def create(cls, workspace: Path, *, artifact: Path | None = None, source: Path | None = None,
               run_id: str | None = None, registry: Path | None = None,
               project_code: str = "EX", document_id: str | None = None, progress=None, stage_progress=None,
               mandatory_ml: bool = False, classifier: Any | None = None,
               mandatory_rag: bool = False) -> DemoSession:
        from c1_requirement_quality import cli
        workspace = workspace.resolve()
        if (mandatory_ml or mandatory_rag) and artifact is not None:
            raise ValueError("Mandatory initial ML analysis requires a new source analysis")
        if workspace.exists():
            raise FileExistsError("New demo workspace must not exist; use --resume for an existing session")
        if artifact is not None:
            artifact = artifact.resolve()
            manifest = json.loads((artifact.parent / "internal/source_manifest.json").read_text(encoding="utf-8"))
            source = source.resolve() if source else artifact.parent / "internal" / manifest["archived_source"]
            _, manifest, data, _ = _verify_snapshot(artifact, source)
            cli._validate_contract_artifact(data)
            initial_hash = manifest["artifact_sha256"]
        else:
            if source is None or registry is None or run_id is None:
                raise ValueError("New analysis requires --srs, --registry and --run-id")
            source = source.resolve()
            if not source.is_file():
                raise FileNotFoundError(source)
            artifact = workspace / "initial/c1/validated_requirements.json"
            initial_hash = None
        if artifact.drive.lower() != workspace.drive.lower():
            raise ValueError("Session and run family must be on the same drive for relative workflow ancestry")
        source_hash = _hash(source.read_bytes())
        original_source = source
        if initial_hash is None:
            source = artifact.parent / "internal/source" / source.name
        workspace.mkdir(parents=True)
        with _session_lock(workspace):
            _write(workspace / "session.json", {"version": 1, "base_artifact": str(artifact),
                "base_sha256": initial_hash, "source": str(source), "source_sha256": source_hash,
                "expected_run_id": run_id if initial_hash is None else None,
                "mandatory_ml": mandatory_ml, "mandatory_rag": mandatory_rag})
            if initial_hash is None:
                try:
                    cli.run(original_source, workspace / "initial", run_id, project_code,
                            registry_path=registry, grounding_mode="rag" if mandatory_rag else "lexical",
                            document_id=document_id, progress=progress, stage_progress=stage_progress,
                            mandatory_rag=mandatory_rag)
                except Exception as error:
                    if mandatory_rag and "Mandatory RAG grounding incomplete" in str(error):
                        _write(workspace / "rag_failure.json", {"status": "incomplete", "error": str(error)})
                    raise
            if mandatory_ml:
                if stage_progress:
                    stage_progress("review", "pending", "Waiting for mandatory ML classification")
                    stage_progress("ml", "running", "Verifying and running local DistilBERT; experimental scores only")
                try:
                    from c1_requirement_quality.ml.ml_diagnostics import defect_diagnostics_run
                    sidecar = workspace / "sidecars/initial-defect-predictions.json"
                    defect_diagnostics_run(artifact, sidecar, classifier=classifier)
                    _, manifest, data, _ = _verify_snapshot(artifact, source)
                    _, digest = _load_diagnostics(sidecar, data, manifest["artifact_sha256"], "distilbert")
                    _write(workspace / "ml_analysis.json", {
                        "status": "completed", "input_sha256": manifest["artifact_sha256"],
                        "sidecar_sha256": digest,
                    })
                except Exception as error:
                    detail = f"{type(error).__name__}: {error}"
                    _write(workspace / "ml_failure.json", {"status": "incomplete", "error": detail})
                    if stage_progress: stage_progress("ml", "failed", detail)
                    raise ValueError(f"Mandatory ML classification incomplete: {detail}") from error
                if stage_progress:
                    stage_progress("ml", "completed", "Five-label scores saved; no threshold or decision effect")
                    stage_progress("review", "running", "Verifying session and saved predictions")
            return cls(workspace)

    def __init__(self, workspace: Path, *, _registry_anchor=None, analyser_factory=None,
                 _evidence_only=False):
        self.workspace = workspace.resolve()
        if (self.workspace / ".deleting").exists():
            raise ValueError("Session deletion is in progress; retained files can only be deleted through the saved-session picker")
        self._registry_anchor = _registry_anchor
        # Evidence reconstruction cannot supply approvals or publish operations.
        # It replays the same source-bound review actions at an exact journal
        # prefix, avoiding recursive approval evaluation when checking answers.
        if _evidence_only and _registry_anchor is None:
            raise ValueError("Evidence reconstruction requires an exact journal prefix")
        from c1_requirement_quality.rag.publication import _factory
        self._analyser_factory = analyser_factory or _factory.get()
        if _registry_anchor is not None:
            if (not isinstance(_registry_anchor, dict) or set(_registry_anchor) != {"sequence", "sha256"}
                    or type(_registry_anchor["sequence"]) is not int or _registry_anchor["sequence"] < 0
                    or (_registry_anchor["sequence"] == 0 and _registry_anchor["sha256"] is not None)
                    or (_registry_anchor["sequence"] > 0 and
                        (not isinstance(_registry_anchor["sha256"], str) or len(_registry_anchor["sha256"]) != 64))):
                raise ValueError("Invalid registry journal prefix anchor")
        self.meta = json.loads((self.workspace / "session.json").read_text(encoding="utf-8"))
        if self.meta.get("version") != 1:
            raise ValueError("Unsupported demo session version")
        self.source = Path(self.meta["source"])
        self.current = Path(self.meta["base_artifact"])
        if not self.current.is_file():
            failure = self.workspace / "rag_failure.json"
            if self.meta.get("mandatory_rag") and failure.is_file():
                raise ValueError(json.loads(failure.read_text(encoding="utf-8"))["error"] + "; no inference replayed")
            raise ValueError("Initial analysis was not published; no operation was replayed. Preserve this workspace and start a fresh one.")
        if self.meta["base_sha256"] and _hash(self.current.read_bytes()) != self.meta["base_sha256"]:
            raise ValueError("Session base artifact changed")
        if _hash(self.source.read_bytes()) != self.meta["source_sha256"]:
            raise ValueError("Session SRS changed")
        self.events = []
        self.pending = None
        self.prepared = None
        self._review_state = None
        self._approval_intents = []
        self.historical_review = False
        for event in _verified_journal(self.workspace, _registry_anchor):
            if event["kind"] == "pending":
                if self.pending is not None or event["parent"] != str(self.current):
                    raise ValueError("Invalid pending operation ordering")
                self.pending = event
                self.prepared = None
            elif event["kind"] == "prepared":
                if (self.pending is None or self.pending.get("operation_version") != 2
                        or self.prepared is not None or event["operation_id"] != self.pending["operation_id"]
                        or event["pending_sha256"] != self.pending["sha256"]):
                    raise ValueError("Invalid prepared operation binding")
                self.prepared = event
            elif event["kind"] in {"completed", "cancelled"}:
                if self.pending is None or event["operation_id"] != self.pending["operation_id"]:
                    raise ValueError("Orphan demo operation receipt")
                if event["kind"] == "completed":
                    self._check_child(self.pending)
                    if self.pending.get("operation_version") == 2 and (
                            event.get("prepared_sha256") != self.prepared["sha256"]
                            or event["artifact_sha256"] != self.prepared["commitment"]["artifact_sha256"]):
                        raise ValueError("Completed operation commitment mismatch")
                    self.current = Path(self.pending["out"]) / "c1/validated_requirements.json"
                    self._review_state = None
                    if _hash(self.current.read_bytes()) != event["artifact_sha256"]:
                        raise ValueError("Published snapshot no longer matches receipt")
                self.pending = None
                self.prepared = None
            elif event["kind"] == "consistency_review":
                from c1_requirement_quality.consistency_review import validate_record
                validate_record(event["record"])
                if any(ref.startswith("CONTEXT:") for ref in event["record"]["evidence"]):
                    from c1_requirement_quality.context_evidence import validate_context_reviews
                    from c1_requirement_quality.source_integrity import _verify_source_local
                    _, context_manifest, context_artifact = _verify_source_local(self.current, self.source)
                    validate_context_reviews(self.current.parent, context_artifact,
                        {k: context_manifest[k] for k in ("document_id", "sha256", "normalized_sha256")}, [event["record"]])
                previous_reviews = [e["record"] for e in self.events if e["kind"] == "consistency_review"
                                    and e["record"]["pair_id"] == event["record"]["pair_id"]]
                expected = previous_reviews[-1]["review_id"] if previous_reviews else None
                if (event["record"]["supersedes"] != expected
                        or event["artifact_sha256"] != _hash(self.current.read_bytes())):
                    raise ValueError("Review supersession or artifact binding mismatch")
            elif event["kind"] == "candidate_evidence_registered":
                from c1_requirement_quality.workflow_persistence import candidate_evidence_path, _candidate_snapshot_identity
                from c1_requirement_quality.source_integrity import VerifiedWorkflowContext, resolve_workflow_policy
                reference = candidate_evidence_path(self.workspace, event["reference"])
                if (event["artifact_sha256"] != _hash(self.current.read_bytes())
                        or _hash(reference.read_bytes()) != event["reference_sha256"]):
                    raise ValueError("Candidate registry journal binding mismatch")
                _, _, manifest, state = resolve_workflow_policy(VerifiedWorkflowContext(self.current, self.source))
                if event.get("snapshot_identity") != _candidate_snapshot_identity(manifest, state):
                    raise ValueError("Candidate registry verified snapshot identity mismatch")
            elif event["kind"] in {"refinement_review", "approval_intent"}:
                if self.pending is not None:
                    raise ValueError("Review cannot overlap a pending publication")
                if not (_evidence_only and event["kind"] == "approval_intent"):
                    self._replay_refinement_review(event)
            elif event["kind"] != "review":
                raise ValueError("Unknown demo journal event")
            self.events.append(event)
        self.read()

    def review_read(self):
        """Display-only draft overlay. Never a published or approvable C1 artifact."""
        data, text, manifest, state = self.read()
        if not manifest.get("rag_policy"):
            return data, text, manifest, state
        if self._review_state is None and state.get("rag_publication"):
            return data, text, manifest, state
        state = copy.deepcopy(self._review_state or state)
        data = copy.deepcopy(data)
        for row in data["requirements"]:
            record = state["requirements"][row["requirement_id"]]
            row["candidates"] = [{"candidate_id": cid, "text": c["text"]}
                                 for cid, c in record["candidates"].items()]
            row["selected_candidate_id"] = record["selected_candidate_id"]
            row["human_decision"] = "pending"
            row["bdd_ready"] = False
        return data, text, manifest, state

    def _review_basis(self, state):
        from c1_requirement_quality.rag.candidate_validation import _canonical, verification_policy
        _, _, manifest, parent = self.read()
        from c1_requirement_quality.workflow_persistence import _candidate_snapshot_identity
        return {"parent": _candidate_snapshot_identity(manifest, parent),
                "source_manifest_sha256": _hash(_canonical(manifest)),
                "draft_sha256": _hash(_canonical(state)),
                "verification_policy": verification_policy()}

    def _review_evaluation(self, rid, state, *, review_version=2, candidate_id=None):
        """Recheck receipt against sealed P; draft answers never become SRS evidence."""
        from c1_requirement_quality.workflow_persistence import (
            _candidate_snapshot_identity, _read_candidate_reference, candidate_evidence_path,
        )
        from c1_requirement_quality.rag.candidate_validation import CandidateGroundingContext
        from c1_requirement_quality.rag.rag_grounding_analyser import RAGGroundingAnalyser
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
        from c1_requirement_quality.effective_consistency import context_from_state
        data, text, manifest, parent = self.read()
        row = next(r for r in data["requirements"] if r["requirement_id"] == rid)
        record = state["requirements"][rid]
        cid = candidate_id if candidate_id is not None else record["selected_candidate_id"]
        candidate = record["candidates"].get(cid)
        if candidate is None or candidate["status"] == "REJECTED":
            raise ValueError("Select a non-rejected candidate before approval intent")
        from c1_requirement_quality.workflow_persistence import current_candidate_references
        refs = current_candidate_references(self.workspace, self.events,
            VerifiedWorkflowContext(self.current, self.source),
            analyser_factory=self._analyser_factory, candidate_id=cid,
            _verified_snapshot=(manifest, parent))
        if cid not in refs:
            raise ValueError("Exactly one journal-registered candidate receipt required")
        event, reference, _ = refs[cid]
        if reference["requirement_id"] != rid or reference["candidate_text"] != candidate["text"]:
            raise ValueError("Candidate registry selection mismatch")
        context = CandidateGroundingContext(self.current, self.source,
            {cid: (candidate_evidence_path(self.workspace, reference["evidence"]), reference["receipt_sha256"])},
            reference["top_k"], self._analyser_factory or RAGGroundingAnalyser)
        if review_version == 2:
            context = self._with_review_evidence(context)
        evaluation = _evaluate_candidate(candidate["text"], text, row["original_text"],
            state["requirements"][rid] if review_version == 2 else parent["requirements"][rid],
            grounding_context=context, requirement_id=rid,
            workflow_context=VerifiedWorkflowContext(self.current, self.source))
        if (evaluation["grounding"].get("validation_binding") != reference["binding"]
                or evaluation["grounding"].get("models") != reference["models"]):
            raise ValueError("Candidate receipt and registered reference binding mismatch")
        peers = copy.deepcopy(data["requirements"])
        for peer in peers:
            draft = state["requirements"][peer["requirement_id"]]
            selected = draft["candidates"].get(draft["selected_candidate_id"])
            if selected is not None:
                peer["final_text"] = selected["text"]
        if review_version == 2:
            # A rejected proposal never replaces the peer's published/original
            # obligation. Keep historical version-1 replay semantics intact.
            peers = self._review_peers(state)
        consistency = _consistency_with_candidate(rid, candidate["text"], peers,
            state["requirements"], context_from_state(state))
        unresolved = clarification_resolution(record, row["original_text"], [])["unresolved_questions"]
        tier = classify_tier(evaluation["quality_findings"], evaluation["grounding"], consistency,
            original_text=row["original_text"], candidate_text=candidate["text"],
            unresolved_clarification=bool(unresolved), human_reviewed=True)
        validation = _candidate_validation(evaluation, consistency, text=candidate["text"], tier=tier["tier"],
            clarification_questions=unresolved, escalation_active=record["escalation_active"])
        return {"candidate_id": cid, "candidate_text_sha256": _hash(candidate["text"].encode()),
                "original_sha256": _hash(row["original_text"].encode()),
                "registry_event_sha256": event["sha256"], "reference_sha256": event["reference_sha256"],
                "receipt_sha256": reference["receipt_sha256"], "binding": reference["binding"],
                "evaluation": evaluation, "consistency": consistency, "tier": tier, "validation": validation}

    def _replay_refinement_review(self, event):
        from c1_requirement_quality.workflow_persistence import _question, _answer, _event
        from c1_requirement_quality.bdd_readiness import is_single_requirement_no_peers
        _, _, manifest, parent = self.read()
        if not manifest.get("rag_policy"):
            raise ValueError("Initial-RAG review requires verified RAG provenance")
        if type(event.get("review_version")) is not int or event["review_version"] not in {1, 2}:
            raise ValueError("Unsupported refinement review version")
        state = copy.deepcopy(self._review_state or parent)
        expected_basis = self._review_basis(state)
        basis = event.get("basis")
        from c1_requirement_quality.rag.candidate_validation import is_historical_policy
        historical = (isinstance(basis, dict)
            and basis.get("verification_policy") != expected_basis["verification_policy"]
            and is_historical_policy(basis.get("verification_policy"))
            and {k: v for k, v in basis.items() if k != "verification_policy"}
                == {k: v for k, v in expected_basis.items() if k != "verification_policy"})
        if basis != expected_basis and not historical:
            raise ValueError("Stale refinement review basis")
        self.historical_review |= historical
        actor = event.get("reviewer")
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("Explicit reviewer required")
        action = event["action"]
        allowed = {"requirement_id", "selected_candidate_text", "selected_candidate_id", "candidate_texts",
                   "clarification_questions", "clarification_answers", "question_actions", "workflow_action", "human_decision"}
        if event["review_version"] == 2:
            allowed |= {"consistency_review", "resolution", "reason", "candidate_proposals", "candidate_validation_failure"}
        if not isinstance(action, dict) or set(action) - allowed:
            raise ValueError("Unsupported initial-RAG review action")
        rid = action.get("requirement_id")
        if rid not in state["requirements"]:
            raise ValueError("Unknown review requirement")
        record = state["requirements"][rid]
        # Proposal metadata is advisory history, never validation authority.
        if "candidate_proposals" in action:
            proposals = action["candidate_proposals"]
            if (set(action) != {"requirement_id", "candidate_proposals"}
                    or not isinstance(proposals, list) or len(proposals) > 3):
                raise ValueError("Record at most three candidate proposals separately")
            for proposal in proposals:
                if (not isinstance(proposal, dict) or not isinstance(proposal.get("text"), str)
                        or not proposal["text"].strip()):
                    raise ValueError("Candidate proposal text must be nonempty")
                cid = stable_candidate_id(rid, proposal["text"])
                candidate = record["candidates"].setdefault(cid, {"text": proposal["text"], "status": "PROPOSED"})
                candidate.setdefault("proposal", copy.deepcopy(proposal))
        if "candidate_validation_failure" in action:
            failure = action["candidate_validation_failure"]
            if (set(action) != {"requirement_id", "candidate_validation_failure"}
                    or not isinstance(failure, dict) or set(failure) != {"candidate_id", "reason"}
                    or failure["candidate_id"] not in record["candidates"]
                    or not isinstance(failure["reason"], str) or not failure["reason"].strip()):
                raise ValueError("Validation failure must identify a retained candidate and reason")
            record["candidates"][failure["candidate_id"]]["validation_error"] = failure["reason"]
        decision = action.get("human_decision")
        work = action.get("workflow_action")
        work_values = {None, "request_clarification", "reopen"}
        if event["review_version"] == 2:
            work_values |= {"escalate", "resolve_escalation"}
        if decision not in {None, "approved", "rejected"} or work not in work_values:
            raise ValueError("Initial-RAG approval/publication integration is pending; unsupported action")
        if event["kind"] == "approval_intent":
            if set(action) != {"requirement_id", "human_decision", "selected_candidate_id"}:
                raise ValueError("Approval intent requires a separate exact selection decision")
            if decision != "approved" or action["selected_candidate_id"] != record["selected_candidate_id"]:
                raise ValueError("Approval intent selection mismatch")
            if not historical:
                checked = self._review_evaluation(rid, state, review_version=event["review_version"])
                if checked != event.get("eligibility"):
                    raise ValueError("Approval intent eligibility mismatch")
                if not self._approval_is_eligible(checked, record):
                    raise ValueError("Candidate is not eligible for approval intent")
            if any(i["basis"] == event["basis"] and i["action"] == action for i in self._approval_intents):
                raise ValueError("Repeated approval intent")
            if event.get("publication_authorized") is not False or event.get("bdd_ready_authorized") is not False:
                raise ValueError("Approval intent cannot authorize publication or readiness")
            self._approval_intents.append(copy.deepcopy(event))
            return
        if decision == "approved":
            raise ValueError("Approval requires independently verified approval intent")
        if "consistency_review" in action:
            if set(action) != {"requirement_id", "consistency_review"}:
                raise ValueError("Record consistency separately from edits and decisions")
            from c1_requirement_quality.effective_consistency import views, context_from_state, create_review
            request = copy.deepcopy(action["consistency_review"])
            ids = request.pop("requirement_ids", None)
            if (not isinstance(ids, list) or len(ids) != 2 or len(set(ids)) != 2
                    or rid != ids[0] or request.get("reviewer") != actor):
                raise ValueError("Consistency review requirement/reviewer binding mismatch")
            data = self._review_peers(state)
            from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
            pairs = [v for v in views(data, state["requirements"], context_from_state(state,
                         source_context=VerifiedWorkflowContext(self.current, self.source)))
                     if v["requirement_ids"] == sorted(ids)]
            if len(pairs) != 1:
                raise ValueError("Unknown consistency pair")
            review = create_review(pairs[0], request)
            from c1_requirement_quality.consistency_review import digest
            review["recorded_at"] = event["recorded_at"]
            review["review_id"] = "REVIEW-" + digest({k: v for k, v in review.items() if k != "review_id"})
            _event(state, rid, "consistency_review_adopted", actor, review)
        texts = action.get("candidate_texts", [])
        if not isinstance(texts, list) or len(texts) > 3:
            raise ValueError("At most three supplied candidates per action")
        texts = list(texts)
        if "selected_candidate_text" in action:
            texts.append(action["selected_candidate_text"])
        for text in texts:
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Candidate text must be nonempty")
            cid = stable_candidate_id(rid, text)
            record["candidates"].setdefault(cid, {"text": text, "status": "PROPOSED"})
        selected = action.get("selected_candidate_id", record["selected_candidate_id"])
        if "selected_candidate_text" in action:
            derived = stable_candidate_id(rid, action["selected_candidate_text"])
            if "selected_candidate_id" in action and selected != derived:
                raise ValueError("Candidate ID and text disagree")
            selected = derived
        if selected is not None and selected not in record["candidates"]:
            raise ValueError("Unknown selected candidate")
        if (selected is not None and record["candidates"][selected]["status"] == "REJECTED"
                and ("selected_candidate_id" in action or "selected_candidate_text" in action)):
            raise ValueError("Rejected candidate cannot be selected")
        record["selected_candidate_id"] = selected
        questions = action.get("clarification_questions", [])
        answers = action.get("clarification_answers", [])
        operations = action.get("question_actions", [])
        if any(not isinstance(v, list) for v in (questions, answers, operations)):
            raise ValueError("Clarification collections must be lists")
        # Stable IDs and timestamps derive from the independently retained event,
        # so replay produces exactly the same clarification basis.
        for question in questions:
            _question(state, rid, question, "human_question", actor)
        for answer in answers:
            if not isinstance(answer, dict) or set(answer) - {"question_id", "question", "answer", "replaces_span"}:
                raise ValueError("Invalid human clarification fields")
            _answer(state, rid, answer, actor, origin="initial_rag_review_journal")
        if work == "reopen" and not operations:
            operations = [{"question_id": qid, "status": "REOPENED"} for qid in record["questions"]]
        for operation in operations:
            if (not isinstance(operation, dict) or set(operation) != {"question_id", "status"}
                    or operation["status"] != "REOPENED" or operation["question_id"] not in record["questions"]):
                raise ValueError("Only explicit question reopening is supported")
            question = record["questions"][operation["question_id"]]
            question.update(status="REOPENED", current_answer_id=None)
        if work in {"reopen", "request_clarification"}:
            record["clarification_requested"] = True
        elif answers:
            original = next(r["original_text"] for r in self.read()[0]["requirements"] if r["requirement_id"] == rid)
            record["clarification_requested"] = bool(clarification_resolution(record, original, [])["unresolved_questions"])
        if decision == "rejected":
            if selected is None:
                raise ValueError("Select a candidate to reject")
            record["candidates"][selected]["status"] = "REJECTED"
        if work == "escalate":
            record["escalation_active"] = True
        if work == "resolve_escalation":
            resolution = action.get("resolution")
            if not isinstance(resolution, str) or not resolution.strip():
                raise ValueError("Explicit escalation resolution is required")
            if not record["escalation_active"]:
                raise ValueError("No active escalation to resolve")
            checked = self._review_evaluation(rid, state) if not historical else None
            if not historical and (not checked["evaluation"]["candidate_eligible"]
                    or checked["evaluation"]["quality_check"] != "pass"
                    or checked["consistency"]["status"] == "conflict"
                    or clarification_resolution(record, next(r["original_text"] for r in
                        self.read()[0]["requirements"] if r["requirement_id"] == rid), [])["unresolved_questions"]):
                raise ValueError("Escalation remains unresolved under independent validation")
            record["escalation_active"] = False
        _event(state, rid, "refinement_review", actor, action)
        # Replace generated audit IDs with journal-derived identities before hashing.
        replacements = {}
        new_events = state["events"][len((self._review_state or parent)["events"]):]
        for index, item in enumerate(new_events):
            replacements[item["event_id"]] = f"REVIEW-{event['sequence']}-{index}"
            item["recorded_at"] = event["recorded_at"]
        for index, answer in enumerate(record["answers"]):
            if answer["event_id"] in replacements:
                replacements[answer["answer_id"]] = f"REVIEW-ANSWER-{event['sequence']}-{index}"
        def stable(value):
            if isinstance(value, dict):
                return {k: stable(v) for k, v in value.items()}
            if isinstance(value, list):
                return [stable(v) for v in value]
            return replacements.get(value, value) if isinstance(value, str) else value
        state = stable(state)
        self._review_state = state

    @staticmethod
    def _approval_is_eligible(checked, record):
        from c1_requirement_quality.bdd_readiness import is_single_requirement_no_peers
        return (checked["evaluation"]["candidate_eligible"]
            and all(v == "pass" for k, v in checked["validation"]["checks"].items() if k != "consistency")
            and (checked["consistency"]["check"] == "pass" or is_single_requirement_no_peers(checked["consistency"]))
            and not record["clarification_requested"] and not record["escalation_active"]
            and checked["tier"]["tier"] == "TIER_1_AUTO_REFINE")

    def approval_assessment(self, requirement_id):
        """Display the exact existing approval gate without recording a decision."""
        state = self.review_read()[3]
        checked = self._review_evaluation(requirement_id, state)
        return {**checked, "approval_eligible": self._approval_is_eligible(checked, state["requirements"][requirement_id])}

    def review_recommendation(self, requirement_id):
        """Preview the unchanged approval checks, conditional on explicit human review.

        Neither the selection nor a human-review/approval decision is persisted.
        Receipts and current human facts are independently verified before the
        existing ranker orders eligible previews. This never runs inference.
        """
        from c1_requirement_quality.rewrite_generator import _rank_candidates
        data, _, _, state = self.review_read()
        row = next(r for r in data["requirements"] if r["requirement_id"] == requirement_id)
        record = state["requirements"][requirement_id]
        eligible, blocked = [], []
        for cid, candidate in record["candidates"].items():
            if candidate["status"] == "REJECTED":
                continue
            try:
                checked = self._review_evaluation(requirement_id, state, candidate_id=cid)
                if self._approval_is_eligible(checked, record):
                    eligible.append({"candidate_id": cid, "text": candidate["text"],
                        "quality_findings": checked["evaluation"]["quality_findings"],
                        "grounding": checked["evaluation"]["grounding"], "consistency": checked["consistency"],
                        "tier": checked["tier"], "validation": checked["validation"], "assessment": checked,
                        "source_evidence": copy.deepcopy(candidate.get("proposal", {}).get("source_evidence", {}))})
                else:
                    reasons = [r["explanation"] for r in checked["validation"]["bdd_readiness"]["reasons"]]
                    blocked.append({"candidate_id": cid, "text": candidate["text"],
                        "reason": "; ".join(reasons) or checked["tier"]["explanation"], "assessment": checked})
            except (ValueError, OSError, RuntimeError) as error:
                reason = str(error)
                try:
                    status = self.candidate_validation_status(requirement_id, cid)
                except (ValueError, OSError, RuntimeError):
                    status = {"state": "UNVALIDATED"}
                needs_validation = status["state"] != "COMPLETED"
                if not needs_validation:
                    reason = "Validation completed / " + status.get("verdict", "unassessed") + ". Current check: " + reason
                elif candidate.get("validation_error"):
                    reason = "Last validation attempt: " + candidate["validation_error"] + "\nCurrent check: " + reason
                blocked.append({"candidate_id": cid, "text": candidate["text"],
                                "reason": reason, "needs_validation": needs_validation})
        ranked = _rank_candidates(eligible, row["defects"], row["original_text"], row["tier"])
        return {"requirement_id": requirement_id, "candidates": ranked, "blocked": blocked,
                "recommended_candidate_id": ranked[0]["candidate_id"] if ranked else None,
                "requires_explicit_human_review": True, "approval_authorized": False}

    def review_action(self, action, reviewer, confirmed):
        """Record a draft or approval intent; never call refinement publication."""
        from datetime import datetime, timezone
        if confirmed is not True or not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("Explicit reviewer and confirmation required")
        if not isinstance(action, dict):
            raise ValueError("Review action must be an object")
        if self._registry_anchor is not None:
            raise ValueError("Registry journal prefix is read-only")
        current = DemoSession(self.workspace, analyser_factory=self._analyser_factory)
        if current.pending is not None:
            raise ValueError("Resolve pending publication first")
        state = current._review_state or current.read()[3]
        kind = "approval_intent" if action.get("human_decision") == "approved" else "refinement_review"
        action = copy.deepcopy(action)
        if action.get("requirement_id") not in state["requirements"]:
            raise ValueError("Unknown review requirement")
        from c1_requirement_quality.validation_lifecycle import answer_type_error
        from c1_requirement_quality.workflow_persistence import question_id
        record = state["requirements"][action["requirement_id"]]
        answers = action.get("clarification_answers", [])
        if not isinstance(answers, list) or any(not isinstance(answer, dict) for answer in answers):
            raise ValueError("Clarification answers must be a list of answer objects")
        for answer in answers:
            qid = answer.get("question_id") or question_id(action["requirement_id"], answer.get("question", ""))
            question = record["questions"].get(qid)
            if question:
                error = answer_type_error(question, answer, record["original_assessment"]["original_text"])
                if error:
                    raise ValueError(error)
        if kind == "approval_intent":
            rid = action["requirement_id"]
            action.setdefault("selected_candidate_id", state["requirements"][rid]["selected_candidate_id"])
        values = {"review_version": 2, "action": action, "reviewer": reviewer.strip(), "basis": current._review_basis(state),
                  "recorded_at": datetime.now(timezone.utc).isoformat()}
        if kind == "approval_intent":
            values.update(eligibility=current._review_evaluation(action["requirement_id"], state),
                          publication_authorized=False, bdd_ready_authorized=False)
        event = {"kind": kind, "sequence": len(current.events) + 1, **values}
        current._replay_refinement_review(event)
        if current._review_basis(state) != values["basis"]:
            raise ValueError("Review provenance changed before journal publication")
        current._append(kind, **values)
        self.__init__(self.workspace, analyser_factory=self._analyser_factory)

    def approval_intents(self):
        """Reverify durable provenance and expose stale intents as historical only."""
        current = DemoSession(self.workspace, analyser_factory=self._analyser_factory)
        basis = current._review_basis(current._review_state or current.read()[3])
        return [{**copy.deepcopy(event), "active": event["basis"] == basis}
                for event in current._approval_intents]

    def generate_review_questions(self, requirement_ids=None):
        """Record neutral rule-derived questions, never stakeholder answers."""
        from c1_requirement_quality.quality_analyser import analyse_requirement
        data, _, _, state = self.review_read()
        known = {row["requirement_id"] for row in data["requirements"]}
        if requirement_ids is not None and not set(requirement_ids) <= known:
            raise ValueError("Unknown clarification requirement ID")
        generated = []
        for row in data["requirements"]:
            rid = row["requirement_id"]
            if requirement_ids is not None and rid not in requirement_ids:
                continue
            questions = clarification_questions_for(row["original_text"])
            from c1_requirement_quality.analysis.quality_analyser import has_responsible_subject, has_independent_obligations
            if not has_responsible_subject(row["original_text"]):
                questions.append("Who or what is the responsible subject of this obligation? Confirm the complete requirement wording.")
            if has_independent_obligations(row["original_text"]):
                questions.append("Which single obligation should this requirement express? Review the remaining obligations separately without changing the archived source or existing ID.")
            for finding in analyse_requirement(row["original_text"]):
                if finding["type"] == "incomplete":
                    continue
                questions.append(f"What stakeholder-defined, verifiable criterion should clarify "
                                 f"'{finding['evidence_span']}' in this requirement?")
            existing = {q["text"] for q in state["requirements"][rid]["questions"].values()}
            questions = list(dict.fromkeys(q for q in questions if q not in existing))
            if questions:
                action = {"requirement_id": rid, "clarification_questions": questions}
                if self.read()[2].get("rag_policy"):
                    self.review_action(action, "system:quality-rules", True)
                else:
                    self.apply(action, "system:quality-rules", True)
                generated.append({"requirement_id": rid, "questions": questions,
                                  "source": "deterministic_quality_rules", "answers": []})
        return generated

    def triage_review_questions(self, requirement_id):
        """Try archived SRS facts first; never answer or close a human question."""
        from c1_requirement_quality.rewrite_generator import DeterministicSubstitutionBackend
        data, source, manifest, state = self.review_read()
        row = next(r for r in data["requirements"] if r["requirement_id"] == requirement_id)
        record = state["requirements"][requirement_id]
        generated = None
        if manifest.get("rag_policy") and not record["questions"] and not record["candidates"] and not record["escalation_active"]:
            class SourceFirst(DeterministicSubstitutionBackend):
                def generate(self, text, defects, chunks, answers, **kwargs):
                    return super().generate(text, defects, [*chunks, {
                        "chunk_id": "ARCHIVED-SRS-CONTEXT", "text": source, "source": "original_srs"}], answers, **kwargs)
            generated = self.generate_review_candidates([requirement_id], backend=SourceFirst())
            item = generated["requirements"][0]
            supported = [c for c in item["ranked_candidates"] + item["diagnostic_suggestions"]
                         if not c["quality_findings"] and c["validation"]["checks"]["grounding"] == "pass"]
            grounded_but_unproven = [c for c in item["rejected_candidates"]
                if c.get("evaluation", {}).get("grounding_check") == "pass"
                and not c["evaluation"]["quality_findings"]]
            if supported or grounded_but_unproven:
                return {"questions": [], "source_fact_verified": True, "generation": generated,
                        "meaning_review_required": bool(grounded_but_unproven) and not supported,
                        "recommendation": self.review_recommendation(requirement_id)}
            candidates = self.review_read()[3]["requirements"][requirement_id]["candidates"]
            if any(self.candidate_validation_status(requirement_id, cid)["state"] != "COMPLETED"
                   for cid in candidates):
                return {"questions": [], "source_fact_verified": False, "verification_incomplete": True,
                        "generation": generated, "recommendation": self.review_recommendation(requirement_id)}
        questions = self.generate_review_questions([requirement_id])
        return {"questions": questions, "source_fact_verified": False, "generation": generated}

    def generate_review_candidates(self, requirement_ids=None, *, backend=None):
        """Use existing offline generator and ranking after trusted receipt registration."""
        from c1_requirement_quality.rewrite_generator import generate_candidate_suggestions, DeterministicSubstitutionBackend
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
        data, text, manifest, state = self.read()
        if not manifest.get("rag_policy"):
            raise ValueError("Initial-RAG review generation requires verified provenance")
        context = self.review_grounding_context()
        session = self
        generator = backend or DeterministicSubstitutionBackend(structural_only_alternative=True)
        if getattr(generator, "generation_kind", None) == "api_llm":
            from c1_requirement_quality.source_integrity import require_cloud_shareable
            require_cloud_shareable(manifest)
        class RegisteredBackend:
            generation_kind = getattr(generator, "generation_kind", None)
            def __init__(self):
                self.index = 0
                self.request_attempts = []
            @property
            def attempts(self):
                attempts = getattr(generator, "attempts", None)
                return attempts if isinstance(attempts, list) else self.request_attempts
            def generation_configuration(self, max_candidates):
                getter = getattr(generator, "generation_configuration", None)
                if callable(getter):
                    config = getter(max_candidates)
                else:
                    config = {"backend": generator.__class__.__name__,
                              "generation_kind": getattr(generator, "generation_kind", "deterministic"),
                              "model_version": next((getattr(generator, key) for key in
                                  ("model", "model_name", "model_id")
                                  if isinstance(getattr(generator, key, None), str)), None),
                              "configured_model_identifier": next((getattr(generator, key) for key in
                                  ("model", "model_name", "model_id")
                                  if isinstance(getattr(generator, key, None), str)), None),
                              "model_revision": None, "temperature": getattr(generator, "temperature", None),
                              "timeout_seconds": getattr(generator, "timeout", None),
                              "max_output_tokens": getattr(generator, "max_output_tokens", None),
                              "max_candidates": max_candidates, "validation_policy": "current-c1-candidate-validation"}
                if not isinstance(config, dict):
                    raise ValueError("Wrapped generation backend returned invalid configuration metadata")
                return {**config, "backend": config.get("backend", generator.__class__.__name__),
                        "workflow_adapter": "DemoSession.RegisteredBackend"}
            def prompt_provenance(self, max_candidates):
                getter = getattr(generator, "prompt_provenance", None)
                if callable(getter):
                    return getter(max_candidates)
                from c1_requirement_quality.rewrite_generator import _generation_metadata
                return _generation_metadata(generator, max_candidates)[1]
            def generate(self, *args, **kwargs):
                rid = generation_ids[self.index]
                self.index += 1
                before = len(self.attempts) if isinstance(self.attempts, list) else 0
                generate = getattr(generator, "generate", None)
                if not callable(generate):
                    generate = getattr(generator, "generate_multiple")
                try:
                    proposals = generate(*args, **kwargs)
                except Exception:
                    if not isinstance(getattr(generator, "attempts", None), list):
                        config = self.generation_configuration(kwargs.get("max_candidates", 3))
                        self.request_attempts.append({"provider": config.get("provider"),
                            "model": config.get("configured_model_identifier"), "status": "failed",
                            "usage": getattr(generator, "last_usage", None) or
                                {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
                            "candidate_count_returned": None})
                    raise
                budget = kwargs.get("max_candidates", 3)
                if not isinstance(proposals, list) or len(proposals) > budget:
                    raise ValueError("Wrapped generation backend exceeded its requested candidate budget")
                if not isinstance(getattr(generator, "attempts", None), list):
                    config = self.generation_configuration(budget)
                    self.request_attempts.append({"provider": config.get("provider"),
                        "model": config.get("configured_model_identifier"), "status": "received",
                        "usage": getattr(generator, "last_usage", None) or
                            {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None},
                        "candidate_count_returned": len(proposals)})
                retained = session.review_read()[3]["requirements"][rid]["candidates"]
                new = [p for p in proposals if stable_candidate_id(rid, p["text"]) not in retained]
                if new:
                    session.review_action({"requirement_id": rid, "candidate_proposals": new},
                                          "system:" + str(getattr(generator, "generation_kind", "deterministic-generator")), True)
                    # Human evidence reconstruction must see the same draft as
                    # the independent evaluator, including the retained proposals.
                    draft["requirements"].update(session.review_read()[3]["requirements"])
                for proposal in proposals:
                    cid = stable_candidate_id(rid, proposal["text"])
                    if cid not in context.receipts:
                        session.validate_candidate_evidence(rid, proposal["text"])
                        context.receipts.update(session.candidate_grounding_context().receipts)
                # New receipt journal entries change the prefix, but never the
                # human facts. Refresh the evidence anchor after registration.
                context.anchor = session._review_anchor()
                return proposals
        draft = self.review_read()[3]
        from c1_requirement_quality.workflow_persistence import current_answer_actions
        from c1_requirement_quality.effective_consistency import context_from_state
        from c1_requirement_quality.rewrite_generator import check_eligibility, _workflow_blocker_details
        answers = current_answer_actions(draft)
        blocked = {rid for rid, record in draft["requirements"].items()
                   if record["escalation_active"] or record["clarification_requested"]}
        for row in data["requirements"]:
            record = draft["requirements"][row["requirement_id"]]
            if clarification_resolution(record, row["original_text"], [])["unresolved_questions"]:
                blocked.add(row["requirement_id"])
        # Match the existing generator's actual backend call order, including
        # skipped requirements and duplicate original text under distinct IDs.
        generation_ids = [row["requirement_id"] for row in data["requirements"]
                          if (requirement_ids is None or row["requirement_id"] in requirement_ids)
                          and row["requirement_id"] not in blocked
                          and check_eligibility(row, next(a["clarification_answers"] for a in answers
                                                        if a["requirement_id"] == row["requirement_id"]))[0]]
        result = generate_candidate_suggestions(data, text, backend=RegisteredBackend(),
            clarification_answers=answers, workflow_records=draft["requirements"],
            consistency_context=context_from_state(draft), requirement_ids=requirement_ids,
            workflow_blocked_ids=blocked,
            workflow_blocker_details={row["requirement_id"]: _workflow_blocker_details(
                row, draft["requirements"][row["requirement_id"]], draft.get("events", []))
                for row in data["requirements"] if row["requirement_id"] in blocked},
            workflow_rejected_ids={cid for record in draft["requirements"].values()
                                   for cid, c in record["candidates"].items() if c["status"] == "REJECTED"},
            grounding_context=context, workflow_context=VerifiedWorkflowContext(self.current, self.source))
        result.update(input_sha256=manifest["artifact_sha256"], source_sha256=manifest["sha256"],
                      workflow_sha256=manifest["workflow_sha256"],
                      review_basis_sha256=_hash(json.dumps(draft, sort_keys=True).encode()),
                      review_basis_anchor=self._review_anchor())
        # Proposals were retained before validation; do not append a duplicate
        # review event after ranking or change the human-evidence anchor again.
        _write(self.workspace / "sidecars" / ("review-generation-" + uuid.uuid4().hex + ".json"), result)
        return result

    def prepare_review_batch(self, requirement_ids=None, *, limit=100, progress=None):
        """Bounded sequential local preparation. Never select, approve, publish or retry."""
        if not 1 <= limit <= 100:
            raise ValueError("Local preparation limit must be between 1 and 100")
        data, _, manifest, _ = self.review_read()
        if not manifest.get("rag_policy"):
            raise ValueError("Automatic preparation requires authenticated RAG provenance")
        known = {r["requirement_id"] for r in data["requirements"]}
        if requirement_ids is not None and not set(requirement_ids) <= known:
            raise ValueError("Unknown preparation requirement")
        rows = [r for r in data["requirements"] if requirement_ids is None or r["requirement_id"] in requirement_ids]
        published_ids = {r["requirement_id"] for r in self.read()[0]["requirements"] if r["bdd_ready"]}
        approved_ids = {e["action"]["requirement_id"] for e in self.approval_intents() if e["active"]}
        token = uuid.uuid4().hex
        _write(self.workspace / "sidecars" / ("local-preparation-start-" + token + ".json"),
               {"scope": "local_processing_only", "requirement_ids": [r["requirement_id"] for r in rows[:limit]]})
        outcomes = []
        from c1_requirement_quality.preparation import preparation_plan
        pairs = self.consistency_pairs(gate_policy=True)
        for index, row in enumerate(rows[:limit], 1):
            rid = row["requirement_id"]
            if progress:
                progress(index, min(limit, len(rows)), rid)
            _, _, _, state = self.review_read()
            record = state["requirements"][rid]
            if rid in published_ids | approved_ids:
                outcomes.append({"requirement_id": rid, "status": "published" if rid in published_ids else "approved"})
                continue
            plan = preparation_plan(row, record, pairs)
            if plan["mode"] in {"conflict", "await_answer"}:
                outcomes.append({"requirement_id": rid, "status": "human_review_required", "plan": plan})
                continue
            try:
                if not record["candidates"]:
                    if plan["mode"] == "evidence_first":
                        triage = self.triage_review_questions(rid)
                        current_record = self.review_read()[3]["requirements"][rid]
                        if (not triage.get("source_fact_verified") and not triage.get("verification_incomplete")
                                and not current_record["questions"] and "manage" in row["original_text"].lower()):
                            self.review_action({"requirement_id": rid, "clarification_questions": [
                                "Which specific operations does this requirement authorize? Confirm the intended operation scope."]},
                                "system:evidence-first-review", True)
                    elif plan["mode"] in {"preserve_original", "wording"}:
                        proposal = plan.get("proposal") or {"text": row["original_text"], "strategy": "preserve_original",
                                    "source_evidence": {"source": "original_srs", "text": row["original_text"]}}
                        self.review_action({"requirement_id": rid, "candidate_proposals": [proposal]}, "system:local-preparation", True)
                        self.validate_candidate_evidence(rid, proposal["text"])
                    else:
                        self.generate_review_candidates([rid])
                recommendation = self.review_recommendation(rid)
                outcomes.append({"requirement_id": rid,
                    "status": "eligible" if recommendation["recommended_candidate_id"] else "review_required",
                    "recommendation": recommendation, "plan": plan})
            except (ValueError, OSError, RuntimeError) as error:
                # The original failure and any retained proposal/receipt remain.
                # Subsequent items still have to pass all normal integrity checks.
                outcomes.append({"requirement_id": rid, "status": "error", "error": str(error)})
        # All previews must share the final current draft, including any peer questions.
        for outcome in outcomes:
            if "recommendation" in outcome:
                outcome["recommendation"] = self.review_recommendation(outcome["requirement_id"])
                outcome["status"] = "eligible" if outcome["recommendation"]["recommended_candidate_id"] else "review_required"
        result = {"requirements": outcomes, "remaining": [r["requirement_id"] for r in rows[limit:]],
                  "approval_authorized": False, "publication_authorized": False}
        _write(self.workspace / "sidecars" / ("local-preparation-done-" + token + ".json"), result)
        return result

    def approve_review_batch(self, selections, reviewer, confirmed):
        """Explicit approval of already human-selected, currently eligible wording."""
        if confirmed is not True or not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("Explicit reviewer and confirmation required")
        if not isinstance(selections, dict) or not selections:
            raise ValueError("Select the exact requirements and candidate IDs to approve")
        state = self.review_read()[3]
        from c1_requirement_quality.consistency_review import review_focus
        undecided = {rid for p in self.consistency_pairs(gate_policy=True)
                     if review_focus(p)[0] <= 1 and p["decision"] == "unresolved"
                     for rid in p["requirement_ids"]}
        for rid, cid in selections.items():
            record = state["requirements"].get(rid)
            if record is None or record["selected_candidate_id"] != cid:
                raise ValueError("Batch approval must match the explicit current candidate selection")
            if rid in undecided or not self.approval_assessment(rid)["approval_eligible"]:
                raise ValueError("Batch includes an unresolved case or ineligible candidate")
        for rid, cid in selections.items():
            self.review_action({"requirement_id": rid, "selected_candidate_id": cid, "human_decision": "approved"}, reviewer, True)
        return {"approved_requirement_ids": list(selections), "publication_authorized": False}

    def propose_review_clarifications(self, requirement_id, *, backend):
        """Existing proposal validator and journal; acceptance remains explicit."""
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
        data, text, manifest, _ = self.read()
        from c1_requirement_quality.source_integrity import require_cloud_shareable
        require_cloud_shareable(manifest)
        state = self.review_read()[3]
        basis = self._review_basis(state)
        row = next((r for r in data["requirements"] if r["requirement_id"] == requirement_id), None)
        if row is None:
            raise ValueError("Unknown clarification requirement")
        context = _context(row, text, state, {}, 6000)
        response = backend.propose_clarification(context)
        grounding = self.review_grounding_context() if self.read()[2].get("rag_policy") else None
        validated = validate_proposal(response["proposal"], context, text, data["requirements"],
            state["requirements"][requirement_id], "docx" if self.source.suffix.lower() == ".docx" else None,
            workflow_context=VerifiedWorkflowContext(self.current, self.source), grounding_context=grounding)
        fresh = DemoSession(self.workspace, analyser_factory=self._analyser_factory)
        if fresh._review_basis(fresh.review_read()[3]) != basis:
            raise ValueError("Review basis changed during clarification generation")
        _write(self.workspace / "sidecars" / ("review-clarifications-" + uuid.uuid4().hex + ".json"),
               {"untrusted_proposal": validated, "local_validation_context": context,
                "disclosure_sha256": getattr(backend, "last_disclosure_sha256", None),
                "provider": getattr(backend, "selected_recipient", None),
                "review_basis": basis, "model": response["model"], "usage": response["usage"]})
        return validated

    def initial_ml_predictions(self):
        """Validate saved initial-text scores; never replay inference on resume."""
        base = Path(self.meta["base_artifact"])
        if not (self.workspace / "ml_analysis.json").is_file():
            failure_path = self.workspace / "ml_failure.json"
            detail = (json.loads(failure_path.read_text(encoding="utf-8")).get("error")
                      if failure_path.is_file() else "No completion receipt was published")
            raise ValueError(f"Mandatory ML classification incomplete: {detail}")
        receipt = json.loads((self.workspace / "ml_analysis.json").read_text(encoding="utf-8"))
        raw = base.read_bytes()
        if receipt.get("status") != "completed" or receipt.get("input_sha256") != _hash(raw):
            raise ValueError("Mandatory ML classification incomplete or input binding changed")
        data, digest = _load_diagnostics(self.workspace / "sidecars/initial-defect-predictions.json",
            json.loads(raw.decode("utf-8")), _hash(raw), "distilbert")
        if receipt.get("sidecar_sha256") != digest or data.get("threshold") is not None:
            raise ValueError("Mandatory ML predictions changed or have an unexpected threshold")
        return data

    def _append(self, kind: str, **values: Any) -> None:
        if self._registry_anchor is not None:
            raise ValueError("Registry journal prefix is read-only")
        event = {"sequence": len(self.events) + 1, "previous": self.events[-1]["sha256"] if self.events else None,
                 "kind": kind, **values}
        event["sha256"] = _hash(json.dumps(event, sort_keys=True).encode())
        _write(self.workspace / "events" / f"{event['sequence']:06}.json", event)
        self.events.append(event)

    def read(self):
        from c1_requirement_quality.contract import validate_contract_artifact as _validate_contract_artifact
        if _hash(self.source.read_bytes()) != self.meta["source_sha256"]:
            raise ValueError("Session SRS changed")
        from c1_requirement_quality.rag.publication import publication_models
        with publication_models(self._analyser_factory):
            text, manifest, data, state = _verify_snapshot(self.current, self.source)
        _validate_contract_artifact(data)
        if self.meta.get("mandatory_rag") and manifest.get("rag_policy") != "c1-initial-rag-v1":
            raise ValueError("Mandatory RAG grounding receipt missing")
        if self.meta.get("expected_run_id") and data["run_id"] != self.meta["expected_run_id"]:
            raise ValueError("Initial run identity mismatch")
        if self.meta.get("mandatory_ml"):
            try:
                self.initial_ml_predictions()
            except (OSError, ValueError, KeyError) as error:
                raise ValueError(f"Mandatory ML classification incomplete or invalid; no inference replayed: {error}") from error
        return data, text, manifest, state

    def _check_child(self, operation):
        from c1_requirement_quality.rag.publication import publication_models
        with publication_models(self._analyser_factory):
            return self._check_child_verified(operation)

    def _check_child_verified(self, operation):
        matches = [event for event in _verified_journal(self.workspace, self._registry_anchor)
                   if event["kind"] == "pending" and event.get("operation_id") == operation.get("operation_id")]
        if len(matches) != 1 or matches[0] != operation:
            raise ValueError("Recovery operation disagrees with the durable journal")
        operation = matches[0]
        actions = Path(operation["actions"])
        parent = Path(operation["parent"])
        child = Path(operation["out"]) / "c1/validated_requirements.json"
        actions_raw = actions.read_bytes()
        parent_raw = parent.read_bytes()
        if _hash(actions_raw) != operation["actions_sha256"] or _hash(parent_raw) != operation["parent_sha256"]:
            raise ValueError("Pending action or parent changed; recovery refused")
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext, resolve_workflow_policy, require_refinement_grounding
        from c1_requirement_quality.workflow_persistence import _candidate_snapshot_identity, refinement_operation_binding
        from c1_requirement_quality.rag.candidate_validation import _canonical
        _, _, parent_manifest, parent_state = resolve_workflow_policy(VerifiedWorkflowContext(parent, self.source))
        if _hash(parent_raw) != parent_manifest["artifact_sha256"]:
            raise ValueError("Recovery parent artifact digest mismatch")
        from c1_requirement_quality.contract import validate_contract_artifact as _validate_contract_artifact
        child_raw = child.read_bytes()
        _, _, manifest, state = resolve_workflow_policy(VerifiedWorkflowContext(child, self.source))
        if _hash(child_raw) != manifest["artifact_sha256"]:
            raise ValueError("Recovery child artifact digest mismatch")
        artifact = json.loads(child_raw)
        _validate_contract_artifact(artifact)
        if not state.get("parent") or (child.parent / state["parent"]["artifact_path"]).resolve() != parent.resolve():
            raise ValueError("Recovery child has unexpected ancestry")
        if operation.get("operation_version") == 2:
            if operation["registry_anchor"] != {"sequence": operation["sequence"] - 1,
                                                "sha256": operation["previous"]}:
                raise ValueError("Recovery registry cutoff must precede its pending operation")
            if self.prepared is None:
                raise ValueError("Operation-bound recovery requires a prepared child receipt")
            # Reopen only through the independently retained prepared event. It
            # precedes this child's completed event, so replay strictly descends.
            prefix = DemoSession(self.workspace, _registry_anchor={
                "sequence": self.prepared["sequence"], "sha256": self.prepared["sha256"]},
                analyser_factory=self._analyser_factory)
            if prefix.pending != operation or prefix.prepared != self.prepared:
                raise ValueError("Recovery operation is not independently journal-bound")
            if operation.get("approval_intent_sha256s"):
                from c1_requirement_quality.rag.publication import authorize_operation
                authorize_operation(operation, self.source, analyser_factory=self._analyser_factory)
            else:
                require_refinement_grounding(parent_manifest)
            commitment = prefix.prepared["commitment"]
            expected = {"version": 1, "snapshot_id": state["snapshot_id"],
                "artifact_sha256": _hash(child_raw), "workflow_sha256": manifest["workflow_sha256"],
                "manifest_sha256": _hash(_canonical(manifest)),
                "diagnostics_sha256": _hash((child.parent / "refinement_diagnostics.json").read_bytes())}
            if (commitment != expected or state["snapshot_id"] != operation["child_snapshot_id"]
                    or _candidate_snapshot_identity(parent_manifest, parent_state) != operation["parent_identity"]
                    or _hash(_canonical(json.loads(actions_raw))) != operation["actions_parsed_sha256"]
                    or state.get("operation_binding") != refinement_operation_binding(operation)
                    or _hash(_canonical(state.get("parent_evidence_links"))) != operation["evidence_links_sha256"]):
                raise ValueError("Operation-bound child commitment mismatch")
            if operation["evidence_candidate_ids"]:
                from c1_requirement_quality.workflow_persistence import verify_child_evidence_links
                verify_child_evidence_links(child, self.source, registry_workspace=self.workspace,
                    registry_anchor=operation["registry_anchor"], analyser_factory=self._analyser_factory)
            elif "parent_evidence_links" in state or (child.parent / "candidate_evidence").exists():
                raise ValueError("Unexpected child evidence selection")
        elif "operation_binding" in state:
            raise ValueError("Operation-bound child cannot use legacy recovery")
        return state

    def recover(self, adopt: bool) -> None:
        if self._registry_anchor is not None:
            raise ValueError("Registry journal prefix is read-only")
        requested = self.pending
        fresh = DemoSession(self.workspace, analyser_factory=self._analyser_factory)
        if requested is None:
            self.__dict__.update(fresh.__dict__)
            return
        matches = [event for event in fresh.events if event["kind"] == "pending"
                   and event.get("operation_id") == requested.get("operation_id")]
        if len(matches) != 1 or matches[0] != requested:
            raise ValueError("Recovery operation disagrees with the durable journal")
        terminal = [event for event in fresh.events if event["kind"] in {"completed", "cancelled"}
                    and event["operation_id"] == requested["operation_id"]]
        if terminal:
            self.__dict__.update(fresh.__dict__)
            if (terminal[-1]["kind"] == "completed") != adopt:
                raise ValueError("Operation already has a conflicting durable terminal outcome")
            return
        if fresh.pending != requested:
            raise ValueError("Recovery operation disagrees with the durable journal")
        if self.prepared is not None and self.prepared != fresh.prepared:
            raise ValueError("Recovery operation is not independently journal-bound")
        self.__dict__.update(fresh.__dict__)
        operation = fresh.pending
        if adopt:
            state = self._check_child(operation)
            child = Path(operation["out"]) / "c1/validated_requirements.json"
            from c1_requirement_quality.source_integrity import require_refinement_grounding
            if not operation.get("approval_intent_sha256s"):
                require_refinement_grounding(verify_source(Path(operation["parent"]), self.source)[1])
            if operation.get("operation_version") != 2 and (
                    "parent_evidence_links" in state or (child.parent / "candidate_evidence").exists()):
                raise ValueError("Evidence-linked recovery requires operation-bound staging; adoption blocked")
            values = ({"artifact_sha256": self.prepared["commitment"]["artifact_sha256"],
                       "prepared_sha256": self.prepared["sha256"]} if operation.get("operation_version") == 2
                      else {"artifact_sha256": _hash(child.read_bytes())})
            self._append("completed", operation_id=operation["operation_id"], **values)
            self.current = child
            self._review_state = None
        else:
            self._append("cancelled", operation_id=operation["operation_id"], note="Human declined replay/adoption; files retained")
        self.pending = None
        self.prepared = None

    def apply(self, action: dict[str, Any] | list[dict[str, Any]], reviewer: str, confirmed: bool,
              *, consistency_reviews: list[dict[str, Any]] | None = None,
              evidence_candidate_ids: list[str] | None = None, analyser_factory=None,
              _approval_intent_sha256s=None) -> None:
        from c1_requirement_quality.cli import refine_run
        if not confirmed or not isinstance(reviewer, str) or not reviewer.strip():
            raise ValueError("Explicit confirmation and reviewer identity are required")
        if self.pending is not None:
            raise ValueError("Resolve pending operation before another action")
        _, _, manifest, state = self.read()
        from c1_requirement_quality.source_integrity import require_refinement_grounding
        if not _approval_intent_sha256s:
            require_refinement_grounding(manifest)
        else:
            from c1_requirement_quality.rag.publication import active_intents
            fresh = DemoSession(self.workspace, analyser_factory=analyser_factory or self._analyser_factory)
            available = {e["sha256"]: e for e in active_intents(fresh)}
            if (manifest.get("rag_policy") != "c1-initial-rag-v1" or consistency_reviews is not None
                    or len(set(_approval_intent_sha256s)) != len(_approval_intent_sha256s)
                    or not set(_approval_intent_sha256s) <= available.keys()):
                raise ValueError("Missing or stale publication approval intents")
            intended = [available[key] for key in _approval_intent_sha256s]
            supplied = action if isinstance(action, list) else [action]
            if (supplied != [e["action"] for e in intended]
                    or evidence_candidate_ids != [e["eligibility"]["candidate_id"] for e in intended]):
                raise ValueError("Publication action differs from approved intent")
        if self._registry_anchor is not None:
            raise ValueError("Registry journal prefix is read-only")
        if analyser_factory is not None:
            self._analyser_factory = analyser_factory
        from c1_requirement_quality.rag.candidate_validation import _canonical
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
        from c1_requirement_quality.workflow_persistence import build_parent_evidence_links, _candidate_snapshot_identity
        anchor = {"sequence": len(self.events), "sha256": self.events[-1]["sha256"] if self.events else None}
        ids = copy.deepcopy(evidence_candidate_ids) if evidence_candidate_ids is not None else []
        links = (build_parent_evidence_links(VerifiedWorkflowContext(self.current, self.source), self.workspace,
            ids, analyser_factory=self._analyser_factory, registry_anchor=anchor) if ids else None)
        token = uuid.uuid4().hex
        actions = self.workspace / "actions" / f"{token}.json"
        actions_list = action if isinstance(action, list) else [action]
        payload = {"requirements": [{**copy.deepcopy(item), "actor_id":
            intended[index]["reviewer"] if _approval_intent_sha256s else reviewer.strip()}
            for index, item in enumerate(actions_list)]}
        if consistency_reviews is not None:
            payload["consistency_reviews"] = copy.deepcopy(consistency_reviews)
        actions_raw = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8")
        _write(actions, actions_raw)
        out = self.workspace / "snapshots" / token
        self._append("pending", operation_version=2, operation_id=token, workspace=str(self.workspace),
            parent=str(self.current), parent_sha256=manifest["artifact_sha256"],
            parent_identity=_candidate_snapshot_identity(manifest, state), actions=str(actions),
            actions_sha256=_hash(actions_raw), actions_parsed_sha256=_hash(_canonical(payload)), out=str(out),
            registry_anchor=anchor, evidence_candidate_ids=ids, evidence_links_sha256=_hash(_canonical(links)),
            child_snapshot_id="SNAPSHOT-" + token,
            **({"approval_intent_sha256s": copy.deepcopy(_approval_intent_sha256s)} if _approval_intent_sha256s else {}))
        self.pending = self.events[-1]
        self.prepared = None
        def prepared(commitment):
            self._append("prepared", operation_id=token, pending_sha256=self.pending["sha256"],
                         commitment=commitment)
            self.prepared = self.events[-1]
            return self.prepared
        from c1_requirement_quality.rag.publication import publication_models
        with publication_models(self._analyser_factory):
            refine_run(self.current, self.source, actions, out,
                evidence_registry=self.workspace if ids else None, evidence_candidate_ids=ids if ids else None,
                analyser_factory=self._analyser_factory, _operation=self.pending, _prepared=prepared)
        self.recover(True)

    def publish_approved(self, reviewer: str, confirmed: bool, *, requirement_ids=None):
        """Publish only active, journal-verified M1 approvals; no inference."""
        from c1_requirement_quality.rag.publication import active_intents
        if confirmed is not True:
            raise ValueError("Explicit publication confirmation required")
        fresh = DemoSession(self.workspace, analyser_factory=self._analyser_factory)
        intents = active_intents(fresh)
        if requirement_ids is not None:
            if (not isinstance(requirement_ids, list) or not requirement_ids
                    or len(set(requirement_ids)) != len(requirement_ids)):
                raise ValueError("Unique publication requirement IDs required")
            intents = [e for e in intents if e["action"]["requirement_id"] in requirement_ids]
            if {e["action"]["requirement_id"] for e in intents} != set(requirement_ids):
                raise ValueError("Selected requirement has no current approved intent")
        if not intents:
            raise ValueError("No current approved intents to publish")
        self.__dict__.update(fresh.__dict__)
        self.apply([e["action"] for e in intents], reviewer, confirmed,
            evidence_candidate_ids=[e["eligibility"]["candidate_id"] for e in intents],
            _approval_intent_sha256s=[e["sha256"] for e in intents])

    def review_receipt(self, sidecar: Path, accepted: bool, item: str) -> None:
        self._append("review", artifact_sha256=_hash(self.current.read_bytes()), sidecar=str(sidecar.resolve()),
                     sidecar_sha256=_hash(sidecar.read_bytes()), accepted=accepted, item=item)

    def validate_candidate_evidence(self, requirement_id: str, candidate_text: str, *, analyser_factory=None, retry=False):
        """Serialize attempts for this candidate while retaining every prior attempt."""
        name = ".validate-" + _hash(stable_candidate_id(requirement_id, candidate_text).encode())[:20] + ".lock"
        with _session_lock(self.workspace, name=name, conflict_error=FileExistsError):
            try:
                return self._validate_candidate_evidence(requirement_id, candidate_text,
                    analyser_factory=analyser_factory, retry=retry)
            except Exception as error:
                try:
                    cid = stable_candidate_id(requirement_id, candidate_text)
                    candidate = self.review_read()[3]["requirements"][requirement_id]["candidates"].get(cid, {})
                    if "proposal" in candidate and self.candidate_validation_status(requirement_id, cid)["state"] != "COMPLETED":
                        self.review_action({"requirement_id": requirement_id, "candidate_validation_failure": {
                            "candidate_id": cid, "reason": f"{type(error).__name__}: {error}"}}, "system:validation", True)
                except Exception:
                    # Retaining diagnostics cannot mask the original failure.
                    pass
                raise

    def candidate_validation_status(self, requirement_id, candidate_id):
        """Read verified receipt state without selecting or running inference."""
        from c1_requirement_quality.workflow_persistence import current_candidate_references
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
        candidate = self.review_read()[3]["requirements"][requirement_id]["candidates"][candidate_id]
        refs = current_candidate_references(self.workspace, self.events,
            VerifiedWorkflowContext(self.current, self.source), analyser_factory=self._analyser_factory,
            candidate_id=candidate_id, allow_stale_models=True)
        if candidate_id not in refs:
            return {"state": "UNVALIDATED", "reason": candidate.get("validation_error") or
                    "No current registered validation receipt. The attempt may have been interrupted."}
        receipt = refs[candidate_id][2]
        return {"state": receipt["completion_status"].upper(), "verdict": receipt["verdict"],
                "reason": "; ".join(receipt["grounding"].get("errors", []))}

    def _validate_candidate_evidence(self, requirement_id, candidate_text, *, analyser_factory=None, retry=False):
        """Trusted registration: only this fresh producer's receipt may be retained.

        No caller-supplied evidence path or digest is accepted. Exclusive slot and
        journal publication fail closed on contention; unjournalled files are not
        restored and are retained for inspection after an interrupted operation.
        """
        from c1_requirement_quality.rag.candidate_validation import (
            validate_candidate_run, load_candidate_validation, _canonical,
        )
        from c1_requirement_quality.rag.rag_grounding_analyser import RAGGroundingAnalyser
        from c1_requirement_quality.workflow_persistence import candidate_evidence_path, _candidate_snapshot_identity
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext, resolve_workflow_policy
        if self._registry_anchor is not None:
            raise ValueError("Registry journal prefix is read-only")
        factory = analyser_factory or self._analyser_factory or RAGGroundingAnalyser
        # Refresh journal ordering before reserving a slot; concurrent append still
        # uses exclusive publication and cannot overwrite another registration.
        current = DemoSession(self.workspace, analyser_factory=factory)
        if current.pending is not None:
            raise ValueError("Resolve pending operation before registering evidence")
        policy = VerifiedWorkflowContext(current.current, current.source)
        _, _, manifest, state = resolve_workflow_policy(policy)
        identity = _candidate_snapshot_identity(manifest, state)
        cid = stable_candidate_id(requirement_id, candidate_text)
        # One full digest keeps Windows paths compact without truncating identity.
        slot_id = _hash(_canonical({"snapshot_identity": identity, "candidate_id": cid}))
        relative = f"candidate_evidence/{slot_id}"
        slot = candidate_evidence_path(self.workspace, relative)
        if slot.exists():
            from c1_requirement_quality.workflow_persistence import current_candidate_references, _read_candidate_reference
            references = current_candidate_references(self.workspace, current.events, policy,
                analyser_factory=factory, candidate_id=cid, allow_stale_models=True,
                _verified_snapshot=(manifest, state))
            if cid in references and references[cid][2]["completion_status"] == "completed":
                raise FileExistsError("Candidate already has completed current validation")
            registered = any(e["kind"] == "candidate_evidence_registered"
                and e["snapshot_identity"] == identity
                and _read_candidate_reference(self.workspace, e)["candidate_id"] == cid for e in current.events)
            if not retry and not registered:
                raise FileExistsError("Interrupted attempt retained; explicitly retry validation")
            relative = "candidate_evidence/" + _hash(_canonical({"attempt": uuid.uuid4().hex,
                "snapshot_identity": identity, "candidate_id": cid}))
            slot = candidate_evidence_path(self.workspace, relative)
        slot.mkdir(parents=True, exist_ok=False)
        evidence = candidate_evidence_path(self.workspace, relative + "/evidence.json")
        digest = validate_candidate_run(current.current, current.source, requirement_id,
            candidate_text, evidence, analyser_factory=factory)
        record = load_candidate_validation(evidence, current.current, current.source,
            requirement_id, candidate_text, expected_sha256=digest, analyser_factory=factory)
        binding = record["binding"]
        if any(binding.get(key) != value for key, value in identity.items()):
            raise ValueError("Candidate registry snapshot changed during registration")
        reference = {"registry_version": 1, "requirement_id": requirement_id,
            "candidate_id": cid, "candidate_text": candidate_text,
            "parent_artifact_sha256": binding["parent_artifact_sha256"],
            "snapshot_id": binding["snapshot_id"], "binding": binding,
            "models": record["models"], "top_k": 5,
            "evidence": relative + "/evidence.json", "receipt_sha256": digest}
        target = candidate_evidence_path(self.workspace, relative + "/reference.json")
        # Anchor only the bytes derived from the independently verified record.
        # A subsequent filesystem edit can never redefine the retained receipt.
        trusted_bytes = _canonical(reference) + b"\n"
        trusted_digest = _hash(trusted_bytes)
        _write(target, trusted_bytes)
        current._append("candidate_evidence_registered", artifact_sha256=manifest["artifact_sha256"],
            snapshot_identity=identity, reference=relative + "/reference.json", reference_sha256=trusted_digest)
        self.__init__(self.workspace, analyser_factory=factory)
        return digest

    def candidate_grounding_context(self, *, analyser_factory=None):
        """Restore verified candidate receipts without running model inference."""
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
        from c1_requirement_quality.workflow_persistence import restore_candidate_receipts
        return restore_candidate_receipts(self.workspace,
            VerifiedWorkflowContext(self.current, self.source), analyser_factory=analyser_factory or self._analyser_factory)

    def _journal_anchor(self):
        return {"sequence": len(self.events), "sha256": self.events[-1]["sha256"] if self.events else None}

    def _review_anchor(self):
        # Approval and evidence-registration events do not change human facts.
        # Retain the state-producing prefix so historical approval verification
        # is stable after later approvals/publication events are appended.
        event = next((e for e in reversed(self.events) if e["kind"] in {"refinement_review", "completed"}), None)
        return {"sequence": event["sequence"], "sha256": event["sha256"]} if event else {"sequence": 0, "sha256": None}

    def _with_review_evidence(self, context):
        from c1_requirement_quality.rag.review_evidence import ReviewedGroundingContext
        return ReviewedGroundingContext(context, self.workspace, self._review_anchor())

    def review_grounding_context(self):
        return self._with_review_evidence(self.candidate_grounding_context())

    def _review_peers(self, state=None):
        state = state or self.review_read()[3]
        rows = copy.deepcopy(self.read()[0]["requirements"])
        for row in rows:
            record = state["requirements"][row["requirement_id"]]
            selected = record["candidates"].get(record["selected_candidate_id"])
            if selected is not None and selected["status"] != "REJECTED":
                row["final_text"] = selected["text"]
        return rows

    def consistency_pairs(self, *, gate_policy: bool = False):
        from c1_requirement_quality.consistency_review import pair_views
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
        data, _, manifest, state = self.read()
        source_context = VerifiedWorkflowContext(self.current, self.source)
        if gate_policy and manifest.get("rag_policy"):
            from c1_requirement_quality.effective_consistency import context_from_state, views
            state = self.review_read()[3]
            return views(self._review_peers(state), state["requirements"], context_from_state(state, source_context=source_context))
        history = []
        # Reconstruct sticky invalidation from immutable, verified snapshots.
        # Reverting wording cannot silently resurrect an older human review.
        for event in self.events:
            if event["kind"] == "consistency_review":
                history.append(copy.deepcopy(event["record"]))
            elif event["kind"] == "completed" and history:
                operation = next(e for e in self.events if e["kind"] == "pending"
                                 and e["operation_id"] == event["operation_id"])
                artifact = Path(operation["out"]) / "c1/validated_requirements.json"
                _, snapshot_manifest, snapshot, snapshot_state = _verify_snapshot(artifact, self.source)
                views = {v["pair_id"]: v for v in pair_views(snapshot, snapshot_manifest, snapshot_state, [])}
                for record in history:
                    view = views.get(record["pair_id"])
                    if view is None or view["binding"] != record["binding"]:
                        record.setdefault("invalidations", []).append({"snapshot_sha256": event["artifact_sha256"],
                            "reason": "Requirement, evidence, source or clarification binding changed"})
        legacy = pair_views(data, manifest, state, history, source_context=source_context)
        from c1_requirement_quality.effective_consistency import context_from_state, views
        context = context_from_state(state, source_context=source_context)
        if gate_policy or context["history"]:
            current = views(data["requirements"], state["requirements"], context)
            for pair, old in zip(current, legacy, strict=True):
                pair["legacy_audit_history"] = old["history"]
            return current
        return legacy

    def adopt_consistency(self, requirement_ids: list[str], **review: Any) -> None:
        reviewer = review.get("reviewer")
        if self.read()[2].get("rag_policy"):
            self.review_action({"requirement_id": requirement_ids[0], "consistency_review":
                {"requirement_ids": requirement_ids, **review}}, reviewer, review.get("confirmed") is True)
            return
        self.apply([], reviewer, review.get("confirmed") is True,
                   consistency_reviews=[{"requirement_ids": requirement_ids, **review}])

    def record_consistency(self, requirement_ids: list[str], **review: Any) -> None:
        from c1_requirement_quality.consistency_review import make_review
        if self.pending is not None:
            raise ValueError("Resolve pending operation before recording a review")
        if (len(requirement_ids) != 2 or len(set(requirement_ids)) != 2):
            raise ValueError("Two distinct requirement IDs are required")
        views = [v for v in self.consistency_pairs() if v["requirement_ids"] == sorted(requirement_ids)]
        if len(views) != 1:
            raise ValueError("Unknown requirement pair")
        record = make_review(views[0], **review)
        self._append("consistency_review", artifact_sha256=_hash(self.current.read_bytes()), record=record)

    def diagnostics(self, path: Path):
        data, _, _, _ = self.read()
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
        model = raw.get("model", {}).get("identifier")
        kind = "distilbert" if model == "distilbert-requirement-defects" else "minilm" if model == "sentence-transformers/all-MiniLM-L6-v2" else None
        if kind is None:
            raise ValueError("Unknown diagnostic model")
        result, _ = _load_diagnostics(path, data, _hash(self.current.read_bytes()), kind)
        return result

    def proposals(self, path: Path, *, grounding_context=None):
        data, text, manifest, state = self.read()
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
        policy_context = VerifiedWorkflowContext(self.current, self.source)
        if manifest.get("rag_policy") or grounding_context is not None:
            from c1_requirement_quality.rag.candidate_validation import context_for_snapshot
            grounding_context = context_for_snapshot(self.current, self.source,
                grounding_context if grounding_context is not None else self.candidate_grounding_context())
        report = json.loads(path.read_text(encoding="utf-8-sig"))
        if (report.get("input_sha256") != _hash(self.current.read_bytes()) or report.get("source_sha256") != manifest["sha256"]
                or report.get("document_id") != manifest["document_id"] or report.get("decision_effect") != "none"):
            raise ValueError("Stale or unbound proposal sidecar")
        rows = {r["requirement_id"]: r for r in data["requirements"]}
        result = []
        seen = set()
        for entry in report["proposals"]:
            p = entry["proposal"]
            rid = p["requirement_id"]
            if rid not in rows or rid in seen:
                raise ValueError("Unknown or duplicate proposal ID")
            seen.add(rid)
            context = _context(rows[rid], text, state, {}, 20000)
            # Advisory references are never evidence. Only known per-requirement
            # namespaces with recorded diagnostic hashes are allowed here.
            for kind, prefix in [("distilbert", "ML"), ("minilm", "SIM")]:
                digest = report.get("diagnostic_sha256", {}).get(kind)
                if isinstance(digest, str) and len(digest) == 64 and all(c in "0123456789abcdef" for c in digest):
                    context["advisory_context"].append({"ref": f"{prefix}:{rid}"})
            value = {k: v for k, v in p.items() if k != "validation"}
            checked = validate_proposal(value, context, text, list(rows.values()), state["requirements"][rid],
                                        "docx" if self.source.suffix.lower() == ".docx" else None,
                                        grounding_context=grounding_context, workflow_context=policy_context)
            result.append(checked)
        return result

    def candidates(self, path: Path, *, grounding_context=None):
        data, text, manifest, state = self.read()
        from c1_requirement_quality.source_integrity import VerifiedWorkflowContext
        policy_context = VerifiedWorkflowContext(self.current, self.source)
        if manifest.get("rag_policy") or grounding_context is not None:
            from c1_requirement_quality.rag.candidate_validation import context_for_snapshot
            grounding_context = context_for_snapshot(self.current, self.source,
                grounding_context if grounding_context is not None else self.candidate_grounding_context())
        report = json.loads(path.read_text(encoding="utf-8-sig"))
        if (report.get("input_sha256") != _hash(self.current.read_bytes())
                or report.get("source_sha256") != manifest["sha256"]
                or report.get("workflow_sha256") != manifest.get("workflow_sha256")
                or report.get("source_document") != data["source_document"]):
            raise ValueError("Stale/unbound candidate sidecar; generate a fresh bound sidecar")
        rows = {r["requirement_id"]: r for r in data["requirements"]}
        result = []
        seen = set()
        for row in report["requirements"]:
            rid = row["requirement_id"]
            if rid not in rows or rid in seen or row["original_text"] != rows[rid]["original_text"]:
                raise ValueError("Candidate ID/text mismatch")
            seen.add(rid)
            for candidate in row["ranked_candidates"] + row["diagnostic_suggestions"]:
                if candidate["candidate_id"] != stable_candidate_id(rid, candidate["text"]):
                    raise ValueError("Candidate identity mismatch")
                evidence = candidate.get("source_evidence", {})
                kind = evidence.get("kind")
                if kind == "srs_chunk":
                    if not evidence.get("text") or evidence["text"] not in text:
                        raise ValueError("Candidate source quotation is not in verified SRS")
                elif kind in {"clarification_answer", "clarification_answers"}:
                    active = clarification_resolution(state["requirements"][rid], rows[rid]["original_text"], [])["active_answers"]
                    allowed = {(a["question"]["text"], a["answer"]["answer"]) for a in active}
                    references = evidence.get("items", []) if kind == "clarification_answers" else [evidence]
                    if not references or any((e.get("question"), e.get("answer")) not in allowed for e in references):
                        raise ValueError("Candidate references inactive or unknown human evidence")
                elif kind != "untrusted_cloud_proposal":
                    raise ValueError("Unknown candidate evidence provenance")
                checked = copy.deepcopy(candidate)
                evaluation = _evaluate_candidate(candidate["text"], text, rows[rid]["original_text"], state["requirements"][rid],
                    source_format="docx" if self.source.suffix.lower() == ".docx" else None,
                    grounding_context=grounding_context, requirement_id=rid, workflow_context=policy_context)
                from c1_requirement_quality.effective_consistency import context_from_state
                consistency = _consistency_with_candidate(rid, candidate["text"], list(rows.values()), state["requirements"], context_from_state(state))
                tier = classify_tier(evaluation["quality_findings"], evaluation["grounding"], consistency,
                                     original_text=rows[rid]["original_text"], candidate_text=candidate["text"])
                unresolved = clarification_resolution(state["requirements"][rid], rows[rid]["original_text"], [])["unresolved_questions"]
                checked["review_validation"] = {"evaluation": evaluation, "consistency": consistency, "tier": tier,
                    "validation": _candidate_validation(evaluation, consistency, text=candidate["text"], tier=tier["tier"],
                        clarification_questions=unresolved, escalation_active=state["requirements"][rid]["escalation_active"])}
                result.append((rid, checked))
        return result


def guided_demo(workspace: Path, *, resume: bool = False, artifact: Path | None = None,
                source: Path | None = None, run_id: str | None = None, registry: Path | None = None,
                project_code: str = "EX", document_id: str | None = None,
                ask: Callable[[str], str] | None = None, tell: Callable[[str], None] = print) -> None:
    from c1_requirement_quality.rewrite_generator import generate_candidates_run
    ask = input if ask is None else ask
    session = DemoSession(workspace) if resume else DemoSession.create(workspace, artifact=artifact, source=source,
                  run_id=run_id, registry=registry, project_code=project_code, document_id=document_id)
    with _session_lock(workspace):
        tell("Saved-sidecar mode: no cloud requests or local model inference. Type pause to stop.")
        while True:
            try:
                if session.pending:
                    tell("Pending operation retained. Published outputs may be adopted; nothing is replayed.")
                    choice = ask("recover published output / cancel operation / pause [recover/cancel/pause]: ").strip()
                    if choice == "pause": break
                    if choice not in {"recover", "cancel"}: continue
                    session.recover(choice == "recover")
                data, _, _, state = session.read()
                tell(f"Authoritative snapshot: {session.current}")
                command = ask("issues / pairs / review-pair / resolve-pair / diagnostics / proposals / candidates / answer / select / edit / decision / generate / pause: ").strip().lower()
                if command == "pause": break
                if command in {"pairs", "review-pair", "resolve-pair"}:
                    pairs = session.consistency_pairs(gate_policy=command == "resolve-pair")
                    if command == "pairs":
                        from c1_requirement_quality.effective_consistency import assess, context_from_state
                        context = context_from_state(state)
                        summaries = [assess(r["requirement_id"], data["requirements"], state["requirements"], context)
                                     for r in data["requirements"]]
                        blocked = {tuple(p["requirement_ids"]) for summary in summaries
                            for p in summary.get("effective_review", {}).get("pairs", []) if p["resolution"] in {"unresolved", "conflict"}}
                        if not context["history"]:
                            blocked = {tuple(p["requirement_ids"]) for p in pairs if p["current_deterministic"]["classification"] != "consistent"}
                        tell(f"{len(blocked)} requirement comparisons remain blocking. Similarity never resolves them.")
                        for pair in pairs:
                            tell(" / ".join(pair["requirement_ids"]) + " | deterministic: "
                                 + pair["current_deterministic"]["classification"] + " | human: "
                                 + pair["decision"] + " | " + (pair["invalidation"] or "audit only"))
                        continue
                    ids = [ask("Requirement ID A: ").strip(), ask("Requirement ID B: ").strip()]
                    matching = [p for p in pairs if p["requirement_ids"] == sorted(ids)]
                    if len(matching) != 1: raise ValueError("Unknown requirement pair")
                    pair = matching[0]
                    for row in pair["requirements"]:
                        tell(f"{row['requirement_id']}: {row['original_text']}")
                        if row["final_text"] != row["original_text"]: tell("Current: " + row["final_text"])
                    for key in ("original_deterministic", "current_deterministic"):
                        finding = pair[key]
                        tell(f"{key.replace('_', ' ')}: {finding['classification']} — {finding['explanation']}")
                    for ref, evidence in pair["evidence"].items():
                        tell(ref + ": " + (evidence.get("text") or "Recorded human clarification; not original source evidence"))
                    for old in pair.get("legacy_audit_history", []) + pair["history"]:
                        tell(f"History: {old['decision']} | {old.get('coverage', 'audit only')} | {old['reviewer']} | {old['rationale']}")
                    if pair["invalidation"]: tell("Previous review is stale and requires reaffirmation.")
                    path = ask("Optional matching saved MiniLM JSON path, or Enter: ").strip()
                    if path:
                        diagnostic = session.diagnostics(Path(path))
                        if "pairs" not in diagnostic: raise ValueError("MiniLM similarity diagnostics required")
                        for item in diagnostic["pairs"]:
                            if sorted(item["requirement_ids"]) == sorted(ids):
                                tell("Advisory similarity only: " + json.dumps(item))
                    decision = ask("Decision [not_applicable/consistent_within_scope/conflict_confirmed/unresolved], or Enter to cancel: ").strip()
                    if not decision: continue
                    refs = [s.strip() for s in ask("Evidence references (comma separated; include both SRS references): ").split(",")]
                    scope = ask("Reviewed scope: ")
                    conditions = ask("Reviewed conditions (explicitly describe any absence): ")
                    rationale = ask("Rationale: ")
                    reviewer = ask("Reviewer ID: ")
                    if command == "resolve-pair":
                        coverage = ask("Coverage [complete/partial] — complete confirms the entire pair obligation was reviewed: ").strip()
                        if ask("Adopt under the reviewed consistency policy in a new verified snapshot? Type yes: ") == "yes":
                            session.adopt_consistency(ids, decision=decision, evidence_refs=refs, scope=scope,
                                conditions=conditions, rationale=rationale, reviewer=reviewer, confirmed=True, coverage=coverage)
                            from c1_requirement_quality.effective_consistency import assess, context_from_state
                            latest, _, _, latest_state = session.read()
                            for rid in ids:
                                summary = assess(rid, latest["requirements"], latest_state["requirements"], context_from_state(latest_state))
                                if rid == ids[0]:
                                    reviewed_pair = next((p for p in summary.get("effective_review", {}).get("pairs", [])
                                                          if sorted(p["requirement_ids"]) == sorted(ids)), None)
                                    if reviewed_pair:
                                        tell("This pair: " + ("blocker remains — " if reviewed_pair["resolution"] in {"unresolved", "conflict"}
                                                               else "consistency blocker cleared — ") + reviewed_pair["resolution"])
                                tell(rid + ": " + summary.get("effective_review", {}).get("explanation", "Deterministic assessment"))
                                row = next(r for r in latest["requirements"] if r["requirement_id"] == rid)
                                tell(f"Tier: {row['tier']} | Human decision: {row['human_decision']} | BDD ready: {row['bdd_ready']}")
                                tell("Remaining validation gates: " + ", ".join(k for k, v in row["validation"].get("checks", {}).items() if v != "pass"))
                        continue
                    if ask("Record audit-only review? Type yes: ") == "yes":
                        session.record_consistency(ids, decision=decision, evidence_refs=refs, scope=scope,
                            conditions=conditions, rationale=rationale, reviewer=reviewer, confirmed=True)
                        tell("Review recorded. Readiness, deterministic findings and approvals are unchanged.")
                    continue
                if command == "issues":
                    for row in data["requirements"]:
                        rid = row["requirement_id"]
                        unresolved = clarification_resolution(state["requirements"][rid], row["original_text"], [])["unresolved_questions"]
                        tell(f"\n{rid}: {row['original_text']}")
                        tell(f"Final: {row['final_text']}")
                        tell(f"Tier: {row['tier']} | Grounding: {row['grounding']['status']} | Human: {row['human_decision']} | BDD ready: {row['bdd_ready']}")
                        tell("Quality findings: " + json.dumps(row["defects"], ensure_ascii=False))
                        tell("Consistency: " + json.dumps(row["consistency"], ensure_ascii=False))
                        tell("Validation/blockers: " + json.dumps(row["validation"], ensure_ascii=False))
                        tell("Source/evidence: " + json.dumps({"source": row["source"], "evidence": row["grounding"].get("evidence", [])}, ensure_ascii=False))
                        tell("Unresolved questions: " + json.dumps(unresolved, ensure_ascii=False))
                        tell("Registered candidates: " + json.dumps(row.get("candidates", []), ensure_ascii=False))
                    tell("potential_conflict may represent unassessed comparisons; unknown is not consistent.")
                    continue
                if command == "diagnostics":
                    path = Path(ask("Saved diagnostic JSON path: "))
                    diagnostic = session.diagnostics(path)
                    tell(f"Experimental advisory model: {diagnostic['model']['identifier']} | threshold: {diagnostic.get('threshold')}")
                    if "pairs" in diagnostic:
                        tell(f"{len(diagnostic['pairs'])} pairs; showing the 15 highest scores (not consistency/applicability decisions)")
                        for pair in sorted(diagnostic["pairs"], key=lambda p: -p["similarity"])[:15]:
                            tell(json.dumps(pair, ensure_ascii=False))
                    else:
                        for row in diagnostic["requirements"]:
                            tell(json.dumps({"id": row["requirement_id"], "selected_labels": row.get("predicted_defects", []),
                                "scores": row["scores"], "truncated": row.get("truncated")}, ensure_ascii=False))
                    tell("Scores are not calibrated confidence. No decisions changed.")
                    continue
                if command in {"proposals", "candidates"}:
                    path = Path(ask("Saved sidecar JSON path: "))
                    items = session.proposals(path) if command == "proposals" else session.candidates(path)
                    for index, item in enumerate(items, 1): tell(f"{index}: {json.dumps(item, ensure_ascii=False, indent=2)}")
                    selection = ask("Item number, all, or 0 to leave pending: ").strip()
                    if selection == "0": continue
                    if selection == "all":
                        selected = items
                    else:
                        index = int(selection)
                        if not 1 <= index <= len(items): raise ValueError("Invalid item number")
                        selected = [items[index - 1]]
                    actions = {}
                    receipts = []
                    if command == "proposals":
                        for item in selected:
                            rid = item["requirement_id"]
                            for q in item["clarification_questions"]:
                                tell(q["question"] + " Reason: " + q["reason"])
                                choice = ask("Accept question / reject / leave pending [accept/reject/pending]: ").strip()
                                if choice == "reject": session.review_receipt(path, False, q["question"])
                                elif choice == "accept":
                                    actions.setdefault(rid, {"requirement_id": rid, "clarification_questions": []})["clarification_questions"].append(q["question"])
                                    receipts.append(q["question"])
                        tell("Optional rewrites remain untrusted; use edit for explicit human-authored submission.")
                    else:
                        for rid, candidate in selected:
                            choice = ask("Register candidate / reject / leave pending [register/reject/pending]: ").strip()
                            if choice == "register":
                                if actions.get(rid, {}).get("human_decision") == "rejected":
                                    raise ValueError("Register and reject alternatives for the same requirement in separate reviews")
                                actions.setdefault(rid, {"requirement_id": rid, "candidate_texts": []})["candidate_texts"].append(candidate["text"])
                            elif choice == "reject":
                                if rid in actions: raise ValueError("Review a rejected candidate separately from another candidate for the same requirement")
                                actions[rid] = {"requirement_id": rid, "candidate_texts": [candidate["text"]],
                                    "selected_candidate_text": candidate["text"], "human_decision": "rejected"}
                    if actions:
                        reviewer = ask("Your reviewer ID: ")
                        if ask("Publish reviewed actions through refine? Type yes: ") == "yes":
                            session.apply(list(actions.values()), reviewer, True)
                            for receipt in receipts: session.review_receipt(path, True, receipt)
                            tell("Reviewed items registered; no rewrite automatically approved. Other old sidecars are now stale.")
                    continue
                if command == "generate":
                    if ask("Run existing deterministic candidate generator only? Type yes: ") == "yes":
                        path = workspace / "sidecars" / ("candidates-" + uuid.uuid4().hex + ".json")
                        generate_candidates_run(session.current, session.source, path)
                        tell(f"Saved candidates: {path}")
                    continue
                if command not in {"answer", "select", "edit", "decision"}:
                    tell("Unknown command; no changes made.")
                    continue
                rid = ask("Requirement ID: ").strip()
                if rid not in {r["requirement_id"] for r in data["requirements"]}: raise ValueError("Unknown requirement ID")
                action = {"requirement_id": rid}
                if command == "answer":
                    record = state["requirements"][rid]
                    questions = list(record["questions"].values())
                    for i, q in enumerate(questions, 1): tell(f"{i}: {q['text']} ({q['status']})")
                    i = int(ask("Question number: "))
                    if not 1 <= i <= len(questions): raise ValueError("Invalid question number")
                    answer = {"question_id": questions[i - 1]["question_id"], "answer": ask("Your answer: ")}
                    span = ask("Exact original span replaced, or Enter if none: ")
                    if span: answer["replaces_span"] = span
                    action["clarification_answers"] = [answer]
                    tell("Recording an answer does not guarantee grounding. Exact scaffold/span binding or a suitable whole-obligation answer may be required.")
                elif command == "select":
                    action["selected_candidate_id"] = ask("Existing candidate ID: ").strip()
                elif command == "edit":
                    action["selected_candidate_text"] = ask("Candidate text (registered/selected pending; no implied approval): ")
                else:
                    decision = ask("Explicit decision [approved/edited/rejected/pending/not_required]: ").strip()
                    if decision not in {"approved", "edited", "rejected", "pending", "not_required"}: raise ValueError("Invalid decision")
                    action["human_decision"] = decision
                    if decision == "edited": action["edited_text"] = ask("Explicitly accepted edited text: ")
                reviewer = ask("Your reviewer ID: ")
                if ask("Publish this action through refine? Type yes: ") == "yes":
                    session.apply(action, reviewer, True)
                    tell("Published and revalidated. Approval never overrides independent checks; inspect issues for blockers.")
            except (EOFError, KeyboardInterrupt):
                tell("Paused. Published snapshots and pending operation records retained; no replay on resume.")
                break
            except (ValueError, OSError, RuntimeError, KeyError, TypeError) as error:
                tell(f"Action stopped: {error}")
