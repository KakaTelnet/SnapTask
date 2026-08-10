#!/usr/bin/env python3
"""Deterministic state and artifact tooling for the Feature Map Skill."""

from __future__ import annotations

import argparse
import configparser
import fnmatch
import hashlib
import json
import os
import re
import shutil
import stat as stat_module
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Mapping, MutableMapping, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from urllib.parse import SplitResult, urlsplit, urlunsplit


SCHEMA_VERSION = 1
PROTOCOL_VERSION = "1.0"
SUCCESS = 0
INVALID_INPUT = 2
BLOCKED_PREREQUISITE = 3
SNAPSHOT_DRIFT = 4
SESSION_LOCK_TIMEOUT_SECONDS = 5.0

FOCUS_FIELDS = frozenset(
    {
        "objective",
        "project_source",
        "source_kind",
        "requested_ref",
        "analysis_root",
        "session_root",
        "snapshot_identity",
        "snapshot_stable",
        "output_path",
        "evidence_base",
        "output_language",
        "confirmed_scope",
        "explicit_non_goals",
        "permission_boundaries",
        "protocol_version",
        "input_resolution",
    }
)
INPUT_DECISION_FIELDS = frozenset({"output_path", "requested_ref", "output_language"})
IMMUTABLE_FOCUS_FIELDS = frozenset(
    {
        "project_source",
        "source_kind",
        "analysis_root",
        "session_root",
        "evidence_base",
        "protocol_version",
        "snapshot_identity",
        "snapshot_stable",
        "input_resolution",
    }
)

PHASES = (
    "INPUT_CONFIRMATION",
    "SNAPSHOT",
    "GOVERNANCE",
    "INVENTORY",
    "INITIAL_RECONNAISSANCE",
    "PRODUCT_MODEL",
    "INVESTIGATION_PLANNING",
    "DOMAIN_INVESTIGATION",
    "NORMALIZATION",
    "EVIDENCE_ADJUDICATION",
    "DEEP_RESEARCH",
    "OMISSION_AUDIT",
    "FINAL_VALIDATION",
    "RENDER",
    "COMPLETE",
)

EVENT_KINDS = frozenset(
    {
        "question-opened",
        "decision-recorded",
        "decision-superseded",
        "permission-requested",
        "permission-resolved",
        "artifact-recorded",
        "task-created",
        "task-transitioned",
        "failure-recorded",
        "degradation-approved",
        "human-review-requested",
        "human-review-recorded",
    }
)

TASK_TRANSITIONS = {
    "PLANNED": {"QUEUED", "STALE", "FAILED", "REPLAN_REQUIRED"},
    "QUEUED": {"RUNNING", "STALE", "FAILED", "REPLAN_REQUIRED"},
    "RUNNING": {"SUBMITTED", "WAITING_PERMISSION", "STALE", "FAILED", "REPLAN_REQUIRED"},
    "WAITING_PERMISSION": {"RUNNING", "STALE", "FAILED", "REPLAN_REQUIRED"},
    "SUBMITTED": {"SCHEMA_VALID", "REVISION_REQUESTED", "STALE", "FAILED"},
    "REVISION_REQUESTED": {"RUNNING", "STALE", "FAILED", "REPLAN_REQUIRED"},
    "SCHEMA_VALID": {"ACCEPTED", "REVISION_REQUESTED", "STALE", "FAILED"},
    "ACCEPTED": {"MERGED", "STALE", "REPLAN_REQUIRED"},
    "MERGED": {"STALE", "REPLAN_REQUIRED"},
    "REPLAN_REQUIRED": {"STALE"},
    "STALE": set(),
    "FAILED": set(),
}

SESSION_REQUIRED_FIELDS = (
    "schema_version",
    "protocol_version",
    "session_id",
    "snapshot_id",
    "artifact_revision",
    "current_phase",
    "focus_lock",
    "decisions",
    "pending_question",
    "task_registry",
    "failure_registry",
    "artifact_registry",
    "degradations",
    "invalidations",
    "created_at",
    "updated_at",
)

PACKET_REQUIRED_FIELDS = (
    "schema_version",
    "protocol_version",
    "packet_id",
    "session_id",
    "snapshot_id",
    "task_id",
    "task_summary",
    "investigation_question",
    "starting_evidence_refs",
    "new_evidence_refs",
    "processed_investigation_items",
    "roles",
    "candidate_functions",
    "isolated_capabilities",
    "referrals",
    "permission_requests",
    "boundary_observations",
    "excluded_hypotheses",
    "conclusion",
    "remaining_unknowns",
    "coverage",
    "suggested_state",
    "suggested_confidence",
)

GRAPH_REQUIRED_FIELDS = (
    "schema_version",
    "protocol_version",
    "metadata",
    "roles",
    "surfaces",
    "current_features",
    "non_current_functions",
    "isolated_evidence",
    "canonical_evidence",
    "investigation_items",
    "accepted_packets",
    "human_review_requests",
    "coverage",
)

GRAPH_METADATA_REQUIRED_FIELDS = (
    "session_id",
    "snapshot_id",
    "artifact_revision",
    "created_at",
    "updated_at",
)

EVIDENCE_REFERENCE_REQUIRED_FIELDS = (
    "evidence_id",
    "snapshot_id",
    "path",
    "evidence_type",
)

CHAIN_STAGE_REQUIRED_FIELDS = (
    "stage",
    "rating",
    "evidence_refs",
)

CHAIN_STAGE_RATINGS = {
    "SUPPORTED",
    "PARTIAL",
    "MISSING",
    "NOT_APPLICABLE",
    "UNKNOWN",
}

FEATURE_REQUIRED_FIELDS = (
    "feature_id",
    "name",
    "roles",
    "surfaces",
    "state",
    "confidence",
    "current_behavior",
    "product_intent",
    "intent_delta",
    "production_reachability",
    "chain_coverage",
    "evidence_refs",
    "coverage_refs",
)


class ContractError(ValueError):
    """Report invalid user input or an artifact contract violation."""


class PrerequisiteError(RuntimeError):
    """Report a required capability or main-Agent access record that is absent."""


class SnapshotDriftError(RuntimeError):
    """Report that inventory no longer matches its bound source snapshot."""


class FeatureMapArgumentParser(argparse.ArgumentParser):
    """Convert argparse failures into the canonical invalid-input result."""

    def error(self, message: str) -> None:
        raise ContractError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = FeatureMapArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser("doctor")
    doctor.add_argument("--request", required=True, type=Path)

    subparsers.add_parser("self-test")

    snapshot = subparsers.add_parser("snapshot")
    snapshot.add_argument("--request", required=True, type=Path)
    snapshot.add_argument("--output", required=True, type=Path)

    inventory = subparsers.add_parser("inventory")
    inventory.add_argument("--analysis-root", required=True, type=Path)
    inventory.add_argument("--snapshot", required=True, type=Path)
    inventory.add_argument("--output", required=True, type=Path)

    session_init = subparsers.add_parser("session-init")
    session_init.add_argument("--request", required=True, type=Path)
    session_init.add_argument("--session-root", required=True, type=Path)

    session_status = subparsers.add_parser("session-status")
    session_status.add_argument("--session-root", required=True, type=Path)

    session_next = subparsers.add_parser("session-next")
    session_next.add_argument("--session-root", required=True, type=Path)

    session_record = subparsers.add_parser("session-record")
    session_record.add_argument("--session-root", required=True, type=Path)
    session_record.add_argument("--event", required=True, type=Path)

    session_checkpoint = subparsers.add_parser("session-checkpoint")
    session_checkpoint.add_argument("--session-root", required=True, type=Path)

    session_transition = subparsers.add_parser("session-transition")
    session_transition.add_argument("--session-root", required=True, type=Path)
    session_transition.add_argument("--to", required=True)

    session_resume = subparsers.add_parser("session-resume")
    session_resume.add_argument("--session-root", required=True, type=Path)
    session_resume.add_argument("--snapshot", required=True, type=Path)

    session_invalidate = subparsers.add_parser("session-invalidate")
    session_invalidate.add_argument("--session-root", required=True, type=Path)
    session_invalidate.add_argument("--cause", required=True, type=Path)

    validate_packet_parser = subparsers.add_parser("validate-packet")
    validate_packet_parser.add_argument("--session-root", required=True, type=Path)
    validate_packet_parser.add_argument("--packet", required=True, type=Path)

    validate_graph_parser = subparsers.add_parser("validate-graph")
    validate_graph_parser.add_argument("--session-root", required=True, type=Path)
    validate_graph_parser.add_argument("--graph", required=True, type=Path)

    render = subparsers.add_parser("render")
    render.add_argument("--session-root", required=True, type=Path)
    render.add_argument("--snapshot", required=True, type=Path)
    render.add_argument("--graph", required=True, type=Path)
    render.add_argument("--draft", required=True, type=Path)
    render.add_argument("--publish", action="store_true")

    lint = subparsers.add_parser("lint")
    lint.add_argument("--session-root", required=True, type=Path)
    lint.add_argument("--snapshot", required=True, type=Path)
    lint.add_argument("--graph", required=True, type=Path)
    lint.add_argument("--markdown", required=True, type=Path)

    return parser


def load_json(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ContractError(f"cannot read JSON file {path}: {exc}") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ContractError(
            f"malformed JSON in {path} at line {exc.lineno}, column {exc.colno}: {exc.msg}"
        ) from exc
    if not isinstance(payload, dict):
        raise ContractError(f"expected a JSON object in {path}")
    return payload


def atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    if not isinstance(payload, Mapping):
        raise ContractError("JSON artifact must be a mapping")
    try:
        text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        validated = json.loads(text)
    except (TypeError, ValueError, json.JSONDecodeError) as exc:
        raise ContractError(f"JSON artifact is not serializable: {exc}") from exc
    if not isinstance(validated, dict):
        raise ContractError("JSON artifact must serialize as an object")
    atomic_write_text(path, text)


def atomic_write_text(path: Path, text: str) -> None:
    if not isinstance(text, str):
        raise ContractError("text artifact must be a string")
    parent = path.parent
    if not parent.is_dir():
        raise ContractError(f"output parent does not exist: {parent}")
    descriptor, temporary_name = tempfile.mkstemp(
        dir=parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            descriptor = -1
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        if temporary_path.read_text(encoding="utf-8") != text:
            raise ContractError("temporary text artifact failed validation")
        os.replace(temporary_path, path)
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        try:
            temporary_path.unlink()
        except FileNotFoundError:
            pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _copy_json_object(payload: Mapping[str, Any], name: str) -> dict[str, Any]:
    if not isinstance(payload, Mapping):
        raise ContractError(f"{name} must be an object")
    try:
        copied = json.loads(json.dumps(payload, ensure_ascii=False))
    except (TypeError, ValueError) as exc:
        raise ContractError(f"{name} is not JSON serializable: {exc}") from exc
    if not isinstance(copied, dict):
        raise ContractError(f"{name} must be an object")
    return copied


def _required_string(payload: Mapping[str, Any], field: str, owner: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value:
        raise ContractError(f"{owner}.{field} must be a non-empty string")
    return value


def _string_array(value: Any, name: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        raise ContractError(f"{name} must be an array of non-empty strings")
    return list(value)


def _session_lock_timeout() -> float:
    raw = os.environ.get("FEATURE_MAP_SESSION_LOCK_TIMEOUT", str(SESSION_LOCK_TIMEOUT_SECONDS))
    try:
        timeout = float(raw)
    except (TypeError, ValueError) as exc:
        raise ContractError("FEATURE_MAP_SESSION_LOCK_TIMEOUT must be numeric") from exc
    if timeout <= 0 or timeout > 60:
        raise ContractError("FEATURE_MAP_SESSION_LOCK_TIMEOUT must be greater than 0 and at most 60")
    return timeout


@contextmanager
def session_lock(session_root: Path, *, create: bool = False):
    """Hold a bounded cross-process lock stored inside the exact session root."""
    root = Path(session_root).resolve()
    if create:
        try:
            root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ContractError(f"cannot create session root {root}: {exc}") from exc
    if not root.is_dir():
        raise ContractError(f"session root does not exist: {root}")
    lock_path = root / ".session.lock"
    try:
        handle = lock_path.open("a+b")
        if lock_path.stat().st_size == 0:
            handle.write(b"\0")
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as exc:
        raise ContractError(f"cannot open session lock {lock_path}: {exc}") from exc
    deadline = time.monotonic() + _session_lock_timeout()
    acquired = False
    try:
        while not acquired:
            try:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except OSError:
                if time.monotonic() >= deadline:
                    raise PrerequisiteError(
                        f"timed out waiting for session lock: {lock_path}"
                    )
                time.sleep(0.025)
        yield
    finally:
        if acquired:
            try:
                handle.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        handle.close()


def _touch_session(session: MutableMapping[str, Any]) -> None:
    revision = session.get("artifact_revision")
    if not isinstance(revision, int) or isinstance(revision, bool) or revision < 0:
        raise ContractError("session artifact_revision must be a non-negative integer")
    session["artifact_revision"] = revision + 1
    session["updated_at"] = _utc_now()


def _input_question(
    focus_lock: Mapping[str, Any], session: Mapping[str, Any] | None = None
) -> dict[str, Any] | None:
    resolution = focus_lock.get("input_resolution")
    if not isinstance(resolution, Mapping):
        resolution = {}
    questions = (
        (
            "output_path",
            "Where should the Feature Map Markdown file be written?",
        ),
        (
            "requested_ref",
            "Which Git branch, tag, or commit should be analyzed? Use the default HEAD if omitted.",
        ),
        ("output_language", "Which output language should the Feature Map use?"),
    )
    for field, prompt in questions:
        if resolution.get(field) is not True:
            decision = _valid_decision(session, field) if session is not None else None
            if decision is not None and decision.get("conclusion") == focus_lock.get(field):
                continue
            return {
                "question_id": f"question-{field.replace('_', '-')}",
                "decision_key": field,
                "prompt": prompt,
                "focus_field": field,
            }
    return None


def _validate_bootstrap_output(
    value: Any,
    session_root: Path,
    analysis_root: Path | None,
    source_kind: str,
) -> str:
    if not isinstance(value, (str, os.PathLike)):
        raise ContractError("output_path must be a filesystem path")
    output = _absolute_path(value, "output_path")
    if output.suffix.lower() != ".md":
        raise ContractError("output_path must be Markdown with a .md suffix")
    if not output.parent.is_dir():
        raise ContractError(f"output parent does not exist: {output.parent}")
    if output.exists():
        raise ContractError(f"user-named output file already exists: {output}")
    if output == session_root or _is_within(output, session_root):
        raise ContractError("output_path must not be inside session_root")
    if source_kind == "git" and analysis_root is not None and (
        output == analysis_root or _is_within(output, analysis_root)
    ):
        raise ContractError("output_path must not be inside temporary remote analysis_root")
    return str(output)


def _valid_decision(session: Mapping[str, Any], decision_key: str) -> Mapping[str, Any] | None:
    decisions = session.get("decisions", [])
    if not isinstance(decisions, list):
        return None
    for decision in reversed(decisions):
        if (
            isinstance(decision, Mapping)
            and decision.get("decision_key") == decision_key
            and decision.get("valid") is True
        ):
            return decision
    return None


def _artifact_matches(
    session: Mapping[str, Any], artifact_type: str, **required_values: Any
) -> bool:
    registry = session.get("artifact_registry")
    if not isinstance(registry, Mapping):
        return False
    for artifact_id, artifact in registry.items():
        if not isinstance(artifact, Mapping) or artifact.get("artifact_type") != artifact_type:
            continue
        if artifact.get("status") == "INVALIDATED":
            continue
        if artifact.get("session_id") != session.get("session_id"):
            continue
        if artifact.get("snapshot_id") != session.get("snapshot_id"):
            continue
        if artifact.get("artifact_revision") != session.get("artifact_revision"):
            continue
        if all(artifact.get(field) == value for field, value in required_values.items()):
            return True
    return False


def _bootstrap_addresses(request: Mapping[str, Any], session_root: Path) -> dict[str, Any]:
    if not isinstance(request, Mapping):
        raise ContractError("request must be an object")
    source_kind = request.get("source_kind")
    if source_kind not in {"local", "git"}:
        raise PrerequisiteError("source_kind must be 'local' or 'git'")
    project_source_value = request.get("project_source")
    if not isinstance(project_source_value, str) or not project_source_value.strip():
        raise PrerequisiteError("missing required address: project_source")
    if source_kind == "git":
        if not _looks_like_git_url(project_source_value):
            raise ContractError("Git project_source must be a repository URL")
        if _credential_bearing_git_url(project_source_value):
            raise ContractError("credential-bearing Git URLs are forbidden")
        project_source: str = redact_git_source(project_source_value)
        analysis_value = request.get("analysis_root")
        analysis_root = (
            _absolute_path(analysis_value, "analysis_root") if analysis_value is not None else None
        )
    else:
        project_path = _absolute_path(project_source_value, "project_source")
        if not project_path.is_dir():
            raise PrerequisiteError(f"project_source is not a directory: {project_path}")
        project_source = str(project_path)
        analysis_root = _absolute_path(
            request.get("analysis_root", project_source), "analysis_root"
        )
        if analysis_root != project_path:
            raise ContractError("local project_source must equal analysis_root")

    root = Path(session_root).resolve()
    requested_session = request.get("session_root")
    if requested_session is not None and _absolute_path(requested_session, "session_root") != root:
        raise ContractError("request session_root does not match --session-root")
    if analysis_root is not None and (
        root == analysis_root or _is_within(root, analysis_root) or _is_within(analysis_root, root)
    ):
        raise ContractError("analysis_root and session_root must be disjoint")
    evidence_base = _absolute_path(
        request.get("evidence_base", str(analysis_root) if analysis_root is not None else None),
        "evidence_base",
    ) if analysis_root is not None else None
    if analysis_root is not None and evidence_base != analysis_root:
        raise ContractError("evidence_base must equal analysis_root")

    output_value = request.get("output_path")
    output_supplied = output_value is not None or request.get("output_target") is not None
    if output_value is None:
        target = request.get("output_target")
        if isinstance(target, str) and target.lower().endswith(".md"):
            output_value = target
    if output_supplied:
        complete_request = dict(request)
        complete_request.update(
            {
                "project_source": project_source_value,
                "analysis_root": str(analysis_root) if analysis_root is not None else None,
                "session_root": str(root),
                "evidence_base": str(evidence_base) if evidence_base is not None else None,
            }
        )
        if output_value is not None:
            complete_request["output_path"] = output_value
        if analysis_root is not None:
            normalized = normalize_addresses(complete_request)
            project_source = str(normalized["project_source"])
            output_value = str(normalized["output_path"])
        else:
            output_value = _validate_bootstrap_output(
                output_value, root, analysis_root, str(source_kind)
            )
    return {
        "project_source": project_source,
        "source_kind": source_kind,
        "analysis_root": analysis_root,
        "session_root": root,
        "evidence_base": evidence_base,
        "output_path": output_value,
    }


def init_session(request: Mapping[str, Any], session_root: Path) -> dict[str, Any]:
    """Initialize bootstrap state once the project address is known."""
    addresses = _bootstrap_addresses(request, session_root)
    source_kind = str(addresses["source_kind"])
    project_source = str(addresses["project_source"])
    analysis_root = addresses["analysis_root"]
    root = Path(addresses["session_root"])
    output_value = addresses["output_path"]
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ContractError(f"cannot create session root {root}: {exc}") from exc
    if (root / "session.json").exists():
        raise ContractError(f"session already exists: {root}")
    language = request.get("output_language")
    if language is not None and (not isinstance(language, str) or not language.strip()):
        raise ContractError("output_language must be a non-empty string or null")
    requested_ref = request.get("requested_ref")
    if requested_ref is not None and (not isinstance(requested_ref, str) or not requested_ref):
        raise ContractError("requested_ref must be a non-empty string or null")

    created_at = _utc_now()
    focus_lock = {
        "objective": request.get(
            "objective", "Produce an evidence-backed Markdown product feature map."
        ),
        "project_source": project_source,
        "source_kind": source_kind,
        "requested_ref": requested_ref,
        "analysis_root": str(analysis_root) if analysis_root is not None else None,
        "session_root": str(root),
        "snapshot_identity": None,
        "snapshot_stable": None,
        "output_path": output_value,
        "evidence_base": (
            str(addresses["evidence_base"]) if addresses["evidence_base"] is not None else None
        ),
        "output_language": language,
        "confirmed_scope": request.get("confirmed_scope", []),
        "explicit_non_goals": request.get("explicit_non_goals", []),
        "permission_boundaries": request.get("permission_boundaries", {}),
        "protocol_version": PROTOCOL_VERSION,
        "input_resolution": {
            "output_path": output_value is not None,
            "requested_ref": source_kind == "local" or "requested_ref" in request,
            "output_language": "output_language" in request and language is not None,
        },
    }
    session: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "session_id": f"session-{uuid.uuid4()}",
        "snapshot_id": None,
        "artifact_revision": 0,
        "current_phase": "INPUT_CONFIRMATION",
        "focus_lock": focus_lock,
        "decisions": [],
        "pending_question": _input_question(focus_lock),
        "task_registry": {},
        "failure_registry": {},
        "artifact_registry": {},
        "degradations": [],
        "invalidations": [],
        "created_at": created_at,
        "updated_at": created_at,
    }
    errors = validate_session(session)
    if errors:
        raise ContractError("invalid initialized session: " + "; ".join(errors))
    append_checkpoint(root, session)
    save_session(root, session)
    return session


def load_session(session_root: Path) -> dict[str, Any]:
    session = load_json(Path(session_root).resolve() / "session.json")
    errors = validate_session(session)
    if errors:
        raise ContractError("invalid session: " + "; ".join(errors))
    return session


def save_session(session_root: Path, session: Mapping[str, Any]) -> None:
    root = Path(session_root).resolve()
    if not root.is_dir():
        raise ContractError(f"session root does not exist: {root}")
    errors = validate_session(session)
    if errors:
        raise ContractError("invalid session: " + "; ".join(errors))
    atomic_write_json(root / "session.json", session)


def record_event(session: MutableMapping[str, Any], event: Mapping[str, Any]) -> None:
    """Apply one whitelisted event to mutable session state."""
    if not isinstance(session, MutableMapping):
        raise ContractError("session must be a mutable object")
    session_errors = validate_session(session)
    if session_errors:
        raise ContractError("invalid session before event: " + "; ".join(session_errors))
    if not isinstance(event, Mapping):
        raise ContractError("event must be an object")
    kind = event.get("kind")
    if not isinstance(kind, str):
        raise ContractError("event kind must be a non-empty string")
    if kind not in EVENT_KINDS:
        raise ContractError(f"unsupported event kind: {kind!r}")

    if kind == "question-opened":
        question = _copy_json_object(event.get("question", {}), "question")
        _required_string(question, "question_id", "question")
        decision_key = _required_string(question, "decision_key", "question")
        _required_string(question, "prompt", "question")
        if session.get("pending_question") is not None:
            raise PrerequisiteError("only one pending question may exist")
        if _valid_decision(session, decision_key) is not None:
            raise PrerequisiteError("a valid decision must not be asked again")
        session["pending_question"] = question

    elif kind in {"decision-recorded", "decision-superseded"}:
        decision = _copy_json_object(event.get("decision", {}), "decision")
        forbidden_fields = {
            "revision",
            "valid",
            "confirmed_at",
            "supersedes_decision_id",
            "superseded_by",
        }.intersection(decision)
        if forbidden_fields:
            raise ContractError(
                "decision contains runtime-managed fields: " + ", ".join(sorted(forbidden_fields))
            )
        decision_id = _required_string(decision, "decision_id", "decision")
        decision_key = _required_string(decision, "decision_key", "decision")
        _required_string(decision, "question", "decision")
        if "original_answer" not in decision or "conclusion" not in decision:
            raise ContractError("decision requires original_answer and conclusion")
        affected_phases = decision.get("affected_phases")
        if not isinstance(affected_phases, list) or not all(
            phase in PHASES for phase in affected_phases
        ):
            raise ContractError("decision.affected_phases must contain known phases")
        decision["decision_dependencies"] = _string_array(
            decision.get("decision_dependencies", []), "decision.decision_dependencies"
        )
        focus_field = decision.get("focus_field")
        focus_lock = session.get("focus_lock")
        if decision_key in INPUT_DECISION_FIELDS and focus_field != decision_key:
            raise ContractError("input decisions require a matching focus_field")
        if focus_field is not None:
            if (
                not isinstance(focus_field, str)
                or focus_field not in FOCUS_FIELDS
                or not isinstance(focus_lock, MutableMapping)
            ):
                raise ContractError("decision.focus_field requires mutable focus_lock")
            if focus_field in IMMUTABLE_FOCUS_FIELDS:
                raise ContractError("decision cannot modify an immutable focus address or identity")
            if decision_key != focus_field:
                raise ContractError("decision_key must match focus_field")
            if focus_field == "output_path":
                analysis_value = focus_lock.get("analysis_root")
                decision["conclusion"] = _validate_bootstrap_output(
                    decision["conclusion"],
                    Path(str(focus_lock.get("session_root"))).resolve(),
                    Path(str(analysis_value)).resolve() if analysis_value is not None else None,
                    str(focus_lock.get("source_kind")),
                )
            elif focus_field == "output_language" and (
                not isinstance(decision.get("conclusion"), str)
                or not decision["conclusion"].strip()
            ):
                raise ContractError("output language conclusion must be a non-empty string")
            elif focus_field == "requested_ref" and decision.get("conclusion") is not None and (
                not isinstance(decision.get("conclusion"), str) or not decision["conclusion"]
            ):
                raise ContractError("requested ref conclusion must be a non-empty string or null")
        pending = session.get("pending_question")
        if isinstance(pending, Mapping):
            expected_keys = {decision_key}
            if kind == "decision-superseded":
                expected_keys.add(f"supersede:{decision_key}")
            if pending.get("decision_key") not in expected_keys:
                raise ContractError("decision does not answer the pending question")
        existing = _valid_decision(session, decision_key)
        exact_replay = (
            kind == "decision-recorded"
            and existing is not None
            and existing.get("conclusion") == decision.get("conclusion")
        )
        if focus_field in {"output_path", "requested_ref"}:
            resolution = focus_lock.get("input_resolution")
            if (
                isinstance(resolution, Mapping)
                and resolution.get(focus_field) is True
                and not exact_replay
            ):
                raise ContractError(
                    "trusted input address changes require an explicit invalidating workflow"
                )
        if kind == "decision-recorded":
            if existing is not None:
                if existing.get("conclusion") == decision.get("conclusion"):
                    if isinstance(pending, Mapping) and pending.get("decision_key") == decision_key:
                        session["pending_question"] = None
                        if focus_field in INPUT_DECISION_FIELDS:
                            resolution = focus_lock.get("input_resolution")
                            if isinstance(resolution, MutableMapping):
                                resolution[focus_field] = True
                        _touch_session(session)
                    return
                raise PrerequisiteError(
                    "conflicting answer requires an explicit decision-superseded event"
                )
            revision = 1
            supersedes = None
        else:
            supersedes_id = _required_string(event, "supersedes_decision_id", "event")
            if existing is None or existing.get("decision_id") != supersedes_id:
                raise PrerequisiteError("supersession must name the current valid decision")
            revision = int(existing.get("revision", 1)) + 1
            supersedes = supersedes_id
        decisions = session.get("decisions")
        if not isinstance(decisions, list):
            raise ContractError("session decisions must be an array")
        if any(
            isinstance(item, Mapping) and item.get("decision_id") == decision_id
            for item in decisions
        ):
            raise ContractError(f"duplicate decision_id: {decision_id}")
        decision.update(
            {
                "revision": revision,
                "valid": True,
                "confirmed_at": _utc_now(),
                "supersedes_decision_id": supersedes,
            }
        )
        if kind == "decision-superseded":
            existing["valid"] = False
            existing["superseded_by"] = decision_id
        decisions.append(decision)
        if focus_field is not None:
            focus_lock[focus_field] = decision["conclusion"]
            resolution = focus_lock.get("input_resolution")
            if isinstance(resolution, MutableMapping) and focus_field in resolution:
                resolution[focus_field] = True
        if isinstance(pending, Mapping) and pending.get("decision_key") == decision_key:
            session["pending_question"] = None
        if kind == "decision-superseded":
            invalidate_dependents(
                session,
                {
                    "kind": "decision-superseded",
                    "decision_ids": [supersedes],
                    "replacement_decision_id": decision_id,
                    "affected_phases": list(existing.get("affected_phases", [])),
                },
            )

    elif kind == "artifact-recorded":
        artifact = _copy_json_object(event.get("artifact", {}), "artifact")
        artifact_id = _required_string(artifact, "artifact_id", "artifact")
        _required_string(artifact, "artifact_type", "artifact")
        _required_string(artifact, "status", "artifact")
        artifact_snapshot = artifact.get("snapshot_id")
        session_snapshot = session.get("snapshot_id")
        if artifact.get("session_id") != session.get("session_id"):
            raise ContractError("artifact.session_id must match the current session")
        if artifact_snapshot is not None and not isinstance(artifact_snapshot, str):
            raise ContractError("artifact.snapshot_id must be a string or null")
        if session_snapshot is not None and artifact_snapshot != session_snapshot:
            raise SnapshotDriftError("artifact snapshot does not match session")
        registry = session.get("artifact_registry")
        if not isinstance(registry, MutableMapping):
            raise ContractError("session artifact_registry must be an object")
        if artifact_id in registry:
            raise ContractError(f"duplicate artifact_id: {artifact_id}")
        if session_snapshot is None and artifact.get("artifact_type") != "snapshot":
            raise PrerequisiteError("non-snapshot artifacts require an established snapshot")
        artifact_revision = artifact.get("artifact_revision")
        expected_revision = int(session.get("artifact_revision", -1)) + 1
        if (
            not isinstance(artifact_revision, int)
            or isinstance(artifact_revision, bool)
            or artifact_revision != expected_revision
        ):
            raise ContractError(
                f"artifact.artifact_revision must equal next session revision {expected_revision}"
            )
        for dependency_field in (
            "decision_dependencies",
            "task_dependencies",
            "role_dependencies",
        ):
            artifact[dependency_field] = _string_array(
                artifact.get(dependency_field, []), f"artifact.{dependency_field}"
            )
        revision = artifact.get("revision", 1)
        if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
            raise ContractError("artifact.revision must be a positive integer")
        producing_phase = artifact.get("producing_phase")
        if producing_phase is not None and producing_phase not in PHASES:
            raise ContractError("artifact.producing_phase must be a known phase")
        if session_snapshot is None and artifact_snapshot is not None:
            if artifact.get("artifact_type") != "snapshot":
                raise SnapshotDriftError("cannot bind session from a non-snapshot artifact")
        artifact.setdefault("session_id", session.get("session_id"))
        artifact["revision"] = revision
        artifact.setdefault("recorded_at", _utc_now())
        if session_snapshot is None and artifact_snapshot is not None:
            session["snapshot_id"] = artifact_snapshot
        registry[artifact_id] = artifact
        if artifact.get("artifact_type") == "snapshot":
            focus_lock = session.get("focus_lock")
            if isinstance(focus_lock, MutableMapping):
                focus_lock["snapshot_identity"] = artifact_snapshot
                focus_lock["snapshot_stable"] = artifact.get("stable", True)

    elif kind == "task-created":
        task = _copy_json_object(event.get("task", {}), "task")
        task_id = _required_string(task, "task_id", "task")
        if task.get("status") != "PLANNED":
            raise ContractError("new task status must be PLANNED")
        task_snapshot = task.get("snapshot_id")
        if session.get("snapshot_id") is None:
            raise PrerequisiteError("task creation requires an established snapshot")
        if session.get("snapshot_id") is not None and task_snapshot != session.get("snapshot_id"):
            raise SnapshotDriftError("task snapshot does not match session")
        registry = session.get("task_registry")
        if not isinstance(registry, MutableMapping):
            raise ContractError("session task_registry must be an object")
        if task_id in registry:
            raise ContractError(f"duplicate task_id: {task_id}")
        task.setdefault("decision_dependencies", [])
        task.setdefault("permissions", {})
        task.setdefault("session_id", session.get("session_id"))
        registry[task_id] = task

    elif kind == "task-transitioned":
        task_id = _required_string(event, "task_id", "event")
        target = _required_string(event, "to", "event")
        registry = session.get("task_registry")
        task = registry.get(task_id) if isinstance(registry, Mapping) else None
        if not isinstance(task, MutableMapping):
            raise ContractError(f"unknown task_id: {task_id}")
        current = task.get("status")
        if target not in TASK_TRANSITIONS.get(str(current), set()):
            raise PrerequisiteError(f"illegal task transition: {current} -> {target}")
        task["status"] = target
        task["updated_at"] = _utc_now()

    elif kind == "permission-requested":
        permission = _copy_json_object(event.get("permission", {}), "permission")
        permission_id = _required_string(permission, "permission_id", "permission")
        task_id = _required_string(permission, "task_id", "permission")
        _required_string(permission, "action", "permission")
        _required_string(permission, "target", "permission")
        registry = session.get("task_registry")
        task = registry.get(task_id) if isinstance(registry, Mapping) else None
        if not isinstance(task, MutableMapping):
            raise ContractError(f"unknown permission task_id: {task_id}")
        if task.get("status") != "RUNNING":
            raise PrerequisiteError("permission requests require a RUNNING task")
        permissions = task.setdefault("permissions", {})
        if not isinstance(permissions, MutableMapping) or permission_id in permissions:
            raise ContractError(f"duplicate permission_id: {permission_id}")
        permission.update({"status": "REQUESTED", "requested_at": _utc_now()})
        permissions[permission_id] = permission
        task["status"] = "WAITING_PERMISSION"

    elif kind == "permission-resolved":
        permission_id = _required_string(event, "permission_id", "event")
        outcome = _required_string(event, "outcome", "event")
        if outcome not in {"APPROVED", "DENIED"}:
            raise ContractError("permission outcome must be APPROVED or DENIED")
        found: MutableMapping[str, Any] | None = None
        owner: MutableMapping[str, Any] | None = None
        registry = session.get("task_registry")
        if isinstance(registry, Mapping):
            for task in registry.values():
                permissions = task.get("permissions") if isinstance(task, MutableMapping) else None
                candidate = permissions.get(permission_id) if isinstance(permissions, Mapping) else None
                if isinstance(candidate, MutableMapping):
                    found, owner = candidate, task
                    break
        if found is None or owner is None:
            raise ContractError(f"unknown permission_id: {permission_id}")
        if found.get("status") != "REQUESTED":
            raise PrerequisiteError("permission is already resolved")
        found.update(
            {
                "status": "RESOLVED",
                "outcome": outcome,
                "decision_id": _required_string(event, "decision_id", "event"),
                "granted_scope": event.get("granted_scope") if outcome == "APPROVED" else None,
                "resolved_at": _utc_now(),
            }
        )
        owner["status"] = "RUNNING"
        pending = session.get("pending_question")
        if isinstance(pending, Mapping) and pending.get("decision_key") == f"permission:{permission_id}":
            session["pending_question"] = None

    elif kind == "failure-recorded":
        failure = _copy_json_object(event.get("failure", {}), "failure")
        failure_id = _required_string(failure, "failure_id", "failure")
        registry = session.get("failure_registry")
        if not isinstance(registry, MutableMapping) or failure_id in registry:
            raise ContractError(f"duplicate failure_id: {failure_id}")
        failure.setdefault("recorded_at", _utc_now())
        registry[failure_id] = failure

    elif kind == "degradation-approved":
        degradation = _copy_json_object(event.get("degradation", {}), "degradation")
        _required_string(degradation, "degradation_id", "degradation")
        degradation.setdefault("approved_at", _utc_now())
        session["degradations"].append(degradation)

    elif kind == "human-review-requested":
        review = _copy_json_object(event.get("review", {}), "review")
        review_id = _required_string(review, "review_id", "review")
        registry = session.get("artifact_registry")
        if not isinstance(registry, MutableMapping) or review_id in registry:
            raise ContractError(f"duplicate review_id: {review_id}")
        review.update({"artifact_id": review_id, "artifact_type": "human_review", "status": "PENDING"})
        review.setdefault("session_id", session.get("session_id"))
        review.setdefault("snapshot_id", session.get("snapshot_id"))
        review.setdefault("artifact_revision", int(session.get("artifact_revision", -1)) + 1)
        review.setdefault("decision_dependencies", [])
        review.setdefault("task_dependencies", [])
        review.setdefault("role_dependencies", [])
        registry[review_id] = review

    elif kind == "human-review-recorded":
        review_id = _required_string(event, "review_id", "event")
        registry = session.get("artifact_registry")
        review = registry.get(review_id) if isinstance(registry, Mapping) else None
        if not isinstance(review, MutableMapping) or review.get("artifact_type") != "human_review":
            raise ContractError(f"unknown review_id: {review_id}")
        if review.get("status") != "PENDING":
            raise PrerequisiteError("human review is already recorded")
        review.update({"status": "RECORDED", "result": event.get("result"), "recorded_at": _utc_now()})

    _touch_session(session)


def allowed_transition(session: Mapping[str, Any], target: str) -> list[str]:
    """Return every reason the requested exact-next transition is blocked."""
    errors: list[str] = []
    current = session.get("current_phase")
    if current not in PHASES:
        return ["current phase is not recognized"]
    if target not in PHASES:
        return ["target phase is not recognized"]
    current_index = PHASES.index(str(current))
    if current_index == len(PHASES) - 1 or PHASES[current_index + 1] != target:
        errors.append(f"transition must follow exact phase order after {current}")
        return errors
    if session.get("pending_question") is not None:
        errors.append("a pending question must be resolved")

    if target == "SNAPSHOT":
        focus = session.get("focus_lock")
        resolution = focus.get("input_resolution") if isinstance(focus, Mapping) else None
        if isinstance(resolution, Mapping):
            if not all(
                resolution.get(field) is True
                or (
                    _valid_decision(session, field) is not None
                    and _valid_decision(session, field).get("conclusion") == focus.get(field)
                )
                for field in INPUT_DECISION_FIELDS
            ):
                errors.append("input confirmation is incomplete")
        elif not isinstance(focus, Mapping) or not focus.get("output_path") or not focus.get("output_language"):
            errors.append("input confirmation is incomplete")
    elif target == "GOVERNANCE" and not session.get("snapshot_id"):
        errors.append("an established snapshot is required")
    elif target == "PRODUCT_MODEL" and not _artifact_matches(
        session, "reconnaissance", status="ACCEPTED"
    ):
        errors.append("accepted reconnaissance is required")
    elif target == "NORMALIZATION" and not _artifact_matches(
        session, "investigation_plan", status="CLOSED"
    ):
        errors.append("a closed investigation plan is required")
    elif target == "OMISSION_AUDIT":
        tasks = session.get("task_registry")
        required_categories = {"low-confidence", "conflict", "high-impact-required"}
        incomplete = []
        if isinstance(tasks, Mapping):
            for task in tasks.values():
                if not isinstance(task, Mapping):
                    continue
                category = task.get("category", task.get("task_type"))
                required = category in required_categories or any(
                    task.get(flag) is True
                    for flag in ("low_confidence", "material_conflict", "required_high_impact")
                )
                if required and task.get("status") not in {"ACCEPTED", "MERGED"}:
                    incomplete.append(task)
        if incomplete:
            errors.append("incomplete required research tasks block omission audit")
    elif target == "FINAL_VALIDATION" and not _artifact_matches(
        session, "omission_audit", outcome="CLEAR"
    ):
        errors.append("a clear comparative audit is required")
    elif target == "RENDER":
        focus = session.get("focus_lock")
        if not isinstance(focus, Mapping) or focus.get("snapshot_stable") is not True:
            errors.append("a stable snapshot is required")
        if not _artifact_matches(session, "feature_graph", status="VALID"):
            errors.append("a valid graph is required")
    elif target == "COMPLETE" and not _artifact_matches(
        session, "linted_output", status="PUBLISHED_ATOMIC"
    ):
        errors.append("a linted atomic output is required")
    return errors


def next_action(session: Mapping[str, Any]) -> dict[str, Any]:
    pending = session.get("pending_question")
    if isinstance(pending, Mapping):
        pending_key = pending.get("decision_key")
        if not isinstance(pending_key, str) or _valid_decision(session, pending_key) is None:
            return {"kind": "ANSWER_QUESTION", "question": _copy_json_object(pending, "question")}
    tasks = session.get("task_registry")
    if isinstance(tasks, Mapping):
        for task in tasks.values():
            permissions = task.get("permissions") if isinstance(task, Mapping) else None
            if isinstance(permissions, Mapping):
                for permission in permissions.values():
                    if isinstance(permission, Mapping) and permission.get("status") == "REQUESTED":
                        permission_id = str(permission.get("permission_id"))
                        return {
                            "kind": "ASK_QUESTION",
                            "question_id": f"question-{permission_id}",
                            "decision_key": f"permission:{permission_id}",
                            "prompt": f"Allow {permission.get('action')} for {permission.get('target')}?",
                            "permission_id": permission_id,
                        }
    if session.get("current_phase") == "INPUT_CONFIRMATION":
        focus = session.get("focus_lock")
        question = _input_question(
            focus if isinstance(focus, Mapping) else {}, session
        )
        if question is not None:
            return {"kind": "ASK_QUESTION", **question}
    current = session.get("current_phase")
    if current not in PHASES or current == "COMPLETE":
        return {"kind": "NONE", "reason": "session is complete or invalid"}
    target = PHASES[PHASES.index(str(current)) + 1]
    errors = allowed_transition(session, target)
    if errors:
        return {"kind": "BLOCKED", "target": target, "reasons": errors}
    return {"kind": "TRANSITION", "target": target}


def invalidate_dependents(
    session: MutableMapping[str, Any], cause: Mapping[str, Any]
) -> list[str]:
    """Invalidate artifacts and tasks whose declared dependencies match the cause."""
    if not isinstance(session, MutableMapping):
        raise ContractError("session must be a mutable object")
    session_errors = validate_session(session)
    if session_errors:
        raise ContractError("invalid session before invalidation: " + "; ".join(session_errors))
    if not isinstance(cause, Mapping):
        raise ContractError("invalidation cause must be an object")
    _required_string(cause, "kind", "cause")
    decision_ids = set(_string_array(cause.get("decision_ids", []), "cause.decision_ids"))
    task_ids = set(_string_array(cause.get("task_ids", []), "cause.task_ids"))
    affected_phases = _string_array(
        cause.get("affected_phases", []), "cause.affected_phases"
    )
    if not all(phase in PHASES for phase in affected_phases):
        raise ContractError("cause.affected_phases must contain known phases")
    role_ids = set()
    if cause.get("kind") == "placeholder-role-merged":
        role_ids.add(_required_string(cause, "placeholder_role_id", "cause"))
        _required_string(cause, "resolved_role_id", "cause")
    snapshot_id = cause.get("snapshot_id")
    if snapshot_id is not None and (not isinstance(snapshot_id, str) or not snapshot_id):
        raise ContractError("cause.snapshot_id must be a non-empty string or null")
    affected_artifacts: list[str] = []
    affected_tasks: list[str] = []
    artifacts = session.get("artifact_registry")
    if isinstance(artifacts, Mapping):
        for artifact_id, artifact in artifacts.items():
            if not isinstance(artifact, MutableMapping) or artifact.get("status") == "INVALIDATED":
                continue
            matched = bool(decision_ids.intersection(artifact.get("decision_dependencies", [])))
            matched = matched or bool(task_ids.intersection(artifact.get("task_dependencies", [])))
            matched = matched or bool(role_ids.intersection(artifact.get("role_dependencies", [])))
            matched = matched or (
                snapshot_id is not None and artifact.get("snapshot_id") not in {None, snapshot_id}
            )
            if matched:
                artifact["status"] = "INVALIDATED"
                artifact["invalidated_at"] = _utc_now()
                affected_artifacts.append(str(artifact_id))
    tasks = session.get("task_registry")
    if isinstance(tasks, Mapping):
        for task_id, task in tasks.items():
            if not isinstance(task, MutableMapping) or task.get("status") == "STALE":
                continue
            matched = bool(decision_ids.intersection(task.get("decision_dependencies", [])))
            matched = matched or bool(role_ids.intersection(task.get("role_dependencies", [])))
            matched = matched or (
                snapshot_id is not None and task.get("snapshot_id") not in {None, snapshot_id}
            )
            if matched:
                task["status"] = "STALE"
                task["invalidated_at"] = _utc_now()
                affected_tasks.append(str(task_id))
    if affected_phases and session.get("current_phase") in PHASES:
        earliest = min(affected_phases, key=PHASES.index)
        if PHASES.index(str(session["current_phase"])) > PHASES.index(earliest):
            session["current_phase"] = earliest
    invalidation = {
        "invalidation_id": f"invalidation-{uuid.uuid4()}",
        "cause": _copy_json_object(cause, "cause"),
        "artifact_ids": sorted(affected_artifacts),
        "task_ids": sorted(affected_tasks),
        "recorded_at": _utc_now(),
    }
    session["invalidations"].append(invalidation)
    return sorted(affected_artifacts)


def append_checkpoint(session_root: Path, session: Mapping[str, Any]) -> None:
    root = Path(session_root).resolve()
    if not root.is_dir():
        raise ContractError(f"session root does not exist: {root}")
    errors = validate_session(session)
    if errors:
        raise ContractError("invalid checkpoint session: " + "; ".join(errors))
    record = {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "session_id": session.get("session_id"),
        "snapshot_id": session.get("snapshot_id"),
        "artifact_revision": session.get("artifact_revision"),
        "session": session,
    }
    canonical = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    record["digest"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    prefix = b""
    checkpoint_path = root / "checkpoint.jsonl"
    try:
        if checkpoint_path.is_file() and checkpoint_path.stat().st_size:
            with checkpoint_path.open("rb") as existing:
                existing.seek(-1, os.SEEK_END)
                if existing.read(1) != b"\n":
                    prefix = b"\n"
    except OSError as exc:
        raise ContractError(f"cannot inspect checkpoint journal: {exc}") from exc
    encoded = prefix + (
        json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")
    try:
        descriptor = os.open(checkpoint_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    except OSError as exc:
        raise ContractError(f"cannot open checkpoint journal: {exc}") from exc
    try:
        try:
            written = os.write(descriptor, encoded)
            os.fsync(descriptor)
        except OSError as exc:
            raise ContractError(f"cannot append checkpoint journal: {exc}") from exc
        if written != len(encoded):
            raise ContractError("checkpoint append was incomplete")
    finally:
        os.close(descriptor)


def _checkpoint_session(record: Any) -> dict[str, Any] | None:
    if not isinstance(record, Mapping) or not isinstance(record.get("session"), Mapping):
        return None
    expected_fields = {
        "schema_version",
        "protocol_version",
        "session_id",
        "snapshot_id",
        "artifact_revision",
        "session",
        "digest",
    }
    if set(record) != expected_fields:
        return None
    session = _copy_json_object(record["session"], "checkpoint session")
    unsigned = {key: value for key, value in record.items() if key != "digest"}
    canonical = json.dumps(unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    if record.get("digest") != digest:
        return None
    if record.get("snapshot_id") != session.get("snapshot_id"):
        raise SnapshotDriftError("checkpoint envelope snapshot does not match embedded session")
    for field in (
        "schema_version",
        "protocol_version",
        "session_id",
        "artifact_revision",
    ):
        if record.get(field) != session.get(field):
            raise ContractError(f"checkpoint envelope {field} does not match embedded session")
    if record.get("schema_version") != SCHEMA_VERSION or record.get("protocol_version") != PROTOCOL_VERSION:
        raise ContractError("checkpoint envelope version is unsupported")
    errors = validate_session(session)
    if errors:
        raise ContractError("invalid checkpoint session: " + "; ".join(errors))
    return session


def resume_session(session_root: Path, snapshot: Mapping[str, Any]) -> dict[str, Any]:
    root = Path(session_root).resolve()
    snapshot_id = _required_string(snapshot, "snapshot_id", "snapshot")
    checkpoint_path = root / "checkpoint.jsonl"
    candidate: dict[str, Any] | None = None
    if checkpoint_path.is_file():
        try:
            lines = checkpoint_path.read_bytes().splitlines()
        except OSError as exc:
            raise ContractError(f"cannot read checkpoint journal: {exc}") from exc
        for raw_line in reversed(lines):
            try:
                record = json.loads(raw_line.decode("utf-8"))
            except (UnicodeError, json.JSONDecodeError):
                continue
            candidate = _checkpoint_session(record)
            if candidate is not None:
                break
    if candidate is None:
        candidate = load_session(root)
    candidate_snapshot = candidate.get("snapshot_id")
    if candidate_snapshot is not None and candidate_snapshot != snapshot_id:
        raise SnapshotDriftError(
            f"checkpoint snapshot {candidate_snapshot!r} does not match {snapshot_id!r}"
        )
    if candidate_snapshot is None:
        candidate["snapshot_id"] = snapshot_id
        focus = candidate.get("focus_lock")
        if isinstance(focus, MutableMapping):
            focus["snapshot_identity"] = snapshot_id
            focus["snapshot_stable"] = snapshot.get("stable_at_start", True)
        _touch_session(candidate)
    append_checkpoint(root, candidate)
    save_session(root, candidate)
    return candidate


DEFAULT_EXCLUSIONS = (
    ".git",
    ".cache",
    ".mypy_cache",
    ".pytest_cache",
    "__pycache__",
    "build",
    "coverage",
    "dist",
    "node_modules",
    "vendor",
)

MANIFEST_NAMES = {
    "cargo.toml",
    "composer.json",
    "deno.json",
    "deno.jsonc",
    "gemfile",
    "go.mod",
    "package.json",
    "pom.xml",
    "pyproject.toml",
    "requirements.txt",
}

SOURCE_SUFFIXES = {
    ".c",
    ".cc",
    ".cpp",
    ".cs",
    ".go",
    ".java",
    ".js",
    ".jsx",
    ".kt",
    ".php",
    ".py",
    ".rb",
    ".rs",
    ".swift",
    ".ts",
    ".tsx",
}


def _local_now() -> datetime:
    return datetime.now().astimezone()


def _looks_like_git_url(value: str) -> bool:
    parsed = urlsplit(value)
    return bool(parsed.scheme and parsed.netloc) or bool(
        re.match(r"^[^/@\s]+@[^/:\s]+:.+$", value)
    )


def _credential_bearing_git_url(value: str) -> bool:
    if "?" in value:
        return True
    parsed = urlsplit(value)
    if parsed.scheme and parsed.netloc:
        if parsed.password is not None:
            return True
        if parsed.scheme.lower() in {"http", "https", "git"} and parsed.username:
            return True
        if parsed.query:
            return True
        if parsed.username and parsed.scheme.lower() == "ssh" and parsed.username != "git":
            return True
        return False
    match = re.match(r"^([^/@\s]+)@[^/:\s]+:.+$", value)
    return bool(match and match.group(1) != "git")


def redact_git_source(value: str) -> str:
    """Return a stable repository identity with credentials and URL extras removed."""
    if not isinstance(value, str) or not value.strip():
        raise ContractError("project_source must be a non-empty string")
    source = value.strip()
    parsed = urlsplit(source)
    if not (parsed.scheme and parsed.netloc):
        return source.split("?", 1)[0].split("#", 1)[0]
    hostname = parsed.hostname or ""
    if ":" in hostname and not hostname.startswith("["):
        hostname = f"[{hostname}]"
    port = f":{parsed.port}" if parsed.port is not None else ""
    username = ""
    if parsed.scheme.lower() == "ssh" and parsed.username == "git":
        username = "git@"
    redacted = SplitResult(
        scheme=parsed.scheme.lower(),
        netloc=f"{username}{hostname}{port}",
        path=parsed.path,
        query="",
        fragment="",
    )
    return urlunsplit(redacted)


def _absolute_path(value: Any, field: str) -> Path:
    if not isinstance(value, (str, os.PathLike)) or not str(value).strip():
        raise PrerequisiteError(f"missing required address: {field}")
    return Path(value).expanduser().resolve()


def _is_within(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
    except ValueError:
        return False
    return True


def _choose_generated_output(directory: Path) -> Path:
    stamp = _local_now().strftime("%Y%m%d-%H%M")
    base = f"feature-map-{stamp}"
    candidate = directory / f"{base}.md"
    sequence = 2
    while candidate.exists():
        candidate = directory / f"{base}-{sequence:02d}.md"
        sequence += 1
    return candidate


def _advance_generated_output(path: Path) -> Path:
    match = re.fullmatch(
        r"(feature-map-\d{8}-\d{4})(?:-(\d{2,}))?\.md",
        path.name,
        flags=re.IGNORECASE,
    )
    if match is None:
        raise ContractError(f"user-named output file already exists: {path}")
    base = match.group(1)
    sequence = int(match.group(2) or "1") + 1
    candidate = path.with_name(f"{base}-{sequence:02d}.md")
    while candidate.exists():
        sequence += 1
        candidate = path.with_name(f"{base}-{sequence:02d}.md")
    return candidate


def normalize_addresses(request: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize source, analysis, session, output, and evidence addresses separately."""
    if not isinstance(request, Mapping):
        raise ContractError("request must be an object")
    source_kind = request.get("source_kind")
    if source_kind not in {"local", "git"}:
        raise PrerequisiteError("source_kind must be 'local' or 'git'")

    project_source_value = request.get("project_source")
    if not isinstance(project_source_value, str) or not project_source_value.strip():
        raise PrerequisiteError("missing required address: project_source")
    if source_kind == "git":
        if not _looks_like_git_url(project_source_value):
            raise ContractError("Git project_source must be a repository URL")
        if _credential_bearing_git_url(project_source_value):
            raise ContractError("credential-bearing Git URLs are forbidden")
        project_source = redact_git_source(project_source_value)
    else:
        project_path = _absolute_path(project_source_value, "project_source")
        if not project_path.is_dir():
            raise PrerequisiteError(f"project_source is not a directory: {project_path}")
        project_source = str(project_path)

    analysis_root = _absolute_path(request.get("analysis_root"), "analysis_root")
    session_root = _absolute_path(request.get("session_root"), "session_root")
    if source_kind == "local" and Path(project_source) != analysis_root:
        raise ContractError("local project_source must equal analysis_root")
    evidence_base = _absolute_path(
        request.get("evidence_base", request.get("analysis_root")),
        "evidence_base",
    )
    if evidence_base != analysis_root:
        raise ContractError("evidence_base must equal analysis_root")
    if analysis_root == session_root or _is_within(analysis_root, session_root) or _is_within(
        session_root, analysis_root
    ):
        raise ContractError("analysis_root and session_root must be disjoint")

    output_target_value = request.get("output_target")
    output_path_value = request.get("output_path")
    if output_target_value is None and output_path_value is None:
        raise PrerequisiteError("missing required address: output_target")
    target = _absolute_path(
        output_target_value if output_target_value is not None else output_path_value,
        "output_target",
    )
    user_named = target.suffix.lower() == ".md" and not target.is_dir()
    if not target.is_dir() and target.suffix.lower() != ".md":
        raise ContractError("output file must be Markdown with a .md suffix")
    if user_named:
        if output_path_value is not None and _absolute_path(output_path_value, "output_path") != target:
            raise ContractError("output_target file and output_path conflict")
        if not target.parent.is_dir():
            raise ContractError(f"output parent does not exist: {target.parent}")
        if target.exists():
            raise ContractError(f"user-named output file already exists: {target}")
        output_path = target
    else:
        if not target.is_dir():
            raise ContractError(f"output target is not an existing directory or .md file: {target}")
        if output_path_value is not None:
            specified = _absolute_path(output_path_value, "output_path")
            if specified.suffix.lower() != ".md":
                raise ContractError("output_path must be Markdown with a .md suffix")
            if specified.parent != target:
                raise ContractError("output_path must be inside output_target directory")
            output_path = specified if not specified.exists() else _advance_generated_output(specified)
        else:
            output_path = _choose_generated_output(target)

    if output_path == session_root or _is_within(output_path, session_root):
        raise ContractError("output_path must not be inside session_root")
    temporary_remote = source_kind == "git" or bool(request.get("temporary_analysis_root"))
    if temporary_remote and (
        output_path == analysis_root or _is_within(output_path, analysis_root)
    ):
        raise ContractError("output_path must not be inside temporary remote analysis_root")
    if source_kind == "git":
        if request.get("temporary_analysis_root") is not True or not (analysis_root / ".git").exists():
            raise ContractError("Git analysis_root must be a validated isolated Git worktree")
        if not _is_managed_clone(analysis_root):
            raise ContractError("Git analysis_root is outside the managed temporary clone root")
        if not _git(
            analysis_root, "rev-parse", "--is-inside-work-tree", allow_failure=True
        ):
            raise ContractError("Git analysis_root is not a valid Git worktree")
        origin = _read_git_origin(analysis_root)
        if origin is None or redact_git_source(origin) != project_source:
            raise ContractError("Git analysis_root origin does not match project_source")

    return {
        "project_source": project_source,
        "analysis_root": str(analysis_root),
        "session_root": str(session_root),
        "output_path": str(output_path),
        "evidence_base": str(evidence_base),
    }


def classify_git_command(
    argv: Sequence[str],
) -> Literal["remote-read", "local-read", "forbidden"]:
    """Classify the narrow Git operations admitted by the acquisition protocol."""
    if isinstance(argv, (str, bytes)) or not argv:
        return "forbidden"
    arguments = [str(item) for item in argv]
    if not _is_git_executable(arguments[0]) or len(arguments) < 2:
        return "forbidden"
    command = arguments[1]
    if command in {"ls-remote", "clone"}:
        forbidden_options = {"--upload-pack", "--receive-pack", "-u", "--exec"}
        lowered = [argument.lower() for argument in arguments[2:]]
        if any(
            argument in forbidden_options
            or any(argument.startswith(f"{option}=") for option in forbidden_options)
            for argument in arguments[2:]
        ) or any(
            argument in {"-c", "--config"}
            or argument.startswith("--config=")
            or "credential." in argument
            or "askpass" in argument
            for argument in lowered
        ) or any(
            _looks_like_git_url(argument) and _credential_bearing_git_url(argument)
            for argument in arguments[2:]
        ):
            return "forbidden"
        if command == "ls-remote" and len(arguments) not in {3, 4}:
            return "forbidden"
        if command == "clone" and _clone_operands(arguments) is None:
            return "forbidden"
        return "remote-read"
    if command == "status" and all(
        item in {"--porcelain=v1", "--untracked-files=all", "--short", "--branch"}
        for item in arguments[2:]
    ):
        return "local-read"
    if command == "rev-parse" and len(arguments) == 3 and (
        arguments[2] in {"HEAD", "--is-inside-work-tree", "--is-shallow-repository", "--git-common-dir"}
        or arguments[2].endswith("^{commit}")
        or arguments[2].startswith("HEAD:")
    ):
        return "local-read"
    if command == "symbolic-ref" and arguments[2:] == ["--quiet", "--short", "HEAD"]:
        return "local-read"
    if command == "show-ref" and len(arguments) == 4 and arguments[2] == "--verify" and arguments[3].startswith(("refs/heads/", "refs/tags/")):
        return "local-read"
    if command == "submodule" and len(arguments) >= 3 and arguments[2] in {"status", "summary"}:
        return "local-read"
    if command == "ls-files" and arguments[2:] in (["--stage"], ["-z"], ["--stage", "-z"]):
        return "local-read"
    if command == "check-attr" and arguments[2:] == ["-z", "filter", "--stdin"]:
        return "local-read"
    if command == "lfs" and len(arguments) >= 3 and arguments[2] in {"env", "version", "ls-files"}:
        return "local-read"
    if command == "tag" and len(arguments) >= 3 and arguments[2] == "--points-at":
        return "local-read"
    return "forbidden"


def _is_git_executable(value: str) -> bool:
    if value.lower() in {"git", "git.exe"}:
        return True
    discovered = shutil.which("git")
    if discovered is None:
        return False
    try:
        return Path(value).resolve() == Path(discovered).resolve()
    except OSError:
        return False


def _clone_operands(arguments: Sequence[str]) -> tuple[str, str] | None:
    operands: list[str] = []
    index = 2
    flag_options = {"--no-checkout", "--single-branch", "--no-tags"}
    value_options = {"--depth", "--branch"}
    while index < len(arguments):
        item = arguments[index]
        if item in flag_options or item.startswith(("--depth=", "--branch=")):
            index += 1
            continue
        if item in value_options:
            if index + 1 >= len(arguments) or arguments[index + 1].startswith("-"):
                return None
            index += 2
            continue
        if item.startswith("-"):
            return None
        operands.append(item)
        index += 1
    return (operands[0], operands[1]) if len(operands) == 2 else None


def _read_git_origin(root: Path) -> str | None:
    git_entry = root / ".git"
    git_dir = git_entry
    if git_entry.is_file():
        text = git_entry.read_text(encoding="utf-8", errors="replace").strip()
        if not text.startswith("gitdir:"):
            return None
        git_dir = (root / text.split(":", 1)[1].strip()).resolve()
    config = configparser.ConfigParser()
    try:
        config.read(git_dir / "config", encoding="utf-8")
        return config.get('remote "origin"', "url", fallback=None)
    except (OSError, configparser.Error):
        return None


def validate_git_command_context(
    argv: Sequence[str], root: Path, *, temporary_clone: bool
) -> Literal["remote-read", "local-read", "forbidden"]:
    arguments = [str(item) for item in argv]
    if not arguments or not _is_git_executable(arguments[0]):
        return "forbidden"
    if (
        not temporary_clone
        or not (Path(root) / ".git").exists()
        or _read_git_origin(Path(root)) is None
        or not _is_managed_clone(Path(root))
    ):
        return "forbidden"
    if len(arguments) >= 2 and arguments[1] == "clone":
        operands = _clone_operands(arguments)
        if operands is None:
            return "forbidden"
        source, destination = operands
        if Path(destination).resolve() != Path(root).resolve():
            return "forbidden"
        origin = _read_git_origin(Path(root))
        return "remote-read" if origin and redact_git_source(source) == redact_git_source(origin) else "forbidden"
    if len(arguments) >= 2 and arguments[1] == "fetch":
        return "remote-read" if len(arguments) in {3, 4} and arguments[2] == "origin" else "forbidden"
    if len(arguments) == 4 and arguments[1:3] == ["checkout", "--detach"]:
        return "local-read" if re.fullmatch(r"[0-9a-fA-F]{40,64}", arguments[3]) else "forbidden"
    return classify_git_command(arguments)


def _is_managed_clone(root: Path) -> bool:
    try:
        relative = root.resolve().relative_to(Path(tempfile.gettempdir()).resolve())
    except (OSError, ValueError):
        return False
    return any(part.startswith("feature-map-remote-") for part in relative.parts)


def _excluded(relative_path: Path, exclusions: Sequence[str]) -> bool:
    parts = relative_path.parts
    patterns = tuple(DEFAULT_EXCLUSIONS) + tuple(str(item) for item in exclusions)
    return any(
        part in DEFAULT_EXCLUSIONS
        or any(fnmatch.fnmatch(part, pattern) or fnmatch.fnmatch(relative_path.as_posix(), pattern) for pattern in patterns)
        for part in parts
    )


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def scan_manifest(root: Path, exclusions: Sequence[str]) -> dict[str, Any]:
    """Build a stable ordinary-file manifest without following boundary links."""
    analysis_root = Path(root).resolve()
    if not analysis_root.is_dir():
        raise ContractError(f"analysis root is not a directory: {analysis_root}")
    entries: list[dict[str, Any]] = []
    for directory, directory_names, file_names in os.walk(analysis_root, followlinks=False):
        directory_path = Path(directory)
        kept_directories: list[str] = []
        for name in sorted(directory_names):
            candidate = directory_path / name
            relative = candidate.relative_to(analysis_root)
            if _excluded(relative, exclusions) or candidate.is_symlink():
                continue
            kept_directories.append(name)
        directory_names[:] = kept_directories
        for name in sorted(file_names):
            path = directory_path / name
            relative = path.relative_to(analysis_root)
            if _excluded(relative, exclusions) or fnmatch.fnmatch(name.lower(), "feature-map*.md"):
                continue
            if path.is_symlink():
                try:
                    target = path.resolve(strict=False)
                except OSError:
                    continue
                if not _is_within(target, analysis_root):
                    continue
                continue
            try:
                stat = path.stat()
                if not path.is_file():
                    continue
                content_sha256 = _hash_file(path)
            except OSError:
                continue
            entries.append(
                {
                    "path": relative.as_posix(),
                    "type": "file",
                    "size": stat.st_size,
                    "mtime_ns": stat.st_mtime_ns,
                    "content_sha256": content_sha256,
                }
            )
    entries.sort(key=lambda item: item["path"])
    encoded = json.dumps(entries, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    newest_ns = max((entry["mtime_ns"] for entry in entries), default=None)
    newest_paths = [entry["path"] for entry in entries if entry["mtime_ns"] == newest_ns]
    newest_mtime = (
        datetime.fromtimestamp(newest_ns / 1_000_000_000).astimezone().isoformat()
        if newest_ns is not None
        else None
    )
    return {
        "digest": digest,
        "entries": entries,
        "file_count": len(entries),
        "newest_paths": newest_paths,
        "newest_mtime": newest_mtime,
        "newest_mtime_ns": newest_ns,
    }


def _git(root: Path, *arguments: str, allow_failure: bool = False) -> str:
    command = ["git", "-C", str(root), *arguments]
    if classify_git_command(("git", *arguments)) != "local-read":
        raise ContractError(f"forbidden local Git command: {' '.join(arguments)}")
    environment = dict(os.environ)
    environment["GIT_CONFIG_GLOBAL"] = os.devnull
    environment["GIT_CONFIG_NOSYSTEM"] = "1"
    try:
        completed = subprocess.run(
            command,
            check=not allow_failure,
            capture_output=True,
            text=True,
            env=environment,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ContractError(f"local Git inspection failed: {' '.join(arguments)}") from exc
    if completed.returncode and not allow_failure:
        raise ContractError(f"local Git inspection failed: {' '.join(arguments)}")
    return completed.stdout.strip() if completed.returncode == 0 else ""


def _git_bytes(root: Path, *arguments: str, input_bytes: bytes | None = None) -> bytes:
    if classify_git_command(("git", *arguments)) != "local-read":
        raise ContractError(f"forbidden local Git command: {' '.join(arguments)}")
    environment = dict(os.environ)
    environment["GIT_CONFIG_GLOBAL"] = os.devnull
    environment["GIT_CONFIG_NOSYSTEM"] = "1"
    environment["LC_ALL"] = "C.UTF-8"
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), *arguments],
            input=input_bytes,
            check=True,
            capture_output=True,
            text=False,
            env=environment,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise ContractError(f"local Git inspection failed: {' '.join(arguments)}") from exc
    return completed.stdout


def _decode_git_path(value: bytes) -> str:
    return value.decode("utf-8", errors="surrogateescape")


def _tracked_index_entries(root: Path) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for record in _git_bytes(root, "ls-files", "--stage", "-z").split(b"\0"):
        if not record:
            continue
        header, separator, raw_path = record.partition(b"\t")
        fields = header.split(b" ")
        if not separator or len(fields) != 3:
            raise ContractError("invalid NUL-delimited Git index record")
        mode, object_id, stage = (field.decode("ascii", errors="strict") for field in fields)
        entries.append(
            {
                "mode": mode,
                "object_id": object_id.lower(),
                "stage": stage,
                "path": _decode_git_path(raw_path),
            }
        )
    return entries


def _git_ref_identity(root: Path, requested_ref: Any, commit_id: str) -> dict[str, str]:
    if requested_ref is not None:
        if not isinstance(requested_ref, str) or not requested_ref:
            raise ContractError("requested_ref must be a non-empty string or null")
        resolved = _git(root, "rev-parse", f"{requested_ref}^{{commit}}")
        if resolved != commit_id:
            raise ContractError("requested_ref does not identify the analyzed HEAD")
        branch_match = _git(root, "show-ref", "--verify", f"refs/heads/{requested_ref}", allow_failure=True)
        tag_match = _git(root, "show-ref", "--verify", f"refs/tags/{requested_ref}", allow_failure=True)
        if branch_match:
            return {"type": "branch", "name": requested_ref}
        if tag_match:
            return {"type": "tag", "name": requested_ref}
        return {"type": "commit", "name": requested_ref}
    branch = _git(root, "symbolic-ref", "--quiet", "--short", "HEAD", allow_failure=True)
    if branch:
        return {"type": "branch", "name": branch}
    tags = _git(root, "tag", "--points-at", "HEAD", allow_failure=True)
    if tags:
        return {"type": "tag", "name": sorted(tags.splitlines())[0]}
    return {"type": "commit", "name": commit_id}


def _declared_submodules(root: Path) -> list[str]:
    gitmodules = root / ".gitmodules"
    if not gitmodules.is_file():
        return []
    try:
        text = gitmodules.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return sorted(
        match.group(1).strip()
        for match in re.finditer(r"(?m)^\s*path\s*=\s*(.+?)\s*$", text)
    )


def _lfs_required(root: Path) -> bool:
    for attributes in root.rglob(".gitattributes"):
        if ".git" in attributes.parts:
            continue
        try:
            if "filter=lfs" in attributes.read_text(encoding="utf-8", errors="replace"):
                return True
        except OSError:
            continue
    return False


def _submodule_state(root: Path) -> list[dict[str, Any]]:
    states: list[dict[str, Any]] = []
    common_raw = _git_bytes(root, "rev-parse", "--git-common-dir").strip()
    common_text = _decode_git_path(common_raw)
    common_dir = (root / common_text).resolve() if not Path(common_text).is_absolute() else Path(common_text).resolve()
    gitlinks = [
        (entry["path"], entry["object_id"])
        for entry in _tracked_index_entries(root)
        if entry["mode"] == "160000" and entry["stage"] == "0"
    ]
    for path, target in sorted(gitlinks):
        relative = Path(path)
        candidate = root / relative
        try:
            _guard_relative_path(root, relative, "submodule path")
            expected_gitdir = _guard_relative_path(
                common_dir,
                Path("modules") / relative,
                "submodule gitdir",
            )
        except ContractError:
            raise
        git_entry = candidate / ".git"
        actual = ""
        if git_entry.exists() or git_entry.is_symlink():
            if _is_reparse(git_entry) or not git_entry.is_file():
                raise ContractError(f"submodule gitdir is not a safe gitdir file: {path}")
            try:
                git_text = git_entry.read_text(encoding="utf-8", errors="surrogateescape").strip()
            except OSError as exc:
                raise ContractError(f"cannot read submodule gitdir: {path}") from exc
            if not git_text.startswith("gitdir:"):
                raise ContractError(f"submodule gitdir file is invalid: {path}")
            gitdir_value = git_text.split(":", 1)[1].strip()
            declared_gitdir = Path(
                os.path.abspath(os.path.join(candidate, gitdir_value))
            )
            if os.path.normcase(str(declared_gitdir)) != os.path.normcase(
                str(expected_gitdir)
            ):
                raise ContractError(f"submodule gitdir does not match gitlink path: {path}")
            actual = _git(candidate, "rev-parse", "HEAD", allow_failure=True)
        states.append(
            {
                "path": path,
                "target_commit": target or None,
                "actual_commit": actual or None,
                "initialized": bool(actual),
                "matches_target": bool(actual and target and actual == target),
            }
        )
    return states


def _is_reparse(path: Path) -> bool:
    try:
        details = path.stat(follow_symlinks=False)
    except OSError:
        return False
    attributes = getattr(details, "st_file_attributes", 0)
    return stat_module.S_ISLNK(details.st_mode) or bool(attributes & 0x400)


def _guard_relative_path(base: Path, relative: Path, label: str) -> Path:
    lexical = Path(relative)
    if lexical.is_absolute() or lexical.drive or ".." in lexical.parts:
        raise ContractError(f"{label} is not a safe lexical relative path: {relative}")
    current = Path(base)
    for part in lexical.parts:
        current = current / part
        if _is_reparse(current):
            raise ContractError(f"{label} crosses a symlink, junction, or reparse point: {relative}")
    try:
        base_resolved = Path(base).resolve()
        resolved = current.resolve(strict=False)
        resolved.relative_to(base_resolved)
    except (OSError, ValueError) as exc:
        raise ContractError(f"{label} resolves outside its trusted root: {relative}") from exc
    return resolved


def _lfs_state(root: Path) -> dict[str, Any]:
    index_entries = [
        entry for entry in _tracked_index_entries(root) if entry["stage"] == "0"
    ]
    tracked = [entry["path"] for entry in index_entries]
    modes = {entry["path"]: entry["mode"] for entry in index_entries}
    lfs_paths: list[str] = []
    if tracked:
        encoded_paths = b"\0".join(
            path.encode("utf-8", errors="surrogateescape") for path in tracked
        ) + b"\0"
        fields = _git_bytes(
            root,
            "check-attr",
            "-z",
            "filter",
            "--stdin",
            input_bytes=encoded_paths,
        ).split(b"\0")
        for index in range(0, len(fields) - 2, 3):
            raw_path, attribute, value = fields[index : index + 3]
            if attribute == b"filter" and value == b"lfs":
                lfs_paths.append(_decode_git_path(raw_path))
    required = bool(lfs_paths)
    pointers: list[str] = []
    hydrated: list[str] = []
    missing: list[str] = []
    unsupported: list[str] = []
    files: list[dict[str, str]] = []
    for relative in sorted(lfs_paths):
        try:
            path = _guard_relative_path(root, Path(relative), "tracked LFS path")
        except ContractError:
            state = "reparse-unsupported"
            unsupported.append(relative)
            files.append({"path": relative, "state": state})
            continue
        index_mode = modes.get(relative, "")
        if index_mode == "120000" or _is_reparse(path):
            state = "symlink-unsupported"
            unsupported.append(relative)
        elif not index_mode.startswith("100"):
            state = "unsupported"
            unsupported.append(relative)
        elif not path.exists():
            state = "missing"
            missing.append(relative)
        else:
            try:
                prefix = path.read_bytes()[:256]
            except OSError:
                state = "missing"
                missing.append(relative)
            else:
                if prefix.startswith(b"version https://git-lfs.github.com/spec/v1"):
                    state = "pointer"
                    pointers.append(relative)
                else:
                    state = "hydrated"
                    hydrated.append(relative)
        files.append({"path": relative, "state": state})
    if not required:
        content_state = "not-required"
    elif pointers or missing:
        content_state = "missing-or-pointer"
    elif hydrated:
        content_state = "hydrated"
    else:
        content_state = "missing-or-pointer"
    return {
        "required": required,
        "tool_available": shutil.which("git-lfs") is not None,
        "pointer_files": sorted(pointers),
        "hydrated_files": sorted(hydrated),
        "missing_files": sorted(missing),
        "unsupported_files": sorted(unsupported),
        "files": files,
        "content_state": content_state,
    }


def _snapshot_id(identity: Mapping[str, Any]) -> str:
    encoded = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "snapshot-" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def create_snapshot(request: Mapping[str, Any]) -> dict[str, Any]:
    addresses = normalize_addresses(request)
    remote_record = None
    if request.get("source_kind") == "git":
        remote_record = _validate_remote_access_check(request)
    root = Path(addresses["analysis_root"])
    exclusions = request.get("exclusions", [])
    if not isinstance(exclusions, list) or not all(isinstance(item, str) for item in exclusions):
        raise ContractError("exclusions must be an array of strings")
    manifest = scan_manifest(root, exclusions)
    is_git = (root / ".git").exists() and bool(
        _git(root, "rev-parse", "--is-inside-work-tree", allow_failure=True)
    )
    if request.get("source_kind") == "git" and not is_git:
        raise ContractError("Git URL analysis_root cannot degrade to a non-Git snapshot")
    common = {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "project_source": addresses["project_source"],
        "analysis_root": addresses["analysis_root"],
        "evidence_base": addresses["evidence_base"],
        "session_root": addresses["session_root"],
        "output_path": addresses["output_path"],
        "exclusions": exclusions,
        "manifest": manifest,
        "manifest_digest": manifest["digest"],
    }
    if is_git:
        commit_id = _git(root, "rev-parse", "HEAD")
        if remote_record is not None and remote_record["resolved_commit"] != commit_id.lower():
            raise ContractError("remote_access_check resolved commit does not match analyzed HEAD")
        resolved_ref = _git_ref_identity(root, request.get("requested_ref"), commit_id)
        submodules = _submodule_state(root)
        lfs = _lfs_state(root)
        identity = {
            "kind": "git",
            "source": addresses["project_source"],
            "commit_id": commit_id,
            "resolved_ref": resolved_ref,
            "dirty": bool(_git(root, "status", "--porcelain=v1", "--untracked-files=all")),
            "shallow": _git(root, "rev-parse", "--is-shallow-repository") == "true",
            "submodules": submodules,
            "lfs": lfs,
            "manifest_digest": manifest["digest"],
        }
        return {
            **common,
            **identity,
            "snapshot_id": _snapshot_id(identity),
            "requested_ref": request.get("requested_ref"),
            "uncommitted_files_included": True,
            "submodules": submodules,
            "lfs": lfs,
            "stable_at_start": True,
        }
    identity = {
        "kind": "non-git",
        "source": addresses["project_source"],
        "manifest_digest": manifest["digest"],
    }
    return {
        **common,
        **identity,
        "snapshot_id": _snapshot_id(identity),
        "newest_paths": manifest["newest_paths"],
        "newest_mtime": manifest["newest_mtime"],
        "stable_at_start": True,
    }


def build_inventory(root: Path, snapshot: Mapping[str, Any]) -> dict[str, Any]:
    if not snapshot.get("snapshot_id") or not snapshot.get("analysis_root"):
        raise PrerequisiteError("inventory requires an established snapshot")
    analysis_root = Path(root).resolve()
    if str(analysis_root) != snapshot.get("analysis_root"):
        raise ContractError("inventory analysis_root does not match snapshot")
    if snapshot.get("kind") == "git":
        commit_id = _git(analysis_root, "rev-parse", "HEAD")
        current = {
            "commit_id": commit_id,
            "resolved_ref": _git_ref_identity(
                analysis_root, snapshot.get("requested_ref"), commit_id
            ),
            "dirty": bool(
                _git(
                    analysis_root,
                    "status",
                    "--porcelain=v1",
                    "--untracked-files=all",
                )
            ),
            "shallow": _git(
                analysis_root, "rev-parse", "--is-shallow-repository"
            )
            == "true",
            "submodules": _submodule_state(analysis_root),
            "lfs": _lfs_state(analysis_root),
        }
        if any(snapshot.get(field) != value for field, value in current.items()):
            raise SnapshotDriftError("Git snapshot identity changed before inventory")
    exclusions = snapshot.get("exclusions", [])
    if not isinstance(exclusions, list):
        raise ContractError("snapshot exclusions are invalid")
    manifest = scan_manifest(analysis_root, exclusions)
    if manifest["digest"] != snapshot.get("manifest_digest"):
        raise SnapshotDriftError("analysis root changed after snapshot establishment")
    paths = [entry["path"] for entry in manifest["entries"]]
    manifests = sorted(
        path
        for path in paths
        if Path(path).name.lower() in MANIFEST_NAMES
        or Path(path).name.lower().endswith((".lock", "lock.json", "lock.yaml", "lock.yml"))
    )
    source_files = sorted(path for path in paths if Path(path).suffix.lower() in SOURCE_SUFFIXES)
    product_documents = sorted(
        path
        for path in paths
        if Path(path).suffix.lower() in {".md", ".rst"}
        or Path(path).name.lower().startswith(("readme", "changelog"))
    )
    tests = sorted(
        path
        for path in paths
        if any(part.lower() in {"test", "tests", "spec", "specs"} for part in Path(path).parts)
        or Path(path).name.lower().startswith(("test_", "spec_"))
    )
    configurations = sorted(
        path
        for path in paths
        if Path(path).suffix.lower() in {".json", ".toml", ".yaml", ".yml", ".ini", ".cfg"}
        and path not in manifests
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "snapshot_id": snapshot.get("snapshot_id"),
        "manifest_digest": manifest["digest"],
        "file_count": manifest["file_count"],
        "files": paths,
        "manifests": manifests,
        "source_files": source_files,
        "product_documents": product_documents,
        "tests": tests,
        "configuration_files": configurations,
        "excluded_patterns": list(DEFAULT_EXCLUSIONS) + list(exclusions),
    }


def _validate_remote_access_check(request: Mapping[str, Any]) -> dict[str, Any]:
    record = request.get("remote_access_check")
    if not isinstance(record, Mapping):
        raise PrerequisiteError("Git URL input requires a main-Agent remote_access_check record")
    argv = record.get("argv")
    if not isinstance(argv, list) or not all(isinstance(item, str) for item in argv):
        raise ContractError("remote_access_check.argv must be an array of strings")
    classification = classify_git_command(argv)
    if argv[1:2] in (["clone"], ["fetch"]):
        classification = validate_git_command_context(
            argv,
            Path(str(request.get("analysis_root", ""))),
            temporary_clone=request.get("temporary_analysis_root") is True,
        )
    if classification != "remote-read":
        raise ContractError("remote_access_check command is not an allowed remote read")
    sanitized_argv: list[str] = []
    for argument in argv:
        if _looks_like_git_url(argument):
            if _credential_bearing_git_url(argument):
                raise ContractError("remote_access_check contains a credential-bearing URL")
            sanitized_argv.append(redact_git_source(argument))
        else:
            sanitized_argv.append(argument)
    exit_code = record.get("exit_code")
    if not isinstance(exit_code, int) or isinstance(exit_code, bool):
        raise ContractError("remote_access_check.exit_code must be an integer")
    if exit_code != 0:
        raise PrerequisiteError("recorded remote repository access failed")
    commit = record.get("resolved_commit")
    if not isinstance(commit, str) or re.fullmatch(r"[0-9a-fA-F]{40,64}", commit) is None:
        raise ContractError("remote_access_check.resolved_commit is invalid")
    expected_source = redact_git_source(str(request.get("project_source", "")))
    record_source = record.get("source")
    if not isinstance(record_source, str) or redact_git_source(record_source) != expected_source:
        raise ContractError("remote_access_check source does not match project_source")
    if record.get("requested_ref") != request.get("requested_ref"):
        raise ContractError("remote_access_check requested_ref does not match request")
    if expected_source not in sanitized_argv:
        raise ContractError("remote_access_check argv is not bound to project_source")
    expected_ref = request.get("requested_ref") or "HEAD"
    if sanitized_argv[1] == "ls-remote" and expected_ref not in sanitized_argv[3:]:
        raise ContractError("remote_access_check argv is not bound to requested_ref")
    return {
        "argv": sanitized_argv,
        "source": expected_source,
        "requested_ref": request.get("requested_ref"),
        "exit_code": exit_code,
        "resolved_commit": commit.lower(),
    }


def doctor_request(request: Mapping[str, Any]) -> dict[str, Any]:
    addresses = normalize_addresses(request)
    analysis_root = Path(addresses["analysis_root"])
    output_parent = Path(addresses["output_path"]).parent
    if not analysis_root.is_dir() or not os.access(analysis_root, os.R_OK):
        raise PrerequisiteError("analysis_root is not readable")
    if not Path(addresses["session_root"]).is_dir():
        raise PrerequisiteError("session_root is not accessible")
    if not output_parent.is_dir() or not os.access(output_parent, os.W_OK):
        raise PrerequisiteError("output parent is not writable")
    capabilities = request.get("capabilities")
    if not isinstance(capabilities, Mapping):
        raise PrerequisiteError("capability evidence is missing")
    multi_agent = capabilities.get("multi_agent")
    if not isinstance(multi_agent, Mapping) or "available" not in multi_agent or "evidence" not in multi_agent:
        raise PrerequisiteError("multi_agent capability evidence is missing")
    remote_record = None
    if request.get("source_kind") == "git":
        if shutil.which("git") is None:
            raise PrerequisiteError("Git is not available")
        remote_record = _validate_remote_access_check(request)
    return {
        "python": {
            "available": sys.version_info >= (3, 10),
            "version": ".".join(str(part) for part in sys.version_info[:3]),
        },
        "addresses": addresses,
        "capabilities": dict(capabilities),
        "remote_access_check": remote_record,
    }


def _missing_field_errors(payload: Mapping[str, Any], required: Sequence[str]) -> list[str]:
    return [f"missing required field: {field}" for field in required if field not in payload]


def _version_errors(payload: Mapping[str, Any]) -> list[str]:
    errors: list[str] = []
    if "schema_version" in payload and (
        not isinstance(payload["schema_version"], int)
        or isinstance(payload["schema_version"], bool)
        or payload["schema_version"] != SCHEMA_VERSION
    ):
        errors.append(
            f"schema_version: expected {SCHEMA_VERSION}, got {payload['schema_version']!r}"
        )
    if "protocol_version" in payload and payload["protocol_version"] != PROTOCOL_VERSION:
        errors.append(
            f"protocol_version: expected {PROTOCOL_VERSION!r}, got {payload['protocol_version']!r}"
        )
    return errors


def _unexpected_field_errors(payload: Mapping[str, Any], allowed: Sequence[str]) -> list[str]:
    allowed_fields = set(allowed)
    return [f"unexpected field: {field}" for field in payload if field not in allowed_fields]


def _type_error(payload: Mapping[str, Any], field: str, expected: type | tuple[type, ...]) -> str | None:
    if field not in payload or isinstance(payload[field], expected):
        return None
    if expected is int:
        expected_name = "integer"
    elif isinstance(expected, tuple):
        expected_name = " or ".join(item.__name__ for item in expected)
    else:
        expected_name = expected.__name__
    return f"{field}: expected {expected_name}"


def _non_empty_string_error(payload: Mapping[str, Any], field: str) -> str | None:
    if field not in payload:
        return None
    if not isinstance(payload[field], str):
        return f"{field}: expected str"
    if not payload[field]:
        return f"{field}: must not be empty"
    return None


def _array_item_type_errors(
    payload: Mapping[str, Any],
    field: str,
    expected: type | tuple[type, ...],
) -> list[str]:
    value = payload.get(field)
    if not isinstance(value, list):
        return []
    return [
        f"{field}[{index}]: expected item of the required type"
        for index, item in enumerate(value)
        if not isinstance(item, expected)
    ]


def _prefixed(errors: Sequence[str], prefix: str) -> list[str]:
    return [f"{prefix}.{error}" for error in errors]


def _validate_evidence_reference(payload: Any) -> list[str]:
    if not isinstance(payload, Mapping):
        return ["expected object"]
    errors = _missing_field_errors(payload, EVIDENCE_REFERENCE_REQUIRED_FIELDS)
    for field in EVIDENCE_REFERENCE_REQUIRED_FIELDS:
        error = _non_empty_string_error(payload, field)
        if error:
            errors.append(error)
    if "symbol" in payload and payload["symbol"] is not None and not isinstance(
        payload["symbol"], str
    ):
        errors.append("symbol: expected str or null")
    for field in ("line_start", "line_end"):
        if field in payload and payload[field] is not None and (
            not isinstance(payload[field], int)
            or isinstance(payload[field], bool)
            or payload[field] < 1
        ):
            errors.append(f"{field}: expected integer >= 1 or null")
    return errors


def _validate_chain_stage(payload: Any) -> list[str]:
    if not isinstance(payload, Mapping):
        return ["expected object"]
    errors = _missing_field_errors(payload, CHAIN_STAGE_REQUIRED_FIELDS)
    error = _non_empty_string_error(payload, "stage")
    if error:
        errors.append(error)
    if "rating" in payload and (
        not isinstance(payload["rating"], str)
        or payload["rating"] not in CHAIN_STAGE_RATINGS
    ):
        errors.append("rating: value is not in the published schema enum")
    error = _type_error(payload, "evidence_refs", list)
    if error:
        errors.append(error)
    errors.extend(_array_item_type_errors(payload, "evidence_refs", str))
    error = _type_error(payload, "rationale", str)
    if error:
        errors.append(error)
    return errors


def _validate_feature(payload: Any) -> list[str]:
    if not isinstance(payload, Mapping):
        return ["expected object"]
    errors = _missing_field_errors(payload, FEATURE_REQUIRED_FIELDS)
    for field in ("feature_id", "name"):
        error = _non_empty_string_error(payload, field)
        if error:
            errors.append(error)
    for field in (
        "state",
        "confidence",
        "current_behavior",
        "product_intent",
        "intent_delta",
    ):
        error = _type_error(payload, field, str)
        if error:
            errors.append(error)
    for field in ("roles", "surfaces", "chain_coverage", "evidence_refs", "coverage_refs"):
        error = _type_error(payload, field, list)
        if error:
            errors.append(error)
    for field in ("roles", "surfaces", "evidence_refs", "coverage_refs"):
        errors.extend(_array_item_type_errors(payload, field, str))
    error = _type_error(payload, "production_reachability", Mapping)
    if error:
        errors.append(error)
    chain_coverage = payload.get("chain_coverage")
    if isinstance(chain_coverage, list):
        for index, stage in enumerate(chain_coverage):
            errors.extend(_prefixed(_validate_chain_stage(stage), f"chain_coverage[{index}]"))
    return errors


def validate_session(payload: Mapping[str, Any]) -> list[str]:
    if not isinstance(payload, Mapping):
        return ["session: expected object"]
    errors = _missing_field_errors(payload, SESSION_REQUIRED_FIELDS)
    errors.extend(_unexpected_field_errors(payload, SESSION_REQUIRED_FIELDS))
    errors.extend(_version_errors(payload))
    for field in ("session_id", "created_at", "updated_at"):
        error = _non_empty_string_error(payload, field)
        if error:
            errors.append(error)
    if "snapshot_id" in payload and payload["snapshot_id"] is not None:
        error = _non_empty_string_error(payload, "snapshot_id")
        if error:
            errors.append(error)
    if "current_phase" in payload and payload["current_phase"] not in PHASES:
        errors.append("current_phase: expected a recognized phase")
    if "artifact_revision" in payload and (
        not isinstance(payload["artifact_revision"], int)
        or isinstance(payload["artifact_revision"], bool)
        or payload["artifact_revision"] < 0
    ):
        errors.append("artifact_revision: expected a non-negative integer")
    for field in ("focus_lock", "task_registry", "failure_registry", "artifact_registry"):
        error = _type_error(payload, field, Mapping)
        if error:
            errors.append(error)
    focus_lock = payload.get("focus_lock")
    if isinstance(focus_lock, Mapping):
        resolution = focus_lock.get("input_resolution")
        if resolution is not None and (
            not isinstance(resolution, Mapping)
            or any(resolution.get(field) not in {True, False} for field in INPUT_DECISION_FIELDS)
        ):
            errors.append("focus_lock.input_resolution: expected input-field booleans")
    for field in ("task_registry", "failure_registry", "artifact_registry"):
        registry = payload.get(field)
        if isinstance(registry, Mapping):
            for key, value in registry.items():
                if not isinstance(key, str) or not key:
                    errors.append(f"{field}: keys must be non-empty strings")
                if not isinstance(value, Mapping):
                    errors.append(f"{field}.{key}: expected object")
    session_id = payload.get("session_id")
    snapshot_id = payload.get("snapshot_id")
    tasks = payload.get("task_registry")
    if isinstance(tasks, Mapping):
        for key, task in tasks.items():
            if not isinstance(task, Mapping):
                continue
            if task.get("task_id") != key:
                errors.append(f"task_registry.{key}.task_id: does not match registry key")
            if task.get("session_id") not in {None, session_id}:
                errors.append(f"task_registry.{key}.session_id: does not match session")
            if snapshot_id is not None and task.get("snapshot_id") not in {None, snapshot_id}:
                errors.append(f"task_registry.{key}.snapshot_id: does not match session")
            if task.get("status") not in TASK_TRANSITIONS:
                errors.append(f"task_registry.{key}.status: unknown task status")
            dependencies = task.get("decision_dependencies")
            if not isinstance(dependencies, list) or not all(
                isinstance(item, str) for item in dependencies
            ):
                errors.append(f"task_registry.{key}.decision_dependencies: expected string array")
            permissions = task.get("permissions")
            if not isinstance(permissions, Mapping):
                errors.append(f"task_registry.{key}.permissions: expected object")
            else:
                for permission_id, permission in permissions.items():
                    if not isinstance(permission_id, str) or not permission_id:
                        errors.append(f"task_registry.{key}.permissions: invalid key")
                    if not isinstance(permission, Mapping):
                        errors.append(
                            f"task_registry.{key}.permissions.{permission_id}: expected object"
                        )
                        continue
                    if permission.get("permission_id") != permission_id:
                        errors.append(
                            f"task_registry.{key}.permissions.{permission_id}: id mismatch"
                        )
                    if permission.get("task_id") != key:
                        errors.append(
                            f"task_registry.{key}.permissions.{permission_id}: task mismatch"
                        )
                    if permission.get("status") not in {"REQUESTED", "RESOLVED"}:
                        errors.append(
                            f"task_registry.{key}.permissions.{permission_id}: invalid status"
                        )
                    decision_id = permission.get("decision_id")
                    if "decision_id" in permission and (
                        not isinstance(decision_id, str) or not decision_id
                    ):
                        errors.append(
                            f"task_registry.{key}.permissions.{permission_id}.decision_id: "
                            "expected non-empty string"
                        )
    artifacts = payload.get("artifact_registry")
    if isinstance(artifacts, Mapping):
        for key, artifact in artifacts.items():
            if not isinstance(artifact, Mapping):
                continue
            if artifact.get("artifact_id") != key:
                errors.append(f"artifact_registry.{key}.artifact_id: does not match registry key")
            for field in ("artifact_type", "status"):
                value = artifact.get(field)
                if not isinstance(value, str) or not value:
                    errors.append(f"artifact_registry.{key}.{field}: expected non-empty string")
            if artifact.get("session_id") != session_id:
                errors.append(f"artifact_registry.{key}.session_id: does not match session")
            if "snapshot_id" not in artifact or (
                snapshot_id is not None and artifact.get("snapshot_id") != snapshot_id
            ):
                errors.append(f"artifact_registry.{key}.snapshot_id: does not match session")
            artifact_revision = artifact.get("artifact_revision")
            if (
                not isinstance(artifact_revision, int)
                or isinstance(artifact_revision, bool)
                or artifact_revision < 0
            ):
                errors.append(
                    f"artifact_registry.{key}.artifact_revision: expected non-negative integer"
                )
            for dependency_field in (
                "decision_dependencies",
                "task_dependencies",
                "role_dependencies",
            ):
                dependencies = artifact.get(dependency_field)
                if dependencies is not None and (
                    not isinstance(dependencies, list)
                    or not all(isinstance(item, str) for item in dependencies)
                ):
                    errors.append(
                        f"artifact_registry.{key}.{dependency_field}: expected string array"
                    )
    failures = payload.get("failure_registry")
    if isinstance(failures, Mapping):
        for key, failure in failures.items():
            if isinstance(failure, Mapping) and failure.get("failure_id") != key:
                errors.append(f"failure_registry.{key}.failure_id: does not match registry key")
    for field in ("decisions", "degradations", "invalidations"):
        error = _type_error(payload, field, list)
        if error:
            errors.append(error)
        errors.extend(_array_item_type_errors(payload, field, Mapping))
    if "pending_question" in payload and payload["pending_question"] is not None and not isinstance(
        payload["pending_question"], Mapping
    ):
        errors.append("pending_question: expected object or null")
    pending = payload.get("pending_question")
    if isinstance(pending, Mapping):
        for field in ("question_id", "decision_key", "prompt"):
            value = pending.get(field)
            if not isinstance(value, str) or not value:
                errors.append(f"pending_question.{field}: expected non-empty string")
    decisions = payload.get("decisions")
    if isinstance(decisions, list):
        decision_ids: set[str] = set()
        valid_keys: set[str] = set()
        for index, decision in enumerate(decisions):
            if not isinstance(decision, Mapping):
                continue
            prefix = f"decisions[{index}]"
            for field in ("decision_id", "decision_key", "question", "confirmed_at"):
                value = decision.get(field)
                if not isinstance(value, str) or not value:
                    errors.append(f"{prefix}.{field}: expected non-empty string")
            if "original_answer" not in decision or "conclusion" not in decision:
                errors.append(f"{prefix}: missing answer or conclusion")
            revision = decision.get("revision")
            if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
                errors.append(f"{prefix}.revision: expected positive integer")
            if not isinstance(decision.get("valid"), bool):
                errors.append(f"{prefix}.valid: expected boolean")
            affected_phases = decision.get("affected_phases")
            if not isinstance(affected_phases, list) or not all(
                phase in PHASES for phase in affected_phases
            ):
                errors.append(f"{prefix}.affected_phases: expected known phase array")
            dependencies = decision.get("decision_dependencies")
            if not isinstance(dependencies, list) or not all(
                isinstance(item, str) and item for item in dependencies
            ):
                errors.append(f"{prefix}.decision_dependencies: expected string array")
            focus_field = decision.get("focus_field")
            if focus_field is not None and focus_field not in FOCUS_FIELDS:
                errors.append(f"{prefix}.focus_field: unknown focus field")
            decision_id = decision.get("decision_id")
            if isinstance(decision_id, str):
                if decision_id in decision_ids:
                    errors.append(f"{prefix}.decision_id: duplicate")
                decision_ids.add(decision_id)
            if decision.get("valid") is True and isinstance(decision.get("decision_key"), str):
                decision_key = str(decision["decision_key"])
                if decision_key in valid_keys:
                    errors.append(f"{prefix}.decision_key: multiple valid revisions")
                valid_keys.add(decision_key)
                if focus_field in INPUT_DECISION_FIELDS and isinstance(focus_lock, Mapping):
                    resolution = focus_lock.get("input_resolution")
                    if focus_lock.get(focus_field) != decision.get("conclusion"):
                        errors.append(f"{prefix}.conclusion: does not match focus lock")
                    if not isinstance(resolution, Mapping) or resolution.get(focus_field) is not True:
                        errors.append(f"{prefix}: valid input decision is not resolved")
    if isinstance(pending, Mapping) and pending.get("decision_key") in valid_keys:
        errors.append("pending_question: valid decision must not be asked again")
    invalidations = payload.get("invalidations")
    if isinstance(invalidations, list):
        for index, invalidation in enumerate(invalidations):
            if not isinstance(invalidation, Mapping):
                continue
            prefix = f"invalidations[{index}]"
            for field in ("invalidation_id", "recorded_at"):
                value = invalidation.get(field)
                if not isinstance(value, str) or not value:
                    errors.append(f"{prefix}.{field}: expected non-empty string")
            if not isinstance(invalidation.get("cause"), Mapping):
                errors.append(f"{prefix}.cause: expected object")
            for field in ("artifact_ids", "task_ids"):
                value = invalidation.get(field)
                if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                    errors.append(f"{prefix}.{field}: expected string array")
    return errors


def validate_packet(payload: Mapping[str, Any], session: Mapping[str, Any]) -> list[str]:
    if not isinstance(payload, Mapping):
        return ["packet: expected object"]
    errors = _missing_field_errors(payload, PACKET_REQUIRED_FIELDS)
    errors.extend(_version_errors(payload))
    for field in (
        "task_summary",
        "investigation_question",
        "conclusion",
        "suggested_state",
        "suggested_confidence",
    ):
        error = _type_error(payload, field, str)
        if error:
            errors.append(error)
    for field in ("packet_id", "session_id", "snapshot_id", "task_id"):
        error = _non_empty_string_error(payload, field)
        if error:
            errors.append(error)
    for field in (
        "starting_evidence_refs",
        "new_evidence_refs",
        "processed_investigation_items",
        "roles",
        "candidate_functions",
        "isolated_capabilities",
        "referrals",
        "permission_requests",
        "boundary_observations",
        "excluded_hypotheses",
        "remaining_unknowns",
    ):
        error = _type_error(payload, field, list)
        if error:
            errors.append(error)
    error = _type_error(payload, "coverage", Mapping)
    if error:
        errors.append(error)
    for field in ("starting_evidence_refs", "new_evidence_refs"):
        references = payload.get(field)
        if isinstance(references, list):
            for index, reference in enumerate(references):
                errors.extend(
                    _prefixed(_validate_evidence_reference(reference), f"{field}[{index}]")
                )
    for field in ("session_id", "snapshot_id"):
        if field in payload and field in session and payload[field] != session[field]:
            errors.append(f"{field}: does not match session")
    return errors


def validate_graph(payload: Mapping[str, Any], session: Mapping[str, Any]) -> list[str]:
    if not isinstance(payload, Mapping):
        return ["graph: expected object"]
    errors = _missing_field_errors(payload, GRAPH_REQUIRED_FIELDS)
    errors.extend(_unexpected_field_errors(payload, GRAPH_REQUIRED_FIELDS))
    errors.extend(_version_errors(payload))
    metadata = payload.get("metadata")
    if isinstance(metadata, Mapping):
        errors.extend(
            f"metadata.{error}" for error in _missing_field_errors(metadata, GRAPH_METADATA_REQUIRED_FIELDS)
        )
        for field in ("session_id", "snapshot_id"):
            error = _non_empty_string_error(metadata, field)
            if error:
                errors.append(f"metadata.{error}")
            if field in metadata and field in session and metadata[field] != session[field]:
                errors.append(f"metadata.{field}: does not match session")
        if "artifact_revision" in metadata and (
            not isinstance(metadata["artifact_revision"], int)
            or isinstance(metadata["artifact_revision"], bool)
            or metadata["artifact_revision"] < 0
        ):
            errors.append("metadata.artifact_revision: expected a non-negative integer")
        for field in ("created_at", "updated_at"):
            error = _non_empty_string_error(metadata, field)
            if error:
                errors.append(f"metadata.{error}")
    elif "metadata" in payload:
        errors.append("metadata: expected object")
    for field in (
        "roles",
        "surfaces",
        "current_features",
        "non_current_functions",
        "isolated_evidence",
        "canonical_evidence",
        "investigation_items",
        "accepted_packets",
        "human_review_requests",
    ):
        error = _type_error(payload, field, list)
        if error:
            errors.append(error)
    for field in (
        "roles",
        "surfaces",
        "isolated_evidence",
        "investigation_items",
        "human_review_requests",
    ):
        errors.extend(_array_item_type_errors(payload, field, Mapping))
    for field in ("current_features", "non_current_functions"):
        features = payload.get(field)
        if isinstance(features, list):
            for index, feature in enumerate(features):
                errors.extend(_prefixed(_validate_feature(feature), f"{field}[{index}]"))
    references = payload.get("canonical_evidence")
    if isinstance(references, list):
        for index, reference in enumerate(references):
            errors.extend(
                _prefixed(_validate_evidence_reference(reference), f"canonical_evidence[{index}]")
            )
    packets = payload.get("accepted_packets")
    if isinstance(packets, list):
        for index, packet in enumerate(packets):
            errors.extend(_prefixed(validate_packet(packet, session), f"accepted_packets[{index}]"))
    error = _type_error(payload, "coverage", Mapping)
    if error:
        errors.append(error)
    return errors


def _preflight_json_arguments(args: argparse.Namespace) -> None:
    for name in ("request", "snapshot", "event", "cause", "packet", "graph"):
        value = getattr(args, name, None)
        if value is not None:
            load_json(value)


def _run_self_test() -> None:
    scripts_root = Path(__file__).resolve().parent
    session_schema = load_json(scripts_root / "session.schema.json")
    graph_schema = load_json(scripts_root / "feature_graph.schema.json")
    if session_schema.get("properties", {}).get("schema_version", {}).get("const") != SCHEMA_VERSION:
        raise ContractError("session schema version does not match runtime")
    if session_schema.get("properties", {}).get("protocol_version", {}).get("const") != PROTOCOL_VERSION:
        raise ContractError("session protocol version does not match runtime")
    if set(session_schema.get("required", ())) != set(SESSION_REQUIRED_FIELDS):
        raise ContractError("session schema required fields do not match runtime")
    if not {
        "decision",
        "pending_question",
        "task",
        "permission",
        "artifact",
        "failure",
        "invalidation",
    }.issubset(session_schema.get("$defs", {})):
        raise ContractError("session schema nested definitions are incomplete")
    session_definitions = session_schema["$defs"]
    if "permissions" not in session_definitions["task"].get("required", ()):
        raise ContractError("session task permissions acceptance domain does not match runtime")
    if (
        session_definitions["permission"]
        .get("properties", {})
        .get("decision_id", {})
        .get("type")
        != "string"
    ):
        raise ContractError("session permission decision acceptance domain does not match runtime")
    if (
        session_definitions["decision"]
        .get("properties", {})
        .get("affected_phases", {})
        .get("items", {})
        .get("enum")
        != list(PHASES)
    ):
        raise ContractError("session phase acceptance domain does not match runtime")
    if graph_schema.get("properties", {}).get("schema_version", {}).get("const") != SCHEMA_VERSION:
        raise ContractError("graph schema version does not match runtime")
    if graph_schema.get("properties", {}).get("protocol_version", {}).get("const") != PROTOCOL_VERSION:
        raise ContractError("graph protocol version does not match runtime")
    if set(graph_schema.get("required", ())) != set(GRAPH_REQUIRED_FIELDS):
        raise ContractError("graph schema required fields do not match runtime")
    if set(graph_schema.get("$defs", {})) != {
        "investigation_packet",
        "chain_stage",
        "evidence_reference",
        "feature",
    }:
        raise ContractError("graph schema definitions are incomplete")
    with tempfile.TemporaryDirectory(prefix="feature-map-self-test-") as temporary_directory:
        temporary_root = Path(temporary_directory)
        target = temporary_root / "atomic.json"
        atomic_write_json(target, {"status": "PASS"})
        if load_json(target) != {"status": "PASS"}:
            raise ContractError("atomic JSON self-test failed")
        project = temporary_root / "project"
        session = temporary_root / "session"
        output = temporary_root / "output"
        project.mkdir()
        session.mkdir()
        output.mkdir()
        (project / "source.txt").write_text("stable\n", encoding="utf-8")
        addresses = normalize_addresses(
            {
                "source_kind": "local",
                "project_source": str(project),
                "analysis_root": str(project),
                "session_root": str(session),
                "output_target": str(output),
                "evidence_base": str(project),
            }
        )
        if not addresses["output_path"].endswith(".md"):
            raise ContractError("address self-test failed")
        if classify_git_command(["git", "diff", "--output=unsafe", "HEAD"]) != "forbidden":
            raise ContractError("Git allowlist self-test failed")
        if scan_manifest(project, [])["file_count"] != 1:
            raise ContractError("manifest self-test failed")
        bootstrap_root = temporary_root / "bootstrap-session"
        bootstrap = init_session(
            {
                "source_kind": "local",
                "project_source": str(project),
                "output_path": str(temporary_root / "feature-map.md"),
                "output_language": "English",
                "requested_ref": None,
            },
            bootstrap_root,
        )
        invalid_nested = dict(bootstrap)
        invalid_nested["pending_question"] = {
            "question_id": "missing-prompt",
            "decision_key": "output_path",
        }
        if not validate_session(invalid_nested):
            raise ContractError("nested session validator self-test failed")
        invalid_task_permissions = dict(bootstrap)
        invalid_task_permissions["task_registry"] = {
            "task-1": {
                "task_id": "task-1",
                "status": "PLANNED",
                "decision_dependencies": [],
            }
        }
        invalid_permission_decision = dict(bootstrap)
        invalid_permission_decision["task_registry"] = {
            "task-1": {
                "task_id": "task-1",
                "status": "PLANNED",
                "decision_dependencies": [],
                "permissions": {
                    "permission-1": {
                        "permission_id": "permission-1",
                        "task_id": "task-1",
                        "status": "RESOLVED",
                        "decision_id": 1,
                    }
                },
            }
        }
        invalid_decision_phase = dict(bootstrap)
        invalid_decision_phase["decisions"] = [
            {
                "decision_id": "decision-1",
                "decision_key": "scope",
                "question": "Which scope?",
                "original_answer": "all",
                "conclusion": "all",
                "affected_phases": ["NOT_A_PHASE"],
                "decision_dependencies": [],
                "revision": 1,
                "valid": True,
                "confirmed_at": _utc_now(),
                "supersedes_decision_id": None,
            }
        ]
        if not all(
            validate_session(payload)
            for payload in (
                invalid_task_permissions,
                invalid_permission_decision,
                invalid_decision_phase,
            )
        ):
            raise ContractError("nested session acceptance-domain self-test failed")


def _validate_internal_output(path: Path, addresses: Mapping[str, Any]) -> None:
    required = {"session_root", "analysis_root", "output_path"}
    if not required.issubset(addresses):
        raise PrerequisiteError("artifact output requires established snapshot addresses")
    output = path.resolve()
    session_root = Path(str(addresses["session_root"])).resolve()
    analysis_root = Path(str(addresses["analysis_root"])).resolve()
    final_output = Path(str(addresses["output_path"])).resolve()
    if output.parent != session_root:
        raise ContractError("artifact output must be a direct child of session_root")
    if output == final_output or output == analysis_root or _is_within(output, analysis_root):
        raise ContractError("artifact output overlaps analyzed or final output")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    raw_argv = list(argv) if argv is not None else sys.argv[1:]
    command_hint = raw_argv[0] if raw_argv and not raw_argv[0].startswith("-") else "unknown"
    try:
        args = parser.parse_args(argv)
        if args.command == "self-test":
            _run_self_test()
            print(json.dumps({"command": "self-test", "status": "PASS"}, sort_keys=True))
            return SUCCESS
        _preflight_json_arguments(args)
        if args.command == "doctor":
            result = doctor_request(load_json(args.request))
            print(
                json.dumps(
                    {"command": "doctor", "status": "PASS", "result": result},
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "snapshot":
            request_payload = load_json(args.request)
            addresses = normalize_addresses(request_payload)
            _validate_internal_output(args.output, addresses)
            snapshot_payload = create_snapshot(request_payload)
            atomic_write_json(args.output, snapshot_payload)
            print(
                json.dumps(
                    {
                        "command": "snapshot",
                        "output": str(args.output.resolve()),
                        "snapshot_id": snapshot_payload["snapshot_id"],
                        "status": "PASS",
                    },
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "inventory":
            snapshot_payload = load_json(args.snapshot)
            _validate_internal_output(args.output, snapshot_payload)
            inventory_payload = build_inventory(args.analysis_root, snapshot_payload)
            atomic_write_json(args.output, inventory_payload)
            print(
                json.dumps(
                    {
                        "command": "inventory",
                        "output": str(args.output.resolve()),
                        "snapshot_id": inventory_payload["snapshot_id"],
                        "status": "PASS",
                    },
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "session-init":
            request_payload = load_json(args.request)
            _bootstrap_addresses(request_payload, args.session_root)
            with session_lock(args.session_root, create=True):
                session_payload = init_session(request_payload, args.session_root)
            print(
                json.dumps(
                    {"command": args.command, "status": "PASS", "result": session_payload},
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "session-status":
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
            print(
                json.dumps(
                    {"command": args.command, "status": "PASS", "result": session_payload},
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "session-next":
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
                action = next_action(session_payload)
                if action.get("kind") == "ASK_QUESTION":
                    question = {key: value for key, value in action.items() if key != "kind"}
                    record_event(
                        session_payload,
                        {"kind": "question-opened", "question": question},
                    )
                    append_checkpoint(args.session_root, session_payload)
                    save_session(args.session_root, session_payload)
                    action = next_action(session_payload)
            print(
                json.dumps(
                    {"command": args.command, "status": "PASS", "result": action},
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "session-record":
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
                record_event(session_payload, load_json(args.event))
                append_checkpoint(args.session_root, session_payload)
                save_session(args.session_root, session_payload)
            print(
                json.dumps(
                    {"command": args.command, "status": "PASS", "result": session_payload},
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "session-checkpoint":
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
                append_checkpoint(args.session_root, session_payload)
            print(
                json.dumps(
                    {
                        "command": args.command,
                        "status": "PASS",
                        "artifact_revision": session_payload["artifact_revision"],
                    },
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "session-transition":
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
                transition_errors = allowed_transition(session_payload, args.to)
                if transition_errors:
                    raise PrerequisiteError("; ".join(transition_errors))
                session_payload["current_phase"] = args.to
                _touch_session(session_payload)
                append_checkpoint(args.session_root, session_payload)
                save_session(args.session_root, session_payload)
            print(
                json.dumps(
                    {"command": args.command, "status": "PASS", "result": session_payload},
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "session-resume":
            with session_lock(args.session_root):
                session_payload = resume_session(args.session_root, load_json(args.snapshot))
            print(
                json.dumps(
                    {"command": args.command, "status": "PASS", "result": session_payload},
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "session-invalidate":
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
                affected = invalidate_dependents(session_payload, load_json(args.cause))
                _touch_session(session_payload)
                append_checkpoint(args.session_root, session_payload)
                save_session(args.session_root, session_payload)
            print(
                json.dumps(
                    {
                        "command": args.command,
                        "status": "PASS",
                        "affected_artifacts": affected,
                        "result": session_payload,
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                )
            )
            return SUCCESS
        print(
            json.dumps(
                {"command": args.command, "status": "BLOCKED_PREREQUISITE"},
                sort_keys=True,
            )
        )
        print(
            f"blocked prerequisite: command {args.command!r} is registered but not implemented in this phase",
            file=sys.stderr,
        )
        return BLOCKED_PREREQUISITE
    except PrerequisiteError as exc:
        command = getattr(locals().get("args"), "command", "unknown")
        print(
            json.dumps(
                {"command": command, "status": "BLOCKED_PREREQUISITE"},
                sort_keys=True,
            )
        )
        print(f"blocked prerequisite: {exc}", file=sys.stderr)
        return BLOCKED_PREREQUISITE
    except SnapshotDriftError as exc:
        command = getattr(locals().get("args"), "command", "unknown")
        print(
            json.dumps(
                {"command": command, "status": "SNAPSHOT_DRIFT"},
                sort_keys=True,
            )
        )
        print(f"snapshot drift: {exc}", file=sys.stderr)
        return SNAPSHOT_DRIFT
    except ContractError as exc:
        print(
            json.dumps(
                {"command": command_hint, "status": "INVALID_INPUT"},
                sort_keys=True,
            )
        )
        print(f"error: {exc}", file=sys.stderr)
        return INVALID_INPUT
    except (TypeError, ValueError, KeyError) as exc:
        print(
            json.dumps(
                {"command": command_hint, "status": "INVALID_INPUT"},
                sort_keys=True,
            )
        )
        print(f"error: invalid nested contract: {exc}", file=sys.stderr)
        return INVALID_INPUT


if __name__ == "__main__":
    raise SystemExit(main())
