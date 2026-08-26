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
SESSION_CLEANUP_OWNER_FILE = ".feature-map-session-owner.json"
OBSERVED_COMMAND_RULE = (
    "Keep commands_observed empty unless the Subagent actually executed a safe static-read "
    "command; never copy an example or placeholder argv into the packet."
)
GRAPH_WRITE_RULE = (
    "Use a direct file-edit or patch operation for feature-graph.json. Do not construct a large "
    "JSON document through shell-generated scripts, heredocs, or command interpolation."
)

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
ARTIFACT_DEPENDENCY_FIELDS = (
    "decision_dependencies",
    "task_dependencies",
    "role_dependencies",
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
    "PLANNED": {"READY"},
    "READY": {"RUNNING", "REFERRED"},
    "RUNNING": {"SUBMITTED", "WAITING_PERMISSION", "REFERRED"},
    "WAITING_PERMISSION": {"RUNNING", "BLOCKED"},
    "SUBMITTED": {"ACCEPTED", "CORRECTION_REQUESTED"},
    "CORRECTION_REQUESTED": {"SUBMITTED"},
    "REFERRED": {"ACCEPTED", "BLOCKED"},
    "ACCEPTED": set(),
    "BLOCKED": set(),
}
TASK_EVENT_TRANSITIONS = {
    "PLANNED": {"READY"},
    "READY": {"RUNNING", "REFERRED"},
    "RUNNING": {"SUBMITTED", "REFERRED"},
    "REFERRED": {"ACCEPTED", "BLOCKED"},
}

TASK_REQUIRED_FIELDS = (
    "task_id",
    "session_id",
    "snapshot_id",
    "protocol_version",
    "status",
    "task_type",
    "assigned_subagent_id",
    "creation_reason",
    "priority",
    "independence_group",
    "blinded_from_task_ids",
    "business_domain",
    "business_objects",
    "target_roles",
    "assigned_investigation_item_ids",
    "processed_investigation_item_ids",
    "invalidated_investigation_item_ids",
    "assigned_product_surfaces",
    "relevant_states_entities",
    "channels",
    "neighboring_domain_interfaces",
    "explicit_exclusions",
    "primary_scope",
    "authorized_lookup_scope",
    "prohibited_scope",
    "permissions",
    "decision_dependencies",
    "correction_count",
    "invalidated",
)
TASK_ARRAY_FIELDS = (
    "blinded_from_task_ids",
    "business_objects",
    "target_roles",
    "assigned_investigation_item_ids",
    "processed_investigation_item_ids",
    "invalidated_investigation_item_ids",
    "assigned_product_surfaces",
    "relevant_states_entities",
    "channels",
    "neighboring_domain_interfaces",
    "explicit_exclusions",
    "primary_scope",
    "authorized_lookup_scope",
    "prohibited_scope",
    "decision_dependencies",
)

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
    "primary_scope",
    "authorized_lookup_scope",
    "prohibited_scope",
    "permissions",
    "commands_observed",
    "forbidden_action_declarations",
    "independence_group",
    "blinded_from_task_ids",
    "artifact_revision",
    "subagent_id",
    "discovered_surface_ids",
    "discovery_evidence_refs",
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
    "material",
    "evidence_refs",
    "rationale",
)

CHAIN_STAGE_RATINGS = {
    "SUPPORTED",
    "MISSING",
    "NOT_APPLICABLE",
    "UNKNOWN",
}

CHAIN_STAGES = (
    "entry",
    "role-and-permission",
    "trigger-and-preconditions",
    "business-rules",
    "data-and-state-changes",
    "external-side-effects",
    "success-failure-and-boundary-results",
    "test-or-contract-evidence",
)

FEATURE_STATES = {
    "Implemented",
    "Partially implemented",
    "Declared",
    "Planned",
    "Disabled or deprecated",
    "Uncertain or conflicting",
}
CONFIDENCE_LEVELS = {"High", "Medium", "Low"}
HIGH_IMPACT_RISK_CATEGORIES = {
    "authorization-and-tenant-isolation",
    "money-or-billing",
    "irreversible-data-operations",
    "security-and-privacy",
    "critical-approval",
    "major-external-state-transitions",
}
SURFACE_TERMINALS = {
    "CURRENT_FEATURE",
    "NON_CURRENT_FUNCTION",
    "ISOLATED_EVIDENCE",
    "EXCLUDED",
    "BLOCKED",
    "NOT_PRODUCT",
    "UNRESOLVED",
}
BLOCKED_REASON_CATEGORIES = {
    "PERMISSION_DENIED",
    "UNREADABLE_OR_CORRUPT_CONTENT",
    "MISSING_DEPENDENCY_OR_GENERATED_CONTENT",
    "MISSING_SUBMODULE_OR_LFS_DATA",
    "UNAUTHORIZED_EXECUTION",
    "UNAVAILABLE_EXTERNAL_SOURCE",
}
FORBIDDEN_SUBAGENT_ACTIONS = {
    "build",
    "test",
    "start-service",
    "install-dependency",
    "project-script",
    "direct-user-contact",
}
COMMAND_KINDS = {"static-read", "filesystem-observation", "git-local-read"}
INVESTIGATION_TERMINALS = {
    "MAPPED",
    "TECHNICAL_ONLY",
    "DEPRECATED",
    "EXCLUDED",
    "BLOCKED",
    "UNRESOLVED",
}
PRIMARY_CONTAINERS = {"CURRENT_FEATURE", "NON_CURRENT_FUNCTION", "ISOLATED_EVIDENCE"}
REACHABILITY_CHECKS = {
    "production_callers",
    "registration",
    "exports",
    "supported_builds",
    "configuration",
    "dynamic_loading",
    "external_surfaces",
}
ISOLATED_ARTIFACT_TYPES = {
    "TEST_ONLY",
    "UNREACHABLE_CODE",
    "UNREGISTERED_ASSET",
    "TECHNICAL_ARTIFACT",
    "DOCUMENT_ONLY",
}
ISOLATED_OUTCOMES = {"TECHNICAL_ONLY", "DEAD_CODE", "EXCLUDED", "UNRESOLVED"}

FEATURE_REQUIRED_FIELDS = (
    "feature_id",
    "name",
    "feature_type",
    "domain",
    "roles",
    "system_actor",
    "product_goal",
    "business_object",
    "observable_result",
    "surfaces",
    "state",
    "confidence",
    "current_behavior",
    "product_intent",
    "intent_delta",
    "production_reachability",
    "dead_code_assessment",
    "chain_coverage",
    "availability_conditions",
    "paths",
    "interactions",
    "data_state_effects",
    "external_side_effects",
    "evidence_groups",
    "evidence_refs",
    "contrary_evidence_refs",
    "coverage_refs",
    "unknowns",
    "material_conflicts",
    "high_impact_assessment",
)

MARKDOWN_SECTION_TITLES = (
    "Document identity",
    "Project snapshot",
    "Scope and boundaries",
    "Method and evidence rules",
    "State and confidence legend",
    "Product overview",
    "Role and permission map",
    "Product-surface map",
    "Feature overview",
    "Detailed feature map",
    "Cross-cutting product functions",
    "Non-functional product characteristics",
    "Non-current functions and isolated evidence",
    "Investigation and validation record",
    "Coverage report",
    "Evidence index",
)

SENSITIVE_MARKDOWN_PATTERNS = (
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", re.IGNORECASE),
    re.compile(
        r"\b(?:ghp_[A-Za-z0-9_-]{20,}|github_pat_[A-Za-z0-9_-]{20,}|glpat-[A-Za-z0-9_-]{20,})\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]{20,}\b", re.IGNORECASE),
    re.compile(r"\b(?:password|passwd|api[_-]?key|secret|token)\s*[:=]\s*[^\s|]{8,}", re.IGNORECASE),
)
PLACEHOLDER_MARKDOWN_PATTERNS = (
    re.compile(r"(?<![A-Za-z0-9])(?:TODO|TBD|FIXME|XXX)(?![A-Za-z0-9])", re.IGNORECASE),
    re.compile(r"\{\{[^{}]+\}\}"),
    re.compile(r"<(?:(?:insert|placeholder|fill)[^>]*)>", re.IGNORECASE),
    re.compile(r"\?\?\?"),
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


def _canonical_digest(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _packet_correction_fields(errors: Sequence[str]) -> list[str]:
    """Extract the top-level packet fields named by deterministic validation errors."""
    fields: set[str] = set()
    allowed = set(PACKET_REQUIRED_FIELDS)
    for error in errors:
        if not isinstance(error, str):
            continue
        match = re.match(r"^([a-z][a-z0-9_]*)(?:\.|\[|:)", error)
        if match and match.group(1) in allowed:
            fields.add(match.group(1))
            continue
        for field in allowed:
            if re.search(rf"(?<![a-z0-9_]){re.escape(field)}(?![a-z0-9_])", error):
                fields.add(field)
    return sorted(fields)


def _packet_correction_scope_errors(
    original: Mapping[str, Any], corrected: Mapping[str, Any], allowed_fields: Sequence[str]
) -> list[str]:
    allowed = {field for field in allowed_fields if field in PACKET_REQUIRED_FIELDS}
    changed = sorted(
        key
        for key in set(original) | set(corrected)
        if key not in allowed and original.get(key) != corrected.get(key)
    )
    return [
        f"{field}: changed outside correction scope; only {sorted(allowed)} may change"
        for field in changed
    ]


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
    validate_graph_parser.add_argument("--repair-mechanics", action="store_true")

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
        text = path.read_text(encoding="utf-8-sig")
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


def _artifact_lineage_errors(
    artifact: Mapping[str, Any],
    session: Mapping[str, Any],
    *,
    prefix: str = "artifact",
    expected_artifact_revision: int | None = None,
    expected_producing_phase: str | None = None,
) -> list[str]:
    """Validate the complete lineage shared by every session artifact."""
    if not isinstance(artifact, Mapping):
        return [f"{prefix}: expected object"]
    errors: list[str] = []
    for field in ("artifact_id", "artifact_type", "status", "session_id"):
        value = artifact.get(field)
        if not isinstance(value, str) or not value:
            errors.append(f"{prefix}.{field}: expected non-empty string")
    if artifact.get("session_id") != session.get("session_id"):
        errors.append(f"{prefix}.session_id: does not match session")

    snapshot_id = artifact.get("snapshot_id")
    if "snapshot_id" not in artifact or (
        snapshot_id is not None and (not isinstance(snapshot_id, str) or not snapshot_id)
    ):
        errors.append(f"{prefix}.snapshot_id: expected non-empty string or null")
    else:
        session_snapshot = session.get("snapshot_id")
        if session_snapshot is not None and snapshot_id != session_snapshot:
            errors.append(f"{prefix}.snapshot_id: does not match session")
        elif session_snapshot is None and artifact.get("artifact_type") != "snapshot":
            errors.append(f"{prefix}.snapshot_id: bootstrap allows only snapshot artifacts")

    schema_version = artifact.get("schema_version")
    if (
        not isinstance(schema_version, int)
        or isinstance(schema_version, bool)
        or schema_version != SCHEMA_VERSION
    ):
        errors.append(f"{prefix}.schema_version: expected {SCHEMA_VERSION}")

    producing_phase = artifact.get("producing_phase")
    if producing_phase not in PHASES:
        errors.append(f"{prefix}.producing_phase: expected a recognized phase")
    elif (
        expected_producing_phase is not None
        and producing_phase != expected_producing_phase
    ):
        errors.append(
            f"{prefix}.producing_phase: expected current phase {expected_producing_phase}"
        )

    artifact_revision = artifact.get("artifact_revision")
    if (
        not isinstance(artifact_revision, int)
        or isinstance(artifact_revision, bool)
        or artifact_revision < 0
    ):
        errors.append(f"{prefix}.artifact_revision: expected non-negative integer")
    elif (
        expected_artifact_revision is not None
        and artifact_revision != expected_artifact_revision
    ):
        errors.append(
            f"{prefix}.artifact_revision: expected {expected_artifact_revision}"
        )

    revision = artifact.get("revision")
    if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
        errors.append(f"{prefix}.revision: expected positive integer")

    for field in ARTIFACT_DEPENDENCY_FIELDS:
        value = artifact.get(field)
        if not isinstance(value, list) or not all(
            isinstance(item, str) and item for item in value
        ):
            errors.append(f"{prefix}.{field}: expected non-empty-string array")
    return errors


def _new_artifact_record(
    session: Mapping[str, Any],
    *,
    artifact_id: str,
    artifact_type: str,
    status: str,
    artifact_revision: int,
    details: Mapping[str, Any] | None = None,
    decision_dependencies: Sequence[str] = (),
    task_dependencies: Sequence[str] = (),
    role_dependencies: Sequence[str] = (),
    revision: int = 1,
) -> dict[str, Any]:
    """Create one artifact through the canonical runtime lineage contract."""
    record = _copy_json_object(details or {}, "artifact details")
    record.update(
        {
            "artifact_id": artifact_id,
            "artifact_type": artifact_type,
            "status": status,
            "session_id": session.get("session_id"),
            "snapshot_id": session.get("snapshot_id"),
            "schema_version": SCHEMA_VERSION,
            "producing_phase": session.get("current_phase"),
            "decision_dependencies": list(decision_dependencies),
            "task_dependencies": list(task_dependencies),
            "role_dependencies": list(role_dependencies),
            "artifact_revision": artifact_revision,
            "revision": revision,
        }
    )
    errors = _artifact_lineage_errors(
        record,
        session,
        expected_artifact_revision=artifact_revision,
        expected_producing_phase=str(session.get("current_phase")),
    )
    if errors:
        raise ContractError("invalid artifact lineage: " + "; ".join(errors))
    return record


def _next_artifact_id(session: Mapping[str, Any], base_id: str) -> str:
    """Return a stable first-cycle ID and a fresh ID after invalidation/re-entry."""
    registry = session.get("artifact_registry")
    if not isinstance(registry, Mapping) or base_id not in registry:
        return base_id
    revision = int(session.get("artifact_revision", 0)) + 1
    candidate = f"{base_id}-r{revision}"
    suffix = 2
    while candidate in registry:
        candidate = f"{base_id}-r{revision}-{suffix}"
        suffix += 1
    return candidate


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
            question = {
                "question_id": f"question-{field.replace('_', '-')}",
                "decision_key": field,
                "prompt": prompt,
                "focus_field": field,
            }
            if field == "output_path":
                recommendation = focus_lock.get("output_recommendation")
                if isinstance(recommendation, str) and recommendation:
                    question["recommended_output_path"] = recommendation
                    question["prompt"] = f"{prompt} Recommended: {recommendation}"
            return question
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


def _valid_decision_by_id(
    session: Mapping[str, Any], decision_id: Any
) -> Mapping[str, Any] | None:
    decisions = session.get("decisions", [])
    if not isinstance(decisions, list) or not isinstance(decision_id, str):
        return None
    for decision in reversed(decisions):
        if (
            isinstance(decision, Mapping)
            and decision.get("decision_id") == decision_id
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
        if _artifact_lineage_errors(
            artifact, session, prefix=f"artifact_registry.{artifact_id}"
        ):
            continue
        if artifact.get("status") == "INVALIDATED":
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
    existing_entries = {path.name for path in root.iterdir()}
    if existing_entries.difference({".session.lock"}):
        raise ContractError("session root must be newly created or empty before ownership registration")
    language = request.get("output_language")
    if language is not None and (not isinstance(language, str) or not language.strip()):
        raise ContractError("output_language must be a non-empty string or null")
    requested_ref = request.get("requested_ref")
    if requested_ref is not None and (not isinstance(requested_ref, str) or not requested_ref):
        raise ContractError("requested_ref must be a non-empty string or null")

    persistent_value = request.get("persistent_working_directory")
    persistent_directory: Path | None = None
    if persistent_value is not None:
        persistent_directory = _absolute_path(
            persistent_value, "persistent_working_directory"
        )
        if not persistent_directory.is_dir():
            raise ContractError("persistent_working_directory must be an existing directory")
        if (
            persistent_directory == root
            or _is_within(persistent_directory, root)
            or _is_within(root, persistent_directory)
        ):
            raise ContractError("persistent_working_directory and session_root must be disjoint")
        if analysis_root is not None and source_kind == "git" and (
            persistent_directory == analysis_root
            or _is_within(persistent_directory, analysis_root)
            or _is_within(analysis_root, persistent_directory)
        ):
            raise ContractError(
                "persistent_working_directory and temporary analysis_root must be disjoint"
            )
    if source_kind == "local" and analysis_root is not None:
        output_recommendation = str((analysis_root / "feature-map.md").resolve())
    elif persistent_directory is not None:
        output_recommendation = str((persistent_directory / "feature-map.md").resolve())
    else:
        output_recommendation = "feature-map.md in the current persistent working directory outside temporary roots"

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
        "output_recommendation": output_recommendation,
        "persistent_working_directory": (
            str(persistent_directory) if persistent_directory is not None else None
        ),
        "evidence_base": (
            str(addresses["evidence_base"]) if addresses["evidence_base"] is not None else None
        ),
        "output_language": language,
        "confirmed_scope": request.get("confirmed_scope", []),
        "explicit_non_goals": request.get("explicit_non_goals", []),
        "permission_boundaries": request.get("permission_boundaries", {}),
        "remote_access_check": (
            _copy_json_object(request["remote_access_check"], "remote_access_check")
            if source_kind == "git" and isinstance(request.get("remote_access_check"), Mapping)
            else None
        ),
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
    owner_token = uuid.uuid4().hex
    remote_root = (
        Path(str(analysis_root)).resolve()
        if source_kind == "git" and analysis_root is not None
        else None
    )
    ownership = {
        "schema_version": SCHEMA_VERSION,
        "session_id": session["session_id"],
        "session_root": str(root),
        "remote_root": str(remote_root) if remote_root is not None else None,
        "remote_identity": None,
        "owner_token": owner_token,
        "created_at": created_at,
    }
    if remote_root is not None:
        git_directory = remote_root / ".git"
        if not git_directory.is_dir():
            raise ContractError("temporary remote cleanup ownership requires a Git clone directory")
        ownership["remote_identity"] = _remote_cleanup_identity(remote_root)
    atomic_write_json(root / SESSION_CLEANUP_OWNER_FILE, ownership)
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
        expected_revision = int(session.get("artifact_revision", -1)) + 1
        lineage_errors = _artifact_lineage_errors(
            artifact,
            session,
            expected_artifact_revision=expected_revision,
            expected_producing_phase=str(session.get("current_phase")),
        )
        if lineage_errors:
            raise ContractError("invalid artifact lineage: " + "; ".join(lineage_errors))
        if session_snapshot is None and artifact_snapshot is not None:
            if artifact.get("artifact_type") != "snapshot":
                raise SnapshotDriftError("cannot bind session from a non-snapshot artifact")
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
        task_errors = _validate_task_contract(
            task, session.get("session_id"), session.get("snapshot_id")
        )
        if task_errors:
            raise ContractError("invalid task: " + "; ".join(task_errors))
        registry[task_id] = task

    elif kind == "task-transitioned":
        task_id = _required_string(event, "task_id", "event")
        target = _required_string(event, "to", "event")
        registry = session.get("task_registry")
        task = registry.get(task_id) if isinstance(registry, Mapping) else None
        if not isinstance(task, MutableMapping):
            raise ContractError(f"unknown task_id: {task_id}")
        if task.get("invalidated") is True:
            raise PrerequisiteError("an invalidated task cannot transition; repartition with a new task_id")
        current = task.get("status")
        if target not in TASK_EVENT_TRANSITIONS.get(str(current), set()):
            raise PrerequisiteError(f"illegal task transition: {current} -> {target}")
        task["status"] = target
        task["updated_at"] = _utc_now()

    elif kind == "permission-requested":
        permission = _copy_json_object(event.get("permission", {}), "permission")
        permission_id = _required_string(permission, "permission_id", "permission")
        task_id = _required_string(permission, "task_id", "permission")
        for field in (
            "expected_decision_type",
            "action",
            "target",
            "purpose",
            "expected_data",
            "risk",
            "requested_permission",
            "evidence_dependency",
        ):
            _required_string(permission, field, "permission")
        if permission["expected_decision_type"] not in {"PERMISSION", "EXTERNAL_ACCESS"}:
            raise ContractError(
                "permission.expected_decision_type must be PERMISSION or EXTERNAL_ACCESS"
            )
        permission["scope"] = _string_array(permission.get("scope"), "permission.scope")
        if not permission["scope"]:
            raise ContractError("permission.scope must not be empty")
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
        if owner.get("status") != "WAITING_PERMISSION":
            raise PrerequisiteError("permission resolution requires a WAITING_PERMISSION task")
        decision_id = _required_string(event, "decision_id", "event")
        decision = _valid_decision_by_id(session, decision_id)
        expected_decision_type = found.get("expected_decision_type")
        if (
            not isinstance(decision, Mapping)
            or decision.get("decision_type") != expected_decision_type
            or expected_decision_type not in {"PERMISSION", "EXTERNAL_ACCESS"}
        ):
            raise ContractError(
                "permission resolution requires the requested typed authorization decision"
            )
        for field in ("task_id", "action", "target", "scope"):
            if decision.get(field) != found.get(field):
                raise ContractError(f"permission decision {field} does not match the request")
        if decision.get("outcome") != outcome or decision.get("conclusion") != outcome:
            raise ContractError("permission decision outcome does not match the resolution")
        found.update(
            {
                "status": "RESOLVED",
                "outcome": outcome,
                "decision_id": decision_id,
                "granted_scope": event.get("granted_scope") if outcome == "APPROVED" else None,
                "resolved_at": _utc_now(),
            }
        )
        owner["status"] = "RUNNING" if outcome == "APPROVED" else "BLOCKED"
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
        registry[review_id] = _new_artifact_record(
            session,
            artifact_id=review_id,
            artifact_type="human_review",
            status="PENDING",
            artifact_revision=int(session.get("artifact_revision", -1)) + 1,
            details=review,
        )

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
    elif target == "GOVERNANCE":
        if not session.get("snapshot_id"):
            errors.append("an established snapshot is required")
        if not _artifact_matches(session, "snapshot", status="STABLE"):
            errors.append("a stable recorded snapshot artifact is required")
    elif target == "INITIAL_RECONNAISSANCE" and not _artifact_matches(
        session, "inventory", status="VALID"
    ):
        errors.append("a valid deterministic inventory is required")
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
        research_complete = _artifact_matches(session, "deep_research", status="COMPLETE")
        if not research_complete:
            errors.append("completed deep research artifact is required")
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
                if (
                    required
                    and task.get("invalidated") is not True
                    and task.get("status") not in ({"ACCEPTED", "BLOCKED"} if research_complete else {"ACCEPTED"})
                ):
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


def _reconnaissance_task(session: Mapping[str, Any]) -> Mapping[str, Any] | None:
    tasks = session.get("task_registry")
    if not isinstance(tasks, Mapping):
        return None
    for task in tasks.values():
        if (
            isinstance(task, Mapping)
            and task.get("task_type") == "reconnaissance"
            and task.get("invalidated") is not True
        ):
            return task
    return None


def _accepted_reconnaissance_tasks(session: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    tasks = session.get("task_registry")
    if not isinstance(tasks, Mapping):
        return []
    return [
        task
        for task_id, task in sorted(tasks.items())
        if isinstance(task, Mapping)
        and task.get("task_type") in {"reconnaissance", "omission-remediation"}
        and task.get("status") == "ACCEPTED"
        and task.get("invalidated") is not True
    ]


def _omission_remediation_context(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any] | None:
    """Recover the latest omission finding set without relying on conversation memory."""
    invalidations = session.get("invalidations")
    cause: Mapping[str, Any] | None = None
    if isinstance(invalidations, list):
        for invalidation in reversed(invalidations):
            candidate = invalidation.get("cause") if isinstance(invalidation, Mapping) else None
            if isinstance(candidate, Mapping) and candidate.get("kind") == "omission-audit-gaps":
                cause = candidate
                break
    if cause is None:
        return None
    embedded = cause.get("remediation")
    if isinstance(embedded, Mapping):
        return _copy_json_object(embedded, "omission remediation")
    if session_root is None:
        return None
    comparison, _ = _load_omission_audit_record(session_root, "omission-audit-comparison.json")
    blind, _ = _load_omission_audit_record(session_root, "omission-audit-blind.json")
    if (
        not isinstance(comparison, Mapping)
        or not isinstance(blind, Mapping)
        or comparison.get("outcome") != "GAPS_FOUND"
        or comparison.get("session_id") != session.get("session_id")
        or comparison.get("snapshot_id") != session.get("snapshot_id")
        or blind.get("session_id") != session.get("session_id")
        or blind.get("snapshot_id") != session.get("snapshot_id")
    ):
        return None
    findings = comparison.get("findings")
    if not isinstance(findings, list) or not findings or not all(
        isinstance(item, Mapping) for item in findings
    ):
        return None
    evidence_paths = sorted(
        {
            str(item["path"])
            for item in blind.get("evidence_refs", [])
            if isinstance(item, Mapping)
            and isinstance(item.get("path"), str)
            and item.get("path")
            and not _path_in_scopes(str(item["path"]), [".agents/skills/snap-feature-map"])
        }
    )
    comparison_digest = _canonical_digest(comparison)
    return {
        "remediation_id": f"remediation-{comparison_digest[:12]}",
        "comparison_digest": comparison_digest,
        "blind_digest": _canonical_digest(blind),
        "finding_ids": sorted(str(item["finding_id"]) for item in findings),
        "candidate_ids": sorted(
            {
                str(candidate_id)
                for item in findings
                for candidate_id in item.get("candidate_ids", [])
                if isinstance(candidate_id, str) and candidate_id
            }
        ),
        "evidence_paths": evidence_paths,
        "findings": _copy_json_object({"items": findings}, "omission findings")["items"],
    }


def _omission_remediation_task_event(
    session: Mapping[str, Any], context: Mapping[str, Any]
) -> dict[str, Any]:
    remediation_id = _required_string(context, "remediation_id", "omission remediation")
    finding_ids = sorted(_string_array(context.get("finding_ids", []), "remediation.finding_ids"))
    evidence_paths = sorted(_string_array(context.get("evidence_paths", []), "remediation.evidence_paths"))
    candidate_ids = sorted(_string_array(context.get("candidate_ids", []), "remediation.candidate_ids"))
    findings = context.get("findings")
    if not isinstance(findings, list) or not findings or not all(isinstance(item, Mapping) for item in findings):
        raise ContractError("omission remediation requires finding objects")
    summaries = [str(item.get("summary")) for item in findings if isinstance(item.get("summary"), str)]
    task_id = f"omission-{_safe_identity_segment(remediation_id)}"
    return {
        "kind": "task-created",
        "task": {
            "task_id": task_id,
            "session_id": session.get("session_id"),
            "snapshot_id": session.get("snapshot_id"),
            "protocol_version": PROTOCOL_VERSION,
            "status": "PLANNED",
            "task_type": "omission-remediation",
            "assigned_subagent_id": f"subagent-{task_id}",
            "creation_reason": (
                "Resolve only the independently audited omission findings; do not repeat the whole-project reconnaissance."
            ),
            "investigation_question": (
                "Trace and classify every listed omission against reachable code and lower-priority declarations: "
                + " | ".join(summaries)
            ),
            "priority": "HIGH",
            "independence_group": remediation_id,
            "blinded_from_task_ids": [],
            "business_domain": "omission-remediation",
            "business_objects": [],
            "target_roles": [],
            "assigned_investigation_item_ids": finding_ids,
            "processed_investigation_item_ids": [],
            "invalidated_investigation_item_ids": [],
            "assigned_product_surfaces": [],
            "remediation_candidate_ids": candidate_ids,
            "remediation_findings": _copy_json_object({"items": findings}, "omission findings")["items"],
            "comparison_digest": context.get("comparison_digest"),
            "blind_digest": context.get("blind_digest"),
            "relevant_states_entities": candidate_ids,
            "channels": [],
            "neighboring_domain_interfaces": [],
            "explicit_exclusions": ["unrelated project-wide rediscovery"],
            "primary_scope": evidence_paths,
            "authorized_lookup_scope": [],
            "prohibited_scope": [".agents/skills/snap-feature-map"],
            "permissions": {},
            "decision_dependencies": [],
            "correction_count": 0,
            "invalidated": False,
        },
    }


def _reconnaissance_task_event(session: Mapping[str, Any]) -> dict[str, Any]:
    session_id = str(session.get("session_id", ""))
    snapshot_id = str(session.get("snapshot_id", ""))
    if not session_id or not snapshot_id:
        raise PrerequisiteError("reconnaissance task requires a bound session and snapshot")
    task_id = "initial-reconnaissance"
    return {
        "kind": "task-created",
        "task": {
            "task_id": task_id,
            "session_id": session_id,
            "snapshot_id": snapshot_id,
            "protocol_version": PROTOCOL_VERSION,
            "status": "PLANNED",
            "task_type": "reconnaissance",
            "assigned_subagent_id": "subagent-initial-reconnaissance",
            "creation_reason": "One broad and deep reconnaissance must precede semantic fanout.",
            "priority": "HIGH",
            "independence_group": "initial-reconnaissance",
            "blinded_from_task_ids": [],
            "business_domain": "project-wide-reconnaissance",
            "business_objects": [],
            "target_roles": [],
            "assigned_investigation_item_ids": [],
            "processed_investigation_item_ids": [],
            "invalidated_investigation_item_ids": [],
            "assigned_product_surfaces": [],
            "relevant_states_entities": [],
            "channels": ["web", "api", "cli", "sdk", "plugin", "job", "event", "notification"],
            "neighboring_domain_interfaces": [],
            "explicit_exclusions": ["dependencies", "build-products", "generated-files", "large-binaries"],
            "primary_scope": [
                "README.md",
                "fixture-manifest.json",
                "src",
                "apps",
                "packages",
                "config",
                "contracts",
                "docs",
                "tests",
            ],
            "authorized_lookup_scope": [],
            "prohibited_scope": [".agents/skills/snap-feature-map"],
            "permissions": {},
            "decision_dependencies": [],
            "correction_count": 0,
            "invalidated": False,
        },
    }


def _reconnaissance_packet_template(
    session: Mapping[str, Any], task: Mapping[str, Any]
) -> dict[str, Any]:
    """Return the complete packet shape while leaving semantic findings to the Subagent."""
    permission_bindings: list[dict[str, Any]] = []
    permissions = task.get("permissions")
    if isinstance(permissions, Mapping):
        for permission in permissions.values():
            if not isinstance(permission, Mapping):
                continue
            if permission.get("status") != "RESOLVED" or permission.get("outcome") != "APPROVED":
                continue
            permission_bindings.append(
                {
                    "permission_id": permission.get("permission_id"),
                    "decision_id": permission.get("decision_id"),
                    "outcome": "APPROVED",
                    "action": permission.get("action"),
                    "target": permission.get("target"),
                    "scope": list(permission.get("scope", [])),
                }
            )
    task_id = str(task.get("task_id", ""))
    return {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "packet_id": f"packet-{task_id}",
        "session_id": session.get("session_id"),
        "snapshot_id": session.get("snapshot_id"),
        "task_id": task_id,
        "task_summary": task.get("creation_reason"),
        "investigation_question": task.get(
            "investigation_question",
            "What product roles, surfaces, domains, reachable functions, code-document deltas, "
            "and material follow-up investigations are present in the assigned project scope?",
        ),
        "starting_evidence_refs": [],
        "new_evidence_refs": [],
        "processed_investigation_items": list(
            task.get("assigned_investigation_item_ids", [])
        ),
        "roles": [],
        "candidate_functions": [],
        "isolated_capabilities": [],
        "referrals": [],
        "permission_requests": [],
        "boundary_observations": [],
        "excluded_hypotheses": [],
        "conclusion": None,
        "remaining_unknowns": [],
        "coverage": {
            "assigned_scope": list(task.get("primary_scope", [])),
            "scanned_scope": [],
            "unreadable_scope": [],
        },
        "suggested_state": "Uncertain or conflicting",
        "suggested_confidence": "Low",
        "primary_scope": list(task.get("primary_scope", [])),
        "authorized_lookup_scope": list(task.get("authorized_lookup_scope", [])),
        "prohibited_scope": list(task.get("prohibited_scope", [])),
        "permissions": permission_bindings,
        "commands_observed": [],
        "forbidden_action_declarations": {
            "build": False,
            "test": False,
            "start_service": False,
            "install_dependency": False,
            "project_script": False,
            "direct_user_contact": False,
        },
        "independence_group": task.get("independence_group"),
        "blinded_from_task_ids": list(task.get("blinded_from_task_ids", [])),
        "artifact_revision": int(session.get("artifact_revision", -1)) + 1,
        "subagent_id": task.get("assigned_subagent_id"),
        "discovered_surface_ids": [],
        "discovery_evidence_refs": [],
    }


def _reconnaissance_packet_item_templates(
    session: Mapping[str, Any], task: Mapping[str, Any]
) -> dict[str, Any]:
    """Return exact nested shapes that an investigator may repeat in packet arrays."""
    evidence_id = "replace-with-packet-evidence-id"
    function_id = "replace-with-stable-function-id"
    surface_id = "replace-with-granular-surface-id"
    return {
        "evidence_reference": {
            "evidence_id": "replace-with-stable-evidence-id",
            "snapshot_id": session.get("snapshot_id"),
            "path": "replace-with-normalized-relative-path",
            "symbol": None,
            "line_start": None,
            "line_end": None,
            "evidence_type": "replace-with-evidence-type",
        },
        "referral": {
            "referral_id": "replace-with-stable-referral-id",
            "classification": "PENDING_MAIN",
            "question": "replace-with-bounded-main-agent-question",
            "evidence_refs": [],
        },
        "boundary_observation": {
            "referral_id": "replace-with-existing-referral-id",
            "observation": "replace-with-evidence-backed-observation",
            "evidence_refs": [],
        },
        "role": {
            "role_id": "replace-with-stable-role-id",
            "capabilities": [function_id],
            "evidence_refs": [evidence_id],
        },
        "candidate_function": {
            "function_id": function_id,
            "name": "replace-with-product-function-name",
            "domain": "replace-with-semantic-domain",
            "surface_ids": [surface_id],
            "roles": [],
            "state": "replace-with-evidence-backed-state-suggestion",
            "production_reachability": "UNKNOWN",
            "evidence_refs": [evidence_id],
        },
        "isolated_capability": {
            "capability": "replace-with-observed-technical-capability",
            "state": "replace-with-evidence-backed-isolation-state",
            "evidence_refs": [evidence_id],
        },
        "surface_rule": {
            "surface_id": surface_id,
            "rule": (
                "Use one stable surface ID for one observable product entry or trigger. "
                "Do not reuse a channel-wide ID across multiple candidate functions."
            ),
        },
    }


def _product_model_action(session: Mapping[str, Any]) -> dict[str, Any]:
    tasks = _accepted_reconnaissance_tasks(session)
    if not tasks:
        raise PrerequisiteError("product model requires accepted reconnaissance")
    task = next((item for item in tasks if item.get("task_type") == "reconnaissance"), tasks[0])
    packet_paths = [f"packets/{task_item.get('task_id')}.json" for task_item in tasks]
    model = {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "session_id": session.get("session_id"),
        "snapshot_id": session.get("snapshot_id"),
        "product_boundary": None,
        "roles": [],
        "domains": [],
        "surface_candidates": [],
        "capability_candidates": [],
        "referrals": [],
        "unresolved_questions": [],
        "fanout_recommendation": None,
    }
    artifact = _new_artifact_record(
        session,
        artifact_id=_next_artifact_id(session, "product-model"),
        artifact_type="product_model",
        status="ACCEPTED",
        artifact_revision=int(session.get("artifact_revision", -1)) + 1,
        task_dependencies=[str(task_item.get("task_id")) for task_item in tasks],
        details={
            "model_path": "product-model.json",
            "source_packet_id": task.get("accepted_packet_id"),
            "source_packet_digest": task.get("accepted_packet_digest"),
            "source_packets": [
                {
                    "task_id": task_item.get("task_id"),
                    "packet_id": task_item.get("accepted_packet_id"),
                    "packet_digest": task_item.get("accepted_packet_digest"),
                }
                for task_item in tasks
            ],
        },
    )
    return {
        "kind": "BUILD_PRODUCT_MODEL",
        "input_packet_path": f"packets/{task.get('task_id')}.json",
        "input_packet_paths": packet_paths,
        "output_path": "product-model.json",
        "product_model_template": model,
        "completion_rule": (
            "Build one global product model from every listed accepted reconnaissance packet. Preserve the original "
            "broad reconnaissance and integrate each bounded omission-remediation packet; do not replace global "
            "normalization with Subagent conclusions."
        ),
        "artifact_event_template": {"kind": "artifact-recorded", "artifact": artifact},
    }


def _investigation_task_template(session: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "task_id": "replace-with-stable-task-id",
        "session_id": session.get("session_id"),
        "snapshot_id": session.get("snapshot_id"),
        "protocol_version": PROTOCOL_VERSION,
        "status": "PLANNED",
        "task_type": "domain",
        "assigned_subagent_id": "replace-with-subagent-id",
        "creation_reason": "replace-with-evidence-backed-reason",
        "priority": "MEDIUM",
        "independence_group": "replace-with-independence-group",
        "blinded_from_task_ids": [],
        "business_domain": "replace-with-semantic-domain",
        "business_objects": [],
        "target_roles": [],
        "assigned_investigation_item_ids": [],
        "processed_investigation_item_ids": [],
        "invalidated_investigation_item_ids": [],
        "assigned_product_surfaces": [],
        "relevant_states_entities": [],
        "channels": [],
        "neighboring_domain_interfaces": [],
        "explicit_exclusions": [],
        "primary_scope": [],
        "authorized_lookup_scope": [],
        "prohibited_scope": [".agents/skills/snap-feature-map"],
        "permissions": {},
        "decision_dependencies": [],
        "correction_count": 0,
        "invalidated": False,
    }


def _investigation_plan_action(session: Mapping[str, Any]) -> dict[str, Any]:
    tasks = _accepted_reconnaissance_tasks(session)
    task = next((item for item in tasks if item.get("task_type") == "reconnaissance"), None)
    source_packets = [
        {
            "task_id": item.get("task_id"),
            "packet_id": item.get("accepted_packet_id"),
            "packet_digest": item.get("accepted_packet_digest"),
        }
        for item in tasks
    ]
    return {
        "kind": "PLAN_INVESTIGATIONS",
        "product_model_path": "product-model.json",
        "reconnaissance_packet_path": (
            f"packets/{task.get('task_id')}.json" if isinstance(task, Mapping) else None
        ),
        "reconnaissance_packet_paths": [
            f"packets/{item.get('task_id')}.json" for item in tasks
        ],
        "output_path": "investigation-plan.json",
        "plan_template": {
            "schema_version": SCHEMA_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "session_id": session.get("session_id"),
            "snapshot_id": session.get("snapshot_id"),
            "source_packet_id": task.get("accepted_packet_id") if isinstance(task, Mapping) else None,
            "source_packet_digest": task.get("accepted_packet_digest") if isinstance(task, Mapping) else None,
            "source_packets": source_packets,
            "fanout_decision": None,
            "rationale": None,
            "tasks": [],
        },
        "task_item_template": _investigation_task_template(session),
    }


def _load_investigation_plan(
    session: Mapping[str, Any], session_root: Path | None
) -> tuple[dict[str, Any] | None, list[str]]:
    if session_root is None:
        return None, ["session_root is required to inspect investigation-plan.json"]
    path = Path(session_root).resolve() / "investigation-plan.json"
    if not path.is_file():
        return None, ["investigation-plan.json is missing"]
    try:
        plan = load_json(path)
    except ContractError as exc:
        return None, [str(exc)]
    errors: list[str] = []
    expected = {
        "schema_version", "protocol_version", "session_id", "snapshot_id",
        "source_packet_id", "source_packet_digest", "source_packets",
        "fanout_decision", "rationale", "tasks",
    }
    if set(plan) != expected:
        errors.append("investigation plan fields do not match the executable template")
    if plan.get("schema_version") != SCHEMA_VERSION or plan.get("protocol_version") != PROTOCOL_VERSION:
        errors.append("investigation plan version mismatch")
    if plan.get("session_id") != session.get("session_id") or plan.get("snapshot_id") != session.get("snapshot_id"):
        errors.append("investigation plan identity mismatch")
    expected_sources = _investigation_plan_action(session)["plan_template"]["source_packets"]
    if plan.get("source_packets") != expected_sources:
        errors.append("investigation plan source packet set is stale")
    if plan.get("fanout_decision") not in {"RECONNAISSANCE_ONLY", "DOMAIN_TASKS"}:
        errors.append("fanout_decision must be RECONNAISSANCE_ONLY or DOMAIN_TASKS")
    if not isinstance(plan.get("rationale"), str) or not plan.get("rationale"):
        errors.append("investigation plan requires a non-empty rationale")
    tasks = plan.get("tasks")
    if not isinstance(tasks, list) or not all(isinstance(task, Mapping) for task in tasks):
        errors.append("investigation plan tasks must be object array")
    elif plan.get("fanout_decision") == "RECONNAISSANCE_ONLY" and tasks:
        errors.append("RECONNAISSANCE_ONLY plan must not contain domain tasks")
    elif plan.get("fanout_decision") == "DOMAIN_TASKS" and not tasks:
        errors.append("DOMAIN_TASKS plan requires at least one task")
    if isinstance(tasks, list):
        ids = [task.get("task_id") for task in tasks if isinstance(task, Mapping)]
        if not all(isinstance(task_id, str) and task_id for task_id in ids) or len(ids) != len(set(ids)):
            errors.append("investigation plan task IDs must be non-empty and unique")
        for index, task in enumerate(tasks):
            if isinstance(task, Mapping):
                errors.extend(_prefixed(
                    _validate_task_contract(task, session.get("session_id"), session.get("snapshot_id")),
                    f"tasks[{index}]",
                ))
    return (plan if not errors else None), errors


def _task_dispatch_entry(
    session: Mapping[str, Any], task: Mapping[str, Any], task_label: str
) -> dict[str, Any]:
    task_id = str(task.get("task_id"))
    return {
        "task_id": task_id,
        "packet_path": f"packets/{task_id}.json",
        "task": _copy_json_object(task, task_label),
        "packet_template": _reconnaissance_packet_template(session, task),
        "packet_item_templates": _reconnaissance_packet_item_templates(session, task),
        "submission_event_template": {
            "kind": "task-transitioned",
            "task_id": task_id,
            "to": "SUBMITTED",
        },
    }


def _planned_task_workflow_action(
    session: Mapping[str, Any],
    session_root: Path | None,
    planned_tasks: Sequence[Mapping[str, Any]],
    *,
    task_label: str,
    accepted_terminal_statuses: set[str],
    blocked_target: str,
) -> dict[str, Any] | None:
    """Advance a task set by global stage and expose one bounded semantic wave."""
    registry = session.get("task_registry")
    tasks = registry if isinstance(registry, Mapping) else {}
    ordered: list[Mapping[str, Any]] = []
    for planned in planned_tasks:
        task_id = str(planned.get("task_id"))
        task = tasks.get(task_id)
        if not isinstance(task, Mapping):
            continue
        ordered.append(task)

    for from_status, to_status in (("PLANNED", "READY"), ("READY", "RUNNING")):
        for task in ordered:
            if task.get("status") == from_status:
                task_id = str(task.get("task_id"))
                return {
                    "kind": "TRANSITION_TASK",
                    "event_template": {
                        "kind": "task-transitioned",
                        "task_id": task_id,
                        "to": to_status,
                    },
                }

    root = Path(session_root).resolve() if session_root is not None else None
    for task in ordered:
        task_id = str(task.get("task_id"))
        packet_path = f"packets/{task_id}.json"
        if task.get("status") == "RUNNING" and root is not None and (root / packet_path).is_file():
            return {
                "kind": "SUBMIT_EXISTING_PACKET",
                "task_id": task_id,
                "packet_path": packet_path,
                "event_template": {
                    "kind": "task-transitioned",
                    "task_id": task_id,
                    "to": "SUBMITTED",
                },
            }

    for task in ordered:
        if task.get("status") == "SUBMITTED":
            task_id = str(task.get("task_id"))
            return {
                "kind": "VALIDATE_PACKET",
                "task_id": task_id,
                "packet_path": f"packets/{task_id}.json",
            }
    for task in ordered:
        if task.get("status") == "CORRECTION_REQUESTED":
            task_id = str(task.get("task_id"))
            return {
                "kind": "CORRECT_AND_VALIDATE_PACKET",
                "task_id": task_id,
                "packet_path": f"packets/{task_id}.json",
                "task": _copy_json_object(task, task_label),
                "packet_template": _reconnaissance_packet_template(session, task),
                "packet_item_templates": _reconnaissance_packet_item_templates(session, task),
                "commands_observed_rule": OBSERVED_COMMAND_RULE,
                "validation_errors": list(task.get("last_packet_errors", [])),
                "correction_count": task.get("correction_count"),
                "correction_allowed_fields": list(task.get("correction_allowed_fields", [])),
                "rejected_packet_path": task.get("rejected_packet_path"),
                "preservation_rule": "Change only correction_allowed_fields; preserve every other rejected packet field exactly.",
            }

    running = [task for task in ordered if task.get("status") == "RUNNING"]
    if running:
        wave = [_task_dispatch_entry(session, task, task_label) for task in running]
        if len(wave) == 1:
            return {
                "kind": "DISPATCH_SUBAGENT_AND_SUBMIT",
                **wave[0],
                "commands_observed_rule": OBSERVED_COMMAND_RULE,
            }
        return {
            "kind": "DISPATCH_SUBAGENT_WAVE_AND_SUBMIT",
            "wave": wave,
            "commands_observed_rule": OBSERVED_COMMAND_RULE,
            "isolation_rule": (
                "Dispatch one Subagent per wave item. Give each Subagent only its own task, packet template, "
                "item templates, and authorized scope. Preserve blinded_from_task_ids and do not expose sibling packets."
            ),
            "completion_rule": (
                "Persist every packet and its exact submission_event_template in this one work cycle; "
                "do not partially submit a wave."
            ),
        }

    for task in ordered:
        status = str(task.get("status"))
        if status not in accepted_terminal_statuses:
            return {
                "kind": "BLOCKED",
                "target": blocked_target,
                "reasons": [f"task {task.get('task_id')} has unsupported terminal status {status}"],
            }
    return None


def _domain_investigation_action(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any]:
    if _artifact_matches(session, "investigation_plan", status="CLOSED"):
        return {"kind": "TRANSITION", "target": "NORMALIZATION"}
    plan, errors = _load_investigation_plan(session, session_root)
    if plan is None:
        return {
            **_investigation_plan_action(session),
            "kind": "REPAIR_INVESTIGATION_PLAN",
            "output_path": "investigation-plan.json",
            "validation_errors": errors,
        }
    registry = session.get("task_registry")
    tasks = registry if isinstance(registry, Mapping) else {}
    for planned in plan["tasks"]:
        task_id = str(planned["task_id"])
        task = tasks.get(task_id)
        if not isinstance(task, Mapping):
            return {
                "kind": "CREATE_PLANNED_INVESTIGATION_TASK",
                "event_template": {"kind": "task-created", "task": _copy_json_object(planned, "planned task")},
            }
    workflow = _planned_task_workflow_action(
        session,
        session_root,
        plan["tasks"],
        task_label="task",
        accepted_terminal_statuses={"ACCEPTED", "BLOCKED"},
        blocked_target="NORMALIZATION",
    )
    if workflow is not None:
        return workflow
    artifact = _new_artifact_record(
        session,
        artifact_id=_next_artifact_id(session, "investigation-plan-closed"),
        artifact_type="investigation_plan",
        status="CLOSED",
        artifact_revision=int(session.get("artifact_revision", -1)) + 1,
        task_dependencies=[str(task["task_id"]) for task in plan["tasks"]],
        details={
            "plan_path": "investigation-plan.json",
            "fanout_decision": plan["fanout_decision"],
            "rationale": plan["rationale"],
        },
    )
    return {
        "kind": "CLOSE_INVESTIGATION_PLAN",
        "event_template": {"kind": "artifact-recorded", "artifact": artifact},
    }


def _accepted_packets_for_graph(
    session: Mapping[str, Any], session_root: Path | None
) -> tuple[list[dict[str, Any]], list[str]]:
    """Load every accepted packet through its immutable task binding."""
    if session_root is None:
        return [], ["session_root is required to assemble accepted packets"]
    root = Path(session_root).resolve()
    registry = session.get("task_registry")
    tasks = registry if isinstance(registry, Mapping) else {}
    packets: list[dict[str, Any]] = []
    errors: list[str] = []
    for task_id in sorted(tasks):
        task = tasks[task_id]
        if (
            not isinstance(task, Mapping)
            or task.get("status") != "ACCEPTED"
            or task.get("invalidated") is True
        ):
            continue
        if not isinstance(task_id, str) or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", task_id) is None:
            errors.append(f"accepted task has unsafe packet path identity {task_id!r}")
            continue
        packet_path = root / "packets" / f"{task_id}.json"
        if not packet_path.is_file():
            errors.append(f"accepted task {task_id} packet is missing")
            continue
        try:
            packet = load_json(packet_path)
        except ContractError as exc:
            errors.append(f"accepted task {task_id} packet: {exc}")
            continue
        packet_errors = validate_packet(packet, session)
        if packet_errors:
            errors.extend(f"accepted task {task_id} packet: {error}" for error in packet_errors)
            continue
        if task.get("accepted_packet_id") != packet.get("packet_id"):
            errors.append(f"accepted task {task_id} packet_id binding mismatch")
        if task.get("accepted_packet_digest") != _canonical_digest(packet):
            errors.append(f"accepted task {task_id} packet digest binding mismatch")
        if task.get("accepted_packet_artifact_revision") != packet.get("artifact_revision"):
            errors.append(f"accepted task {task_id} packet artifact_revision binding mismatch")
        packets.append(_copy_json_object(packet, f"accepted packet {task_id}"))
    if not packets:
        errors.append("normalization requires at least one accepted investigation packet")
    return packets, errors


def _feature_graph_item_templates(session: Mapping[str, Any]) -> dict[str, Any]:
    evidence_id = "replace-with-canonical-evidence-id"
    feature_id = "replace-with-stable-feature-id"
    checks = {field: False for field in sorted(REACHABILITY_CHECKS)}
    return {
        "role": {
            "role_id": "replace-with-stable-role-id",
            "name": "replace-with-role-name",
            "actor_type": "human",
            "responsibilities": [],
            "goals": [],
            "permissions": [],
            "data_scope": "replace-with-data-scope",
            "accessible_domains": [],
            "common_features": [],
            "distinct_features": [],
            "evidence_refs": [],
            "placeholder": False,
            "investigation_status": "COMPLETE",
        },
        "surface": {
            "surface_id": "replace-with-authoritative-surface-id",
            "surface_type": "replace-with-surface-type",
            "name": "replace-with-surface-name",
            "terminal_classification": "CURRENT_FEATURE",
            "terminal_refs": [feature_id],
        },
        "feature": {
            "feature_id": feature_id,
            "name": "replace-with-product-feature-name",
            "feature_type": "replace-with-product-feature-type",
            "domain": "replace-with-semantic-domain",
            "roles": [],
            "system_actor": None,
            "product_goal": "replace-with-product-goal",
            "business_object": "replace-with-business-object",
            "observable_result": "replace-with-observable-result",
            "surfaces": [],
            "state": "Uncertain or conflicting",
            "confidence": "Low",
            "current_behavior": "replace-with-code-backed-current-behavior",
            "product_intent": "replace-with-lower-priority-declared-intent-or-empty",
            "intent_delta": "replace-with-code-versus-intent-delta",
            "production_reachability": {
                "status": "UNKNOWN",
                "evidence_refs": [],
                "dynamic": False,
            },
            "dead_code_assessment": None,
            "chain_coverage": [
                {
                    "stage": stage,
                    "rating": "UNKNOWN",
                    "material": True,
                    "evidence_refs": [],
                    "rationale": "replace-with-evidence-backed-stage-rationale",
                }
                for stage in CHAIN_STAGES
            ],
            "availability_conditions": [],
            "paths": [],
            "interactions": [],
            "data_state_effects": [],
            "external_side_effects": [],
            "evidence_groups": [],
            "evidence_refs": [],
            "contrary_evidence_refs": [],
            "coverage_refs": [],
            "unknowns": [],
            "material_conflicts": [],
            "high_impact_assessment": {
                "is_high_impact": False,
                "risk_categories": [],
                "second_investigation_required": False,
                "rationale": "No high-impact consequence is established by current evidence.",
            },
            "inputs": [],
            "dependencies": [],
            "non_functional_characteristics": [],
        },
        "isolated_evidence": {
            "item_id": "replace-with-stable-isolated-id",
            "artifact_type": "TECHNICAL_ARTIFACT",
            "discovered_behavior": "replace-with-observed-technical-behavior",
            "production_reachability_search": {
                "status": "UNKNOWN",
                "evidence_refs": [evidence_id],
                "checks": checks,
            },
            "dead_code_assessment": {"outcome": "UNKNOWN", "checks": checks},
            "missing_product_link": "replace-with-missing-product-link",
            "role_ids": [],
            "evidence_refs": [evidence_id],
            "investigation_outcome": "UNRESOLVED",
            "confidence": "Low",
            "terminal_classification": "UNRESOLVED",
        },
        "canonical_evidence": {
            "evidence_id": evidence_id,
            "snapshot_id": session.get("snapshot_id"),
            "path": "replace-with-normalized-relative-path",
            "symbol": None,
            "line_start": None,
            "line_end": None,
            "evidence_type": "replace-with-evidence-type",
            "claim_ids": [],
        },
        "investigation_item": {
            "item_id": "replace-with-assigned-investigation-item-id",
            "item_type": "replace-with-investigation-item-type",
            "owner_task_id": "replace-with-accepted-owner-task-id",
            "terminal_classification": "MAPPED",
            "primary_container": "CURRENT_FEATURE",
            "primary_id": feature_id,
        },
        "human_review_request": {
            "review_id": "replace-with-stable-review-id",
            "status": "PENDING",
            "blocking": False,
            "question": "replace-with-focused-review-question",
            "affected_claim_ids": [],
        },
        "availability_condition": {
            "dimension": "replace-with-availability-dimension",
            "condition": "replace-with-observable-condition",
            "supported": True,
            "evidence_refs": [evidence_id],
        },
        "interaction": {
            "interaction_id": "replace-with-stable-interaction-id",
            "observable_result": "replace-with-observable-result",
            "independent_claims": [],
            "evidence_refs": [evidence_id],
            "inherited_evidence_group_id": None,
        },
        "evidence_group": {
            "group_id": "replace-with-stable-evidence-group-id",
            "evidence_refs": [evidence_id],
            "claim_ids": [feature_id],
        },
        "material_conflict": {
            "conflict_id": "replace-with-stable-conflict-id",
            "comparable_claim": "replace-with-the-conflicting-comparable-claim",
            "material": True,
            "evidence_refs": [evidence_id],
        },
        "input": {
            "input_id": "replace-with-stable-input-id",
            "name": "replace-with-input-name",
            "source": "replace-with-input-source",
            "required": True,
            "evidence_refs": [evidence_id],
        },
        "dependency": {
            "dependency_id": "replace-with-stable-dependency-id",
            "name": "replace-with-dependency-name",
            "relationship": "replace-with-observed-relationship",
            "evidence_refs": [evidence_id],
        },
        "non_functional_characteristic": {
            "characteristic_id": "replace-with-stable-characteristic-id",
            "category": "replace-with-characteristic-category",
            "scope": "replace-with-characteristic-scope",
            "current_characteristic": "replace-with-code-backed-current-characteristic",
            "product_intent": "replace-with-declared-intent-or-empty-string",
            "intent_delta": "replace-with-current-versus-intent-delta",
            "metric_or_constraint": "replace-with-observed-metric-or-constraint",
            "validation": "replace-with-validation-evidence-summary",
            "state": "Uncertain or conflicting",
            "evidence_refs": [evidence_id],
            "unknowns": [],
        },
    }


def _feature_graph_enum_contract() -> dict[str, list[str]]:
    return {
        "feature_state": sorted(FEATURE_STATES),
        "confidence": sorted(CONFIDENCE_LEVELS),
        "production_reachability": ["REACHABLE", "UNREACHABLE", "UNKNOWN"],
        "dead_code_outcome": ["DEAD_CODE", "NOT_DEAD", "UNKNOWN"],
        "role_actor_type": ["human", "system"],
        "role_investigation_status": ["PENDING", "COMPLETE"],
        "surface_terminal": sorted(SURFACE_TERMINALS),
        "investigation_terminal": sorted(INVESTIGATION_TERMINALS),
        "primary_container": sorted(PRIMARY_CONTAINERS),
        "isolated_artifact_type": sorted(ISOLATED_ARTIFACT_TYPES),
        "isolated_outcome": sorted(ISOLATED_OUTCOMES),
        "high_impact_risk": sorted(HIGH_IMPACT_RISK_CATEGORIES),
        "chain_stage": list(CHAIN_STAGES),
        "chain_rating": sorted(CHAIN_STAGE_RATINGS),
    }


def _feature_graph_action(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any]:
    packets, errors = _accepted_packets_for_graph(session, session_root)
    if errors:
        return {"kind": "BLOCKED", "target": "NORMALIZATION", "reasons": errors}
    discovered_ids: list[str] = []
    source_refs: list[dict[str, Any]] = []
    for packet in packets:
        for surface_id in packet.get("discovered_surface_ids", []):
            if surface_id not in discovered_ids:
                discovered_ids.append(surface_id)
        source_refs.append(
            {
                "source_type": "ACCEPTED_PACKET",
                "source_id": packet.get("packet_id"),
                "session_id": packet.get("session_id"),
                "snapshot_id": packet.get("snapshot_id"),
                "artifact_revision": packet.get("artifact_revision"),
                "digest": _canonical_digest(packet),
                "evidence_refs": list(packet.get("discovery_evidence_refs", [])),
            }
        )
    canonical_evidence: list[dict[str, Any]] = []
    evidence_ids: set[str] = set()
    for packet in packets:
        for field in ("starting_evidence_refs", "new_evidence_refs"):
            for evidence in packet.get(field, []):
                if not isinstance(evidence, Mapping):
                    continue
                evidence_id = evidence.get("evidence_id")
                if not isinstance(evidence_id, str) or not evidence_id or evidence_id in evidence_ids:
                    continue
                evidence_ids.add(evidence_id)
                canonical_evidence.append(
                    {
                        "evidence_id": evidence_id,
                        "snapshot_id": evidence.get("snapshot_id"),
                        "path": evidence.get("path"),
                        "symbol": evidence.get("symbol"),
                        "line_start": evidence.get("line_start"),
                        "line_end": evidence.get("line_end"),
                        "evidence_type": evidence.get("evidence_type"),
                        "claim_ids": [],
                    }
                )
    now = _utc_now()
    graph = {
        "schema_version": SCHEMA_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "metadata": {
            "session_id": session.get("session_id"),
            "snapshot_id": session.get("snapshot_id"),
            "artifact_revision": int(session.get("artifact_revision", -1)) + 1,
            "created_at": now,
            "updated_at": now,
        },
        "roles": [],
        "surfaces": [],
        "current_features": [],
        "non_current_functions": [],
        "isolated_evidence": [],
        "canonical_evidence": canonical_evidence,
        "investigation_items": [],
        "accepted_packets": packets,
        "human_review_requests": [],
        "coverage": {
            "primary_container_counts": {"current": 0, "non_current": 0, "isolated": 0, "total": 0},
            "feature_count": 0,
            "evidence_count": 0,
            "surface_counts": {},
            "blocked_counts": {},
            "discovered_surface_ids": discovered_ids,
            "discovery_source_refs": source_refs,
        },
    }
    graph_path = (
        Path(session_root).resolve() / "feature-graph.json"
        if session_root is not None
        else None
    )
    templates = _feature_graph_item_templates(session)
    if graph_path is None or not graph_path.is_file():
        return {
        "kind": "INITIALIZE_FEATURE_GRAPH_DRAFT",
        "product_model_path": "product-model.json",
        "investigation_plan_path": "investigation-plan.json",
        "accepted_packet_paths": [f"packets/{packet['task_id']}.json" for packet in packets],
        "output_path": "feature-graph.json",
        "graph_draft": graph,
        "draft_policy": "MECHANICAL_STRUCTURE_NOT_PRODUCT_ADJUDICATION",
        "item_templates": templates,
        "enum_contract": _feature_graph_enum_contract(),
        "write_rule": GRAPH_WRITE_RULE,
        }
    try:
        current_graph = load_json(graph_path)
    except ContractError as exc:
        return {
            "kind": "BLOCKED",
            "target": "NORMALIZATION",
            "reasons": [f"feature-graph.json cannot be read: {exc}"],
        }
    current_bindings = {
        (item.get("packet_id"), _canonical_digest(item))
        for item in current_graph.get("accepted_packets", [])
        if isinstance(item, Mapping) and isinstance(item.get("packet_id"), str)
    }
    delta_packet = next(
        (
            packet
            for packet in packets
            if (packet.get("packet_id"), _canonical_digest(packet)) not in current_bindings
        ),
        None,
    )
    if delta_packet is not None:
        packet_id = str(delta_packet.get("packet_id"))
        return {
            "kind": "NORMALIZE_ACCEPTED_PACKET_DELTA",
            "graph_path": "feature-graph.json",
            "packet_path": f"packets/{delta_packet.get('task_id')}.json",
            "packet": _copy_json_object(delta_packet, f"accepted packet {packet_id}"),
            "expected_discovery_source_ref": next(
                (
                    _copy_json_object(source, "discovery source")
                    for source in source_refs
                    if source.get("source_id") == packet_id
                ),
                None,
            ),
            "item_templates": templates,
            "enum_contract": _feature_graph_enum_contract(),
            "normalization_rules": {
                "main_agent_owns_semantics": True,
                "preserve_existing_valid_semantics": True,
                "append_exact_immutable_packet": True,
                "canonicalize_new_evidence_once": True,
                "reconcile_existing_surfaces_and_features": True,
                "classify_every_new_surface_exactly_once": True,
                "reachable_non_dead_code_establishes_current_function": True,
                "documentation_cannot_override_code": True,
                "allow_placeholder_values": False,
            },
            "completion_rule": (
                "Merge exactly this newly accepted packet into the existing graph. Preserve valid existing surfaces "
                "and features, update them when the packet supplies omitted role, state, chain, interaction, policy, "
                "or evidence detail, and create terminals for every genuinely new authoritative surface. Append the "
                "exact packet and its bound discovery source, canonicalize its evidence once, and close all forward "
                "and reverse references. Do not process another packet in this action."
            ),
            "write_rule": GRAPH_WRITE_RULE,
        }
    present_surface_ids = {
        item.get("surface_id")
        for item in current_graph.get("surfaces", [])
        if isinstance(item, Mapping) and isinstance(item.get("surface_id"), str)
    }
    missing_surface_id = next(
        (surface_id for surface_id in discovered_ids if surface_id not in present_surface_ids),
        None,
    )
    if missing_surface_id is None:
        return {"kind": "TRANSITION", "target": "EVIDENCE_ADJUDICATION"}
    candidates = [
        _copy_json_object(candidate, "candidate function")
        for packet in packets
        for candidate in packet.get("candidate_functions", [])
        if isinstance(candidate, Mapping)
        and missing_surface_id in candidate.get("surface_ids", [])
    ]
    relevant_role_ids = {
        role_id
        for candidate in candidates
        for role_id in candidate.get("roles", [])
        if isinstance(role_id, str)
    }
    roles = [
        _copy_json_object(role, "packet role")
        for packet in packets
        for role in packet.get("roles", [])
        if isinstance(role, Mapping) and role.get("role_id") in relevant_role_ids
    ]
    relevant_evidence_ids = {
        evidence_id
        for candidate in candidates
        for evidence_id in candidate.get("evidence_refs", [])
        if isinstance(evidence_id, str)
    }
    evidence = [
        _copy_json_object(item, "canonical evidence")
        for item in canonical_evidence
        if item.get("evidence_id") in relevant_evidence_ids
    ]
    return {
        "kind": "NORMALIZE_FEATURE_SURFACE",
        "graph_path": "feature-graph.json",
        "surface_id": missing_surface_id,
        "surface_position": discovered_ids.index(missing_surface_id) + 1,
        "surface_count": len(discovered_ids),
        "candidate_functions": candidates,
        "role_context": roles,
        "evidence_context": evidence,
        "item_templates": {
            key: templates[key]
            for key in (
                "role",
                "surface",
                "feature",
                "isolated_evidence",
                "investigation_item",
                "human_review_request",
                "availability_condition",
                "interaction",
                "evidence_group",
                "material_conflict",
                "input",
                "dependency",
                "non_functional_characteristic",
            )
        },
        "enum_contract": _feature_graph_enum_contract(),
        "normalization_rules": {
            "main_agent_owns_semantics": True,
            "reuse_existing_feature_when_same_capability": True,
            "reachable_non_dead_code_establishes_current_function": True,
            "documentation_cannot_override_code": True,
            "classify_surface_exactly_once": True,
            "preserve_accepted_packets": True,
            "allow_placeholder_values": False,
        },
        "completion_rule": (
            "Normalize exactly this one authoritative surface in the current graph: create or update its "
            "canonical product capability, roles, evidence-backed details, terminal surface record, and any "
            "required investigation or isolated record. Reuse an existing feature for the same cross-channel "
            "capability. Do not author another surface in this action."
        ),
        "write_rule": GRAPH_WRITE_RULE,
    }


def _feature_graph_adjudication_action(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any]:
    if session_root is None:
        return {
            "kind": "BLOCKED",
            "target": "EVIDENCE_ADJUDICATION",
            "reasons": ["session_root is required to adjudicate feature-graph.json"],
        }
    graph_path = Path(session_root).resolve() / "feature-graph.json"
    if not graph_path.is_file():
        return {
            "kind": "BLOCKED",
            "target": "EVIDENCE_ADJUDICATION",
            "reasons": ["feature-graph.json is missing; return to normalization"],
        }
    try:
        graph = load_json(graph_path)
    except ContractError as exc:
        return {
            "kind": "CORRECT_FEATURE_GRAPH",
            "graph_path": "feature-graph.json",
            "validation_errors": [str(exc)],
            "item_templates": _feature_graph_item_templates(session),
            "enum_contract": _feature_graph_enum_contract(),
            "write_rule": GRAPH_WRITE_RULE,
            "completion_rule": (
                "Correct EVERY returned validation error in this action while preserving already valid "
                "semantic records, then run validate-graph and checkpoint before responding."
            ),
        }
    errors = validate_graph(graph, session)
    if errors:
        graph_probe = _copy_json_object(graph, "feature graph repair probe")
        session_probe = _copy_json_object(session, "session repair probe")
        mechanical_changes = repair_graph_mechanics(graph_probe, session_probe)
        if mechanical_changes:
            return {
                "kind": "REPAIR_GRAPH_MECHANICS",
                "graph_path": "feature-graph.json",
                "mechanical_changes": mechanical_changes,
                "command": [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "validate-graph",
                    "--session-root",
                    str(Path(session_root).resolve()),
                    "--graph",
                    str(graph_path),
                    "--repair-mechanics",
                ],
                "repair_boundary": (
                    "Only derive reverse evidence links, coverage counts, unambiguous feature-to-item "
                    "coverage references, and owner-task investigation assignments. Do not change product semantics."
                ),
            }
        return {
            "kind": "CORRECT_FEATURE_GRAPH",
            "graph_path": "feature-graph.json",
            "validation_errors": errors,
            "item_templates": _feature_graph_item_templates(session),
            "enum_contract": _feature_graph_enum_contract(),
            "write_rule": GRAPH_WRITE_RULE,
            "completion_rule": (
                "Correct EVERY returned validation error in this action while preserving already valid "
                "semantic records, then run validate-graph and checkpoint before responding."
            ),
        }
    digest = _canonical_digest(graph)
    artifacts = session.get("artifact_registry")
    if isinstance(artifacts, Mapping):
        for artifact in artifacts.values():
            if (
                isinstance(artifact, Mapping)
                and artifact.get("artifact_type") == "feature_graph"
                and artifact.get("status") == "VALID"
                and artifact.get("invalidated") is not True
                and artifact.get("artifact_revision") == session.get("artifact_revision")
                and artifact.get("graph_digest") == digest
            ):
                return {"kind": "TRANSITION", "target": "DEEP_RESEARCH"}
    task_dependencies = sorted(
        str(task_id)
        for task_id, task in (
            session.get("task_registry", {}).items()
            if isinstance(session.get("task_registry"), Mapping)
            else []
        )
        if isinstance(task, Mapping)
        and task.get("status") == "ACCEPTED"
        and task.get("invalidated") is not True
    )
    artifact = _new_artifact_record(
        session,
        artifact_id=_next_artifact_id(session, "feature-graph-valid"),
        artifact_type="feature_graph",
        status="VALID",
        artifact_revision=int(session.get("artifact_revision", -1)) + 1,
        task_dependencies=task_dependencies,
        role_dependencies=[
            str(role.get("role_id"))
            for role in graph.get("roles", [])
            if isinstance(role, Mapping) and isinstance(role.get("role_id"), str)
        ],
        details={
            "graph_path": "feature-graph.json",
            "graph_digest": digest,
            "feature_count": graph.get("coverage", {}).get("feature_count"),
            "evidence_count": graph.get("coverage", {}).get("evidence_count"),
        },
    )
    return {
        "kind": "RECORD_VALID_FEATURE_GRAPH",
        "graph_path": "feature-graph.json",
        "graph_digest": digest,
        "artifact_event_template": {"kind": "artifact-recorded", "artifact": artifact},
    }


def _load_feature_graph(session_root: Path | None) -> tuple[dict[str, Any] | None, list[str]]:
    if session_root is None:
        return None, ["session_root is required to load feature-graph.json"]
    path = Path(session_root).resolve() / "feature-graph.json"
    if not path.is_file():
        return None, ["feature-graph.json is missing"]
    try:
        return load_json(path), []
    except ContractError as exc:
        return None, [str(exc)]


def _safe_identity_segment(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return normalized or hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def _deep_research_requirements(graph: Mapping[str, Any]) -> list[dict[str, Any]]:
    requirements: list[dict[str, Any]] = []
    for container in ("current_features", "non_current_functions"):
        for feature in graph.get(container, []):
            if not isinstance(feature, Mapping):
                continue
            feature_id = feature.get("feature_id")
            if not isinstance(feature_id, str) or not feature_id:
                continue
            segment = _safe_identity_segment(feature_id)
            if feature.get("confidence") == "Low":
                task_id = f"research-low-confidence-{segment}"
                requirements.append(
                    {
                        "requirement_id": f"low-confidence:{feature_id}",
                        "category": "LOW_CONFIDENCE",
                        "affected_feature_ids": [feature_id],
                        "required_investigation_count": 1,
                        "risk_categories": [],
                        "rationale": f"Feature {feature_id} has Low confidence and requires focused deep research.",
                        "independence_group": f"research-{segment}",
                        "task_ids": [task_id],
                    }
                )
            conflicts = feature.get("material_conflicts")
            material_conflicts = (
                [
                    conflict
                    for conflict in conflicts
                    if isinstance(conflict, Mapping) and conflict.get("material") is True
                ]
                if isinstance(conflicts, list)
                else []
            )
            for conflict in material_conflicts:
                conflict_id = str(conflict.get("conflict_id") or "material-conflict")
                conflict_segment = _safe_identity_segment(conflict_id)
                task_ids = [
                    f"research-conflict-{segment}-{conflict_segment}-{suffix}"
                    for suffix in ("a", "b")
                ]
                requirements.append(
                    {
                        "requirement_id": f"material-conflict:{feature_id}:{conflict_id}",
                        "category": "MATERIAL_CONFLICT",
                        "affected_feature_ids": [feature_id],
                        "required_investigation_count": 2,
                        "risk_categories": [],
                        "rationale": (
                            f"Material comparable-production conflict {conflict_id} requires two blinded investigations."
                        ),
                        "independence_group": f"conflict-{segment}-{conflict_segment}",
                        "task_ids": task_ids,
                    }
                )
            assessment = feature.get("high_impact_assessment")
            if (
                isinstance(assessment, Mapping)
                and assessment.get("is_high_impact") is True
                and assessment.get("second_investigation_required") is True
                and not material_conflicts
            ):
                task_ids = [
                    f"research-high-impact-{segment}-{suffix}" for suffix in ("a", "b")
                ]
                requirements.append(
                    {
                        "requirement_id": f"high-impact:{feature_id}",
                        "category": "HIGH_IMPACT",
                        "affected_feature_ids": [feature_id],
                        "required_investigation_count": 2,
                        "risk_categories": list(assessment.get("risk_categories", [])),
                        "rationale": str(assessment.get("rationale") or "High-impact conclusion requires independent confirmation."),
                        "independence_group": f"high-impact-{segment}",
                        "task_ids": task_ids,
                    }
                )
    return requirements


def _deep_research_task(
    session: Mapping[str, Any],
    feature: Mapping[str, Any],
    requirement: Mapping[str, Any],
    task_id: str,
    evidence_paths: Sequence[str],
) -> dict[str, Any]:
    task = _investigation_task_template(session)
    feature_id = str(feature.get("feature_id"))
    sibling_ids = [str(value) for value in requirement.get("task_ids", []) if str(value) != task_id]
    category = str(requirement.get("category"))
    task_type = {
        "LOW_CONFIDENCE": "low-confidence",
        "MATERIAL_CONFLICT": "conflict",
        "HIGH_IMPACT": "high-impact-required",
    }.get(category, "low-confidence")
    paths = [path for path in evidence_paths if isinstance(path, str) and path]
    task.update(
        {
            "task_id": task_id,
            "task_type": task_type,
            "assigned_subagent_id": f"subagent-{task_id}",
            "creation_reason": str(requirement["rationale"]),
            "priority": "HIGH",
            "independence_group": str(requirement["independence_group"]),
            "blinded_from_task_ids": sibling_ids,
            "business_domain": str(feature.get("domain") or "cross-cutting"),
            "business_objects": [str(feature.get("business_object"))]
            if feature.get("business_object")
            else [],
            "target_roles": [str(role) for role in feature.get("roles", []) if isinstance(role, str)],
            "assigned_investigation_item_ids": [f"research-item-{_safe_identity_segment(task_id)}"],
            "assigned_product_surfaces": [
                str(surface) for surface in feature.get("surfaces", []) if isinstance(surface, str)
            ],
            "relevant_states_entities": [str(feature.get("state"))],
            "channels": [],
            "primary_scope": paths or ["."],
            "authorized_lookup_scope": [],
            "low_confidence": category == "LOW_CONFIDENCE",
            "material_conflict": category == "MATERIAL_CONFLICT",
            "required_high_impact": category == "HIGH_IMPACT",
            "affected_feature_ids": [feature_id],
            "investigation_question": (
                f"Resolve the {category.casefold().replace('_', ' ')} claims for {feature_id} from independent static evidence."
            ),
        }
    )
    return task


def _deep_research_plan_action(
    session: Mapping[str, Any], graph: Mapping[str, Any]
) -> dict[str, Any]:
    requirements = _deep_research_requirements(graph)
    feature_by_id = {
        str(feature["feature_id"]): feature
        for container in ("current_features", "non_current_functions")
        for feature in graph.get(container, [])
        if isinstance(feature, Mapping) and isinstance(feature.get("feature_id"), str)
    }
    evidence_path_by_id = {
        str(evidence["evidence_id"]): str(evidence["path"])
        for evidence in graph.get("canonical_evidence", [])
        if isinstance(evidence, Mapping)
        and isinstance(evidence.get("evidence_id"), str)
        and isinstance(evidence.get("path"), str)
        and evidence.get("path")
    }
    tasks = [
        _deep_research_task(
            session,
            feature_by_id[str(requirement["affected_feature_ids"][0])],
            requirement,
            str(task_id),
            sorted(
                {
                    evidence_path_by_id[evidence_id]
                    for evidence_id in feature_by_id[
                        str(requirement["affected_feature_ids"][0])
                    ].get("evidence_refs", [])
                    if evidence_id in evidence_path_by_id
                }
            ),
        )
        for requirement in requirements
        for task_id in requirement["task_ids"]
    ]
    accepted_graph_digest = _canonical_digest(graph)
    artifacts = session.get("artifact_registry")
    if isinstance(artifacts, Mapping):
        for artifact in artifacts.values():
            if (
                isinstance(artifact, Mapping)
                and artifact.get("artifact_type") == "feature_graph"
                and artifact.get("status") == "VALID"
                and artifact.get("invalidated") is not True
                and isinstance(artifact.get("graph_digest"), str)
            ):
                accepted_graph_digest = str(artifact["graph_digest"])
                break
    return {
        "kind": "PLAN_DEEP_RESEARCH",
        "graph_path": "feature-graph.json",
        "output_path": "deep-research-plan.json",
        "plan_template": {
            "schema_version": SCHEMA_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "session_id": session.get("session_id"),
            "snapshot_id": session.get("snapshot_id"),
            "graph_digest": accepted_graph_digest,
            "requirements": requirements,
            "tasks": tasks,
        },
    }


def _load_deep_research_plan(
    session: Mapping[str, Any], session_root: Path | None, graph: Mapping[str, Any]
) -> tuple[dict[str, Any] | None, list[str]]:
    if session_root is None:
        return None, ["session_root is required to inspect deep-research-plan.json"]
    path = Path(session_root).resolve() / "deep-research-plan.json"
    if not path.is_file():
        return None, ["deep-research-plan.json is missing"]
    try:
        plan = load_json(path)
    except ContractError as exc:
        return None, [str(exc)]
    expected = _deep_research_plan_action(session, graph)["plan_template"]
    errors: list[str] = []
    if set(plan) != set(expected):
        errors.append("deep research plan fields do not match the executable template")
    if plan.get("schema_version") != SCHEMA_VERSION or plan.get("protocol_version") != PROTOCOL_VERSION:
        errors.append("deep research plan version mismatch")
    if plan.get("session_id") != session.get("session_id") or plan.get("snapshot_id") != session.get("snapshot_id"):
        errors.append("deep research plan identity mismatch")
    if plan.get("graph_digest") != expected["graph_digest"]:
        errors.append("deep research plan graph digest mismatch")
    tasks = plan.get("tasks")
    requirements = plan.get("requirements")
    if not isinstance(requirements, list):
        errors.append("deep research plan requirements must be an array")
        requirements = []
    planned_task_ids = {
        str(task.get("task_id"))
        for task in tasks
        if isinstance(tasks, list) and isinstance(task, Mapping) and isinstance(task.get("task_id"), str)
    } if isinstance(tasks, list) else set()
    required_task_ids = {
        str(task_id)
        for requirement in requirements
        if isinstance(requirement, Mapping)
        for task_id in requirement.get("task_ids", [])
        if isinstance(task_id, str)
    }
    if planned_task_ids != required_task_ids:
        errors.append("deep research plan tasks do not match its frozen requirements")
    if isinstance(tasks, list):
        for index, task in enumerate(tasks):
            if isinstance(task, Mapping):
                errors.extend(
                    _prefixed(
                        _validate_task_contract(task, session.get("session_id"), session.get("snapshot_id")),
                        f"tasks[{index}]",
                    )
                )
    return (plan if not errors else None), errors


def _deep_research_action(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any]:
    if _artifact_matches(session, "deep_research", status="COMPLETE"):
        return {"kind": "TRANSITION", "target": "OMISSION_AUDIT"}
    graph, graph_errors = _load_feature_graph(session_root)
    if graph is None:
        return {"kind": "BLOCKED", "target": "DEEP_RESEARCH", "reasons": graph_errors}
    plan, plan_errors = _load_deep_research_plan(session, session_root, graph)
    if plan is None:
        action = _deep_research_plan_action(session, graph)
        if any(error != "deep-research-plan.json is missing" for error in plan_errors):
            action = {**action, "kind": "REPAIR_DEEP_RESEARCH_PLAN", "validation_errors": plan_errors}
        return action
    registry = session.get("task_registry")
    tasks = registry if isinstance(registry, Mapping) else {}
    for planned in plan["tasks"]:
        task_id = str(planned["task_id"])
        task = tasks.get(task_id)
        if not isinstance(task, Mapping):
            return {
                "kind": "CREATE_DEEP_RESEARCH_TASK",
                "event_template": {"kind": "task-created", "task": _copy_json_object(planned, "deep research task")},
            }
    workflow = _planned_task_workflow_action(
        session,
        session_root,
        plan["tasks"],
        task_label="deep research task",
        accepted_terminal_statuses={"ACCEPTED", "BLOCKED"},
        blocked_target="OMISSION_AUDIT",
    )
    if workflow is not None:
        return workflow
    errors = validate_graph(graph, session)
    graph_items = {
        str(item.get("owner_task_id"))
        for item in graph.get("investigation_items", [])
        if isinstance(item, Mapping) and isinstance(item.get("owner_task_id"), str)
    }
    graph_reviews = {
        str(review.get("task_id"))
        for review in graph.get("human_review_requests", [])
        if isinstance(review, Mapping) and isinstance(review.get("task_id"), str)
    }
    blocked_tasks = [
        tasks.get(str(planned["task_id"]))
        for planned in plan["tasks"]
        if isinstance(tasks.get(str(planned["task_id"])), Mapping)
        and tasks[str(planned["task_id"])].get("status") == "BLOCKED"
    ]
    for task in blocked_tasks:
        task_id = str(task["task_id"])
        if task_id not in graph_items or task_id not in graph_reviews:
            errors.append(
                f"blocked deep research task {task_id} requires a graph item and non-blocking human review"
            )
    if errors:
        items = []
        reviews = []
        for requirement in plan["requirements"]:
            feature_id = str(requirement["affected_feature_ids"][0])
            container = next(
                (
                    "CURRENT_FEATURE" if container_name == "current_features" else "NON_CURRENT_FUNCTION"
                    for container_name in ("current_features", "non_current_functions")
                    for feature in graph.get(container_name, [])
                    if isinstance(feature, Mapping) and feature.get("feature_id") == feature_id
                ),
                "NON_CURRENT_FUNCTION",
            )
            for task_id_value in requirement["task_ids"]:
                task_id = str(task_id_value)
                task = tasks.get(task_id)
                blocked = isinstance(task, Mapping) and task.get("status") == "BLOCKED"
                item = {
                    "item_id": f"research-item-{_safe_identity_segment(task_id)}",
                    "item_type": "deep-research",
                    "owner_task_id": task_id,
                    "terminal_classification": "BLOCKED" if blocked else "MAPPED",
                    "primary_container": container,
                    "primary_id": feature_id,
                    "status": "COMPLETE",
                    "affected_feature_ids": [feature_id],
                }
                if blocked:
                    item["blocked"] = {
                        "reason_category": "UNREADABLE_OR_CORRUPT_CONTENT",
                        "affected_paths": list(task.get("primary_scope", [])),
                        "affected_surfaces": list(task.get("assigned_product_surfaces", [])),
                        "roles": list(task.get("target_roles", [])),
                        "domains": [str(task.get("business_domain"))]
                        if task.get("business_domain")
                        else [],
                        "affected_claim_ids": [feature_id],
                        "evidence_chain_ids": [],
                        "attempted_static_alternatives": ["one packet correction"],
                        "supporting_ids": [task_id],
                        "residual_impact": (
                            "The bounded investigation did not return a structurally valid packet after its one "
                            "allowed correction; the affected feature remains conservatively adjudicated."
                        ),
                    }
                    reviews.append(
                        {
                            "review_id": f"review-{_safe_identity_segment(task_id)}",
                            "status": "PENDING",
                            "blocking": False,
                            "question": (
                                f"Review the unresolved evidence scope for {feature_id} after investigation "
                                f"task {task_id} could not return a valid packet."
                            ),
                            "affected_claim_ids": [feature_id],
                            "task_id": task_id,
                        }
                    )
                items.append(item)
        return {
            "kind": "MERGE_DEEP_RESEARCH",
            "graph_path": "feature-graph.json",
            "accepted_packet_paths": [
                f"packets/{task['task_id']}.json"
                for task in plan["tasks"]
                if isinstance(tasks.get(str(task["task_id"])), Mapping)
                and tasks[str(task["task_id"])].get("status") == "ACCEPTED"
            ],
            "investigation_item_templates": items,
            "human_review_request_templates": reviews,
            "validation_errors": errors,
            "merge_rules": {
                "preserve_packet_bytes": True,
                "canonicalize_new_evidence_once": True,
                "new_evidence_claim_ids": "Use only the affected feature_id unless an existing graph owner exposes a more specific forward claim.",
                "feature_forward_link": "Add every new canonical evidence ID to the affected feature evidence_refs.",
                "do_not_invent_claim_ids": True,
                "preserve_blocked_low_confidence": True,
            },
            "completion_rule": (
                "Merge accepted research evidence and add every supplied terminal investigation item. Add each "
                "supplied human review request unchanged; it is non-blocking and does not block omission audit or output."
            ),
            "write_rule": GRAPH_WRITE_RULE,
        }
    artifact = _new_artifact_record(
        session,
        artifact_id=_next_artifact_id(session, "deep-research-complete"),
        artifact_type="deep_research",
        status="COMPLETE",
        artifact_revision=int(session.get("artifact_revision", -1)) + 1,
        task_dependencies=[str(task["task_id"]) for task in plan["tasks"]],
        details={"plan_path": "deep-research-plan.json", "graph_digest": _canonical_digest(graph)},
    )
    return {"kind": "RECORD_DEEP_RESEARCH_COMPLETE", "artifact_event_template": {"kind": "artifact-recorded", "artifact": artifact}}


def _omission_auditor_id(session: Mapping[str, Any]) -> str:
    session_id = str(session.get("session_id") or "session")
    return f"omission-auditor-{hashlib.sha256(session_id.encode('utf-8')).hexdigest()[:12]}"


def _load_omission_audit_record(
    session_root: Path | None, name: str
) -> tuple[dict[str, Any] | None, list[str]]:
    if session_root is None:
        return None, ["session_root is required for omission audit"]
    path = Path(session_root).resolve() / name
    if not path.is_file():
        return None, [f"{name} is missing"]
    try:
        return load_json(path), []
    except ContractError as exc:
        return None, [str(exc)]


def _validate_blind_omission_audit(
    payload: Mapping[str, Any], session: Mapping[str, Any]
) -> list[str]:
    expected = {
        "schema_version", "protocol_version", "session_id", "snapshot_id",
        "auditor_subagent_id", "audit_pass", "candidate_inventory", "evidence_refs", "conclusion",
    }
    errors: list[str] = []
    if set(payload) != expected:
        errors.append("blind omission audit fields do not match the executable template")
    if payload.get("schema_version") != SCHEMA_VERSION or payload.get("protocol_version") != PROTOCOL_VERSION:
        errors.append("blind omission audit version mismatch")
    if payload.get("session_id") != session.get("session_id") or payload.get("snapshot_id") != session.get("snapshot_id"):
        errors.append("blind omission audit identity mismatch")
    if payload.get("auditor_subagent_id") != _omission_auditor_id(session):
        errors.append("blind omission audit auditor identity mismatch")
    primary_agents = {
        str(task.get("assigned_subagent_id"))
        for task in (
            session.get("task_registry", {}).values()
            if isinstance(session.get("task_registry"), Mapping)
            else []
        )
        if isinstance(task, Mapping)
    }
    if payload.get("auditor_subagent_id") in primary_agents:
        errors.append("omission auditor must not have participated in primary synthesis")
    if payload.get("audit_pass") != "BLIND_DISCOVERY":
        errors.append("first omission audit pass must be BLIND_DISCOVERY")
    for field in ("candidate_inventory", "evidence_refs"):
        if not isinstance(payload.get(field), list):
            errors.append(f"blind omission audit {field} must be an array")
    if not isinstance(payload.get("conclusion"), str) or not payload.get("conclusion"):
        errors.append("blind omission audit conclusion must be non-empty")
    return errors


def _validate_comparative_omission_audit(
    payload: Mapping[str, Any], session: Mapping[str, Any], blind: Mapping[str, Any], graph: Mapping[str, Any]
) -> list[str]:
    expected = {
        "schema_version", "protocol_version", "session_id", "snapshot_id",
        "auditor_subagent_id", "audit_pass", "blind_digest", "graph_digest",
        "outcome", "findings", "coverage_checks",
    }
    errors: list[str] = []
    if set(payload) != expected:
        errors.append("comparative omission audit fields do not match the executable template")
    if payload.get("schema_version") != SCHEMA_VERSION or payload.get("protocol_version") != PROTOCOL_VERSION:
        errors.append("comparative omission audit version mismatch")
    if payload.get("session_id") != session.get("session_id") or payload.get("snapshot_id") != session.get("snapshot_id"):
        errors.append("comparative omission audit identity mismatch")
    if payload.get("auditor_subagent_id") != blind.get("auditor_subagent_id"):
        errors.append("both omission audit passes require the same independent auditor")
    if payload.get("audit_pass") != "COMPARATIVE":
        errors.append("second omission audit pass must be COMPARATIVE")
    if payload.get("blind_digest") != _canonical_digest(blind):
        errors.append("comparative omission audit blind digest mismatch")
    if payload.get("graph_digest") != _canonical_digest(graph):
        errors.append("comparative omission audit graph digest mismatch")
    if payload.get("outcome") not in {"CLEAR", "GAPS_FOUND"}:
        errors.append("comparative omission audit outcome must be CLEAR or GAPS_FOUND")
    findings = payload.get("findings")
    if not isinstance(findings, list) or not all(isinstance(item, Mapping) for item in findings):
        errors.append("comparative omission audit findings must be an object array")
        findings = []
    if payload.get("outcome") == "CLEAR" and findings:
        errors.append("CLEAR omission audit cannot retain material findings")
    if payload.get("outcome") == "GAPS_FOUND" and not findings:
        errors.append("GAPS_FOUND omission audit requires material findings")
    for index, finding in enumerate(findings):
        for field in ("finding_id", "affected_phase", "summary"):
            if not isinstance(finding.get(field), str) or not finding.get(field):
                errors.append(f"omission finding {index}.{field} must be non-empty")
        if finding.get("affected_phase") not in PHASES[: PHASES.index("OMISSION_AUDIT")]:
            errors.append(f"omission finding {index}.affected_phase must reopen an earlier phase")
    if not isinstance(payload.get("coverage_checks"), Mapping) or not payload.get("coverage_checks"):
        errors.append("comparative omission audit requires coverage_checks")
    return errors


def _omission_audit_action(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any]:
    if _artifact_matches(session, "omission_audit", outcome="CLEAR"):
        return {"kind": "TRANSITION", "target": "FINAL_VALIDATION"}
    graph, graph_errors = _load_feature_graph(session_root)
    if graph is None:
        return {"kind": "BLOCKED", "target": "OMISSION_AUDIT", "reasons": graph_errors}
    auditor_id = _omission_auditor_id(session)
    blind, blind_load_errors = _load_omission_audit_record(session_root, "omission-audit-blind.json")
    if blind is None:
        return {
            "kind": "DISPATCH_BLIND_OMISSION_AUDIT",
            "snapshot_id": session.get("snapshot_id"),
            "analysis_scope": list(session.get("focus_lock", {}).get("confirmed_scope", [])),
            "auditor_subagent_id": auditor_id,
            "output_path": "omission-audit-blind.json",
            "dispatch_contract": {
                "sequence": [
                    "spawn_agent",
                    "wait only after spawn_agent returns a receiver id",
                    "persist the returned audit at output_path",
                ],
                "failure_rule": (
                    "If spawn_agent is unavailable or returns no receiver id, record a bounded "
                    "capability failure; never call wait with an empty receiver list."
                ),
            },
            "subagent_task": {
                "auditor_subagent_id": auditor_id,
                "objective": (
                    "Independently discover product roles, surfaces, registered functions, states, "
                    "conditions, and omissions from the stable analyzed project snapshot."
                ),
                "allowed_inputs": [
                    "the analyzed project under the confirmed analysis root",
                    "snapshot identity",
                    "analysis scope",
                    "omission-audit contract",
                    "blind_template",
                ],
                "forbidden_inputs": [
                    "draft feature graph",
                    "main-Agent conclusions",
                    "prior feature list",
                    "sibling or primary investigation packets",
                ],
                "output_path": "omission-audit-blind.json",
                "completion": (
                    "Fill blind_template candidate_inventory, evidence_refs, and conclusion from static evidence."
                ),
            },
            "blind_template": {
                "schema_version": SCHEMA_VERSION,
                "protocol_version": PROTOCOL_VERSION,
                "session_id": session.get("session_id"),
                "snapshot_id": session.get("snapshot_id"),
                "auditor_subagent_id": auditor_id,
                "audit_pass": "BLIND_DISCOVERY",
                "candidate_inventory": [],
                "evidence_refs": [],
                "conclusion": None,
            },
            **({"validation_errors": blind_load_errors} if any(error != "omission-audit-blind.json is missing" for error in blind_load_errors) else {}),
        }
    blind_errors = _validate_blind_omission_audit(blind, session)
    if blind_errors:
        return {
            "kind": "CORRECT_BLIND_OMISSION_AUDIT",
            "output_path": "omission-audit-blind.json",
            "validation_errors": blind_errors,
        }
    comparison, comparison_load_errors = _load_omission_audit_record(
        session_root, "omission-audit-comparison.json"
    )
    if comparison is None:
        return {
            "kind": "DISPATCH_COMPARATIVE_OMISSION_AUDIT",
            "auditor_subagent_id": auditor_id,
            "blind_path": "omission-audit-blind.json",
            "graph_path": "feature-graph.json",
            "output_path": "omission-audit-comparison.json",
            "dispatch_contract": {
                "sequence": [
                    "send_message",
                    "wait only on the existing auditor receiver id",
                    "persist the returned comparison at output_path",
                ],
                "failure_rule": (
                    "Resume the same independent auditor identified by auditor_subagent_id; "
                    "do not replace it with a primary investigator or the main Agent."
                ),
            },
            "subagent_task": {
                "auditor_subagent_id": auditor_id,
                "objective": (
                    "Compare the already completed blind candidate inventory with feature-graph.json "
                    "and report only material omissions or a CLEAR outcome."
                ),
                "allowed_inputs": [
                    "omission-audit-blind.json",
                    "feature-graph.json",
                    "comparison_template",
                ],
                "output_path": "omission-audit-comparison.json",
                "completion": (
                    "Fill outcome, findings, and coverage_checks without changing the blind artifact or graph."
                ),
            },
            "comparison_template": {
                "schema_version": SCHEMA_VERSION,
                "protocol_version": PROTOCOL_VERSION,
                "session_id": session.get("session_id"),
                "snapshot_id": session.get("snapshot_id"),
                "auditor_subagent_id": auditor_id,
                "audit_pass": "COMPARATIVE",
                "blind_digest": _canonical_digest(blind),
                "graph_digest": _canonical_digest(graph),
                "outcome": None,
                "findings": [],
                "coverage_checks": {},
            },
            **({"validation_errors": comparison_load_errors} if any(error != "omission-audit-comparison.json is missing" for error in comparison_load_errors) else {}),
        }
    comparison_errors = _validate_comparative_omission_audit(comparison, session, blind, graph)
    if comparison_errors:
        return {
            "kind": "CORRECT_COMPARATIVE_OMISSION_AUDIT",
            "output_path": "omission-audit-comparison.json",
            "validation_errors": comparison_errors,
        }
    if comparison.get("outcome") == "GAPS_FOUND":
        affected = sorted(
            {
                "INITIAL_RECONNAISSANCE",
                *(str(finding["affected_phase"]) for finding in comparison["findings"]),
            },
            key=PHASES.index,
        )
        comparison_digest = _canonical_digest(comparison)
        evidence_paths = sorted(
            {
                str(item["path"])
                for item in blind.get("evidence_refs", [])
                if isinstance(item, Mapping)
                and isinstance(item.get("path"), str)
                and item.get("path")
                and not _path_in_scopes(str(item["path"]), [".agents/skills/snap-feature-map"])
            }
        )
        return {
            "kind": "INVALIDATE_OMISSION_GAPS",
            "findings": _copy_json_object({"items": comparison["findings"]}, "omission findings")["items"],
            "cause_template": {
                "kind": "omission-audit-gaps",
                "decision_ids": [],
                "task_ids": sorted(
                    str(task_id)
                    for task_id, task in (
                        session.get("task_registry", {}).items()
                        if isinstance(session.get("task_registry"), Mapping)
                        else []
                    )
                    if isinstance(task, Mapping)
                    and task.get("task_type") in {
                        "low-confidence", "conflict", "high-impact-required"
                    }
                    and task.get("invalidated") is not True
                ),
                "affected_phases": affected,
                "snapshot_id": session.get("snapshot_id"),
                "remediation": {
                    "remediation_id": f"remediation-{comparison_digest[:12]}",
                    "comparison_digest": comparison_digest,
                    "blind_digest": _canonical_digest(blind),
                    "finding_ids": sorted(
                        str(finding["finding_id"]) for finding in comparison["findings"]
                    ),
                    "candidate_ids": sorted(
                        {
                            str(candidate_id)
                            for finding in comparison["findings"]
                            for candidate_id in finding.get("candidate_ids", [])
                            if isinstance(candidate_id, str) and candidate_id
                        }
                    ),
                    "evidence_paths": evidence_paths,
                    "findings": _copy_json_object(
                        {"items": comparison["findings"]}, "omission findings"
                    )["items"],
                },
            },
        }
    artifact = _new_artifact_record(
        session,
        artifact_id=_next_artifact_id(session, "omission-audit-clear"),
        artifact_type="omission_audit",
        status="ACCEPTED",
        artifact_revision=int(session.get("artifact_revision", -1)) + 1,
        details={
            "outcome": "CLEAR",
            "auditor_subagent_id": auditor_id,
            "blind_path": "omission-audit-blind.json",
            "blind_digest": _canonical_digest(blind),
            "comparison_path": "omission-audit-comparison.json",
            "comparison_digest": _canonical_digest(comparison),
            "graph_digest": _canonical_digest(graph),
        },
    )
    return {
        "kind": "RECORD_CLEAR_OMISSION_AUDIT",
        "artifact_event_template": {"kind": "artifact-recorded", "artifact": artifact},
    }


def _snapshot_request_template(session: Mapping[str, Any]) -> dict[str, Any]:
    focus = session.get("focus_lock")
    if not isinstance(focus, Mapping):
        raise ContractError("snapshot action requires focus_lock")
    request = {
        "source_kind": focus.get("source_kind"),
        "project_source": focus.get("project_source"),
        "analysis_root": focus.get("analysis_root"),
        "evidence_base": focus.get("evidence_base"),
        "session_root": focus.get("session_root"),
        "output_path": focus.get("output_path"),
        "requested_ref": focus.get("requested_ref"),
        "exclusions": [],
    }
    if focus.get("source_kind") == "git":
        request["temporary_analysis_root"] = True
        if isinstance(focus.get("remote_access_check"), Mapping):
            request["remote_access_check"] = _copy_json_object(
                focus["remote_access_check"], "remote_access_check"
            )
    return request


def _snapshot_phase_action(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any]:
    if session_root is None:
        return {
            "kind": "BLOCKED",
            "target": "SNAPSHOT",
            "reasons": ["session_root is required to establish snapshot.json"],
        }
    root = Path(session_root).resolve()
    snapshot_path = root / "snapshot.json"
    if session.get("snapshot_id") is None:
        if snapshot_path.is_file():
            return {
                "kind": "BIND_INITIAL_SNAPSHOT",
                "snapshot_path": "snapshot.json",
                "command": "session-resume",
            }
        request = _snapshot_request_template(session)
        action = {
            "kind": "CAPTURE_INITIAL_SNAPSHOT",
            "snapshot_path": "snapshot.json",
            "request_path": "snapshot-request.json",
            "request_template": request,
            "command_templates": [
                {
                    "command": "snapshot",
                    "args": {"request": "snapshot-request.json", "output": "snapshot.json"},
                },
                {
                    "command": "session-resume",
                    "args": {"session_root": str(root), "snapshot": "snapshot.json"},
                },
            ],
        }
        if request.get("source_kind") == "git":
            action["required_main_agent_fields"] = ["remote_access_check"]
        return action
    if not snapshot_path.is_file():
        return {
            "kind": "BLOCKED",
            "target": "SNAPSHOT",
            "reasons": ["bound snapshot record is missing from session_root/snapshot.json"],
        }
    try:
        snapshot = load_json(snapshot_path)
    except ContractError as exc:
        return {"kind": "REPAIR_INITIAL_SNAPSHOT", "validation_errors": [str(exc)]}
    if snapshot.get("snapshot_id") != session.get("snapshot_id"):
        return {
            "kind": "BLOCKED",
            "target": "SNAPSHOT",
            "reasons": ["snapshot.json identity does not match the bound session snapshot"],
        }
    if _artifact_matches(session, "snapshot", status="STABLE"):
        return {"kind": "TRANSITION", "target": "GOVERNANCE"}
    artifact = _new_artifact_record(
        session,
        artifact_id=_next_artifact_id(session, "initial-snapshot"),
        artifact_type="snapshot",
        status="STABLE",
        artifact_revision=int(session.get("artifact_revision", -1)) + 1,
        details={
            "snapshot_path": "snapshot.json",
            "manifest_digest": snapshot.get("manifest_digest"),
            "stable": snapshot.get("stable_at_start") is True,
        },
    )
    return {
        "kind": "RECORD_INITIAL_SNAPSHOT",
        "snapshot_path": "snapshot.json",
        "artifact_event_template": {"kind": "artifact-recorded", "artifact": artifact},
    }


def _inventory_phase_action(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any]:
    if session_root is None:
        return {
            "kind": "BLOCKED",
            "target": "INVENTORY",
            "reasons": ["session_root is required to build inventory.json"],
        }
    root = Path(session_root).resolve()
    snapshot_path = root / "snapshot.json"
    inventory_path = root / "inventory.json"
    if not snapshot_path.is_file():
        return {
            "kind": "BLOCKED",
            "target": "INVENTORY",
            "reasons": ["snapshot.json is required before inventory"],
        }
    try:
        snapshot = load_json(snapshot_path)
    except ContractError as exc:
        return {"kind": "REPAIR_INITIAL_SNAPSHOT", "validation_errors": [str(exc)]}
    if not inventory_path.is_file():
        return {
            "kind": "BUILD_INVENTORY",
            "snapshot_path": "snapshot.json",
            "analysis_root": snapshot.get("analysis_root"),
            "output_path": "inventory.json",
            "command": "inventory",
            "command_args": {
                "analysis_root": snapshot.get("analysis_root"),
                "snapshot": "snapshot.json",
                "output": "inventory.json",
            },
        }
    try:
        inventory = load_json(inventory_path)
        expected = build_inventory(Path(str(snapshot.get("analysis_root"))), snapshot)
    except (ContractError, PrerequisiteError, SnapshotDriftError) as exc:
        return {"kind": "REBUILD_INVENTORY", "validation_errors": [str(exc)]}
    if inventory != expected:
        return {
            "kind": "REBUILD_INVENTORY",
            "validation_errors": ["inventory.json differs from the current deterministic inventory"],
        }
    if _artifact_matches(session, "inventory", status="VALID"):
        return {"kind": "TRANSITION", "target": "INITIAL_RECONNAISSANCE"}
    artifact = _new_artifact_record(
        session,
        artifact_id=_next_artifact_id(session, "inventory"),
        artifact_type="inventory",
        status="VALID",
        artifact_revision=int(session.get("artifact_revision", -1)) + 1,
        details={
            "inventory_path": "inventory.json",
            "inventory_digest": _canonical_digest(inventory),
            "file_count": inventory.get("file_count"),
            "manifest_digest": inventory.get("manifest_digest"),
            "discovered_surface_ids": [],
            "discovery_evidence_refs": [],
            "digest": _canonical_digest(
                {"discovered_surface_ids": [], "discovery_evidence_refs": []}
            ),
            "invalidated": False,
        },
    )
    return {
        "kind": "RECORD_INVENTORY",
        "inventory_path": "inventory.json",
        "artifact_event_template": {"kind": "artifact-recorded", "artifact": artifact},
    }


def _final_validation_action(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any]:
    if session_root is None:
        return {
            "kind": "BLOCKED",
            "target": "FINAL_VALIDATION",
            "reasons": ["session_root is required for final validation"],
        }
    root = Path(session_root).resolve()
    snapshot_path = root / "snapshot.json"
    graph_path = root / "feature-graph.json"
    missing = [path.name for path in (snapshot_path, graph_path) if not path.is_file()]
    if missing:
        return {
            "kind": "BLOCKED",
            "target": "FINAL_VALIDATION",
            "reasons": ["missing final-validation artifact: " + ", ".join(missing)],
        }
    try:
        snapshot = load_json(snapshot_path)
        graph = load_json(graph_path)
    except ContractError as exc:
        return {"kind": "CORRECT_FINAL_ARTIFACTS", "validation_errors": [str(exc)]}
    if snapshot.get("snapshot_id") != session.get("snapshot_id"):
        return {
            "kind": "SNAPSHOT_DRIFT",
            "validation_errors": ["snapshot.json identity does not match the active session"],
        }
    try:
        stability_errors = verify_stable_snapshot(
            snapshot, Path(str(snapshot.get("analysis_root")))
        )
    except (ContractError, PrerequisiteError) as exc:
        stability_errors = [str(exc)]
    if stability_errors:
        return {
            "kind": "SNAPSHOT_DRIFT",
            "validation_errors": stability_errors,
            "disposition": "start a new snapshot-bound session; do not publish stale findings",
        }
    graph_errors = validate_graph(graph, session)
    if graph_errors:
        return {
            "kind": "CORRECT_FINAL_FEATURE_GRAPH",
            "graph_path": "feature-graph.json",
            "validation_errors": graph_errors,
            "item_templates": _feature_graph_item_templates(session),
        }
    digest = _canonical_digest(graph)
    if _artifact_matches(session, "feature_graph", status="VALID"):
        return {"kind": "TRANSITION", "target": "RENDER"}
    artifact_revision = int(session.get("artifact_revision", -1)) + 1
    artifact = _new_artifact_record(
        session,
        artifact_id=f"final-feature-graph-{artifact_revision}",
        artifact_type="feature_graph",
        status="VALID",
        artifact_revision=artifact_revision,
        task_dependencies=sorted(
            str(task_id)
            for task_id, task in (
                session.get("task_registry", {}).items()
                if isinstance(session.get("task_registry"), Mapping)
                else []
            )
            if isinstance(task, Mapping)
            and task.get("status") == "ACCEPTED"
            and task.get("invalidated") is not True
        ),
        role_dependencies=sorted(
            str(role.get("role_id"))
            for role in graph.get("roles", [])
            if isinstance(role, Mapping) and isinstance(role.get("role_id"), str)
        ),
        details={
            "graph_path": "feature-graph.json",
            "graph_digest": digest,
            "graph_artifact_revision": graph.get("metadata", {}).get("artifact_revision"),
            "final_snapshot_path": "snapshot.json",
            "snapshot_stable": True,
        },
    )
    return {
        "kind": "RECORD_FINAL_VALID_FEATURE_GRAPH",
        "graph_path": "feature-graph.json",
        "snapshot_path": "snapshot.json",
        "artifact_event_template": {"kind": "artifact-recorded", "artifact": artifact},
    }


def _render_phase_action(
    session: Mapping[str, Any], session_root: Path | None
) -> dict[str, Any]:
    if session_root is None:
        return {
            "kind": "BLOCKED",
            "target": "RENDER",
            "reasons": ["session_root is required for render, lint, and publish"],
        }
    root = Path(session_root).resolve()
    draft_path = root / "draft.md"
    paths = {
        "snapshot_path": "snapshot.json",
        "graph_path": "feature-graph.json",
        "draft_path": "draft.md",
    }
    if _artifact_matches(session, "linted_output", status="PUBLISHED_ATOMIC"):
        return {"kind": "TRANSITION", "target": "COMPLETE"}
    if not draft_path.is_file():
        return {
            "kind": "RENDER_DRAFT",
            "command": "render",
            "command_args": {
                "session_root": str(root),
                "snapshot": paths["snapshot_path"],
                "graph": paths["graph_path"],
                "draft": paths["draft_path"],
            },
            **paths,
        }
    try:
        snapshot = load_json(root / paths["snapshot_path"])
        graph = load_json(root / paths["graph_path"])
    except ContractError as exc:
        return {"kind": "CORRECT_RENDER_INPUT", "validation_errors": [str(exc)], **paths}
    linted = _linted_artifact(session, snapshot, graph, draft_path)
    if linted is None:
        return {
            "kind": "LINT_DRAFT",
            "command": "lint",
            "command_args": {
                "session_root": str(root),
                "snapshot": paths["snapshot_path"],
                "graph": paths["graph_path"],
                "markdown": paths["draft_path"],
            },
            **paths,
        }
    return {
        "kind": "PUBLISH_MARKDOWN",
        "command": "render",
        "publish": True,
        "command_args": {
            "session_root": str(root),
            "snapshot": paths["snapshot_path"],
            "graph": paths["graph_path"],
            "draft": paths["draft_path"],
            "publish": True,
        },
        **paths,
    }


def next_action(
    session: Mapping[str, Any], session_root: Path | None = None
) -> dict[str, Any]:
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
    if current == "SNAPSHOT":
        return _snapshot_phase_action(session, session_root)
    if current == "INVENTORY":
        return _inventory_phase_action(session, session_root)
    if current == "INITIAL_RECONNAISSANCE" and not _artifact_matches(
        session, "reconnaissance", status="ACCEPTED"
    ):
        remediation = _omission_remediation_context(session, session_root)
        remediation_event = (
            _omission_remediation_task_event(session, remediation)
            if isinstance(remediation, Mapping)
            else None
        )
        remediation_task_id = (
            str(remediation_event["task"]["task_id"])
            if isinstance(remediation_event, Mapping)
            else None
        )
        registry = session.get("task_registry")
        task = (
            registry.get(remediation_task_id)
            if remediation_task_id is not None and isinstance(registry, Mapping)
            else _reconnaissance_task(session)
        )
        if task is None:
            if remediation_event is not None:
                return {
                    "kind": "CREATE_OMISSION_REMEDIATION_TASK",
                    "event_template": remediation_event,
                }
            return {
                "kind": "CREATE_RECONNAISSANCE_TASK",
                "event_template": _reconnaissance_task_event(session),
            }
        task_id = str(task.get("task_id"))
        status = task.get("status")
        if status == "PLANNED":
            return {
                "kind": "TRANSITION_TASK",
                "task_id": task_id,
                "to": "READY",
                "event_template": {
                    "kind": "task-transitioned",
                    "task_id": task_id,
                    "to": "READY",
                },
            }
        if status == "READY":
            return {
                "kind": "TRANSITION_TASK",
                "task_id": task_id,
                "to": "RUNNING",
                "event_template": {
                    "kind": "task-transitioned",
                    "task_id": task_id,
                    "to": "RUNNING",
                },
            }
        if status == "RUNNING":
            packet_path = f"packets/{task_id}.json"
            if session_root is not None and (Path(session_root).resolve() / packet_path).is_file():
                return {
                    "kind": "SUBMIT_EXISTING_PACKET",
                    "task_id": task_id,
                    "packet_path": packet_path,
                    "event_template": {
                        "kind": "task-transitioned",
                        "task_id": task_id,
                        "to": "SUBMITTED",
                    },
                }
            return {
                "kind": "DISPATCH_SUBAGENT_AND_SUBMIT",
                "task_id": task_id,
                "packet_path": packet_path,
                "task": _copy_json_object(task, "task"),
                "packet_template": _reconnaissance_packet_template(session, task),
                "packet_item_templates": _reconnaissance_packet_item_templates(session, task),
                "commands_observed_rule": OBSERVED_COMMAND_RULE,
                "submission_event_template": {
                    "kind": "task-transitioned",
                    "task_id": task_id,
                    "to": "SUBMITTED",
                },
            }
        if status == "SUBMITTED":
            return {
                "kind": "VALIDATE_PACKET",
                "task_id": task_id,
                "packet_path": f"packets/{task_id}.json",
            }
        if status == "CORRECTION_REQUESTED":
            return {
                "kind": "CORRECT_AND_VALIDATE_PACKET",
                "task_id": task_id,
                "packet_path": f"packets/{task_id}.json",
                "task": _copy_json_object(task, "task"),
                "packet_template": _reconnaissance_packet_template(session, task),
                "packet_item_templates": _reconnaissance_packet_item_templates(session, task),
                "commands_observed_rule": OBSERVED_COMMAND_RULE,
                "validation_errors": list(task.get("last_packet_errors", [])),
                "correction_count": task.get("correction_count"),
                "correction_allowed_fields": list(task.get("correction_allowed_fields", [])),
                "rejected_packet_path": task.get("rejected_packet_path"),
                "preservation_rule": "Change only correction_allowed_fields; preserve every other rejected packet field exactly.",
            }
        if status == "ACCEPTED":
            remediation_details = (
                {
                    "remediation_id": remediation.get("remediation_id"),
                    "comparison_digest": remediation.get("comparison_digest"),
                    "blind_digest": remediation.get("blind_digest"),
                    "finding_ids": list(remediation.get("finding_ids", [])),
                }
                if isinstance(remediation, Mapping)
                else {}
            )
            artifact_base_id = (
                f"reconnaissance-{task_id}"
                if task.get("task_type") == "omission-remediation"
                else "initial-reconnaissance"
            )
            artifact = _new_artifact_record(
                session,
                artifact_id=_next_artifact_id(session, artifact_base_id),
                artifact_type="reconnaissance",
                status="ACCEPTED",
                artifact_revision=int(session.get("artifact_revision", -1)) + 1,
                task_dependencies=[task_id],
                details={
                    "packet_id": task.get("accepted_packet_id"),
                    "packet_digest": task.get("accepted_packet_digest"),
                    "packet_path": f"packets/{task_id}.json",
                    **remediation_details,
                },
            )
            return {
                "kind": "RECORD_RECONNAISSANCE_ARTIFACT",
                "event_template": {"kind": "artifact-recorded", "artifact": artifact},
            }
        if status == "BLOCKED":
            return {"kind": "BLOCKED", "target": "PRODUCT_MODEL", "reasons": ["reconnaissance task is blocked"]}
    if current == "PRODUCT_MODEL" and not _artifact_matches(
        session, "product_model", status="ACCEPTED"
    ):
        return _product_model_action(session)
    if current == "INVESTIGATION_PLANNING":
        plan, errors = _load_investigation_plan(session, session_root)
        if plan is None:
            action = _investigation_plan_action(session)
            if any(error != "investigation-plan.json is missing" for error in errors):
                action = {
                    **action,
                    "kind": "REPAIR_INVESTIGATION_PLAN",
                    "validation_errors": errors,
                }
            return action
    if current == "DOMAIN_INVESTIGATION":
        return _domain_investigation_action(session, session_root)
    if current == "NORMALIZATION":
        return _feature_graph_action(session, session_root)
    if current == "EVIDENCE_ADJUDICATION":
        return _feature_graph_adjudication_action(session, session_root)
    if current == "DEEP_RESEARCH":
        return _deep_research_action(session, session_root)
    if current == "OMISSION_AUDIT":
        return _omission_audit_action(session, session_root)
    if current == "FINAL_VALIDATION":
        return _final_validation_action(session, session_root)
    if current == "RENDER":
        return _render_phase_action(session, session_root)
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
        earliest_affected = (
            min(affected_phases, key=PHASES.index) if affected_phases else None
        )
        for artifact_id, artifact in artifacts.items():
            if not isinstance(artifact, MutableMapping) or artifact.get("status") == "INVALIDATED":
                continue
            matched = bool(decision_ids.intersection(artifact.get("decision_dependencies", [])))
            matched = matched or bool(task_ids.intersection(artifact.get("task_dependencies", [])))
            matched = matched or bool(role_ids.intersection(artifact.get("role_dependencies", [])))
            matched = matched or (
                snapshot_id is not None and artifact.get("snapshot_id") not in {None, snapshot_id}
            )
            producing_phase = artifact.get("producing_phase")
            matched = matched or (
                earliest_affected is not None
                and producing_phase in PHASES
                and PHASES.index(str(producing_phase)) >= PHASES.index(earliest_affected)
            )
            if matched:
                artifact["status"] = "INVALIDATED"
                artifact["invalidated_at"] = _utc_now()
                affected_artifacts.append(str(artifact_id))
    tasks = session.get("task_registry")
    if isinstance(tasks, Mapping):
        for task_id, task in tasks.items():
            if not isinstance(task, MutableMapping) or task.get("invalidated") is True:
                continue
            matched = bool(decision_ids.intersection(task.get("decision_dependencies", [])))
            matched = matched or bool(role_ids.intersection(task.get("role_dependencies", [])))
            matched = matched or (
                snapshot_id is not None and task.get("snapshot_id") not in {None, snapshot_id}
            )
            if matched:
                task["invalidated"] = True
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
    canonical_snapshot_fields = {
        "schema_version",
        "protocol_version",
        "snapshot_id",
        "kind",
        "analysis_root",
        "session_root",
        "output_path",
        "manifest_digest",
        "stable_at_start",
    }
    if canonical_snapshot_fields.issubset(snapshot):
        atomic_write_json(root / "snapshot.json", snapshot)
    append_checkpoint(root, candidate)
    save_session(root, candidate)
    return candidate


DEFAULT_EXCLUSIONS = (
    ".agents",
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
            ).resolve()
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
        session_root = Path(addresses["session_root"])
        if (session_root / SESSION_CLEANUP_OWNER_FILE).is_file():
            with session_lock(session_root):
                _register_remote_cleanup_owner(
                    session_root,
                    Path(addresses["analysis_root"]),
                    str(addresses["project_source"]),
                    Path(addresses["output_path"]),
                )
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
    if "claim_ids" in payload:
        claim_ids = payload.get("claim_ids")
        if not isinstance(claim_ids, list) or not all(
            isinstance(item, str) and item for item in claim_ids
        ):
            errors.append("claim_ids: expected non-empty string array")
    if payload.get("external_source") is not None and not isinstance(
        payload.get("external_source"), bool
    ):
        errors.append("external_source: expected boolean")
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
    error = _non_empty_string_error(payload, "rationale")
    if error:
        errors.append(error)
    if "material" in payload and not isinstance(payload.get("material"), bool):
        errors.append("material: expected boolean")
    rating = payload.get("rating")
    evidence_refs = payload.get("evidence_refs")
    rationale = payload.get("rationale")
    if rating == "SUPPORTED" and isinstance(evidence_refs, list) and not evidence_refs:
        errors.append("SUPPORTED: requires evidence_refs")
    if isinstance(rating, str) and rating in {"NOT_APPLICABLE", "MISSING", "UNKNOWN"} and (
        not isinstance(rationale, str) or not rationale.strip()
    ):
        errors.append(f"{rating}: requires rationale")
    return errors


def _validate_feature(payload: Any) -> list[str]:
    if not isinstance(payload, Mapping):
        return ["expected object"]
    errors = _missing_field_errors(payload, FEATURE_REQUIRED_FIELDS)
    for field in (
        "feature_id",
        "name",
        "feature_type",
        "domain",
        "product_goal",
        "business_object",
        "observable_result",
    ):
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
    if payload.get("state") not in FEATURE_STATES:
        errors.append("state: expected a recognized feature state")
    if payload.get("confidence") not in CONFIDENCE_LEVELS:
        errors.append("confidence: expected High, Medium, or Low")
    system_actor = payload.get("system_actor")
    if system_actor is not None and (not isinstance(system_actor, str) or not system_actor):
        errors.append("system_actor: expected non-empty string or null")
    for field in (
        "roles",
        "surfaces",
        "chain_coverage",
        "availability_conditions",
        "paths",
        "interactions",
        "data_state_effects",
        "external_side_effects",
        "evidence_groups",
        "evidence_refs",
        "contrary_evidence_refs",
        "coverage_refs",
        "unknowns",
        "material_conflicts",
    ):
        error = _type_error(payload, field, list)
        if error:
            errors.append(error)
    for field in (
        "roles",
        "surfaces",
        "paths",
        "evidence_refs",
        "contrary_evidence_refs",
        "coverage_refs",
        "unknowns",
    ):
        errors.extend(_array_item_type_errors(payload, field, str))
    error = _type_error(payload, "production_reachability", Mapping)
    if error:
        errors.append(error)
    reachability = payload.get("production_reachability")
    if isinstance(reachability, Mapping):
        if reachability.get("status") not in {"REACHABLE", "UNREACHABLE", "UNKNOWN"}:
            errors.append("production_reachability.status: expected REACHABLE, UNREACHABLE, or UNKNOWN")
        refs = reachability.get("evidence_refs")
        if not isinstance(refs, list) or not all(isinstance(item, str) and item for item in refs):
            errors.append("production_reachability.evidence_refs: expected string array")
        if reachability.get("status") == "REACHABLE" and not refs:
            errors.append("production_reachability: REACHABLE requires evidence")
    if isinstance(reachability, Mapping) and reachability.get("status") != "REACHABLE":
        assessment = payload.get("dead_code_assessment")
        if not isinstance(assessment, Mapping):
            errors.append("dead_code_assessment: required when reachability is not established")
        else:
            if assessment.get("outcome") not in {"DEAD_CODE", "NOT_DEAD", "UNKNOWN"}:
                errors.append("dead_code_assessment.outcome: expected a recognized outcome")
            checks = assessment.get("checks")
            if not isinstance(checks, Mapping) or set(checks) != REACHABILITY_CHECKS or not all(
                isinstance(value, bool) for value in checks.values()
            ):
                errors.append("dead_code_assessment.checks: incomplete reachability search")
    chain_coverage = payload.get("chain_coverage")
    if isinstance(chain_coverage, list):
        stages = [stage.get("stage") for stage in chain_coverage if isinstance(stage, Mapping)]
        if stages != list(CHAIN_STAGES):
            errors.append("chain_coverage: requires each canonical stage exactly once and in order")
        for index, stage in enumerate(chain_coverage):
            errors.extend(_prefixed(_validate_chain_stage(stage), f"chain_coverage[{index}]"))
    for index, condition in enumerate(payload.get("availability_conditions", [])):
        prefix = f"availability_conditions[{index}]"
        if not isinstance(condition, Mapping):
            errors.append(f"{prefix}: expected object")
            continue
        for field in ("dimension", "condition"):
            if not isinstance(condition.get(field), str) or not condition.get(field):
                errors.append(f"{prefix}.{field}: expected non-empty string")
        if not isinstance(condition.get("supported"), bool):
            errors.append(f"{prefix}.supported: expected boolean")
        if not isinstance(condition.get("evidence_refs"), list):
            errors.append(f"{prefix}.evidence_refs: expected array")
    errors.extend(_array_item_type_errors(payload, "interactions", Mapping))
    errors.extend(_array_item_type_errors(payload, "evidence_groups", Mapping))
    errors.extend(_array_item_type_errors(payload, "material_conflicts", Mapping))
    conflicts = payload.get("material_conflicts")
    if isinstance(conflicts, list):
        conflict_ids: set[str] = set()
        for index, conflict in enumerate(conflicts):
            if not isinstance(conflict, Mapping):
                continue
            prefix = f"material_conflicts[{index}]"
            conflict_id = conflict.get("conflict_id")
            if not isinstance(conflict_id, str) or not conflict_id:
                errors.append(f"{prefix}.conflict_id: expected non-empty string")
            elif conflict_id in conflict_ids:
                errors.append(f"{prefix}.conflict_id: duplicate")
            else:
                conflict_ids.add(conflict_id)
            if not isinstance(conflict.get("comparable_claim"), str) or not conflict.get("comparable_claim"):
                errors.append(f"{prefix}.comparable_claim: expected non-empty string")
            if conflict.get("material") is not True:
                errors.append(f"{prefix}.material: material_conflicts contains only material conflicts")
            refs = conflict.get("evidence_refs")
            if not isinstance(refs, list) or not refs or not all(
                isinstance(item, str) and item for item in refs
            ) or len(refs) != len(set(refs or [])):
                errors.append(f"{prefix}.evidence_refs: expected unique non-empty string array")
    assessment = payload.get("high_impact_assessment")
    if not isinstance(assessment, Mapping):
        errors.append("high_impact_assessment: expected object")
    else:
        required = {
            "is_high_impact", "risk_categories", "second_investigation_required", "rationale"
        }
        if set(assessment) != required:
            errors.append("high_impact_assessment: fields do not match the executable contract")
        is_high = assessment.get("is_high_impact")
        second = assessment.get("second_investigation_required")
        risks = assessment.get("risk_categories")
        rationale = assessment.get("rationale")
        if not isinstance(is_high, bool) or not isinstance(second, bool):
            errors.append("high_impact_assessment: decision flags must be boolean")
        if not isinstance(risks, list) or not all(
            isinstance(item, str) and item in HIGH_IMPACT_RISK_CATEGORIES for item in risks
        ) or len(risks) != len(set(risks or [])):
            errors.append("high_impact_assessment.risk_categories: expected unique canonical risks")
        elif (is_high is True) != bool(risks):
            errors.append("high_impact_assessment: high-impact decision and risks are inconsistent")
        if second is True and is_high is not True:
            errors.append("high_impact_assessment: second investigation requires high impact")
        if not isinstance(rationale, str) or not rationale:
            errors.append("high_impact_assessment.rationale: expected non-empty string")
    structured_fields = {
        "inputs": (
            ("input_id", str),
            ("name", str),
            ("source", str),
            ("required", bool),
            ("evidence_refs", list),
        ),
        "dependencies": (
            ("dependency_id", str),
            ("name", str),
            ("relationship", str),
            ("evidence_refs", list),
        ),
        "non_functional_characteristics": (
            ("characteristic_id", str),
            ("category", str),
            ("scope", str),
            ("current_characteristic", str),
            ("product_intent", str),
            ("intent_delta", str),
            ("metric_or_constraint", str),
            ("validation", str),
            ("state", str),
            ("evidence_refs", list),
            ("unknowns", list),
        ),
    }
    for field, required_fields in structured_fields.items():
        records = payload.get(field, [])
        if not isinstance(records, list):
            errors.append(f"{field}: expected array")
            continue
        id_field = required_fields[0][0]
        seen_ids: set[str] = set()
        for index, record in enumerate(records):
            prefix = f"{field}[{index}]"
            if not isinstance(record, Mapping):
                errors.append(f"{prefix}: expected object")
                continue
            for record_field, expected_type in required_fields:
                value = record.get(record_field)
                if expected_type is str and (not isinstance(value, str) or not value):
                    errors.append(f"{prefix}.{record_field}: expected non-empty string")
                elif expected_type is bool and not isinstance(value, bool):
                    errors.append(f"{prefix}.{record_field}: expected boolean")
                elif expected_type is list and (
                    not isinstance(value, list)
                    or not all(isinstance(item, str) and item for item in value)
                ):
                    errors.append(f"{prefix}.{record_field}: expected non-empty string array")
            record_id = record.get(id_field)
            if isinstance(record_id, str):
                if record_id in seen_ids:
                    errors.append(f"{prefix}.{id_field}: duplicate")
                seen_ids.add(record_id)
            evidence_refs = record.get("evidence_refs")
            if isinstance(evidence_refs, list) and not evidence_refs:
                errors.append(f"{prefix}.evidence_refs: requires evidence")
            if field == "non_functional_characteristics" and record.get("state") not in FEATURE_STATES:
                errors.append(f"{prefix}.state: expected a recognized feature state")
    return errors


def _validate_task_contract(
    task: Mapping[str, Any], session_id: Any, snapshot_id: Any
) -> list[str]:
    errors = _missing_field_errors(task, TASK_REQUIRED_FIELDS)
    for field in (
        "task_id",
        "session_id",
        "snapshot_id",
        "protocol_version",
        "task_type",
        "assigned_subagent_id",
        "creation_reason",
        "priority",
        "independence_group",
        "business_domain",
    ):
        error = _non_empty_string_error(task, field)
        if error:
            errors.append(error)
    if task.get("session_id") != session_id:
        errors.append("session_id: does not match session")
    if snapshot_id is not None and task.get("snapshot_id") != snapshot_id:
        errors.append("snapshot_id: does not match session")
    if task.get("protocol_version") != PROTOCOL_VERSION:
        errors.append("protocol_version: does not match runtime")
    if task.get("status") not in TASK_TRANSITIONS:
        errors.append("status: unknown task status")
    for field in TASK_ARRAY_FIELDS:
        value = task.get(field)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            errors.append(f"{field}: expected string array")
        elif len(value) != len(set(value)):
            errors.append(f"{field}: duplicate item ID")
    assigned_items = set(task.get("assigned_investigation_item_ids", []))
    processed_items = set(task.get("processed_investigation_item_ids", []))
    invalidated_items = set(task.get("invalidated_investigation_item_ids", []))
    if not processed_items.issubset(assigned_items):
        errors.append("processed_investigation_item_ids: item is not assigned")
    if not invalidated_items.issubset(assigned_items):
        errors.append("invalidated_investigation_item_ids: item is not assigned")
    if processed_items.intersection(invalidated_items):
        errors.append("investigation item cannot be both processed and invalidated")
    if not isinstance(task.get("permissions"), Mapping):
        errors.append("permissions: expected object")
    correction_count = task.get("correction_count")
    if (
        not isinstance(correction_count, int)
        or isinstance(correction_count, bool)
        or correction_count not in {0, 1}
    ):
        errors.append("correction_count: expected 0 or 1")
    if not isinstance(task.get("invalidated"), bool):
        errors.append("invalidated: expected boolean")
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
    for field in ("created_at", "updated_at"):
        if field in payload and not _is_datetime_string(payload.get(field)):
            errors.append(f"{field}: expected ISO 8601 date-time")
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
            errors.extend(
                _prefixed(
                    _validate_task_contract(task, session_id, snapshot_id),
                    f"task_registry.{key}",
                )
            )
            if task.get("task_id") != key:
                errors.append(f"task_registry.{key}.task_id: does not match registry key")
            if task.get("session_id") not in {None, session_id}:
                errors.append(f"task_registry.{key}.session_id: does not match session")
            if snapshot_id is not None and task.get("snapshot_id") not in {None, snapshot_id}:
                errors.append(f"task_registry.{key}.snapshot_id: does not match session")
            if task.get("status") not in TASK_TRANSITIONS:
                errors.append(f"task_registry.{key}.status: unknown task status")
            correction_count = task.get("correction_count", 0)
            if (
                not isinstance(correction_count, int)
                or isinstance(correction_count, bool)
                or correction_count not in {0, 1}
            ):
                errors.append(f"task_registry.{key}.correction_count: expected 0 or 1")
            if not isinstance(task.get("invalidated", False), bool):
                errors.append(f"task_registry.{key}.invalidated: expected boolean")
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
                    if permission.get("expected_decision_type") not in {
                        "PERMISSION",
                        "EXTERNAL_ACCESS",
                    }:
                        errors.append(
                            f"task_registry.{key}.permissions.{permission_id}.expected_decision_type: "
                            "expected PERMISSION or EXTERNAL_ACCESS"
                        )
                    requested_at = permission.get("requested_at")
                    if not _is_datetime_string(requested_at):
                        errors.append(
                            f"task_registry.{key}.permissions.{permission_id}.requested_at: "
                            "expected ISO 8601 date-time"
                        )
                    if permission.get("status") == "RESOLVED":
                        if not _is_datetime_string(permission.get("resolved_at")):
                            errors.append(
                                f"task_registry.{key}.permissions.{permission_id}.resolved_at: "
                                "expected ISO 8601 date-time"
                            )
                        if permission.get("outcome") not in {"APPROVED", "DENIED"}:
                            errors.append(
                                f"task_registry.{key}.permissions.{permission_id}.outcome: "
                                "expected APPROVED or DENIED"
                            )
                    decision_id = permission.get("decision_id")
                    if "decision_id" in permission and (
                        not isinstance(decision_id, str) or not decision_id
                    ):
                        errors.append(
                            f"task_registry.{key}.permissions.{permission_id}.decision_id: "
                            "expected non-empty string"
                        )
                    for binding_field in ("action", "target"):
                        binding_value = permission.get(binding_field)
                        if not isinstance(binding_value, str) or not binding_value:
                            errors.append(
                                f"task_registry.{key}.permissions.{permission_id}.{binding_field}: "
                                "expected non-empty string"
                            )
                    scope = permission.get("scope")
                    if not isinstance(scope, list) or not scope or not all(
                        isinstance(item, str) and item for item in scope
                    ):
                        errors.append(
                            f"task_registry.{key}.permissions.{permission_id}.scope: "
                            "expected non-empty string array"
                        )
    artifacts = payload.get("artifact_registry")
    if isinstance(artifacts, Mapping):
        for key, artifact in artifacts.items():
            if not isinstance(artifact, Mapping):
                continue
            if artifact.get("artifact_id") != key:
                errors.append(f"artifact_registry.{key}.artifact_id: does not match registry key")
            errors.extend(
                _artifact_lineage_errors(
                    artifact, payload, prefix=f"artifact_registry.{key}"
                )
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
            if "confirmed_at" in decision and not _is_datetime_string(decision.get("confirmed_at")):
                errors.append(f"{prefix}.confirmed_at: expected ISO 8601 date-time")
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
            decision_type = decision.get("decision_type")
            if decision_type is not None:
                if decision_type not in {
                    "PERMISSION",
                    "EXTERNAL_ACCESS",
                    "HUMAN_REVIEW_BLOCKING",
                }:
                    errors.append(f"{prefix}.decision_type: unknown typed decision")
                for binding_field in ("task_id", "action", "target", "outcome"):
                    value = decision.get(binding_field)
                    if not isinstance(value, str) or not value:
                        errors.append(f"{prefix}.{binding_field}: expected non-empty string")
                scope = decision.get("scope")
                if not isinstance(scope, list) or not scope or not all(
                    isinstance(item, str) and item for item in scope
                ):
                    errors.append(f"{prefix}.scope: expected non-empty string array")
                if decision.get("outcome") not in {"APPROVED", "DENIED"}:
                    errors.append(f"{prefix}.outcome: expected APPROVED or DENIED")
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
            if "recorded_at" in invalidation and not _is_datetime_string(
                invalidation.get("recorded_at")
            ):
                errors.append(f"{prefix}.recorded_at: expected ISO 8601 date-time")
            if not isinstance(invalidation.get("cause"), Mapping):
                errors.append(f"{prefix}.cause: expected object")
            for field in ("artifact_ids", "task_ids"):
                value = invalidation.get(field)
                if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
                    errors.append(f"{prefix}.{field}: expected string array")
    return errors


def _normalized_evidence_path(value: Any) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    normalized = value.replace("\\", "/").strip("/")
    parts = normalized.split("/")
    if not normalized or value.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", value):
        return None
    if any(part in {"", ".", ".."} for part in parts):
        return None
    return "/".join(parts)


def _normalized_command_cwd(value: Any) -> str | None:
    if value == ".":
        return "."
    normalized = _normalized_evidence_path(value)
    if normalized is None or value != normalized or "\\" in value:
        return None
    return normalized


def _resolve_command_read_target(cwd: str, value: Any) -> str | None:
    if value == ".":
        return cwd
    normalized = _normalized_evidence_path(value)
    if normalized is None:
        return None
    return normalized if cwd == "." else f"{cwd}/{normalized}"


def _is_datetime_string(value: Any) -> bool:
    if not isinstance(value, str) or not value:
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def _path_in_scopes(path: str, scopes: Sequence[str]) -> bool:
    normalized = _normalized_evidence_path(path)
    if normalized is None:
        return False
    for scope in scopes:
        normalized_scope = _normalized_evidence_path(scope)
        if normalized_scope is not None and (
            normalized == normalized_scope or normalized.startswith(normalized_scope + "/")
        ):
            return True
    return False


def _path_overlaps_scopes(path: str, scopes: Sequence[str]) -> bool:
    """Return true when a read target is inside, equal to, or contains a scope."""
    normalized = "." if path == "." else _normalized_evidence_path(path)
    if normalized is None:
        return False
    for scope in scopes:
        normalized_scope = _normalized_evidence_path(scope)
        if normalized_scope is None:
            continue
        if normalized == "." or normalized == normalized_scope:
            return True
        if normalized.startswith(normalized_scope + "/"):
            return True
        if normalized_scope.startswith(normalized + "/"):
            return True
    return False


def _has_command_wildcard(value: str) -> bool:
    return any(marker in value for marker in ("*", "?", "[", "]"))


def _valid_decision_ids(session: Mapping[str, Any]) -> set[str]:
    return {
        str(decision["decision_id"])
        for decision in session.get("decisions", [])
        if isinstance(decision, Mapping)
        and decision.get("valid") is True
        and isinstance(decision.get("decision_id"), str)
    }


def _observed_command_risk(argv: Sequence[str]) -> str | None:
    if not argv:
        return "malformed"
    raw_executable = argv[0].replace("\\", "/")
    executable = raw_executable.rsplit("/", 1)[-1].lower()
    if executable.endswith(".exe"):
        executable = executable[:-4]
    lowered = [item.lower() for item in argv]
    if executable in {
        "curl",
        "wget",
        "invoke-webrequest",
        "iwr",
        "invoke-restmethod",
        "irm",
        "ssh",
        "scp",
        "sftp",
        "ftp",
        "gh",
    }:
        return "external"
    if executable == "git":
        remote_actions = {"clone", "fetch", "ls-remote", "pull", "push", "remote"}
        if any(item in remote_actions for item in lowered[1:]):
            return "external"
        mutating_actions = {
            "add", "apply", "am", "branch", "checkout", "cherry-pick", "clean", "commit",
            "merge", "mv", "rebase", "reset", "restore", "revert", "rm", "stash", "switch",
            "tag", "worktree",
        }
        if any(item in mutating_actions for item in lowered[1:]):
            return "forbidden"
        index = 1
        while index < len(lowered) and lowered[index] in {"--no-pager", "--literal-pathspecs"}:
            index += 1
        if index < len(argv) and argv[index] == "-C":
            if index + 1 >= len(lowered) or not argv[index + 1]:
                return "malformed"
            index += 2
        elif index < len(lowered) and lowered[index] == "-c":
            return "execution-hook"
        if index >= len(lowered) or lowered[index] not in {
            "status", "diff", "show", "log", "ls-files", "grep", "rev-parse", "cat-file",
            "check-ignore", "describe", "name-rev", "for-each-ref", "symbolic-ref",
        }:
            return "unknown"
        if any(
            item == "--ext-diff"
            or item == "--textconv"
            or item.startswith("--exec")
            or item.startswith("--open-files-in-pager")
            or item.startswith("--upload-pack")
            for item in lowered[index + 1 :]
        ):
            return "execution-hook"
        return None
    if executable in {"pytest", "cargo", "go", "mvn", "gradle", "gradlew", "dotnet"} and (
        executable == "pytest" or "test" in lowered[1:]
    ):
        return "forbidden"
    if executable in {"npm", "pnpm", "yarn"} and any(
        item in {"test", "build", "start", "install", "serve", "dev"} for item in lowered[1:]
    ):
        return "forbidden"
    if executable in {"pip", "pip3", "poetry"} and any(
        item in {"install", "sync", "update"} for item in lowered[1:]
    ):
        return "forbidden"
    if executable in {
        "cmd", "powershell", "pwsh", "sh", "bash", "python", "python3", "py", "node",
        "ruby", "perl", "wscript", "cscript",
    }:
        return "wrapper"
    if executable in {"make", "ninja", "cmake", "task", "just", "tox", "nox"}:
        return "project-script"
    if "/" in raw_executable or executable.endswith(
        (".py", ".pyw", ".sh", ".ps1", ".js", ".mjs", ".cjs", ".bat", ".cmd")
    ):
        return "project-script"
    if executable == "rg":
        forbidden_rg = {"--pre", "--pre-glob"}
        if any(item in forbidden_rg or item.startswith("--pre=") for item in lowered[1:]):
            return "execution-hook"
        allowed_boolean = {
            "--files", "--line-number", "-n", "--no-heading", "--hidden", "--json",
            "--fixed-strings", "-i", "--ignore-case", "-s", "--case-sensitive", "-w",
            "--word-regexp", "-x", "--line-regexp", "-v", "--invert-match", "--count",
            "--count-matches", "--files-with-matches", "--files-without-match",
        }
        value_options = {
            "-g", "--glob", "-t", "--type", "-e", "--regexp", "--max-count",
            "--max-depth", "--context", "--sort", "--sortr", "-f", "--file",
        }
        index = 1
        while index < len(argv):
            token = argv[index]
            lowered_token = token.lower()
            if token == "--":
                break
            if lowered_token in allowed_boolean:
                index += 1
                continue
            if lowered_token in value_options:
                if index + 1 >= len(argv) or not argv[index + 1]:
                    return "malformed"
                index += 2
                continue
            if token.startswith("-"):
                return "unknown-option"
            index += 1
        return None
    if executable in {"get-content", "gc"}:
        allowed_flags = {"-raw", "-force"}
        value_options = {"-literalpath", "-path", "-totalcount", "-tail", "-encoding"}
        index = 1
        while index < len(argv):
            token = argv[index].lower()
            if token in allowed_flags:
                index += 1
            elif token in value_options:
                if index + 1 >= len(argv) or not argv[index + 1]:
                    return "malformed"
                index += 2
            elif token.startswith("-"):
                return "unknown-option"
            else:
                index += 1
        return None
    if executable in {"get-childitem", "gci"}:
        allowed_flags = {"-recurse", "-force", "-file", "-directory", "-name"}
        value_options = {"-literalpath", "-path", "-filter", "-include", "-exclude", "-depth"}
        index = 1
        while index < len(argv):
            token = argv[index].lower()
            if token in allowed_flags:
                index += 1
            elif token in value_options:
                if index + 1 >= len(argv) or not argv[index + 1]:
                    return "malformed"
                index += 2
            elif token.startswith("-"):
                return "unknown-option"
            else:
                index += 1
        return None
    if executable in {"select-string", "sls"}:
        allowed_flags = {
            "-allmatches", "-casesensitive", "-list", "-notmatch", "-quiet",
            "-simplematch",
        }
        value_options = {"-encoding", "-literalpath", "-path", "-pattern"}
        index = 1
        while index < len(argv):
            token = argv[index].lower()
            if token in allowed_flags:
                index += 1
            elif token in value_options:
                if index + 1 >= len(argv) or not argv[index + 1]:
                    return "malformed"
                index += 2
            elif token.startswith("-"):
                return "unknown-option"
            else:
                index += 1
        return None
    return "unknown"


def _observed_command_read_targets(
    argv: Sequence[str], cwd: str
) -> tuple[list[str], str | None]:
    """Return normalized repository read targets, rejecting ambiguous argv semantics."""
    executable = argv[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    if executable.endswith(".exe"):
        executable = executable[:-4]
    raw_targets: list[str] = []

    if executable == "rg":
        allowed_boolean = {
            "--files", "--line-number", "-n", "--no-heading", "--hidden", "--json",
            "--fixed-strings", "-i", "--ignore-case", "-s", "--case-sensitive", "-w",
            "--word-regexp", "-x", "--line-regexp", "-v", "--invert-match", "--count",
            "--count-matches", "--files-with-matches", "--files-without-match",
        }
        value_options = {
            "-g", "--glob", "-t", "--type", "-e", "--regexp", "--max-count",
            "--max-depth", "--context", "--sort", "--sortr", "-f", "--file",
        }
        files_mode = False
        explicit_pattern = False
        positionals: list[str] = []
        index = 1
        while index < len(argv):
            token = argv[index]
            lowered = token.lower()
            if token == "--":
                positionals.extend(argv[index + 1 :])
                break
            if lowered in allowed_boolean:
                files_mode = files_mode or lowered == "--files"
                index += 1
                continue
            if lowered in value_options:
                value = argv[index + 1]
                if lowered in {"-e", "--regexp"}:
                    explicit_pattern = True
                elif lowered in {"-f", "--file"}:
                    explicit_pattern = True
                    raw_targets.append(value)
                index += 2
                continue
            if token.startswith("-"):
                return [], "unknown or ambiguous rg option"
            positionals.append(token)
            index += 1
        if files_mode or explicit_pattern:
            raw_targets.extend(positionals)
        elif not positionals:
            return [], "rg requires a pattern or --files"
        else:
            raw_targets.extend(positionals[1:])

    elif executable in {"get-content", "gc", "get-childitem", "gci"}:
        if executable in {"get-content", "gc"}:
            allowed_flags = {"-raw", "-force"}
            value_options = {"-literalpath", "-path", "-totalcount", "-tail", "-encoding"}
        else:
            allowed_flags = {"-recurse", "-force", "-file", "-directory", "-name"}
            value_options = {"-literalpath", "-path", "-filter", "-include", "-exclude", "-depth"}
        path_options = {"-literalpath", "-path"}
        index = 1
        while index < len(argv):
            token = argv[index]
            lowered = token.lower()
            if lowered in allowed_flags:
                index += 1
            elif lowered in value_options:
                if lowered in path_options:
                    raw_targets.append(argv[index + 1])
                index += 2
            elif token.startswith("-"):
                return [], f"unknown or ambiguous {executable} option"
            else:
                raw_targets.append(token)
                index += 1

    elif executable in {"select-string", "sls"}:
        allowed_flags = {
            "-allmatches", "-casesensitive", "-list", "-notmatch", "-quiet",
            "-simplematch",
        }
        value_options = {"-encoding", "-literalpath", "-path", "-pattern"}
        path_options = {"-literalpath", "-path"}
        has_pattern = False
        index = 1
        while index < len(argv):
            token = argv[index]
            lowered = token.lower()
            if lowered in allowed_flags:
                index += 1
            elif lowered in value_options:
                has_pattern = has_pattern or lowered == "-pattern"
                if lowered in path_options:
                    raw_targets.append(argv[index + 1])
                index += 2
            else:
                return [], "Select-String requires explicit -Pattern and path options"
        if not has_pattern:
            return [], "Select-String requires explicit -Pattern"

    elif executable == "git":
        index = 1
        while index < len(argv) and argv[index].lower() in {"--no-pager", "--literal-pathspecs"}:
            index += 1
        effective_cwd = cwd
        if index < len(argv) and argv[index] == "-C":
            if index + 1 >= len(argv):
                return [], "git -C requires a read target"
            resolved_git_cwd = _resolve_command_read_target(cwd, argv[index + 1])
            if resolved_git_cwd is None:
                return [], "git -C target is not a normalized relative path"
            effective_cwd = resolved_git_cwd
            index += 2
        if index >= len(argv):
            return [], "git inspection command is missing"
        command = argv[index].lower()
        arguments = list(argv[index + 1 :])
        known_options = {
            "status": {"--short", "-s", "--branch", "-b", "--porcelain", "--ignored"},
            "diff": {"--stat", "--name-only", "--name-status", "--cached", "--staged", "--no-ext-diff"},
            "show": {"--stat", "--name-only", "--name-status", "--oneline", "--no-ext-diff"},
            "log": {"--oneline", "--stat", "--name-only", "--name-status", "--no-decorate"},
            "ls-files": {"--cached", "--deleted", "--modified", "--others", "--ignored", "--stage"},
            "grep": {"-n", "--line-number", "-i", "--ignore-case", "-w", "--word-regexp", "-F", "--fixed-strings"},
            "rev-parse": {"--show-toplevel", "--show-prefix", "--is-inside-work-tree", "--verify", "--short"},
            "cat-file": {"-e", "-p", "-t", "-s"},
            "check-ignore": {"-q", "--quiet", "-v", "--verbose"},
            "describe": {"--always", "--tags", "--contains", "--exact-match"},
            "name-rev": {"--name-only", "--tags", "--always"},
            "for-each-ref": {"--count", "--format", "--sort"},
            "symbolic-ref": {"-q", "--quiet", "--short"},
        }.get(command)
        if known_options is None:
            return [], "unknown git inspection command"
        pathspecs: list[str] = []
        if "--" in arguments:
            separator = arguments.index("--")
            before, pathspecs = arguments[:separator], arguments[separator + 1 :]
        else:
            before = arguments
        value_options = {"--format", "--sort", "--count"}
        resolved_targets: list[str] = []
        selector_count = 0
        semantic_tokens: list[str] = []
        arg_index = 0
        while arg_index < len(before):
            token = before[arg_index]
            lowered = token.lower()
            if lowered in value_options:
                if arg_index + 1 >= len(before):
                    return [], f"git {command} option requires a value"
                arg_index += 2
            elif any(lowered.startswith(option + "=") for option in value_options):
                arg_index += 1
            elif lowered in {item.lower() for item in known_options}:
                arg_index += 1
            elif token.startswith("-"):
                return [], f"unknown or ambiguous git {command} option"
            elif ":" in token:
                if re.match(r"^[A-Za-z]:[\\/]", token) or token.count(":") != 1:
                    return [], "Git semantic argument is an unsafe drive or colon variant"
                if command not in {
                    "diff", "show", "log", "rev-parse", "cat-file", "describe",
                    "name-rev",
                }:
                    return [], f"git {command} does not have a path-bound object-selector position"
                object_name, object_path = token.split(":", 1)
                normalized_object_path = _normalized_evidence_path(object_path)
                if (
                    not object_name
                    or normalized_object_path is None
                    or _has_command_wildcard(object_path)
                ):
                    return [], f"git {command} object selector path is not a precise relative path"
                resolved_targets.append(normalized_object_path)
                selector_count += 1
                arg_index += 1
            elif command in {"show", "log", "rev-parse", "cat-file", "describe", "name-rev", "symbolic-ref", "for-each-ref"}:
                semantic_tokens.append(token)
                arg_index += 1
            else:
                return [], f"git {command} path requires an explicit -- separator"
        for pathspec in pathspecs:
            if ":" in pathspec or _has_command_wildcard(pathspec):
                return [], "git pathspec is not a precise relative path"
            resolved = _resolve_command_read_target(effective_cwd, pathspec)
            if resolved is None:
                return [], "git pathspec is not a normalized relative path"
            resolved_targets.append(resolved)
        if command == "cat-file":
            if selector_count != 1 or semantic_tokens or pathspecs:
                return [], "git cat-file requires exactly one path-bound REV:path selector"
            return resolved_targets, None
        if selector_count:
            if semantic_tokens or pathspecs:
                return [], f"git {command} object selector semantics are ambiguous"
            return resolved_targets, None
        if pathspecs:
            return resolved_targets, None
        if command == "show" and not any(
            token.lower() in {"--stat", "--name-only", "--name-status", "--oneline"}
            for token in before
        ):
            return [], "git show plain object is not path-bound"
        if command in {"status", "diff", "show", "log", "ls-files", "grep", "check-ignore"}:
            return ["."], None
        return [effective_cwd], None
    else:
        return [], "unknown command target semantics"

    if not raw_targets:
        return [cwd], None
    targets: list[str] = []
    for raw_target in raw_targets:
        if _has_command_wildcard(raw_target):
            return [], "read target contains wildcard syntax"
        resolved = _resolve_command_read_target(cwd, raw_target)
        if resolved is None:
            return [], "read target is not a normalized relative path"
        targets.append(resolved)
    return targets, None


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
        "independence_group",
    ):
        error = _non_empty_string_error(payload, field)
        if error:
            errors.append(error)
    if payload.get("suggested_state") not in FEATURE_STATES:
        errors.append("suggested_state: expected a recognized non-final suggestion")
    if payload.get("suggested_confidence") not in CONFIDENCE_LEVELS:
        errors.append("suggested_confidence: expected High, Medium, or Low")
    for field in ("packet_id", "session_id", "snapshot_id", "task_id"):
        error = _non_empty_string_error(payload, field)
        if error:
            errors.append(error)
    array_fields = (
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
        "primary_scope",
        "authorized_lookup_scope",
        "prohibited_scope",
        "permissions",
        "commands_observed",
        "blinded_from_task_ids",
        "discovered_surface_ids",
        "discovery_evidence_refs",
    )
    for field in array_fields:
        error = _type_error(payload, field, list)
        if error:
            errors.append(error)
    for field in (
        "primary_scope",
        "authorized_lookup_scope",
        "prohibited_scope",
        "blinded_from_task_ids",
        "discovered_surface_ids",
        "discovery_evidence_refs",
    ):
        errors.extend(_array_item_type_errors(payload, field, str))
    error = _type_error(payload, "coverage", Mapping)
    if error:
        errors.append(error)
    artifact_revision = payload.get("artifact_revision")
    if (
        not isinstance(artifact_revision, int)
        or isinstance(artifact_revision, bool)
        or artifact_revision < 0
    ):
        errors.append("artifact_revision: expected a non-negative integer")
    error = _non_empty_string_error(payload, "subagent_id")
    if error:
        errors.append(error)
    declarations = payload.get("forbidden_action_declarations")
    declaration_keys = {
        "build",
        "test",
        "start_service",
        "install_dependency",
        "project_script",
        "direct_user_contact",
    }
    if not isinstance(declarations, Mapping) or set(declarations) != declaration_keys:
        errors.append("forbidden_action_declarations: requires the complete declaration set")
    elif any(value is not False for value in declarations.values()):
        errors.append("forbidden_action_declarations: every forbidden action must be false")

    for field in ("session_id", "snapshot_id"):
        if field in payload and field in session and payload[field] != session[field]:
            errors.append(f"{field}: does not match session")
    tasks = session.get("task_registry")
    task = tasks.get(payload.get("task_id")) if isinstance(tasks, Mapping) else None
    if not isinstance(task, Mapping):
        errors.append("task_id: does not identify a current session task")
        task = {}
    elif task.get("invalidated") is True:
        errors.append("task_id: task is invalidated; repartition with a new task_id")
    elif task.get("status") not in {"SUBMITTED", "CORRECTION_REQUESTED", "ACCEPTED"}:
        errors.append("task_id: packet requires a submitted or correction transaction task")
    for field in ("session_id", "snapshot_id"):
        if task and payload.get(field) != task.get(field):
            errors.append(f"{field}: does not match task identity")
    for field in ("primary_scope", "authorized_lookup_scope", "prohibited_scope"):
        if task and payload.get(field) != task.get(field):
            errors.append(f"{field}: does not match the main-Agent assigned task scope")
    if task and payload.get("independence_group") != task.get("independence_group"):
        errors.append("independence_group: does not match task metadata")
    if task and payload.get("blinded_from_task_ids") != task.get("blinded_from_task_ids"):
        errors.append("blinded_from_task_ids: does not match task metadata")
    if task and payload.get("subagent_id") != task.get("assigned_subagent_id"):
        errors.append("subagent_id: does not match the task assigned subagent")
    processed_items = payload.get("processed_investigation_items")
    if isinstance(processed_items, list):
        if not all(isinstance(item, str) and item for item in processed_items):
            errors.append("processed_investigation_items: expected non-empty string IDs")
        if len(processed_items) != len(set(processed_items)):
            errors.append("processed_investigation_items: duplicate item ID")
        assigned_items = set(task.get("assigned_investigation_item_ids", []))
        prior_processed = set(task.get("processed_investigation_item_ids", []))
        invalidated_items = set(task.get("invalidated_investigation_item_ids", []))
        accepted_replay = (
            task.get("status") == "ACCEPTED"
            and task.get("accepted_packet_id") == payload.get("packet_id")
        )
        for item_id in processed_items:
            if item_id not in assigned_items:
                errors.append(
                    f"processed_investigation_items: item {item_id!r} is not assigned to task"
                )
            if item_id in invalidated_items:
                errors.append(
                    f"processed_investigation_items: item {item_id!r} is invalidated"
                )
            if item_id in prior_processed and not accepted_replay:
                errors.append(
                    f"processed_investigation_items: item {item_id!r} is already processed"
                )
            if accepted_replay and item_id not in prior_processed:
                errors.append(
                    f"processed_investigation_items: accepted packet item {item_id!r} is not transaction-recorded"
                )

    authorized_scopes = [
        *payload.get("primary_scope", []),
        *payload.get("authorized_lookup_scope", []),
    ] if all(isinstance(payload.get(field), list) for field in ("primary_scope", "authorized_lookup_scope")) else []
    valid_decisions = _valid_decision_ids(session)
    packet_evidence_ids: set[str] = set()
    for field in ("starting_evidence_refs", "new_evidence_refs"):
        references = payload.get(field)
        if isinstance(references, list):
            for index, reference in enumerate(references):
                prefix = f"{field}[{index}]"
                errors.extend(_prefixed(_validate_evidence_reference(reference), prefix))
                if not isinstance(reference, Mapping):
                    continue
                evidence_id = reference.get("evidence_id")
                if isinstance(evidence_id, str) and evidence_id:
                    if evidence_id in packet_evidence_ids:
                        errors.append(f"{prefix}.evidence_id: duplicate evidence_id")
                    packet_evidence_ids.add(evidence_id)
                path = reference.get("path")
                if _normalized_evidence_path(path) is None:
                    errors.append(f"{prefix}.path: expected normalized relative path")
                elif isinstance(path, str) and _path_in_scopes(
                    path, payload.get("prohibited_scope", [])
                ):
                    errors.append(f"{prefix}.path: prohibited scope takes precedence")
                elif isinstance(path, str) and not _path_in_scopes(path, authorized_scopes):
                    errors.append(f"{prefix}.path: outside authorized read scope")
                if reference.get("snapshot_id") != session.get("snapshot_id"):
                    errors.append(f"{prefix}.snapshot_id: does not match session")
                if reference.get("external_source") is True:
                    decision_id = reference.get("external_access_decision_id")
                    decision = _valid_decision_by_id(session, decision_id)
                    matching_permission = next(
                        (
                            item
                            for item in payload.get("permissions", [])
                            if isinstance(item, Mapping) and item.get("decision_id") == decision_id
                        ),
                        None,
                    )
                    if not isinstance(decision, Mapping) or decision.get("decision_type") != "EXTERNAL_ACCESS":
                        errors.append(f"{prefix}: requires a typed EXTERNAL_ACCESS decision")
                    elif decision.get("outcome") != "APPROVED" or decision.get("conclusion") != "APPROVED":
                        errors.append(f"{prefix}: external access decision outcome must be APPROVED")
                    elif not isinstance(matching_permission, Mapping) or any(
                        decision.get(binding) != matching_permission.get(binding)
                        for binding in ("task_id", "action", "target", "scope")
                        if binding != "task_id"
                    ) or decision.get("task_id") != payload.get("task_id"):
                        errors.append(f"{prefix}: external decision action, target, and scope are not packet-bound")
                    elif isinstance(path, str) and not _path_in_scopes(path, decision.get("scope", [])):
                        errors.append(f"{prefix}: external decision scope does not authorize evidence path")
                origin_task = reference.get("origin_task_id")
                if origin_task in payload.get("blinded_from_task_ids", []):
                    errors.append(f"{prefix}: blinded task evidence or conclusion was exposed")
    discovery_refs = payload.get("discovery_evidence_refs")
    discovered_ids = payload.get("discovered_surface_ids")
    if isinstance(discovered_ids, list):
        if not all(isinstance(surface_id, str) and surface_id for surface_id in discovered_ids):
            errors.append("discovered_surface_ids: expected non-empty string IDs")
        if len(discovered_ids) != len(set(discovered_ids)):
            errors.append("discovered_surface_ids: duplicate surface ID")
    if isinstance(discovery_refs, list):
        if len(discovery_refs) != len(set(discovery_refs)):
            errors.append("discovery_evidence_refs: duplicate evidence reference")
        for evidence_id in discovery_refs:
            if evidence_id not in packet_evidence_ids:
                errors.append(
                    f"discovery_evidence_refs: unknown packet evidence {evidence_id!r}"
                )
    if isinstance(discovered_ids, list) and discovered_ids and not discovery_refs:
        errors.append("discovery_evidence_refs: discovered surfaces require evidence")

    role_ids: set[str] = set()
    role_capabilities: dict[str, set[str]] = {}
    roles = payload.get("roles")
    if isinstance(roles, list):
        expected_role_fields = {"role_id", "capabilities", "evidence_refs"}
        for index, role in enumerate(roles):
            prefix = f"roles[{index}]"
            if not isinstance(role, Mapping):
                errors.append(f"{prefix}: expected object")
                continue
            if set(role) != expected_role_fields:
                errors.append(f"{prefix}: fields do not match the executable role template")
            role_id = role.get("role_id")
            if not isinstance(role_id, str) or not role_id:
                errors.append(f"{prefix}.role_id: expected non-empty string")
                continue
            if role_id in role_ids:
                errors.append(f"{prefix}.role_id: duplicate")
            role_ids.add(role_id)
            capabilities = role.get("capabilities")
            if not isinstance(capabilities, list) or not all(
                isinstance(item, str) and item for item in capabilities
            ) or len(capabilities) != len(set(capabilities or [])):
                errors.append(f"{prefix}.capabilities: expected unique string array")
                capabilities = []
            role_capabilities[role_id] = set(capabilities)
            evidence_refs = role.get("evidence_refs")
            if not isinstance(evidence_refs, list) or not evidence_refs or not all(
                isinstance(item, str) and item in packet_evidence_ids for item in evidence_refs
            ) or len(evidence_refs) != len(set(evidence_refs or [])):
                errors.append(f"{prefix}.evidence_refs: expected unique known packet evidence")

    candidate_ids: set[str] = set()
    candidate_roles: dict[str, set[str]] = {}
    surface_owner: dict[str, str] = {}
    candidates = payload.get("candidate_functions")
    if isinstance(candidates, list):
        expected_candidate_fields = {
            "function_id", "name", "domain", "surface_ids", "roles", "state",
            "production_reachability", "evidence_refs"
        }
        for index, candidate in enumerate(candidates):
            prefix = f"candidate_functions[{index}]"
            if not isinstance(candidate, Mapping):
                errors.append(f"{prefix}: expected object")
                continue
            if set(candidate) != expected_candidate_fields:
                errors.append(f"{prefix}: fields do not match the executable candidate template")
            function_id = candidate.get("function_id")
            if not isinstance(function_id, str) or not function_id:
                errors.append(f"{prefix}.function_id: expected non-empty string")
                continue
            if function_id in candidate_ids:
                errors.append(f"{prefix}.function_id: duplicate")
            candidate_ids.add(function_id)
            for field in ("name", "domain", "state"):
                if not isinstance(candidate.get(field), str) or not candidate.get(field):
                    errors.append(f"{prefix}.{field}: expected non-empty string")
            if candidate.get("production_reachability") not in {
                "REACHABLE", "UNREACHABLE", "UNKNOWN"
            }:
                errors.append(
                    f"{prefix}.production_reachability: expected REACHABLE, UNREACHABLE, or UNKNOWN"
                )
            surface_refs = candidate.get("surface_ids")
            if not isinstance(surface_refs, list) or not all(
                isinstance(item, str) and item for item in surface_refs
            ) or len(surface_refs) != len(set(surface_refs or [])):
                errors.append(f"{prefix}.surface_ids: expected unique string array")
                surface_refs = []
            for surface_id in surface_refs:
                if surface_id not in set(discovered_ids or []):
                    errors.append(f"{prefix}.surface_ids: unknown discovered surface {surface_id!r}")
                previous = surface_owner.get(surface_id)
                if previous is not None and previous != function_id:
                    errors.append(
                        f"{prefix}.surface_ids: surface {surface_id!r} is shared with {previous!r}; "
                        "use granular observable-entry surface IDs"
                    )
                else:
                    surface_owner[surface_id] = function_id
            function_roles = candidate.get("roles")
            if not isinstance(function_roles, list) or not all(
                isinstance(item, str) and item for item in function_roles
            ) or len(function_roles) != len(set(function_roles or [])):
                errors.append(f"{prefix}.roles: expected unique string array")
                function_roles = []
            candidate_roles[function_id] = set(function_roles)
            for role_id in function_roles:
                if role_id not in role_ids:
                    errors.append(f"{prefix}.roles: unknown packet role {role_id!r}")
            evidence_refs = candidate.get("evidence_refs")
            if not isinstance(evidence_refs, list) or not evidence_refs or not all(
                isinstance(item, str) and item in packet_evidence_ids for item in evidence_refs
            ) or len(evidence_refs) != len(set(evidence_refs or [])):
                errors.append(f"{prefix}.evidence_refs: expected unique known packet evidence")

    for role_id, capabilities in role_capabilities.items():
        expected = {
            function_id
            for function_id, assigned_roles in candidate_roles.items()
            if role_id in assigned_roles
        }
        if not capabilities.issubset(candidate_ids):
            errors.append(f"roles[{role_id}].capabilities: unknown candidate function")
        if capabilities != expected:
            errors.append(
                f"roles[{role_id}].capabilities: does not match candidate function role assignments"
            )

    isolated_capabilities = payload.get("isolated_capabilities")
    if isinstance(isolated_capabilities, list):
        expected_isolated_fields = {"capability", "state", "evidence_refs"}
        seen_capabilities: set[str] = set()
        for index, isolated in enumerate(isolated_capabilities):
            prefix = f"isolated_capabilities[{index}]"
            if not isinstance(isolated, Mapping):
                errors.append(f"{prefix}: expected object")
                continue
            if set(isolated) != expected_isolated_fields:
                errors.append(f"{prefix}: fields do not match the executable isolated template")
            capability = isolated.get("capability")
            if not isinstance(capability, str) or not capability:
                errors.append(f"{prefix}.capability: expected non-empty string")
            elif capability in seen_capabilities:
                errors.append(f"{prefix}.capability: duplicate")
            else:
                seen_capabilities.add(capability)
            if not isinstance(isolated.get("state"), str) or not isolated.get("state"):
                errors.append(f"{prefix}.state: expected non-empty string")
            evidence_refs = isolated.get("evidence_refs")
            if not isinstance(evidence_refs, list) or not evidence_refs or not all(
                isinstance(item, str) and item in packet_evidence_ids for item in evidence_refs
            ) or len(evidence_refs) != len(set(evidence_refs or [])):
                errors.append(f"{prefix}.evidence_refs: expected unique known packet evidence")

    permissions = payload.get("permissions")
    task_permissions = task.get("permissions") if isinstance(task, Mapping) else None
    if isinstance(permissions, list):
        for index, permission in enumerate(permissions):
            prefix = f"permissions[{index}]"
            if not isinstance(permission, Mapping):
                errors.append(f"{prefix}: expected object")
                continue
            permission_id = permission.get("permission_id")
            source = task_permissions.get(permission_id) if isinstance(task_permissions, Mapping) else None
            if not isinstance(source, Mapping) or source.get("status") != "RESOLVED":
                errors.append(f"{prefix}: permission is not resolved by the main Agent")
            elif permission.get("decision_id") != source.get("decision_id"):
                errors.append(f"{prefix}.decision_id: does not match resolved permission")
            elif permission.get("decision_id") not in valid_decisions:
                errors.append(f"{prefix}.decision_id: does not identify a valid decision")
            elif source.get("outcome") != "APPROVED" or permission.get("outcome") != "APPROVED":
                errors.append(f"{prefix}: permission outcome must be APPROVED")
            else:
                decision = _valid_decision_by_id(session, permission.get("decision_id"))
                expected_type = source.get("expected_decision_type")
                if (
                    not isinstance(decision, Mapping)
                    or expected_type not in {"PERMISSION", "EXTERNAL_ACCESS"}
                    or decision.get("decision_type") != expected_type
                    or not _is_datetime_string(source.get("requested_at"))
                    or not _is_datetime_string(source.get("resolved_at"))
                ):
                    errors.append(f"{prefix}: permission is not backed by a typed event chain")
                elif decision.get("decision_type") not in {
                    "PERMISSION",
                    "EXTERNAL_ACCESS",
                }:
                    errors.append(f"{prefix}: permission requires a typed authorization decision")
                elif decision.get("outcome") != "APPROVED" or decision.get("conclusion") != "APPROVED":
                    errors.append(f"{prefix}: authorization decision outcome must be APPROVED")
                elif any(
                    decision.get(field) != permission.get(field)
                    for field in ("action", "target", "scope")
                ) or decision.get("task_id") != payload.get("task_id"):
                    errors.append(f"{prefix}: decision action, target, and scope are not packet-bound")

    commands = payload.get("commands_observed")
    if isinstance(commands, list):
        for index, command in enumerate(commands):
            prefix = f"commands_observed[{index}]"
            if not isinstance(command, Mapping):
                errors.append(f"{prefix}: expected object")
                continue
            if command.get("actor") != payload.get("subagent_id"):
                errors.append(f"{prefix}.actor: does not belong to packet task subagent")
            kind = command.get("kind")
            if kind in FORBIDDEN_SUBAGENT_ACTIONS and command.get("executed") is True:
                errors.append(f"{prefix}: forbidden Subagent action {command.get('kind')}")
            elif kind not in COMMAND_KINDS:
                errors.append(f"{prefix}.kind: unknown command kind")
            argv = command.get("argv")
            cwd = _normalized_command_cwd(command.get("cwd"))
            if cwd is None:
                errors.append(
                    f"{prefix}.cwd: expected normalized path relative to analysis_root"
                )
            if not isinstance(argv, list) or not all(isinstance(item, str) and item for item in argv):
                errors.append(f"{prefix}.argv: expected string array")
            elif command.get("executed") is not True:
                errors.append(f"{prefix}.executed: expected true for an observed command")
            else:
                risk = _observed_command_risk(argv)
                if risk is not None:
                    errors.append(
                        f"{prefix}.argv: safe-read allowlist rejected {risk} command semantics"
                    )
                elif cwd is not None:
                    targets, target_error = _observed_command_read_targets(argv, cwd)
                    if target_error is not None:
                        errors.append(f"{prefix}.argv: command read target: {target_error}")
                    else:
                        for target in targets:
                            if _path_overlaps_scopes(
                                target, payload.get("prohibited_scope", [])
                            ):
                                errors.append(
                                    f"{prefix}.argv: command read target {target!r} is prohibited"
                                )
                            elif not _path_in_scopes(target, authorized_scopes):
                                errors.append(
                                    f"{prefix}.argv: command read target {target!r} is outside authorized scope"
                                )

    referrals = payload.get("referrals")
    referral_ids: set[str] = set()
    if isinstance(referrals, list):
        for index, referral in enumerate(referrals):
            prefix = f"referrals[{index}]"
            if not isinstance(referral, Mapping):
                errors.append(f"{prefix}: expected object")
                continue
            referral_id = referral.get("referral_id")
            if not isinstance(referral_id, str) or not referral_id:
                errors.append(f"{prefix}.referral_id: expected non-empty string")
            else:
                if referral_id in referral_ids:
                    errors.append(f"{prefix}.referral_id: duplicate referral_id")
                referral_ids.add(referral_id)
            if referral.get("classification") != "PENDING_MAIN":
                errors.append(f"{prefix}.classification: only PENDING_MAIN may await main-Agent classification")
    observations = payload.get("boundary_observations")
    if isinstance(observations, list):
        for index, observation in enumerate(observations):
            if not isinstance(observation, Mapping) or observation.get("referral_id") not in referral_ids:
                errors.append(f"boundary_observations[{index}]: boundary observation requires a referral")
    return errors


def _graph_forward_claims(
    payload: Mapping[str, Any], session: Mapping[str, Any]
) -> dict[str, set[str]]:
    """Return the canonical evidence reverse index implied by graph forward links."""
    claims_by_evidence: dict[str, set[str]] = {}

    def bind(claim_id: Any, evidence_refs: Any) -> None:
        if not isinstance(claim_id, str) or not claim_id or not isinstance(evidence_refs, list):
            return
        for evidence_id in evidence_refs:
            if isinstance(evidence_id, str) and evidence_id:
                claims_by_evidence.setdefault(evidence_id, set()).add(claim_id)

    for role in payload.get("roles", []):
        if isinstance(role, Mapping):
            bind(f"role:{role.get('role_id')}", role.get("evidence_refs"))
    for container in ("current_features", "non_current_functions"):
        for feature in payload.get(container, []):
            if not isinstance(feature, Mapping):
                continue
            feature_id = feature.get("feature_id")
            if not isinstance(feature_id, str) or not feature_id:
                continue
            bind(feature_id, feature.get("evidence_refs"))
            reachability = feature.get("production_reachability")
            if isinstance(reachability, Mapping):
                bind(f"{feature_id}:reachability", reachability.get("evidence_refs"))
            bind(f"{feature_id}:contrary", feature.get("contrary_evidence_refs"))
            for stage in feature.get("chain_coverage", []):
                if isinstance(stage, Mapping):
                    bind(
                        f"{feature_id}:chain:{stage.get('stage')}",
                        stage.get("evidence_refs"),
                    )
            for group in feature.get("evidence_groups", []):
                if not isinstance(group, Mapping):
                    continue
                for claim_id in group.get("claim_ids", []):
                    bind(claim_id, group.get("evidence_refs"))
            for interaction in feature.get("interactions", []):
                if isinstance(interaction, Mapping):
                    bind(
                        f"{feature_id}:interaction:{interaction.get('interaction_id')}",
                        interaction.get("evidence_refs"),
                    )
            for index, condition in enumerate(feature.get("availability_conditions", [])):
                if isinstance(condition, Mapping):
                    bind(
                        f"{feature_id}:availability:{index}",
                        condition.get("evidence_refs"),
                    )
            for field, id_field, segment in (
                ("inputs", "input_id", "input"),
                ("dependencies", "dependency_id", "dependency"),
                ("non_functional_characteristics", "characteristic_id", "nfr"),
            ):
                for record in feature.get(field, []):
                    if isinstance(record, Mapping):
                        bind(
                            f"{feature_id}:{segment}:{record.get(id_field)}",
                            record.get("evidence_refs"),
                        )
    for isolated in payload.get("isolated_evidence", []):
        if not isinstance(isolated, Mapping):
            continue
        isolated_id = isolated.get("feature_id", isolated.get("item_id"))
        claim_id = f"isolated:{isolated_id}"
        bind(claim_id, isolated.get("evidence_refs"))
        reachability = isolated.get("production_reachability_search")
        if isinstance(reachability, Mapping):
            bind(claim_id, reachability.get("evidence_refs"))
    coverage = payload.get("coverage")
    if isinstance(coverage, Mapping):
        accepted_packets = {
            packet.get("packet_id"): packet
            for packet in payload.get("accepted_packets", [])
            if isinstance(packet, Mapping) and isinstance(packet.get("packet_id"), str)
        }
        artifact_registry = session.get("artifact_registry")
        for source in coverage.get("discovery_source_refs", []):
            if not isinstance(source, Mapping):
                continue
            source_record: Mapping[str, Any] | None = None
            if source.get("source_type") == "ACCEPTED_PACKET":
                candidate = accepted_packets.get(source.get("source_id"))
                source_record = candidate if isinstance(candidate, Mapping) else None
            elif source.get("source_type") == "SESSION_INVENTORY" and isinstance(
                artifact_registry, Mapping
            ):
                candidate = artifact_registry.get(source.get("source_id"))
                source_record = candidate if isinstance(candidate, Mapping) else None
            discovered = (
                source_record.get("discovered_surface_ids", [])
                if isinstance(source_record, Mapping)
                else []
            )
            for surface_id in discovered:
                bind(f"surface-discovery:{surface_id}", source.get("evidence_refs"))
    return claims_by_evidence


def repair_graph_mechanics(
    payload: MutableMapping[str, Any], session: MutableMapping[str, Any]
) -> list[str]:
    """Repair only graph fields that are uniquely derivable from existing semantic records."""
    changes: list[str] = []
    items = [
        item
        for item in payload.get("investigation_items", [])
        if isinstance(item, Mapping)
    ]
    item_ids = {
        str(item["item_id"])
        for item in items
        if isinstance(item.get("item_id"), str) and item.get("item_id")
    }
    task_registry = session.get("task_registry")
    if isinstance(task_registry, MutableMapping):
        for item in items:
            item_id = item.get("item_id")
            owner_id = item.get("owner_task_id")
            owner = task_registry.get(owner_id) if isinstance(owner_id, str) else None
            if (
                isinstance(item_id, str)
                and item_id
                and isinstance(owner, MutableMapping)
                and owner.get("invalidated") is not True
            ):
                assigned = owner.get("assigned_investigation_item_ids")
                if isinstance(assigned, list) and item_id not in assigned:
                    assigned.append(item_id)
                    changes.append(f"task:{owner_id}:assigned:{item_id}")

    container_names = {
        "current_features": "CURRENT_FEATURE",
        "non_current_functions": "NON_CURRENT_FUNCTION",
    }
    for container, primary_container in container_names.items():
        for feature in payload.get(container, []):
            if not isinstance(feature, MutableMapping):
                continue
            refs = feature.get("coverage_refs")
            if not isinstance(refs, list) or all(ref in item_ids for ref in refs):
                continue
            feature_id = feature.get("feature_id")
            matching = sorted(
                str(item["item_id"])
                for item in items
                if item.get("primary_container") == primary_container
                and item.get("primary_id") == feature_id
                and isinstance(item.get("item_id"), str)
            )
            if matching:
                feature["coverage_refs"] = matching
                changes.append(f"{container}:{feature_id}:coverage_refs")

    claims_by_evidence = _graph_forward_claims(payload, session)
    for reference in payload.get("canonical_evidence", []):
        if not isinstance(reference, MutableMapping):
            continue
        evidence_id = reference.get("evidence_id")
        expected = sorted(claims_by_evidence.get(str(evidence_id), set()))
        if reference.get("claim_ids") != expected:
            reference["claim_ids"] = expected
            changes.append(f"canonical_evidence:{evidence_id}:claim_ids")

    coverage = payload.get("coverage")
    if isinstance(coverage, MutableMapping):
        expected_primary = {
            "current": len(payload.get("current_features", [])),
            "non_current": len(payload.get("non_current_functions", [])),
            "isolated": len(payload.get("isolated_evidence", [])),
        }
        expected_primary["total"] = sum(expected_primary.values())
        expected_scalars: dict[str, Any] = {
            "primary_container_counts": expected_primary,
            "feature_count": expected_primary["current"] + expected_primary["non_current"],
            "evidence_count": len(
                {
                    reference.get("evidence_id")
                    for reference in payload.get("canonical_evidence", [])
                    if isinstance(reference, Mapping)
                    and isinstance(reference.get("evidence_id"), str)
                }
            ),
        }
        terminal_to_count = {
            "CURRENT_FEATURE": "mapped",
            "NON_CURRENT_FUNCTION": "mapped",
            "ISOLATED_EVIDENCE": "isolated",
            "EXCLUDED": "excluded",
            "BLOCKED": "blocked",
            "NOT_PRODUCT": "excluded",
            "UNRESOLVED": "unresolved",
        }
        surface_counts: dict[str, dict[str, int]] = {}
        for surface in payload.get("surfaces", []):
            if not isinstance(surface, Mapping) or not isinstance(surface.get("surface_type"), str):
                continue
            actual = surface_counts.setdefault(
                str(surface["surface_type"]),
                {
                    key: 0
                    for key in (
                        "discovered",
                        "scanned",
                        "mapped",
                        "isolated",
                        "excluded",
                        "blocked",
                        "unresolved",
                    )
                },
            )
            actual["discovered"] += 1
            actual["scanned"] += 1
            count_key = terminal_to_count.get(str(surface.get("terminal_classification")))
            if count_key is not None:
                actual[count_key] += 1
        expected_scalars["surface_counts"] = surface_counts
        blocked_counts: dict[str, int] = {}
        for item in items:
            blocked = item.get("blocked")
            category = blocked.get("reason_category") if isinstance(blocked, Mapping) else None
            if item.get("terminal_classification") == "BLOCKED" and category in BLOCKED_REASON_CATEGORIES:
                blocked_counts[str(category)] = blocked_counts.get(str(category), 0) + 1
        expected_scalars["blocked_counts"] = blocked_counts
        for field, expected in expected_scalars.items():
            if coverage.get(field) != expected:
                coverage[field] = expected
                changes.append(f"coverage:{field}")
    return changes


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
            elif not _is_datetime_string(metadata.get(field)):
                errors.append(f"metadata.{field}: expected ISO 8601 date-time")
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
    evidence_by_id: dict[str, Mapping[str, Any]] = {}
    canonical_locations: dict[tuple[Any, ...], str] = {}
    if isinstance(references, list):
        for index, reference in enumerate(references):
            errors.extend(
                _prefixed(_validate_evidence_reference(reference), f"canonical_evidence[{index}]")
            )
            if not isinstance(reference, Mapping):
                continue
            evidence_id = reference.get("evidence_id")
            if isinstance(evidence_id, str):
                if evidence_id in evidence_by_id:
                    errors.append(f"canonical_evidence[{index}].evidence_id: duplicate")
                evidence_by_id[evidence_id] = reference
            location = tuple(
                reference.get(field)
                for field in (
                    "snapshot_id",
                    "path",
                    "symbol",
                    "line_start",
                    "line_end",
                    "evidence_type",
                )
            )
            previous = canonical_locations.get(location)
            if previous is not None and previous != evidence_id:
                errors.append(
                    f"canonical_evidence[{index}]: duplicate canonical evidence location for {previous}"
                )
            elif isinstance(evidence_id, str):
                canonical_locations[location] = evidence_id
            if reference.get("snapshot_id") != session.get("snapshot_id"):
                errors.append(f"canonical_evidence[{index}].snapshot_id: does not match session")
            path = reference.get("path")
            if _normalized_evidence_path(path) is None:
                errors.append(
                    f"canonical_evidence[{index}].path: expected normalized relative path"
                )
            if reference.get("external_source") is True:
                decision = _valid_decision_by_id(
                    session, reference.get("external_access_decision_id")
                )
                if (
                    not isinstance(decision, Mapping)
                    or decision.get("decision_type") != "EXTERNAL_ACCESS"
                    or decision.get("outcome") != "APPROVED"
                    or decision.get("conclusion") != "APPROVED"
                ):
                    errors.append(
                        f"canonical_evidence[{index}]: external access requires approved typed decision"
                    )
                else:
                    for field, evidence_field in (
                        ("task_id", "external_task_id"),
                        ("action", "external_action"),
                        ("target", "external_target"),
                    ):
                        if reference.get(evidence_field) != decision.get(field):
                            errors.append(
                                f"canonical_evidence[{index}].{evidence_field}: external access binding mismatch"
                            )
                    if isinstance(path, str) and not _path_in_scopes(
                        path, decision.get("scope", [])
                    ):
                        errors.append(
                            f"canonical_evidence[{index}].path: outside external access scope"
                        )
    packets = payload.get("accepted_packets")
    accepted_packet_by_id: dict[str, Mapping[str, Any]] = {}
    accepted_packet_by_task: dict[str, Mapping[str, Any]] = {}
    if isinstance(packets, list):
        for index, packet in enumerate(packets):
            errors.extend(_prefixed(validate_packet(packet, session), f"accepted_packets[{index}]"))
            if not isinstance(packet, Mapping):
                continue
            packet_id = packet.get("packet_id")
            task_id = packet.get("task_id")
            if isinstance(packet_id, str):
                if packet_id in accepted_packet_by_id:
                    errors.append(f"accepted_packets[{index}].packet_id: duplicate packet_id")
                accepted_packet_by_id[packet_id] = packet
            if isinstance(task_id, str):
                if task_id in accepted_packet_by_task:
                    errors.append(f"accepted_packets[{index}]: one accepted packet is allowed per task")
                accepted_packet_by_task[task_id] = packet
                registry = session.get("task_registry")
                task = registry.get(task_id) if isinstance(registry, Mapping) else None
                if not isinstance(task, Mapping) or task.get("status") != "ACCEPTED":
                    errors.append(f"accepted_packets[{index}].task_id: task is not ACCEPTED")
                else:
                    digest = _canonical_digest(packet)
                    if task.get("accepted_packet_id") != packet_id:
                        errors.append(f"accepted_packets[{index}]: accepted_packet_id does not match task")
                    if task.get("accepted_packet_digest") != digest:
                        errors.append(f"accepted_packets[{index}]: accepted packet digest does not match task")
                    if task.get("accepted_packet_artifact_revision") != packet.get("artifact_revision"):
                        errors.append(
                            f"accepted_packets[{index}]: accepted packet artifact_revision does not match task"
                        )
    registry = session.get("task_registry")
    if isinstance(registry, Mapping):
        for task_id, task in registry.items():
            if (
                isinstance(task, Mapping)
                and task.get("accepted_packet_id") is not None
                and task_id not in accepted_packet_by_task
            ):
                errors.append(f"accepted_packets: task {task_id} accepted packet is missing from graph")
    error = _type_error(payload, "coverage", Mapping)
    if error:
        errors.append(error)
    claim_forward_evidence: dict[str, set[str]] = {}

    def require_reverse(evidence_id: Any, claim_id: str, context: str) -> None:
        reference = evidence_by_id.get(str(evidence_id))
        if reference is None:
            errors.append(f"{context}: unknown canonical evidence {evidence_id!r}")
            return
        claim_ids = reference.get("claim_ids")
        if not isinstance(claim_ids, list) or claim_id not in claim_ids:
            errors.append(f"{context}: canonical evidence lacks reverse link to {claim_id}")

    def register_forward(claim_id: str, evidence_refs: Any) -> None:
        if not isinstance(evidence_refs, list):
            return
        claim_forward_evidence.setdefault(claim_id, set()).update(
            str(evidence_id)
            for evidence_id in evidence_refs
            if isinstance(evidence_id, str) and evidence_id
        )

    roles = payload.get("roles")
    role_ids: set[str] = set()
    if isinstance(roles, list):
        required_role_fields = {
            "role_id",
            "name",
            "actor_type",
            "responsibilities",
            "goals",
            "permissions",
            "data_scope",
            "accessible_domains",
            "common_features",
            "distinct_features",
            "evidence_refs",
            "placeholder",
            "investigation_status",
        }
        for index, role in enumerate(roles):
            if not isinstance(role, Mapping):
                continue
            prefix = f"roles[{index}]"
            missing = required_role_fields.difference(role)
            if missing:
                errors.append(f"{prefix}: missing role fields: {', '.join(sorted(missing))}")
            role_id = role.get("role_id")
            if not isinstance(role_id, str) or not role_id:
                errors.append(f"{prefix}.role_id: expected non-empty string")
                continue
            if role_id in role_ids:
                errors.append(f"{prefix}.role_id: duplicate")
            role_ids.add(role_id)
            if role.get("actor_type") not in {"human", "system"}:
                errors.append(f"{prefix}.actor_type: expected human or system")
            if role.get("investigation_status") not in {"PENDING", "COMPLETE"}:
                errors.append(f"{prefix}.investigation_status: expected PENDING or COMPLETE")
            if not isinstance(role.get("placeholder"), bool):
                errors.append(f"{prefix}.placeholder: expected boolean")
            for field in (
                "responsibilities",
                "goals",
                "permissions",
                "accessible_domains",
                "common_features",
                "distinct_features",
                "evidence_refs",
            ):
                value = role.get(field)
                if not isinstance(value, list) or not all(
                    isinstance(item, str) and item for item in value
                ):
                    errors.append(f"{prefix}.{field}: expected string array")
                elif len(value) != len(set(value)):
                    errors.append(f"{prefix}.{field}: duplicate reference")
            if not isinstance(role.get("data_scope"), str) or not role.get("data_scope"):
                errors.append(f"{prefix}.data_scope: expected non-empty string")
            for evidence_id in role.get("evidence_refs", []):
                require_reverse(evidence_id, f"role:{role_id}", f"{prefix}.evidence_refs")
            register_forward(f"role:{role_id}", role.get("evidence_refs"))
            if role.get("placeholder") is True and role.get("investigation_status") != "COMPLETE":
                errors.append(f"{prefix}: placeholder role requires completed focused investigation")

    all_feature_ids: dict[str, str] = {}
    feature_by_id: dict[str, Mapping[str, Any]] = {}
    valid_claim_ids: set[str] = {f"role:{role_id}" for role_id in role_ids}
    for container in ("current_features", "non_current_functions"):
        features = payload.get(container)
        if not isinstance(features, list):
            continue
        for index, feature in enumerate(features):
            if not isinstance(feature, Mapping):
                continue
            prefix = f"{container}[{index}]"
            feature_id = feature.get("feature_id")
            if not isinstance(feature_id, str) or not feature_id:
                continue
            if feature_id in all_feature_ids:
                errors.append(
                    f"{prefix}.feature_id: duplicate feature_id across primary container {all_feature_ids[feature_id]}"
                )
                errors.append(f"{prefix}: record occurs in more than one primary container")
            all_feature_ids[feature_id] = container
            feature_by_id[feature_id] = feature
            valid_claim_ids.update(
                {feature_id, f"{feature_id}:reachability", f"{feature_id}:contrary"}
            )
            feature_roles = feature.get("roles")
            if isinstance(feature_roles, list):
                for role_id in feature_roles:
                    if role_id not in role_ids:
                        errors.append(f"{prefix}.roles: unknown role {role_id!r}")
                if not feature_roles and not feature.get("system_actor"):
                    errors.append(f"{prefix}: requires a role or system actor")
            reachability = feature.get("production_reachability")
            reachability_status = (
                reachability.get("status") if isinstance(reachability, Mapping) else None
            )
            state = feature.get("state")
            confidence = feature.get("confidence")
            if state == "Implemented" and reachability_status != "REACHABLE":
                errors.append(f"{prefix}: Implemented requires REACHABLE production reachability")
            if container == "current_features" and reachability_status != "REACHABLE":
                errors.append(f"{prefix}: current primary container requires production reachability")
            if container == "non_current_functions" and reachability_status == "REACHABLE":
                errors.append(f"{prefix}: reachable code takes priority and belongs in current_features")
            material_ratings = [
                stage.get("rating")
                for stage in feature.get("chain_coverage", [])
                if isinstance(stage, Mapping)
                and stage.get("material", True) is True
                and isinstance(stage.get("rating"), str)
            ]
            if state == "Implemented" and any(
                rating in {"MISSING", "UNKNOWN"} for rating in material_ratings
            ):
                errors.append(f"{prefix}: Implemented cannot have a material MISSING or UNKNOWN chain stage")
            if state == "Partially implemented" and (
                reachability_status != "REACHABLE" or "MISSING" not in material_ratings
            ):
                errors.append(
                    f"{prefix}: Partially implemented requires reachability and a material MISSING stage"
                )
            if "UNKNOWN" in material_ratings:
                if confidence != "Low":
                    errors.append(f"{prefix}: material UNKNOWN requires Low confidence")
                research_complete = any(
                    isinstance(item, Mapping)
                    and item.get("item_type") == "deep-research"
                    and item.get("status") == "COMPLETE"
                    and feature_id in item.get("affected_feature_ids", [])
                    for item in payload.get("investigation_items", [])
                )
                if (
                    not research_complete
                    and session.get("current_phase") != "EVIDENCE_ADJUDICATION"
                ):
                    errors.append(f"{prefix}: material UNKNOWN requires completed deep-research")
            if reachability_status == "UNKNOWN" and confidence != "Low":
                errors.append(f"{prefix}: unresolved dynamic reachability requires Low confidence")
            for evidence_id in feature.get("evidence_refs", []):
                require_reverse(evidence_id, feature_id, f"{prefix}.evidence_refs")
            register_forward(feature_id, feature.get("evidence_refs"))
            if isinstance(reachability, Mapping):
                for evidence_id in reachability.get("evidence_refs", []):
                    require_reverse(
                        evidence_id, f"{feature_id}:reachability", f"{prefix}.production_reachability"
                    )
                register_forward(
                    f"{feature_id}:reachability", reachability.get("evidence_refs")
                )
            for evidence_id in feature.get("contrary_evidence_refs", []):
                require_reverse(evidence_id, f"{feature_id}:contrary", f"{prefix}.contrary_evidence_refs")
            register_forward(f"{feature_id}:contrary", feature.get("contrary_evidence_refs"))
            for stage in feature.get("chain_coverage", []):
                if isinstance(stage, Mapping):
                    claim_id = f"{feature_id}:chain:{stage.get('stage')}"
                    valid_claim_ids.add(claim_id)
                    for evidence_id in stage.get("evidence_refs", []):
                        require_reverse(evidence_id, claim_id, f"{prefix}.chain_coverage")
                    register_forward(claim_id, stage.get("evidence_refs"))
            groups: dict[str, Mapping[str, Any]] = {}
            for group in feature.get("evidence_groups", []):
                if not isinstance(group, Mapping) or not isinstance(group.get("group_id"), str):
                    continue
                group_id = str(group["group_id"])
                if group_id in groups:
                    errors.append(f"{prefix}.evidence_groups: duplicate group_id {group_id}")
                groups[group_id] = group
            for group_id, group in groups.items():
                claim_ids = group.get("claim_ids")
                if not isinstance(claim_ids, list) or not claim_ids:
                    errors.append(f"{prefix}.evidence_groups[{group_id}]: requires claim_ids")
                    continue
                for evidence_id in group.get("evidence_refs", []):
                    for claim_id in claim_ids:
                        if isinstance(claim_id, str):
                            require_reverse(evidence_id, claim_id, f"{prefix}.evidence_groups[{group_id}]")
                            register_forward(claim_id, group.get("evidence_refs"))
            for interaction in feature.get("interactions", []):
                if not isinstance(interaction, Mapping):
                    continue
                interaction_id = interaction.get("interaction_id")
                claim_id = f"{feature_id}:interaction:{interaction_id}"
                valid_claim_ids.add(claim_id)
                direct_refs = interaction.get("evidence_refs")
                inherited = interaction.get("inherited_evidence_group_id")
                independent = interaction.get("independent_claims")
                if not isinstance(interaction_id, str) or not interaction_id:
                    errors.append(f"{prefix}.interactions: interaction_id is required")
                if not isinstance(direct_refs, list) or not isinstance(independent, list):
                    errors.append(f"{prefix}.interactions[{interaction_id}]: malformed evidence fields")
                    continue
                if independent and not direct_refs:
                    errors.append(
                        f"{prefix}.interactions[{interaction_id}]: independent claim requires direct evidence"
                    )
                if not direct_refs and inherited not in groups:
                    errors.append(
                        f"{prefix}.interactions[{interaction_id}]: missing direct or hierarchical evidence"
                    )
                for evidence_id in direct_refs:
                    require_reverse(evidence_id, claim_id, f"{prefix}.interactions[{interaction_id}]")
                register_forward(claim_id, direct_refs)
            for condition_index, condition in enumerate(feature.get("availability_conditions", [])):
                if not isinstance(condition, Mapping):
                    continue
                claim_id = f"{feature_id}:availability:{condition_index}"
                valid_claim_ids.add(claim_id)
                for evidence_id in condition.get("evidence_refs", []):
                    require_reverse(evidence_id, claim_id, f"{prefix}.availability_conditions")
                register_forward(claim_id, condition.get("evidence_refs"))
            for field, id_field, claim_segment in (
                ("inputs", "input_id", "input"),
                ("dependencies", "dependency_id", "dependency"),
                (
                    "non_functional_characteristics",
                    "characteristic_id",
                    "nfr",
                ),
            ):
                for record_index, record in enumerate(feature.get(field, [])):
                    if not isinstance(record, Mapping):
                        continue
                    record_id = record.get(id_field)
                    if not isinstance(record_id, str) or not record_id:
                        continue
                    claim_id = f"{feature_id}:{claim_segment}:{record_id}"
                    valid_claim_ids.add(claim_id)
                    evidence_refs = record.get("evidence_refs")
                    for evidence_id in evidence_refs if isinstance(evidence_refs, list) else []:
                        require_reverse(
                            evidence_id,
                            claim_id,
                            f"{prefix}.{field}[{record_index}]",
                        )
                    register_forward(claim_id, evidence_refs)

    current_feature_ids = {
        feature_id
        for feature_id, container in all_feature_ids.items()
        if container == "current_features"
    }
    current_features_by_role: dict[str, set[str]] = {role_id: set() for role_id in role_ids}
    for feature_id in current_feature_ids:
        feature = feature_by_id.get(feature_id, {})
        for role_id in feature.get("roles", []):
            if role_id in current_features_by_role:
                current_features_by_role[role_id].add(feature_id)
    for index, role in enumerate(roles if isinstance(roles, list) else []):
        if not isinstance(role, Mapping) or not isinstance(role.get("role_id"), str):
            continue
        role_id = str(role["role_id"])
        common = set(role.get("common_features", [])) if isinstance(
            role.get("common_features"), list
        ) else set()
        distinct = set(role.get("distinct_features", [])) if isinstance(
            role.get("distinct_features"), list
        ) else set()
        if not common.issubset(current_feature_ids):
            errors.append(f"roles[{index}].common_features: unknown current feature")
        if not distinct.issubset(current_feature_ids):
            errors.append(f"roles[{index}].distinct_features: unknown current feature")
        if common.intersection(distinct) or common.union(distinct) != current_features_by_role.get(
            role_id, set()
        ):
            errors.append(
                f"roles[{index}]: role feature sets are inconsistent with current feature roles"
            )

    isolated = payload.get("isolated_evidence")
    isolated_ids: set[str] = set()
    isolated_required = {
        "item_id",
        "artifact_type",
        "discovered_behavior",
        "production_reachability_search",
        "dead_code_assessment",
        "missing_product_link",
        "role_ids",
        "evidence_refs",
        "investigation_outcome",
        "confidence",
        "terminal_classification",
    }
    if isinstance(isolated, list):
        for index, item in enumerate(isolated):
            if not isinstance(item, Mapping):
                continue
            primary_id = item.get("feature_id", item.get("item_id"))
            missing = isolated_required.difference(item)
            if missing:
                errors.append(
                    f"isolated_evidence[{index}]: missing required fields: {', '.join(sorted(missing))}"
                )
            if not isinstance(primary_id, str) or not primary_id:
                errors.append(f"isolated_evidence[{index}]: requires item_id or feature_id")
                continue
            if primary_id in all_feature_ids or primary_id in isolated_ids:
                errors.append(f"isolated_evidence[{index}]: record occurs in more than one primary container")
            isolated_ids.add(primary_id)
            prefix = f"isolated_evidence[{index}]"
            for field in ("discovered_behavior", "missing_product_link"):
                if not isinstance(item.get(field), str) or not item.get(field):
                    errors.append(f"{prefix}.{field}: expected non-empty string")
            if item.get("artifact_type") not in ISOLATED_ARTIFACT_TYPES:
                errors.append(f"{prefix}.artifact_type: unknown isolated artifact type")
            outcome = item.get("investigation_outcome")
            if outcome not in ISOLATED_OUTCOMES:
                errors.append(f"{prefix}.investigation_outcome: unknown isolated outcome")
            if item.get("terminal_classification") != outcome:
                errors.append(
                    f"{prefix}.terminal_classification: must match investigation_outcome"
                )
            if item.get("confidence") not in CONFIDENCE_LEVELS:
                errors.append(f"{prefix}.confidence: expected High, Medium, or Low")
            role_refs = item.get("role_ids")
            if not isinstance(role_refs, list) or not all(
                isinstance(role_id, str) and role_id for role_id in role_refs
            ):
                errors.append(f"{prefix}.role_ids: expected string array")
            else:
                if len(role_refs) != len(set(role_refs)):
                    errors.append(f"{prefix}.role_ids: duplicate role")
                for role_id in role_refs:
                    if role_id not in role_ids:
                        errors.append(f"{prefix}.role_ids: unknown role {role_id!r}")
            evidence_refs = item.get("evidence_refs")
            if not isinstance(evidence_refs, list) or not evidence_refs or not all(
                isinstance(evidence_id, str) and evidence_id for evidence_id in evidence_refs
            ):
                errors.append(f"{prefix}.evidence_refs: expected non-empty string array")
            elif len(evidence_refs) != len(set(evidence_refs)):
                errors.append(f"{prefix}.evidence_refs: duplicate evidence")
            reachability_search = item.get("production_reachability_search")
            reachability_status = None
            if not isinstance(reachability_search, Mapping):
                errors.append(f"{prefix}.production_reachability_search: expected object")
            else:
                reachability_status = reachability_search.get("status")
                if reachability_status not in {"UNREACHABLE", "UNKNOWN"}:
                    errors.append(
                        f"{prefix}.production_reachability_search.status: isolated evidence cannot be REACHABLE"
                    )
                search_refs = reachability_search.get("evidence_refs")
                if not isinstance(search_refs, list) or not search_refs or not all(
                    isinstance(evidence_id, str) and evidence_id for evidence_id in search_refs
                ):
                    errors.append(
                        f"{prefix}.production_reachability_search.evidence_refs: expected non-empty string array"
                    )
                elif len(search_refs) != len(set(search_refs)):
                    errors.append(
                        f"{prefix}.production_reachability_search.evidence_refs: duplicate evidence"
                    )
                checks = reachability_search.get("checks")
                if not isinstance(checks, Mapping) or set(checks) != REACHABILITY_CHECKS or not all(
                    isinstance(value, bool) for value in checks.values()
                ):
                    errors.append(
                        f"{prefix}.production_reachability_search.checks: incomplete reachability search"
                    )
            dead_code = item.get("dead_code_assessment")
            dead_outcome = None
            if not isinstance(dead_code, Mapping):
                errors.append(f"{prefix}.dead_code_assessment: expected object")
            else:
                dead_outcome = dead_code.get("outcome")
                if dead_outcome not in {"DEAD_CODE", "UNKNOWN"}:
                    errors.append(f"{prefix}.dead_code_assessment.outcome: invalid isolated outcome")
                checks = dead_code.get("checks")
                if not isinstance(checks, Mapping) or set(checks) != REACHABILITY_CHECKS or not all(
                    isinstance(value, bool) for value in checks.values()
                ):
                    errors.append(f"{prefix}.dead_code_assessment.checks: incomplete reachability search")
            if outcome == "DEAD_CODE" and (
                reachability_status != "UNREACHABLE" or dead_outcome != "DEAD_CODE"
            ):
                errors.append(f"{prefix}: isolated DEAD_CODE state is inconsistent")
            if (reachability_status == "UNKNOWN" or dead_outcome == "UNKNOWN") and item.get(
                "confidence"
            ) != "Low":
                errors.append(f"{prefix}: unresolved isolated evidence requires Low confidence")
            claim_id = f"isolated:{primary_id}"
            valid_claim_ids.add(claim_id)
            for evidence_id in item.get("evidence_refs", []):
                require_reverse(evidence_id, claim_id, f"isolated_evidence[{index}].evidence_refs")
            register_forward(claim_id, item.get("evidence_refs"))
            if isinstance(reachability_search, Mapping):
                for evidence_id in reachability_search.get("evidence_refs", []):
                    require_reverse(
                        evidence_id,
                        claim_id,
                        f"isolated_evidence[{index}].production_reachability_search",
                    )
                register_forward(claim_id, reachability_search.get("evidence_refs"))

    surfaces = payload.get("surfaces")
    surface_ids: set[str] = set()
    surface_by_id: dict[str, Mapping[str, Any]] = {}
    surface_actual: dict[str, dict[str, int]] = {}
    if isinstance(surfaces, list):
        terminal_to_count = {
            "CURRENT_FEATURE": "mapped",
            "NON_CURRENT_FUNCTION": "mapped",
            "ISOLATED_EVIDENCE": "isolated",
            "EXCLUDED": "excluded",
            "BLOCKED": "blocked",
            "NOT_PRODUCT": "excluded",
            "UNRESOLVED": "unresolved",
        }
        for index, surface in enumerate(surfaces):
            if not isinstance(surface, Mapping):
                continue
            prefix = f"surfaces[{index}]"
            surface_id = surface.get("surface_id")
            surface_type = surface.get("surface_type")
            terminal = surface.get("terminal_classification")
            refs = surface.get("terminal_refs")
            if not isinstance(surface_id, str) or not surface_id or surface_id in surface_ids:
                errors.append(f"{prefix}.surface_id: expected unique non-empty string")
            else:
                surface_ids.add(surface_id)
                surface_by_id[surface_id] = surface
            if not isinstance(surface_type, str) or not surface_type:
                errors.append(f"{prefix}.surface_type: expected non-empty string")
                continue
            if not isinstance(surface.get("name"), str) or not surface.get("name"):
                errors.append(f"{prefix}.name: expected non-empty string")
            if terminal not in SURFACE_TERMINALS:
                errors.append(f"{prefix}.terminal_classification: unknown terminal")
            if not isinstance(refs, list) or len(refs) != 1 or not isinstance(refs[0], str):
                errors.append(f"{prefix}: requires exactly one terminal reference")
            actual = surface_actual.setdefault(
                surface_type,
                {key: 0 for key in ("discovered", "scanned", "mapped", "isolated", "excluded", "blocked", "unresolved")},
            )
            actual["discovered"] += 1
            actual["scanned"] += 1
            count_key = terminal_to_count.get(str(terminal))
            if count_key:
                actual[count_key] += 1

    blocked_actual: dict[str, int] = {}
    items = payload.get("investigation_items")
    item_ids: set[str] = set()
    item_terminal_by_id: dict[str, Any] = {}
    item_by_id: dict[str, Mapping[str, Any]] = {}
    if isinstance(items, list):
        for index, item in enumerate(items):
            if not isinstance(item, Mapping):
                continue
            item_prefix = f"investigation_items[{index}]"
            item_id = item.get("item_id")
            if not isinstance(item_id, str) or not item_id or item_id in item_ids:
                errors.append(f"{item_prefix}.item_id: expected unique non-empty string")
            else:
                item_ids.add(item_id)
                item_by_id[item_id] = item
            terminal = item.get("terminal_classification")
            if isinstance(item_id, str) and item_id:
                item_terminal_by_id[item_id] = terminal
            if terminal not in INVESTIGATION_TERMINALS:
                errors.append(f"{item_prefix}.terminal_classification: unknown terminal classification")
            if not isinstance(item.get("item_type"), str) or not item.get("item_type"):
                errors.append(f"{item_prefix}.item_type: expected non-empty string")
            owner_task_id = item.get("owner_task_id")
            task_registry = session.get("task_registry")
            owner_task = (
                task_registry.get(owner_task_id)
                if isinstance(task_registry, Mapping) and isinstance(owner_task_id, str)
                else None
            )
            if not isinstance(owner_task, Mapping) or owner_task.get("invalidated") is True:
                errors.append(f"{item_prefix}.owner_task_id: unknown or invalidated task")
            elif item_id not in set(owner_task.get("assigned_investigation_item_ids", [])):
                errors.append(
                    f"{item_prefix}.owner_task_id: item is missing from owner task assignment"
                )
            elif item_id in set(owner_task.get("invalidated_investigation_item_ids", [])):
                errors.append(f"{item_prefix}.item_id: investigation item is invalidated")
            primary_container = item.get("primary_container")
            primary_id = item.get("primary_id")
            if primary_container not in PRIMARY_CONTAINERS:
                errors.append(f"{item_prefix}.primary_container: unknown primary container")
            elif not isinstance(primary_id, str) or not primary_id:
                errors.append(f"{item_prefix}.primary_id: expected non-empty string")
            elif (
                (primary_container == "CURRENT_FEATURE" and all_feature_ids.get(primary_id) != "current_features")
                or (primary_container == "NON_CURRENT_FUNCTION" and all_feature_ids.get(primary_id) != "non_current_functions")
                or (primary_container == "ISOLATED_EVIDENCE" and primary_id not in isolated_ids)
            ):
                errors.append(f"{item_prefix}.primary_id: does not resolve in primary_container")
            if terminal != "BLOCKED":
                continue
            prefix = f"{item_prefix}.blocked"
            blocked = item.get("blocked")
            if not isinstance(blocked, Mapping):
                errors.append(f"{prefix}: blocked item requires impact record")
                continue
            category = blocked.get("reason_category")
            if category not in BLOCKED_REASON_CATEGORIES:
                errors.append(f"{prefix}.reason_category: unknown blocked taxonomy")
            else:
                blocked_actual[str(category)] = blocked_actual.get(str(category), 0) + 1
            for field in (
                "affected_paths",
                "affected_surfaces",
                "roles",
                "domains",
                "affected_claim_ids",
                "evidence_chain_ids",
                "attempted_static_alternatives",
                "supporting_ids",
            ):
                value = blocked.get(field)
                if not isinstance(value, list) or not all(isinstance(entry, str) for entry in value):
                    errors.append(f"{prefix}.{field}: expected string array")
            if not isinstance(blocked.get("residual_impact"), str) or not blocked.get("residual_impact"):
                errors.append(f"{prefix}.residual_impact: expected non-empty string")

    task_registry = session.get("task_registry")
    if isinstance(task_registry, Mapping):
        for task_id, registered_task in task_registry.items():
            if (
                not isinstance(registered_task, Mapping)
                or registered_task.get("invalidated") is True
                or registered_task.get("status") != "ACCEPTED"
            ):
                continue
            invalidated = set(registered_task.get("invalidated_investigation_item_ids", []))
            for assigned_id in registered_task.get("assigned_investigation_item_ids", []):
                if assigned_id in invalidated:
                    continue
                assigned_item = item_by_id.get(str(assigned_id))
                if not isinstance(assigned_item, Mapping):
                    errors.append(
                        f"task_registry[{task_id!r}].assigned_investigation_item_ids: "
                        f"owner task assignment {assigned_id!r} is absent from graph"
                    )
                elif assigned_item.get("owner_task_id") != task_id:
                    errors.append(
                        f"task_registry[{task_id!r}].assigned_investigation_item_ids: "
                        f"owner task assignment {assigned_id!r} points to another task"
                    )

    for container in ("current_features", "non_current_functions"):
        for index, feature in enumerate(payload.get(container, [])):
            if not isinstance(feature, Mapping):
                continue
            for surface_id in feature.get("surfaces", []):
                if surface_id not in surface_ids:
                    errors.append(f"{container}[{index}].surfaces: unknown surface {surface_id!r}")
            for item_id in feature.get("coverage_refs", []):
                if item_id not in item_ids:
                    errors.append(f"{container}[{index}].coverage_refs: unknown investigation item {item_id!r}")

    terminal_targets = {
        "CURRENT_FEATURE": set(all_feature_ids_by_id for all_feature_ids_by_id, value in all_feature_ids.items() if value == "current_features"),
        "NON_CURRENT_FUNCTION": set(all_feature_ids_by_id for all_feature_ids_by_id, value in all_feature_ids.items() if value == "non_current_functions"),
        "ISOLATED_EVIDENCE": isolated_ids,
        "EXCLUDED": item_ids,
        "BLOCKED": item_ids,
        "NOT_PRODUCT": item_ids,
        "UNRESOLVED": item_ids,
    }
    for index, surface in enumerate(payload.get("surfaces", [])):
        if not isinstance(surface, Mapping):
            continue
        terminal = surface.get("terminal_classification")
        refs = surface.get("terminal_refs")
        if (
            terminal in terminal_targets
            and isinstance(refs, list)
            and len(refs) == 1
            and refs[0] not in terminal_targets[terminal]
        ):
            errors.append(f"surfaces[{index}]: terminal reference does not resolve")
        if isinstance(refs, list) and len(refs) == 1:
            expected_item_terminal = {
                "EXCLUDED": "EXCLUDED",
                "BLOCKED": "BLOCKED",
                "NOT_PRODUCT": "TECHNICAL_ONLY",
                "UNRESOLVED": "UNRESOLVED",
            }.get(terminal)
            if (
                expected_item_terminal is not None
                and item_terminal_by_id.get(refs[0]) != expected_item_terminal
            ):
                errors.append(
                    f"surfaces[{index}]: terminal taxonomy does not match investigation item"
                )

    for packet_index, packet in enumerate(packets if isinstance(packets, list) else []):
        if not isinstance(packet, Mapping):
            continue
        for candidate_index, candidate in enumerate(packet.get("candidate_functions", [])):
            if not isinstance(candidate, Mapping):
                continue
            reachability = candidate.get("production_reachability")
            for surface_id in candidate.get("surface_ids", []):
                surface = surface_by_id.get(str(surface_id))
                if not isinstance(surface, Mapping):
                    continue
                terminal = surface.get("terminal_classification")
                refs = surface.get("terminal_refs")
                terminal_ref = refs[0] if isinstance(refs, list) and len(refs) == 1 else None
                if reachability == "REACHABLE":
                    if terminal not in {"CURRENT_FEATURE", "NON_CURRENT_FUNCTION"}:
                        errors.append(
                            f"accepted_packets[{packet_index}].candidate_functions[{candidate_index}]: "
                            f"REACHABLE candidate surface {surface_id!r} cannot terminate as {terminal!r}"
                        )
                    mapped = feature_by_id.get(str(terminal_ref))
                    mapped_reachability = (
                        mapped.get("production_reachability", {}).get("status")
                        if isinstance(mapped, Mapping)
                        and isinstance(mapped.get("production_reachability"), Mapping)
                        else None
                    )
                    if mapped_reachability != "REACHABLE":
                        errors.append(
                            f"accepted_packets[{packet_index}].candidate_functions[{candidate_index}]: "
                            f"REACHABLE candidate surface {surface_id!r} lacks a reachable feature terminal"
                        )
                elif reachability == "UNREACHABLE" and terminal == "CURRENT_FEATURE":
                    errors.append(
                        f"accepted_packets[{packet_index}].candidate_functions[{candidate_index}]: "
                        f"UNREACHABLE candidate surface {surface_id!r} cannot terminate as CURRENT_FEATURE"
                    )

    isolated_owned = {
        str(item.get("primary_id"))
        for item in item_by_id.values()
        if item.get("primary_container") == "ISOLATED_EVIDENCE"
        and isinstance(item.get("primary_id"), str)
    }
    isolated_owned.update(
        str(surface["terminal_refs"][0])
        for surface in payload.get("surfaces", [])
        if isinstance(surface, Mapping)
        and surface.get("terminal_classification") == "ISOLATED_EVIDENCE"
        and isinstance(surface.get("terminal_refs"), list)
        and len(surface["terminal_refs"]) == 1
        and isinstance(surface["terminal_refs"][0], str)
    )
    for isolated_id in isolated_ids:
        if isolated_id not in isolated_owned:
            errors.append(
                f"isolated_evidence[{isolated_id}]: requires investigation or surface ownership"
            )
    for packet_index, packet in enumerate(packets if isinstance(packets, list) else []):
        if not isinstance(packet, Mapping):
            continue
        for item_id in packet.get("processed_investigation_items", []):
            item = item_by_id.get(str(item_id))
            if item is None:
                errors.append(
                    f"accepted_packets[{packet_index}].processed_investigation_items: unknown graph item {item_id!r}"
                )
            elif item.get("owner_task_id") != packet.get("task_id"):
                errors.append(
                    f"accepted_packets[{packet_index}].processed_investigation_items: item is assigned to another task"
                )

    reviews = payload.get("human_review_requests")
    valid_decisions = _valid_decision_ids(session)
    review_ids: set[str] = set()
    review_claim_refs: list[tuple[int, str]] = []
    if isinstance(reviews, list):
        for index, review in enumerate(reviews):
            if not isinstance(review, Mapping):
                continue
            prefix = f"human_review_requests[{index}]"
            missing = {
                "review_id", "status", "blocking", "question", "affected_claim_ids"
            }.difference(review)
            if missing:
                errors.append(
                    f"{prefix}: missing required fields: {', '.join(sorted(missing))}"
                )
            review_id = review.get("review_id")
            if not isinstance(review_id, str) or not review_id:
                errors.append(f"{prefix}.review_id: expected non-empty string")
            elif review_id in review_ids:
                errors.append(f"{prefix}.review_id: duplicate")
            else:
                review_ids.add(review_id)
            if review.get("status") not in {"PENDING", "COMPLETED"}:
                errors.append(f"{prefix}.status: expected PENDING or COMPLETED")
            if not isinstance(review.get("blocking"), bool):
                errors.append(f"{prefix}.blocking: expected boolean")
            if not isinstance(review.get("question"), str) or not review.get("question"):
                errors.append(f"{prefix}.question: expected non-empty string")
            affected_claims = review.get("affected_claim_ids")
            if not isinstance(affected_claims, list) or not affected_claims or not all(
                isinstance(claim_id, str) and claim_id for claim_id in affected_claims
            ):
                errors.append(f"{prefix}.affected_claim_ids: expected non-empty string array")
            elif len(affected_claims) != len(set(affected_claims)):
                errors.append(f"{prefix}.affected_claim_ids: duplicate claim")
            else:
                review_claim_refs.extend((index, claim_id) for claim_id in affected_claims)
            if review.get("blocking") is True:
                decision = _valid_decision_by_id(session, review.get("blocking_decision_id"))
                if (
                    not isinstance(decision, Mapping)
                    or decision.get("decision_type") != "HUMAN_REVIEW_BLOCKING"
                    or decision.get("outcome") != "APPROVED"
                    or decision.get("conclusion") != "APPROVED"
                ):
                    errors.append(
                        f"human_review_requests[{index}]: blocking requires typed HUMAN_REVIEW_BLOCKING decision"
                    )
                else:
                    for field in ("task_id", "action", "target", "scope"):
                        if review.get(field) != decision.get(field):
                            errors.append(
                                f"human_review_requests[{index}].{field}: blocking decision binding mismatch"
                            )

    coverage = payload.get("coverage")
    if isinstance(coverage, Mapping):
        discovered_surface_ids = coverage.get("discovered_surface_ids")
        source_refs = coverage.get("discovery_source_refs")
        if not isinstance(discovered_surface_ids, list) or not all(
            isinstance(item, str) and item for item in discovered_surface_ids
        ) or len(discovered_surface_ids) != len(set(discovered_surface_ids or [])):
            errors.append("coverage.discovered_surface_ids: expected unique string array")
            discovered_surface_ids = []
        if not isinstance(source_refs, list) or not source_refs:
            errors.append("coverage.discovery_source_refs: requires at least one authoritative discovery source")
            source_refs = []
        authoritative_ids: set[str] = set()
        for index, source_ref in enumerate(source_refs):
            prefix = f"coverage.discovery_source_refs[{index}]"
            if not isinstance(source_ref, Mapping):
                errors.append(f"{prefix}: expected object")
                continue
            for field in ("source_id", "session_id", "snapshot_id", "digest"):
                if not isinstance(source_ref.get(field), str) or not source_ref.get(field):
                    errors.append(f"{prefix}.{field}: expected non-empty string")
            if source_ref.get("session_id") != session.get("session_id"):
                errors.append(f"{prefix}.session_id: does not match session")
            if source_ref.get("snapshot_id") != session.get("snapshot_id"):
                errors.append(f"{prefix}.snapshot_id: does not match session")
            revision = source_ref.get("artifact_revision")
            if not isinstance(revision, int) or isinstance(revision, bool) or revision < 0:
                errors.append(f"{prefix}.artifact_revision: expected non-negative integer")
            expected_ids: list[str] = []
            expected_evidence: list[str] = []
            source_type = source_ref.get("source_type")
            if source_type == "SESSION_INVENTORY":
                artifacts = session.get("artifact_registry")
                artifact = (
                    artifacts.get(source_ref.get("source_id"))
                    if isinstance(artifacts, Mapping)
                    else None
                )
                if (
                    not isinstance(artifact, Mapping)
                    or artifact.get("artifact_type") != "inventory"
                    or artifact.get("status") != "VALID"
                    or artifact.get("invalidated") is True
                ):
                    errors.append(f"{prefix}: inventory source is not current and valid")
                    continue
                for field in ("session_id", "snapshot_id", "artifact_revision", "digest"):
                    if source_ref.get(field) != artifact.get(field):
                        errors.append(f"{prefix}.{field}: does not bind inventory source")
                expected_ids = list(artifact.get("discovered_surface_ids", []))
                expected_evidence = list(artifact.get("discovery_evidence_refs", []))
                expected_digest = _canonical_digest(
                    {
                        "discovered_surface_ids": expected_ids,
                        "discovery_evidence_refs": expected_evidence,
                    }
                )
                if artifact.get("digest") != expected_digest:
                    errors.append(f"{prefix}.digest: inventory source digest is invalid")
            elif source_type == "ACCEPTED_PACKET":
                packet = accepted_packet_by_id.get(str(source_ref.get("source_id")))
                if not isinstance(packet, Mapping):
                    errors.append(f"{prefix}: accepted packet source is not present")
                    continue
                if source_ref.get("session_id") != packet.get("session_id"):
                    errors.append(f"{prefix}.session_id: does not bind accepted packet")
                if source_ref.get("snapshot_id") != packet.get("snapshot_id"):
                    errors.append(f"{prefix}.snapshot_id: does not bind accepted packet")
                if source_ref.get("artifact_revision") != packet.get("artifact_revision"):
                    errors.append(f"{prefix}.artifact_revision: does not bind accepted packet")
                if source_ref.get("digest") != _canonical_digest(packet):
                    errors.append(f"{prefix}.digest: does not bind accepted packet")
                expected_ids = list(packet.get("discovered_surface_ids", []))
                expected_evidence = list(packet.get("discovery_evidence_refs", []))
            else:
                errors.append(f"{prefix}.source_type: expected SESSION_INVENTORY or ACCEPTED_PACKET")
                continue
            if source_ref.get("evidence_refs") != expected_evidence:
                errors.append(f"{prefix}.evidence_refs: does not bind discovery source")
            authoritative_ids.update(expected_ids)
            for surface_id in expected_ids:
                claim_id = f"surface-discovery:{surface_id}"
                valid_claim_ids.add(claim_id)
                for evidence_id in expected_evidence:
                    require_reverse(evidence_id, claim_id, f"{prefix}.evidence_refs")
                register_forward(claim_id, expected_evidence)
        if set(discovered_surface_ids) != authoritative_ids:
            errors.append("coverage.discovered_surface_ids: does not match authoritative discovered set")
        if surface_ids != authoritative_ids:
            errors.append("surfaces: missing or extra authoritative discovered surface")
        expected_primary = {
            "current": len(payload.get("current_features", [])),
            "non_current": len(payload.get("non_current_functions", [])),
            "isolated": len(payload.get("isolated_evidence", [])),
        }
        expected_primary["total"] = sum(expected_primary.values())
        if coverage.get("primary_container_counts") != expected_primary:
            errors.append("coverage.primary_container_counts: does not reconcile with three primary containers")
        if coverage.get("feature_count") != (
            expected_primary["current"] + expected_primary["non_current"]
        ):
            errors.append("coverage.feature_count: does not reconcile")
        if coverage.get("evidence_count") != len(evidence_by_id):
            errors.append("coverage.evidence_count: does not reconcile")
        if coverage.get("surface_counts") != surface_actual:
            errors.append("coverage.surface_counts: does not reconcile with surface terminals")
        if coverage.get("blocked_counts") != blocked_actual:
            errors.append("coverage.blocked_counts: does not reconcile with blocked taxonomy")

    for index, reference in enumerate(payload.get("canonical_evidence", [])):
        if not isinstance(reference, Mapping):
            continue
        claim_ids = reference.get("claim_ids")
        if not isinstance(claim_ids, list) or not claim_ids:
            errors.append(f"canonical_evidence[{index}].claim_ids: expected non-empty canonical claims")
            continue
        seen_claims: set[str] = set()
        for claim_id in claim_ids:
            if claim_id in seen_claims:
                errors.append(f"canonical_evidence[{index}].claim_ids: duplicate claim_id {claim_id!r}")
            seen_claims.add(str(claim_id))
            if claim_id not in valid_claim_ids:
                errors.append(f"canonical_evidence[{index}].claim_ids: claim is not in canonical claim registry")
            elif reference.get("evidence_id") not in claim_forward_evidence.get(
                str(claim_id), set()
            ):
                errors.append(
                    f"canonical_evidence[{index}].claim_ids: claim lacks owner forward link"
                )
    for review_index, claim_id in review_claim_refs:
        if claim_id not in valid_claim_ids:
            errors.append(
                f"human_review_requests[{review_index}].affected_claim_ids: unknown canonical claim"
            )
    return errors


def _markdown_cell(value: Any) -> str:
    if value is None or value == "" or value == [] or value == {}:
        return "Not applicable: none recorded in the validated graph."
    if isinstance(value, bool):
        text = "Yes" if value else "No"
    elif isinstance(value, Mapping):
        text = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(", ", ": "))
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        text = "; ".join(_markdown_cell(item) for item in value)
    else:
        text = str(value)
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\r\n", "<br>").replace("\n", "<br>")


def _markdown_list(value: Any) -> str:
    if not isinstance(value, list) or not value:
        return "Not applicable: none recorded in the validated graph."
    return ", ".join(str(item) for item in value)


def _markdown_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> list[str]:
    rendered = [
        "| " + " | ".join(_markdown_cell(header) for header in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    if rows:
        rendered.extend(
            "| " + " | ".join(_markdown_cell(cell) for cell in row) + " |" for row in rows
        )
    else:
        rendered.append(
            "| "
            + " | ".join(
                ["Not applicable: no validated records.", *(["Not applicable."] * (len(headers) - 1))]
            )
            + " |"
        )
    return rendered


def _append_section(lines: list[str], title: str) -> None:
    lines.extend((f"## {title}", ""))


def _append_label(lines: list[str], label: str, value: Any) -> None:
    lines.extend((f"- {label}: {_markdown_cell(value)}",))


def _feature_detail_lines(
    feature: Mapping[str, Any],
    *,
    roles: Sequence[Mapping[str, Any]] = (),
    surfaces: Sequence[Mapping[str, Any]] = (),
    packets: Sequence[Mapping[str, Any]] = (),
) -> list[str]:
    feature_id = feature.get("feature_id", "unknown-feature")
    lines = [f"### {_markdown_cell(feature_id)} — {_markdown_cell(feature.get('name'))}", ""]
    chain_by_stage = {
        str(stage.get("stage")): stage
        for stage in feature.get("chain_coverage", [])
        if isinstance(stage, Mapping)
    }
    feature_roles = [
        role for role in roles if role.get("role_id") in feature.get("roles", [])
    ]
    feature_surfaces = [
        surface for surface in surfaces if surface.get("surface_id") in feature.get("surfaces", [])
    ]
    interactions = [
        interaction
        for interaction in feature.get("interactions", [])
        if isinstance(interaction, Mapping)
    ]
    packet_findings = []
    for packet in packets:
        candidates = packet.get("candidate_functions", [])
        if any(
            isinstance(candidate, Mapping) and candidate.get("function_id") == feature_id
            for candidate in candidates
        ):
            packet_findings.append(packet)
    rejected_hypotheses = [
        hypothesis
        for packet in packet_findings
        for hypothesis in packet.get("excluded_hypotheses", [])
    ]
    scalar_fields = (
        ("Feature type", "feature_type"),
        ("Domain", "domain"),
        ("Roles", "roles"),
        ("System actor", "system_actor"),
        ("Product goal", "product_goal"),
        ("Business object", "business_object"),
        ("Observable result", "observable_result"),
        ("Surfaces", "surfaces"),
        ("State", "state"),
        ("Confidence", "confidence"),
        ("Current behavior", "current_behavior"),
        ("Product intent", "product_intent"),
        ("Intent delta", "intent_delta"),
        ("Production reachability", "production_reachability"),
        ("Dead-code assessment", "dead_code_assessment"),
        ("Availability conditions", "availability_conditions"),
        ("Paths", "paths"),
        ("Interactions", "interactions"),
        ("Data and state effects", "data_state_effects"),
        ("External side effects", "external_side_effects"),
        ("Evidence groups", "evidence_groups"),
        ("Evidence references", "evidence_refs"),
        ("Contrary evidence references", "contrary_evidence_refs"),
        ("Coverage references", "coverage_refs"),
        ("Unknowns", "unknowns"),
        ("Material conflicts", "material_conflicts"),
        ("High-impact assessment", "high_impact_assessment"),
    )
    for label, field in scalar_fields:
        _append_label(lines, label, feature.get(field))
    canonical_details = (
        ("Entries and channels", feature_surfaces),
        (
            "Trigger and preconditions",
            {
                "availability_conditions": feature.get("availability_conditions"),
                "chain_stage": chain_by_stage.get("trigger-and-preconditions"),
            },
        ),
        ("Inputs", feature.get("inputs")),
        (
            "Outputs and observable results",
            {
                "observable_result": feature.get("observable_result"),
                "interaction_results": [item.get("observable_result") for item in interactions],
            },
        ),
        (
            "Normal flow",
            {
                "current_behavior": feature.get("current_behavior"),
                "interactions": interactions,
            },
        ),
        (
            "Branches, failures, and boundaries",
            chain_by_stage.get("success-failure-and-boundary-results"),
        ),
        ("Page interaction", interactions),
        (
            "Permissions and business rules",
            {
                "roles": [
                    {
                        "role_id": role.get("role_id"),
                        "permissions": role.get("permissions"),
                        "data_scope": role.get("data_scope"),
                    }
                    for role in feature_roles
                ],
                "chain_stage": chain_by_stage.get("business-rules"),
            },
        ),
        (
            "Role and channel differences",
            {
                "roles": [role.get("role_id") for role in feature_roles],
                "channels": [surface.get("surface_type") for surface in feature_surfaces],
                "surfaces": [surface.get("surface_id") for surface in feature_surfaces],
                "availability_conditions": feature.get("availability_conditions"),
            },
        ),
        ("Related and dependent functions", feature.get("dependencies")),
        (
            "Implementation, test, contract, and product evidence",
            {
                "supporting": feature.get("evidence_refs"),
                "groups": feature.get("evidence_groups"),
                "paths": feature.get("paths"),
            },
        ),
        ("Contrary evidence and conflicts", feature.get("contrary_evidence_refs")),
        ("Rejected hypotheses", rejected_hypotheses),
        ("Residual unknowns", feature.get("unknowns")),
    )
    for label, value in canonical_details:
        _append_label(lines, label, value)
    lines.extend(("", "#### Chain coverage", ""))
    chain_rows = [
        (
            stage.get("stage"),
            stage.get("rating"),
            stage.get("material"),
            stage.get("evidence_refs"),
            stage.get("rationale"),
        )
        for stage in feature.get("chain_coverage", [])
        if isinstance(stage, Mapping)
    ]
    lines.extend(
        _markdown_table(
            ("Stage", "Rating", "Material", "Evidence references", "Rationale"),
            chain_rows,
        )
    )
    lines.append("")
    return lines


def render_markdown(snapshot: Mapping[str, Any], graph: Mapping[str, Any]) -> str:
    """Render deterministic Markdown from validated snapshot and graph artifacts."""
    if not isinstance(snapshot, Mapping) or not isinstance(graph, Mapping):
        raise ContractError("render requires snapshot and graph objects")
    metadata = graph.get("metadata")
    if not isinstance(metadata, Mapping):
        raise ContractError("render requires validated graph metadata")
    coverage = graph.get("coverage") if isinstance(graph.get("coverage"), Mapping) else {}
    current_features = [item for item in graph.get("current_features", []) if isinstance(item, Mapping)]
    non_current = [item for item in graph.get("non_current_functions", []) if isinstance(item, Mapping)]
    isolated = [item for item in graph.get("isolated_evidence", []) if isinstance(item, Mapping)]
    roles = [item for item in graph.get("roles", []) if isinstance(item, Mapping)]
    surfaces = [item for item in graph.get("surfaces", []) if isinstance(item, Mapping)]
    items = [item for item in graph.get("investigation_items", []) if isinstance(item, Mapping)]
    evidence = [item for item in graph.get("canonical_evidence", []) if isinstance(item, Mapping)]
    packets = [item for item in graph.get("accepted_packets", []) if isinstance(item, Mapping)]
    external_bindings = sorted(
        {
            (
                str(reference.get("external_access_decision_id")),
                str(reference.get("external_task_id")),
                str(reference.get("external_action")),
                str(reference.get("external_target")),
            )
            for reference in evidence
            if reference.get("external_source") is True
        }
    )
    external_authorizations = [
        {"decision_id": decision, "task_id": task, "action": action, "target": target}
        for decision, task, action, target in external_bindings
    ]
    all_features = [*current_features, *non_current]
    state_counts = {state: sum(feature.get("state") == state for feature in all_features) for state in sorted(FEATURE_STATES)}
    confidence_counts = {
        confidence: sum(feature.get("confidence") == confidence for feature in all_features)
        for confidence in ("High", "Medium", "Low")
    }
    domains = sorted(
        {str(feature.get("domain")) for feature in all_features if feature.get("domain")}
    )

    def role_domain_index_rows() -> list[tuple[Any, Any, Any, Any, Any]]:
        rows = []
        for role in roles:
            role_id = role.get("role_id")
            accessible_domains = list(role.get("accessible_domains", []))
            role_isolated = sorted(
                {
                    str(item.get("item_id"))
                    for item in isolated
                    if role_id in item.get("role_ids", [])
                }
            )
            for domain in accessible_domains:
                rows.append(
                    (
                        role_id,
                        domain,
                        sorted(
                            str(feature.get("feature_id"))
                            for feature in current_features
                            if role_id in feature.get("roles", [])
                            and feature.get("domain") == domain
                        ),
                        sorted(
                            str(feature.get("feature_id"))
                            for feature in non_current
                            if role_id in feature.get("roles", [])
                            and feature.get("domain") == domain
                        ),
                        [],
                    )
                )
            if role_isolated or not accessible_domains:
                rows.append((role_id, "Not applicable", [], [], role_isolated))
        return rows

    lines = ["# Product Feature Map", ""]

    _append_section(lines, MARKDOWN_SECTION_TITLES[0])
    identity_rows = (
        ("Document name", "Product Feature Map"),
        ("Project or product", snapshot.get("project_name", Path(str(snapshot.get("analysis_root", "project"))).name)),
        ("Source type", snapshot.get("kind")),
        ("Redacted source address", snapshot.get("project_source", snapshot.get("source"))),
        ("Requested ref", snapshot.get("requested_ref")),
        ("Output filename", Path(str(snapshot.get("output_path", "feature-map.md"))).name),
        ("Analysis start", metadata.get("created_at")),
        ("Analysis end", metadata.get("updated_at")),
        ("Time zone", "Recorded by ISO 8601 offsets in analysis timestamps."),
        ("Output language", snapshot.get("output_language", "Repository and product terms preserved as recorded.")),
        ("Protocol version", graph.get("protocol_version")),
    )
    lines.extend(_markdown_table(("Field", "Value"), identity_rows))
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[1])
    snapshot_rows: list[tuple[Any, Any]] = [
        ("Snapshot ID", snapshot.get("snapshot_id")),
        ("Snapshot kind", snapshot.get("kind")),
        ("Manifest digest", snapshot.get("manifest_digest")),
    ]
    if snapshot.get("kind") == "git":
        snapshot_rows.extend(
            (
                ("Commit ID", snapshot.get("commit_id")),
                ("Resolved ref", snapshot.get("resolved_ref")),
                ("Dirty working tree", snapshot.get("dirty")),
                ("Uncommitted files analyzed", snapshot.get("uncommitted_files_included")),
                ("Shallow clone", snapshot.get("shallow")),
                ("Submodules", snapshot.get("submodules")),
                ("Git LFS", snapshot.get("lfs")),
            )
        )
    else:
        snapshot_rows.extend(
            (
                ("Newest file paths", snapshot.get("newest_paths")),
                ("Newest file mtime", snapshot.get("newest_mtime")),
            )
        )
    snapshot_rows.append(("Stable at analysis start", snapshot.get("stable_at_start")))
    lines.extend(_markdown_table(("Field", "Value"), snapshot_rows))
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[2])
    scope_rows = (
        ("Analysis root", snapshot.get("analysis_root")),
        ("Evidence base", snapshot.get("evidence_base")),
        ("Explicit exclusions", snapshot.get("exclusions")),
        ("Default output exclusion", "feature-map*.md"),
        ("Blocked investigation items", [item.get("item_id") for item in items if item.get("terminal_classification") == "BLOCKED"]),
        ("External-source decisions", external_authorizations),
    )
    lines.extend(_markdown_table(("Boundary", "Validated value"), scope_rows))
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[3])
    lines.extend(
        (
            "This document is a complete rebuild from one stable snapshot. It presents validated graph records only. ",
            "Top-down surface discovery and bottom-up evidence tracing feed separate current-behavior and product-intent fields. Production reachability, dead-code assessment, role splitting, chain coverage, uncertainty research, normalization, and omission audit remain explicit in the records below.",
            "",
            "Canonical evidence is stored once in the Evidence index; feature, role, surface, and coverage sections reference evidence IDs.",
            "",
        )
    )

    _append_section(lines, MARKDOWN_SECTION_TITLES[4])
    lines.extend(
        _markdown_table(
            ("Dimension", "Value", "Meaning"),
            (
                ("State", "Implemented", "Reachable behavior with complete material chain support."),
                ("State", "Partially implemented", "Reachable behavior with a material missing chain stage."),
                ("State", "Declared", "Declared product function without established current implementation."),
                ("State", "Planned", "Future intent supported by planning evidence."),
                ("State", "Disabled or deprecated", "Non-current, disabled, stopped, or deprecated function."),
                ("State", "Uncertain or conflicting", "Evidence remains unresolved or conflicts."),
                ("Confidence", "High", "Strong, direct evidence with no material unresolved gap."),
                ("Confidence", "Medium", "Supported conclusion with bounded residual uncertainty."),
                ("Confidence", "Low", "Material uncertainty remains after required investigation."),
            ),
        )
    )
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[5])
    overview_rows = (
        ("Audiences and roles", [role.get("role_id") for role in roles]),
        ("Product domains", domains),
        ("Product surfaces", [surface.get("surface_id") for surface in surfaces]),
        ("Primary-container counts", coverage.get("primary_container_counts")),
        ("Feature count", coverage.get("feature_count")),
        ("Evidence count", coverage.get("evidence_count")),
        ("State counts", state_counts),
        ("Confidence counts", confidence_counts),
        ("Surface coverage", coverage.get("surface_counts")),
        ("Blocked residual risks", coverage.get("blocked_counts")),
    )
    lines.extend(_markdown_table(("Measure", "Value"), overview_rows))
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[6])
    role_rows = [
        (
            role.get("role_id"),
            role.get("name"),
            role.get("actor_type"),
            role.get("responsibilities"),
            role.get("goals"),
            role.get("permissions"),
            role.get("data_scope"),
            role.get("accessible_domains"),
            role.get("common_features"),
            role.get("distinct_features"),
            role.get("evidence_refs"),
            role.get("placeholder"),
            role.get("investigation_status"),
        )
        for role in roles
    ]
    lines.extend(
        _markdown_table(
            (
                "Role ID", "Name", "Actor type", "Responsibilities", "Goals", "Permissions", "Data scope",
                "Domains", "Current common features", "Current distinct features", "Evidence references",
                "Placeholder", "Investigation status",
            ),
            role_rows,
        )
    )
    lines.extend(("", "### Role-by-domain index", ""))
    lines.extend(
        _markdown_table(
            (
                "Role ID",
                "Domain",
                "Current feature IDs",
                "Non-current feature IDs",
                "Isolated item IDs",
            ),
            role_domain_index_rows(),
        )
    )
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[7])
    surface_rows = [
        (
            surface.get("surface_id"),
            surface.get("surface_type"),
            surface.get("name"),
            surface.get("terminal_classification"),
            surface.get("terminal_refs"),
        )
        for surface in surfaces
    ]
    lines.extend(_markdown_table(("Surface ID", "Type", "Name", "Terminal classification", "Terminal references"), surface_rows))
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[8])
    feature_rows = [
        (feature.get("domain"), feature.get("feature_id"), feature.get("name"), feature.get("feature_type"), feature.get("roles") or feature.get("system_actor"), feature.get("state"), feature.get("confidence"))
        for feature in current_features
    ]
    lines.extend(_markdown_table(("Domain", "Feature ID", "Name", "Type", "Primary role or actor", "State", "Confidence"), feature_rows))
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[9])
    if current_features:
        for feature in sorted(current_features, key=lambda item: (str(item.get("domain")), str(item.get("feature_id")))):
            lines.extend(
                _feature_detail_lines(
                    feature,
                    roles=roles,
                    surfaces=surfaces,
                    packets=packets,
                )
            )
    else:
        lines.extend(("Not applicable: no current features occur in the validated graph.", ""))

    _append_section(lines, MARKDOWN_SECTION_TITLES[10])
    cross_cutting_rows = [
        (
            feature.get("feature_id"),
            feature.get("name"),
            feature.get("domain"),
            feature.get("roles") or feature.get("system_actor"),
            feature.get("surfaces"),
            feature.get("current_behavior"),
            feature.get("product_intent"),
            feature.get("intent_delta"),
            feature.get("state"),
            feature.get("confidence"),
            feature.get("evidence_refs"),
        )
        for feature in all_features
        if str(feature.get("feature_type")).casefold()
        == "cross-cutting product function".casefold()
    ]
    lines.extend(
        _markdown_table(
            (
                "Feature ID", "Name", "Domain", "Roles or actor", "Surfaces",
                "Current behavior", "Product intent", "Delta", "State", "Confidence",
                "Evidence",
            ),
            cross_cutting_rows,
        )
    )
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[11])
    non_functional_rows = [
        (
            feature.get("feature_id"),
            characteristic.get("characteristic_id"),
            characteristic.get("category"),
            characteristic.get("scope"),
            characteristic.get("current_characteristic"),
            characteristic.get("product_intent"),
            characteristic.get("intent_delta"),
            characteristic.get("metric_or_constraint"),
            characteristic.get("validation"),
            characteristic.get("state"),
            characteristic.get("evidence_refs"),
            characteristic.get("unknowns"),
        )
        for feature in all_features
        for characteristic in feature.get("non_functional_characteristics", [])
        if isinstance(characteristic, Mapping)
    ]
    lines.extend(
        _markdown_table(
            (
                "Feature ID", "Characteristic ID", "Category", "Scope",
                "Current characteristic", "Documented commitment or intent", "Delta",
                "Metric or constraint", "Validation", "State", "Evidence", "Unverified areas",
            ),
            non_functional_rows,
        )
    )
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[12])
    lines.extend(("### Non-current function register", ""))
    if non_current:
        for feature in sorted(non_current, key=lambda item: str(item.get("feature_id"))):
            lines.extend(
                _feature_detail_lines(
                    feature,
                    roles=roles,
                    surfaces=surfaces,
                    packets=packets,
                )
            )
    else:
        lines.extend(("Not applicable: no non-current functions occur in the validated graph.", ""))
    lines.extend(("### Isolated evidence register", ""))
    isolated_rows = [
        (
            item.get("item_id", item.get("feature_id")),
            item.get("artifact_type"),
            item.get("discovered_behavior"),
            item.get("production_reachability_search"),
            item.get("dead_code_assessment"),
            item.get("missing_product_link"),
            item.get("role_ids"),
            item.get("evidence_refs"),
            item.get("investigation_outcome"),
            item.get("confidence"),
            item.get("terminal_classification"),
        )
        for item in isolated
    ]
    lines.extend(_markdown_table(("Item ID", "Artifact type", "Discovered behavior", "Reachability search", "Dead-code assessment", "Missing product link", "Roles", "Evidence", "Outcome", "Confidence", "Terminal"), isolated_rows))
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[13])
    packet_rows = [
        (
            packet.get("packet_id"),
            packet.get("task_id"),
            packet.get("task_summary"),
            packet.get("conclusion"),
            packet.get("excluded_hypotheses"),
            packet.get("remaining_unknowns"),
            packet.get("referrals"),
            packet.get("boundary_observations"),
            packet.get("coverage"),
            packet.get("permissions"),
            packet.get("commands_observed"),
        )
        for packet in packets
    ]
    lines.extend(
        _markdown_table(
            (
                "Packet ID", "Task ID", "Summary", "Conclusion", "Excluded hypotheses",
                "Remaining unknowns", "Referrals", "Boundary observations", "Coverage",
                "Permissions", "Executed commands",
            ),
            packet_rows,
        )
    )
    lines.extend(("", "### Human-review requests", ""))
    review_rows = [
        (review.get("review_id"), review.get("status"), review.get("blocking"), review.get("question"), review.get("affected_claim_ids"))
        for review in graph.get("human_review_requests", [])
        if isinstance(review, Mapping)
    ]
    lines.extend(_markdown_table(("Review ID", "Status", "Blocking", "Question", "Affected claims"), review_rows))
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[14])
    coverage_rows = [(key.replace("_", " ").title(), value) for key, value in sorted(coverage.items())]
    lines.extend(_markdown_table(("Coverage measure", "Value"), coverage_rows))
    lines.extend(("", "### Role-by-domain coverage", ""))
    lines.extend(
        _markdown_table(
            ("Role ID", "Domain", "Current features", "Non-current features", "Isolated items"),
            role_domain_index_rows(),
        )
    )

    lines.extend(("", "### Domain-by-surface coverage", ""))
    surface_by_id = {
        str(surface.get("surface_id")): surface for surface in surfaces
    }
    current_by_id = {
        str(feature.get("feature_id")): feature for feature in current_features
    }
    non_current_by_id = {
        str(feature.get("feature_id")): feature for feature in non_current
    }
    isolated_by_id = {
        str(item.get("item_id")): item for item in isolated
    }
    domain_surface_index: dict[tuple[str, str], dict[str, list[str]]] = {}
    for surface_id, surface in surface_by_id.items():
        terminal = surface.get("terminal_classification")
        for terminal_ref in surface.get("terminal_refs", []):
            reference_id = str(terminal_ref)
            domains_for_reference: list[str] = []
            container_key: str | None = None
            if terminal == "CURRENT_FEATURE" and reference_id in current_by_id:
                domains_for_reference = [str(current_by_id[reference_id].get("domain"))]
                container_key = "current"
            elif terminal == "NON_CURRENT_FUNCTION" and reference_id in non_current_by_id:
                domains_for_reference = [str(non_current_by_id[reference_id].get("domain"))]
                container_key = "non_current"
            elif terminal == "ISOLATED_EVIDENCE" and reference_id in isolated_by_id:
                domains_for_reference = ["Not applicable"]
                container_key = "isolated"
            if container_key is None:
                continue
            for domain in domains_for_reference:
                key = (domain, str(surface.get("surface_type", "unknown")))
                indexed = domain_surface_index.setdefault(
                    key,
                    {
                        "surfaces": [],
                        "current": [],
                        "non_current": [],
                        "isolated": [],
                    },
                )
                indexed["surfaces"].append(surface_id)
                indexed[container_key].append(reference_id)
    lines.extend(
        _markdown_table(
            (
                "Domain",
                "Surface type",
                "Surface IDs",
                "Current feature IDs",
                "Non-current feature IDs",
                "Isolated item IDs",
            ),
            [
                (
                    domain,
                    surface_type,
                    sorted(set(values["surfaces"])),
                    sorted(set(values["current"])),
                    sorted(set(values["non_current"])),
                    sorted(set(values["isolated"])),
                )
                for (domain, surface_type), values in sorted(domain_surface_index.items())
            ],
        )
    )

    lines.extend(("", "### Surface outcome counts", ""))
    surface_count_rows = [
        (
            surface_type,
            counts.get("discovered"),
            counts.get("scanned"),
            counts.get("mapped"),
            counts.get("isolated"),
            counts.get("excluded"),
            counts.get("blocked"),
            counts.get("unresolved"),
        )
        for surface_type, counts in sorted(coverage.get("surface_counts", {}).items())
        if isinstance(counts, Mapping)
    ]
    lines.extend(
        _markdown_table(
            ("Surface type", "Discovered", "Scanned", "Mapped", "Isolated", "Excluded", "Blocked", "Unresolved"),
            surface_count_rows,
        )
    )

    lines.extend(("", "### Investigation-item terminal counts", ""))
    terminal_groups: dict[str, list[str]] = {}
    for item in items:
        terminal_groups.setdefault(str(item.get("terminal_classification")), []).append(
            str(item.get("item_id"))
        )
    lines.extend(
        _markdown_table(
            ("Terminal classification", "Count", "Investigation item IDs"),
            [(terminal, len(item_ids), item_ids) for terminal, item_ids in sorted(terminal_groups.items())],
        )
    )

    lines.extend(("", "### Feature outcome counts", ""))
    feature_outcome_rows = []
    for dimension, values in (
        ("Domain", sorted({str(feature.get("domain")) for feature in all_features})),
        ("Feature type", sorted({str(feature.get("feature_type")) for feature in all_features})),
        ("State", sorted(FEATURE_STATES)),
        ("Confidence", ["High", "Medium", "Low"]),
    ):
        field = {"Domain": "domain", "Feature type": "feature_type", "State": "state", "Confidence": "confidence"}[dimension]
        for value in values:
            feature_outcome_rows.append(
                (
                    dimension,
                    value,
                    sum(feature.get(field) == value for feature in all_features),
                    [feature.get("feature_id") for feature in all_features if feature.get(field) == value],
                )
            )
    lines.extend(_markdown_table(("Dimension", "Value", "Count", "Feature IDs"), feature_outcome_rows))

    lines.extend(("", "### Production reachability and intent deltas", ""))
    lines.extend(
        _markdown_table(
            ("Feature ID", "Reachability", "Dead-code assessment", "Intent delta", "State", "Confidence"),
            [
                (
                    feature.get("feature_id"),
                    feature.get("production_reachability"),
                    feature.get("dead_code_assessment"),
                    feature.get("intent_delta"),
                    feature.get("state"),
                    feature.get("confidence"),
                )
                for feature in all_features
            ],
        )
    )

    lines.extend(("", "### Chain-stage outcome counts", ""))
    chain_groups: dict[tuple[str, str], list[str]] = {}
    for feature in all_features:
        for stage in feature.get("chain_coverage", []):
            if isinstance(stage, Mapping):
                key = (str(stage.get("stage")), str(stage.get("rating")))
                chain_groups.setdefault(key, []).append(str(feature.get("feature_id")))
    lines.extend(
        _markdown_table(
            ("Stage", "Outcome", "Count", "Affected feature IDs"),
            [
                (stage, rating, len(feature_ids), feature_ids)
                for (stage, rating), feature_ids in sorted(chain_groups.items())
            ],
        )
    )

    lines.extend(("", "### Placeholder-role coverage", ""))
    lines.extend(
        _markdown_table(
            ("Role ID", "Status", "Domains", "Current features", "Permission branches"),
            [
                (
                    role.get("role_id"),
                    role.get("investigation_status"),
                    role.get("accessible_domains"),
                    [feature.get("feature_id") for feature in all_features if role.get("role_id") in feature.get("roles", [])],
                    role.get("permissions"),
                )
                for role in roles
                if role.get("placeholder") is True
            ],
        )
    )

    lines.extend(("", "### Snapshot stability", ""))
    lines.extend(
        _markdown_table(
            ("Snapshot ID", "Kind", "Stable at analysis start", "Manifest digest", "Final check"),
            [
                (
                    snapshot.get("snapshot_id"),
                    snapshot.get("kind"),
                    snapshot.get("stable_at_start"),
                    snapshot.get("manifest_digest"),
                    "Repeated by lint and publish before atomic publication.",
                )
            ],
        )
    )

    lines.extend(("", "### Exclusions and project exceptions", ""))
    lines.extend(
        _markdown_table(
            ("Default output exclusion", "Project exclusions", "Manifest file count"),
            [
                (
                    "feature-map*.md",
                    snapshot.get("exclusions"),
                    snapshot.get("manifest", {}).get("file_count")
                    if isinstance(snapshot.get("manifest"), Mapping)
                    else None,
                )
            ],
        )
    )

    lines.extend(("", "### Dynamic-validation coverage", ""))
    lines.extend(
        _markdown_table(
            ("Packet ID", "Commands observed", "Permission requests", "Denied or unresolved requests", "Localized effects"),
            [
                (
                    packet.get("packet_id"),
                    packet.get("commands_observed"),
                    packet.get("permission_requests"),
                    [
                        request
                        for request in packet.get("permission_requests", [])
                        if isinstance(request, Mapping)
                        and request.get("outcome") in {"DENIED", None}
                    ],
                    packet.get("remaining_unknowns"),
                )
                for packet in packets
            ],
        )
    )

    lines.extend(("", "### External-evidence coverage", ""))
    external_evidence = [reference for reference in evidence if reference.get("external_source") is True]
    lines.extend(
        _markdown_table(
            ("Count", "Evidence IDs", "Paths", "Associated claims"),
            [
                (
                    len(external_evidence),
                    [reference.get("evidence_id") for reference in external_evidence],
                    [reference.get("path") for reference in external_evidence],
                    [reference.get("claim_ids") for reference in external_evidence],
                )
            ],
        )
    )

    lines.extend(("", "### Subagent, audit, and review outcomes", ""))
    lines.extend(
        _markdown_table(
            ("Accepted packet IDs", "Task IDs", "Packet conclusions", "Human-review requests", "Residual unknowns"),
            [
                (
                    [packet.get("packet_id") for packet in packets],
                    [packet.get("task_id") for packet in packets],
                    [packet.get("conclusion") for packet in packets],
                    graph.get("human_review_requests"),
                    [packet.get("remaining_unknowns") for packet in packets],
                )
            ],
        )
    )
    lines.extend(("", "### Blocked impacts", ""))
    blocked_rows = []
    for item in items:
        blocked = item.get("blocked")
        if item.get("terminal_classification") == "BLOCKED" and isinstance(blocked, Mapping):
            blocked_rows.append(
                (
                    item.get("item_id"),
                    blocked.get("reason_category"),
                    blocked.get("affected_paths"),
                    blocked.get("affected_surfaces"),
                    blocked.get("roles"),
                    blocked.get("domains"),
                    blocked.get("affected_claim_ids"),
                    blocked.get("evidence_chain_ids"),
                    blocked.get("attempted_static_alternatives"),
                    blocked.get("residual_impact"),
                    blocked.get("supporting_ids"),
                )
            )
    lines.extend(_markdown_table(("Item ID", "Reason", "Paths", "Surfaces", "Roles", "Domains", "Claims", "Evidence chains", "Static alternatives", "Residual impact", "Supporting IDs"), blocked_rows))
    lines.append("")

    _append_section(lines, MARKDOWN_SECTION_TITLES[15])
    evidence_rows = [
        (
            reference.get("evidence_id"),
            reference.get("path"),
            reference.get("symbol", reference.get("location")),
            (
                f"{reference.get('line_start')}-{reference.get('line_end')}"
                if reference.get("line_start") is not None
                else "Not applicable: no line range recorded."
            ),
            reference.get("evidence_type"),
            reference.get("claim_ids"),
            reference.get("external_source", False),
            reference.get("external_access_decision_id"),
            reference.get("external_task_id"),
            reference.get("external_action"),
            reference.get("external_target"),
        )
        for reference in sorted(evidence, key=lambda item: str(item.get("evidence_id")))
    ]
    lines.extend(
        _markdown_table(
            (
                "Evidence ID",
                "Evidence-base-relative path",
                "Symbol or location",
                "Lines",
                "Evidence type",
                "Associated claim IDs",
                "External source",
                "External decision ID",
                "External task ID",
                "External action",
                "External target",
            ),
            evidence_rows,
        )
    )
    return "\n".join(lines).rstrip() + "\n"


def lint_markdown(
    text: str, snapshot: Mapping[str, Any], graph: Mapping[str, Any]
) -> list[str]:
    """Validate deterministic structure, reconciliation, and publication hygiene."""
    if not isinstance(text, str):
        return ["markdown: expected text"]
    errors: list[str] = []
    headings = [line[3:] for line in text.splitlines() if line.startswith("## ")]
    if headings != list(MARKDOWN_SECTION_TITLES):
        errors.append("section order: expected all 16 required sections exactly once")
    for pattern in SENSITIVE_MARKDOWN_PATTERNS:
        if pattern.search(text):
            errors.append("sensitive pattern: Markdown contains credential-like material")
            break
    for pattern in PLACEHOLDER_MARKDOWN_PATTERNS:
        if pattern.search(text):
            errors.append("placeholder: unresolved placeholder marker remains")
            break
    expected = render_markdown(snapshot, graph)
    if text != expected:
        errors.append("deterministic rendering: draft differs from the validated snapshot and graph")
    evidence_section = text.split("## Evidence index", 1)
    if len(evidence_section) == 2:
        for reference in graph.get("canonical_evidence", []):
            if not isinstance(reference, Mapping):
                continue
            evidence_id = reference.get("evidence_id")
            if isinstance(evidence_id, str):
                cell_prefix = f"| {_markdown_cell(evidence_id)} |"
                occurrences = sum(
                    line.startswith(cell_prefix) for line in evidence_section[1].splitlines()
                )
                if occurrences != 1:
                    errors.append(f"evidence index: {evidence_id} must occur exactly once")
    coverage = graph.get("coverage")
    if isinstance(coverage, Mapping):
        counts = coverage.get("primary_container_counts")
        if counts is not None and _markdown_cell(counts) not in text:
            errors.append("primary-container counts: rendered count is missing")
    return errors


def verify_stable_snapshot(original: Mapping[str, Any], root: Path) -> list[str]:
    """Recompute the source identity without mutating the analyzed project."""
    if not isinstance(original, Mapping):
        return ["snapshot: expected object"]
    errors: list[str] = []
    try:
        analysis_root = Path(root).resolve(strict=True)
    except OSError as exc:
        return [f"analysis root: cannot resolve: {exc}"]
    expected_root = original.get("analysis_root")
    if not isinstance(expected_root, str) or analysis_root != Path(expected_root).resolve():
        errors.append("analysis root: does not match original snapshot")
        return errors
    exclusions = original.get("exclusions", [])
    if not isinstance(exclusions, list) or not all(isinstance(item, str) for item in exclusions):
        return ["snapshot exclusions: expected string array"]
    try:
        manifest = scan_manifest(analysis_root, exclusions)
    except ContractError as exc:
        return [str(exc)]
    if manifest.get("digest") != original.get("manifest_digest"):
        errors.append("manifest fingerprint changed since the original snapshot")
    if original.get("kind") == "git":
        commit_id = _git(analysis_root, "rev-parse", "HEAD", allow_failure=True)
        if not commit_id or commit_id != original.get("commit_id"):
            errors.append("Git commit changed since the original snapshot")
        dirty = bool(_git(analysis_root, "status", "--porcelain=v1", "--untracked-files=all", allow_failure=True))
        if dirty != original.get("dirty"):
            errors.append("Git dirty state changed since the original snapshot")
    elif original.get("kind") != "non-git":
        errors.append("snapshot kind: expected git or non-git")
    return errors


def choose_output_path(target: Path, now: datetime) -> Path:
    """Choose a collision-free generated path or validate one user-named path."""
    candidate = Path(target).expanduser().resolve()
    if candidate.is_dir():
        base = f"feature-map-{now.strftime('%Y%m%d-%H%M')}"
        output = candidate / f"{base}.md"
        sequence = 2
        while output.exists():
            output = candidate / f"{base}-{sequence:02d}.md"
            sequence += 1
        return output
    if candidate.suffix.lower() != ".md":
        raise ContractError("output target must be an existing directory or a Markdown file")
    if not candidate.parent.is_dir():
        raise ContractError(f"output parent does not exist: {candidate.parent}")
    if candidate.exists():
        raise ContractError(f"user-named output file already exists: {candidate}")
    return candidate


def _resolved_cleanup_directory(path: Path, label: str) -> Path:
    raw = str(path)
    if any(character in raw for character in "*?[]{}"):
        raise ContractError(f"{label} must not contain a glob")
    try:
        resolved = Path(path).expanduser().resolve(strict=True)
    except OSError as exc:
        raise ContractError(f"{label} must resolve to an existing directory: {exc}") from exc
    if not resolved.is_dir():
        raise ContractError(f"{label} must resolve to an existing directory")
    if resolved == Path(resolved.anchor):
        raise ContractError(f"{label} must not be a drive or filesystem root")
    return resolved


def _validated_session_cleanup_owner(session_root: Path) -> dict[str, Any]:
    try:
        session = load_json(session_root / "session.json")
        owner = load_json(session_root / SESSION_CLEANUP_OWNER_FILE)
    except ContractError as exc:
        raise ContractError("session ownership record is missing or unreadable") from exc
    focus = session.get("focus_lock")
    expected = {
        "schema_version": SCHEMA_VERSION,
        "session_id": session.get("session_id"),
        "session_root": str(session_root),
    }
    if not isinstance(focus, Mapping) or focus.get("session_root") != str(session_root):
        raise ContractError("session ownership does not bind the session focus root")
    if not all(owner.get(field) == value for field, value in expected.items()):
        raise ContractError("session ownership record does not bind this session root")
    token = owner.get("owner_token")
    if not isinstance(token, str) or not re.fullmatch(r"[0-9a-f]{32}", token):
        raise ContractError("session ownership record has an invalid owner token")
    return owner


def _remote_cleanup_identity(remote_root: Path) -> dict[str, Any]:
    git_directory = remote_root / ".git"
    try:
        remote_stat = remote_root.stat()
        git_stat = git_directory.stat()
    except OSError as exc:
        raise ContractError("registered remote_root identity cannot be read") from exc
    return {
        "remote_device": remote_stat.st_dev,
        "remote_inode": remote_stat.st_ino,
        "git_device": git_stat.st_dev,
        "git_inode": git_stat.st_ino,
        "origin": redact_git_source(_read_git_origin(remote_root) or ""),
    }


def _register_remote_cleanup_owner(
    session_root: Path,
    remote_root: Path,
    project_source: str,
    output_path: Path,
) -> None:
    """Bind an acquired temporary clone to the existing pre-clone session."""
    root = Path(session_root).resolve()
    remote = Path(remote_root).resolve(strict=True)
    output = Path(output_path).resolve()
    session = load_session(root)
    owner = _validated_session_cleanup_owner(root)
    focus = session.get("focus_lock")
    if not isinstance(focus, MutableMapping) or focus.get("source_kind") != "git":
        raise ContractError("remote cleanup registration requires a Git bootstrap session")
    if focus.get("project_source") != project_source:
        raise ContractError("remote cleanup registration source does not match session focus")
    if not _is_managed_clone(remote) or not (remote / ".git").is_dir():
        raise ContractError("remote cleanup registration requires a managed temporary clone")
    origin = _read_git_origin(remote)
    if origin is None or redact_git_source(origin) != project_source:
        raise ContractError("remote cleanup registration origin does not match project source")
    if output == remote or _is_within(output, remote):
        raise ContractError("output_path must not be inside temporary remote analysis_root")
    identity = _remote_cleanup_identity(remote)
    registered_root = owner.get("remote_root")
    if registered_root is not None:
        if registered_root != str(remote) or owner.get("remote_identity") != identity:
            raise ContractError("session ownership is already bound to a different remote_root")
    for field in ("analysis_root", "evidence_base"):
        if focus.get(field) not in {None, str(remote)}:
            raise ContractError(f"session focus {field} conflicts with acquired remote_root")
    if Path(str(focus.get("output_path"))).resolve() != output:
        raise ContractError("snapshot output_path does not match session focus")
    if registered_root is not None and all(
        focus.get(field) == str(remote) for field in ("analysis_root", "evidence_base")
    ):
        return
    updated_owner = dict(owner)
    updated_owner["remote_root"] = str(remote)
    updated_owner["remote_identity"] = identity
    focus["analysis_root"] = str(remote)
    focus["evidence_base"] = str(remote)
    _touch_session(session)
    atomic_write_json(root / SESSION_CLEANUP_OWNER_FILE, updated_owner)
    append_checkpoint(root, session)
    save_session(root, session)


def _validate_remote_cleanup_owner(
    remote_root: Path, session_owner: Mapping[str, Any]
) -> None:
    if session_owner.get("remote_root") != str(remote_root):
        raise ContractError("remote_root was not registered by session ownership")
    git_directory = remote_root / ".git"
    if not git_directory.is_dir():
        raise ContractError("registered remote_root is not a temporary Git clone")
    expected_identity = _remote_cleanup_identity(remote_root)
    if session_owner.get("remote_identity") != expected_identity:
        raise ContractError("remote_root identity does not match the session ownership record")


def validate_cleanup_targets(
    session_root: Path, remote_root: Path | None, output_path: Path
) -> list[str]:
    """Return only exact cleanup roots proven disjoint from persistent output."""
    output_raw = str(output_path)
    if any(character in output_raw for character in "*?[]{}"):
        raise ContractError("output_path must not contain a glob")
    output = Path(output_path).expanduser().resolve()
    if output.suffix.lower() != ".md" or not output.parent.is_dir():
        raise ContractError("output_path must be a Markdown path with an existing parent")
    targets = [_resolved_cleanup_directory(session_root, "session_root")]
    session_owner = _validated_session_cleanup_owner(targets[0])
    if remote_root is not None:
        targets.append(_resolved_cleanup_directory(remote_root, "remote_root"))
        if not _is_managed_clone(targets[-1]):
            raise ContractError("remote_root must be inside a managed temporary clone root")
        _validate_remote_cleanup_owner(targets[-1], session_owner)
    elif session_owner.get("remote_root") is not None:
        raise ContractError("registered remote cleanup root is required")
    for target in targets:
        if output == target or _is_within(output, target):
            raise ContractError("cleanup target equals or contains output_path")
    if len(targets) == 2 and (
        targets[0] == targets[1]
        or _is_within(targets[0], targets[1])
        or _is_within(targets[1], targets[0])
    ):
        raise ContractError("cleanup targets must be exact disjoint roots")
    return [str(target) for target in targets]


def _render_context_errors(
    snapshot: Mapping[str, Any], graph: Mapping[str, Any], session: Mapping[str, Any]
) -> list[str]:
    errors: list[str] = []
    if snapshot.get("snapshot_id") != session.get("snapshot_id"):
        errors.append("snapshot_id does not match session")
    metadata = graph.get("metadata")
    if not isinstance(metadata, Mapping):
        errors.append("graph metadata is missing")
    else:
        if metadata.get("session_id") != session.get("session_id"):
            errors.append("graph session_id does not match session")
        if metadata.get("snapshot_id") != snapshot.get("snapshot_id"):
            errors.append("graph snapshot_id does not match snapshot")
    errors.extend(validate_graph(graph, session))
    return errors


def _markdown_bytes_digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _linted_artifact(
    session: Mapping[str, Any], snapshot: Mapping[str, Any], graph: Mapping[str, Any], path: Path
) -> Mapping[str, Any] | None:
    registry = session.get("artifact_registry")
    artifact = registry.get("linted-output") if isinstance(registry, Mapping) else None
    metadata = graph.get("metadata") if isinstance(graph.get("metadata"), Mapping) else {}
    if not isinstance(artifact, Mapping):
        return None
    expected = {
        "artifact_type": "linted_output",
        "status": "LINTED",
        "session_id": session.get("session_id"),
        "snapshot_id": snapshot.get("snapshot_id"),
        "artifact_revision": session.get("artifact_revision"),
        "graph_artifact_revision": metadata.get("artifact_revision"),
        "markdown_path": str(path.resolve()),
        "output_path": str(Path(str(snapshot.get("output_path"))).resolve()),
    }
    if all(artifact.get(field) == value for field, value in expected.items()):
        return artifact
    return None


def _publish_linted_bytes(draft: Path, output_path: Path, expected_digest: str) -> None:
    output = output_path.resolve()
    if not output.parent.is_dir():
        raise ContractError(f"output parent does not exist: {output.parent}")
    reservation_token = os.urandom(32)
    reservation_identity: tuple[int, int] | None = None
    reservation_descriptor = -1
    descriptor = -1
    temporary: Path | None = None
    published = False

    def reservation_is_owned(*, retry_transient_identity: bool = False) -> bool:
        if reservation_identity is None:
            return False
        attempts = 5 if retry_transient_identity else 1
        for attempt in range(attempts):
            try:
                stat = output.stat()
                if output.read_bytes() != reservation_token:
                    return False
                if (stat.st_dev, stat.st_ino) == reservation_identity:
                    return True
            except OSError:
                return False
            if attempt + 1 < attempts:
                time.sleep(0.01)
        return False

    try:
        try:
            reservation_descriptor = os.open(
                output,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
        except FileExistsError as exc:
            raise ContractError(f"output path collision: {output}") from exc
        os.write(reservation_descriptor, reservation_token)
        os.fsync(reservation_descriptor)
        reserved_stat = os.fstat(reservation_descriptor)
        reservation_identity = (reserved_stat.st_dev, reserved_stat.st_ino)
        os.close(reservation_descriptor)
        reservation_descriptor = -1
        descriptor, temporary_name = tempfile.mkstemp(
            dir=output.parent, prefix=f".{output.name}.", suffix=".tmp"
        )
        temporary = Path(temporary_name)
        with draft.open("rb") as source, os.fdopen(descriptor, "wb") as destination:
            descriptor = -1
            shutil.copyfileobj(source, destination)
            destination.flush()
            os.fsync(destination.fileno())
        copied = temporary.read_bytes()
        if _markdown_bytes_digest(copied) != expected_digest:
            raise ContractError("temporary Markdown copy failed digest verification")
        if not reservation_is_owned(retry_transient_identity=True):
            raise ContractError("output reservation was replaced or modified before publication")
        os.replace(temporary, output)
        published = True
    except OSError as exc:
        raise ContractError(f"cannot publish Markdown atomically: {exc}") from exc
    finally:
        if reservation_descriptor >= 0:
            os.close(reservation_descriptor)
        if descriptor >= 0:
            os.close(descriptor)
        if temporary is not None:
            try:
                temporary.unlink()
            except FileNotFoundError:
                pass
        if not published and reservation_is_owned(retry_transient_identity=True):
            try:
                output.unlink()
            except FileNotFoundError:
                pass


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
    if set(session_definitions["task"].get("required", ())) != set(TASK_REQUIRED_FIELDS):
        raise ContractError("session task required fields do not match runtime")
    if (
        session_definitions["task"]
        .get("properties", {})
        .get("status", {})
        .get("enum")
        != list(TASK_TRANSITIONS)
    ):
        raise ContractError("session task lifecycle does not match runtime")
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
    required_graph_definitions = {
        "investigation_packet",
        "chain_stage",
        "evidence_reference",
        "canonical_evidence_reference",
        "feature",
        "permission_binding",
        "observed_command",
        "coverage_source",
        "role",
        "surface",
        "isolated_evidence",
        "investigation_item",
        "human_review_request",
    }
    if not required_graph_definitions.issubset(graph_schema.get("$defs", {})):
        raise ContractError("graph schema definitions are incomplete")
    graph_definitions = graph_schema["$defs"]
    if set(graph_definitions["investigation_packet"].get("required", ())) != set(
        PACKET_REQUIRED_FIELDS
    ):
        raise ContractError("packet schema required fields do not match runtime")
    if set(graph_definitions["feature"].get("required", ())) != set(FEATURE_REQUIRED_FIELDS):
        raise ContractError("feature schema required fields do not match runtime")
    if set(graph_definitions["chain_stage"].get("required", ())) != set(
        CHAIN_STAGE_REQUIRED_FIELDS
    ):
        raise ContractError("chain-stage schema required fields do not match runtime")
    if set(
        graph_definitions["chain_stage"]
        .get("properties", {})
        .get("rating", {})
        .get("enum", ())
    ) != CHAIN_STAGE_RATINGS:
        raise ContractError("chain-stage ratings do not match runtime")
    if set(
        graph_definitions["observed_command"]
        .get("properties", {})
        .get("kind", {})
        .get("enum", ())
    ) != COMMAND_KINDS:
        raise ContractError("observed-command kinds do not match runtime")
    if "cwd" not in graph_definitions["observed_command"].get("required", ()):
        raise ContractError("observed-command cwd is missing from schema")
    if not graph_definitions["observed_command"].get("properties", {}).get(
        "cwd", {}
    ).get("pattern"):
        raise ContractError("observed-command cwd normalization is missing from schema")
    if set(
        graph_schema.get("properties", {})
        .get("coverage", {})
        .get("required", ())
    ) != {
        "primary_container_counts",
        "feature_count",
        "evidence_count",
        "surface_counts",
        "blocked_counts",
        "discovered_surface_ids",
        "discovery_source_refs",
    }:
        raise ContractError("coverage schema required fields do not match runtime")
    task_schema_properties = session_definitions["task"].get("properties", {})
    if not {
        "accepted_packet_id",
        "accepted_packet_digest",
        "accepted_packet_artifact_revision",
    }.issubset(task_schema_properties):
        raise ContractError("accepted-packet task bindings are missing from schema")
    if (
        graph_definitions["permission_binding"]
        .get("properties", {})
        .get("outcome", {})
        .get("const")
        != "APPROVED"
    ):
        raise ContractError("packet permission schema must reject denied authorization")
    packet_schema_properties = graph_definitions["investigation_packet"].get("properties", {})
    if not packet_schema_properties.get("processed_investigation_items", {}).get(
        "uniqueItems"
    ):
        raise ContractError("processed investigation item uniqueness is missing from schema")
    if not packet_schema_properties.get("discovered_surface_ids", {}).get("uniqueItems"):
        raise ContractError("discovered surface uniqueness is missing from schema")
    decision_conditionals = session_definitions["decision"].get("allOf", [])
    typed_decision_required = {
        "decision_type", "task_id", "action", "target", "scope", "outcome"
    }
    if (
        not decision_conditionals
        or not typed_decision_required.issubset(
            decision_conditionals[0].get("then", {}).get("required", ())
        )
    ):
        raise ContractError("typed decision conditional requirements are missing from schema")
    isolated_schema = graph_definitions["isolated_evidence"]
    if set(
        isolated_schema.get("properties", {}).get("artifact_type", {}).get("enum", ())
    ) != ISOLATED_ARTIFACT_TYPES:
        raise ContractError("isolated evidence artifact enum does not match runtime")
    if not {
        "review_id", "status", "blocking", "question", "affected_claim_ids"
    }.issubset(graph_definitions["human_review_request"].get("required", ())):
        raise ContractError("human review schema required fields do not match runtime")
    if not graph_definitions["role"].get("properties", {}).get(
        "common_features", {}
    ).get("uniqueItems"):
        raise ContractError("role feature reference uniqueness is missing from schema")
    if (
        _is_datetime_string("not-a-date")
        or _normalized_evidence_path("../escape.py") is not None
        or _normalized_evidence_path("C:/absolute.py") is not None
        or _observed_command_risk(["pytest", "-q"]) != "forbidden"
        or _observed_command_risk(["npm", "build"]) != "forbidden"
        or _observed_command_risk(["curl", "https://example.invalid"]) != "external"
        or _observed_command_risk(["unknown-tool", "source.txt"]) != "unknown"
        or _observed_command_risk(["rg", "--pre", "hook", "x"]) != "execution-hook"
        or _observed_command_risk(["rg", "stable", "source.txt"]) is not None
        or _observed_command_risk(["Get-Content", "-LiteralPath", "source.txt"])
        is not None
        or _observed_command_risk(["git", "status", "--short"]) is not None
        or _normalized_command_cwd(".") != "."
        or _normalized_command_cwd("../escape") is not None
        or _observed_command_read_targets(
            ["Get-Content", "-LiteralPath", "../escape"], "src"
        )[1] is None
        or _observed_command_read_targets(
            ["Select-String", "pattern", "source.txt"], "."
        )[1] is None
        or not _path_overlaps_scopes("src", ["src/secrets"])
        or _observed_command_read_targets(
            ["git", "show", "HEAD:source.txt"], "."
        ) != (["source.txt"], None)
        or _observed_command_read_targets(
            ["git", "rev-parse", "--verify", "HEAD:source.txt"], "."
        ) != (["source.txt"], None)
        or _observed_command_read_targets(
            ["git", "cat-file", "-p", "HEAD"], "."
        )[1] is None
        or _observed_command_read_targets(
            ["git", "diff", "--", "source.txt:variant"], "."
        )[1] is None
        or _observed_command_read_targets(
            ["git", "rev-parse", "--verify", "C:/outside"], "."
        )[1] is None
        or _observed_command_read_targets(
            ["Get-Content", "-Path", "src/*/*"], "."
        )[1] is None
    ):
        raise ContractError("packet/graph negative acceptance-domain self-test failed")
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

        valid_session = json.loads(json.dumps(bootstrap))
        valid_session["snapshot_id"] = "snapshot-self-test"
        valid_session["current_phase"] = "DOMAIN_INVESTIGATION"
        valid_session["task_registry"] = {
            "task-self-test": {
                "task_id": "task-self-test",
                "session_id": valid_session["session_id"],
                "snapshot_id": "snapshot-self-test",
                "protocol_version": PROTOCOL_VERSION,
                "status": "SUBMITTED",
                "task_type": "domain-investigation",
                "assigned_subagent_id": "agent-self-test",
                "creation_reason": "Validate the complete packet contract.",
                "priority": "NORMAL",
                "independence_group": "self-test-group",
                "blinded_from_task_ids": [],
                "business_domain": "self-test",
                "business_objects": ["source"],
                "target_roles": [],
                "assigned_investigation_item_ids": ["item-self-test"],
                "processed_investigation_item_ids": [],
                "invalidated_investigation_item_ids": [],
                "assigned_product_surfaces": [],
                "relevant_states_entities": [],
                "channels": [],
                "neighboring_domain_interfaces": [],
                "explicit_exclusions": [],
                "primary_scope": ["source.txt"],
                "authorized_lookup_scope": [],
                "prohibited_scope": ["secrets"],
                "permissions": {},
                "decision_dependencies": [],
                "correction_count": 0,
                "invalidated": False,
            }
        }
        discovery_contract = {
            "discovered_surface_ids": [],
            "discovery_evidence_refs": [],
        }
        discovery_digest = _canonical_digest(discovery_contract)
        valid_session["artifact_registry"] = {
            "inventory-self-test": {
                "artifact_id": "inventory-self-test",
                "artifact_type": "inventory",
                "status": "VALID",
                "session_id": valid_session["session_id"],
                "snapshot_id": "snapshot-self-test",
                "schema_version": SCHEMA_VERSION,
                "producing_phase": "INVENTORY",
                "artifact_revision": 0,
                "decision_dependencies": [],
                "task_dependencies": [],
                "role_dependencies": [],
                "revision": 1,
                "invalidated": False,
                **discovery_contract,
                "digest": discovery_digest,
            }
        }
        valid_packet = {
            "schema_version": SCHEMA_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "packet_id": "packet-self-test",
            "session_id": valid_session["session_id"],
            "snapshot_id": "snapshot-self-test",
            "artifact_revision": 0,
            "task_id": "task-self-test",
            "subagent_id": "agent-self-test",
            "task_summary": "Inspect the bounded source.",
            "investigation_question": "What static behavior is present?",
            "starting_evidence_refs": [],
            "new_evidence_refs": [
                {
                    "evidence_id": "evidence-self-test",
                    "snapshot_id": "snapshot-self-test",
                    "path": "source.txt",
                    "evidence_type": "production-code",
                }
            ],
            "processed_investigation_items": ["item-self-test"],
            "roles": [],
            "candidate_functions": [],
            "isolated_capabilities": [],
            "referrals": [],
            "permission_requests": [],
            "boundary_observations": [],
            "excluded_hypotheses": [],
            "conclusion": "The bounded source was statically inspected.",
            "remaining_unknowns": [],
            "coverage": {},
            "suggested_state": "Uncertain or conflicting",
            "suggested_confidence": "Low",
            "primary_scope": ["source.txt"],
            "authorized_lookup_scope": [],
            "prohibited_scope": ["secrets"],
            "permissions": [],
            "commands_observed": [
                {
                    "actor": "agent-self-test",
                    "kind": "static-read",
                    "cwd": ".",
                    "argv": ["rg", "stable", "source.txt"],
                    "executed": True,
                }
            ],
            "forbidden_action_declarations": {
                "build": False,
                "test": False,
                "start_service": False,
                "install_dependency": False,
                "project_script": False,
                "direct_user_contact": False,
            },
            "independence_group": "self-test-group",
            "blinded_from_task_ids": [],
            "discovered_surface_ids": [],
            "discovery_evidence_refs": [],
        }
        packet_errors = validate_packet(valid_packet, valid_session)
        if packet_errors:
            raise ContractError(
                "complete packet instance self-test failed: " + "; ".join(packet_errors)
            )
        invalid_packet = json.loads(json.dumps(valid_packet))
        invalid_packet["processed_investigation_items"] = [
            "item-self-test",
            "item-self-test",
        ]
        if not validate_packet(invalid_packet, valid_session):
            raise ContractError("duplicate packet item negative self-test failed")
        invalid_packet = json.loads(json.dumps(valid_packet))
        invalid_packet["discovered_surface_ids"] = ["surface-duplicate", "surface-duplicate"]
        if not validate_packet(invalid_packet, valid_session):
            raise ContractError("duplicate discovered surface negative self-test failed")
        invalid_packet = json.loads(json.dumps(valid_packet))
        invalid_packet["commands_observed"][0]["cwd"] = "secrets"
        invalid_packet["commands_observed"][0]["argv"] = ["rg", "stable"]
        if not validate_packet(invalid_packet, valid_session):
            raise ContractError("command cwd scope negative self-test failed")

        now = _utc_now()
        valid_graph = {
            "schema_version": SCHEMA_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "metadata": {
                "session_id": valid_session["session_id"],
                "snapshot_id": "snapshot-self-test",
                "artifact_revision": 0,
                "created_at": now,
                "updated_at": now,
            },
            "roles": [],
            "surfaces": [],
            "current_features": [],
            "non_current_functions": [],
            "isolated_evidence": [],
            "canonical_evidence": [],
            "investigation_items": [],
            "accepted_packets": [],
            "human_review_requests": [],
            "coverage": {
                "primary_container_counts": {
                    "current": 0,
                    "non_current": 0,
                    "isolated": 0,
                    "total": 0,
                },
                "feature_count": 0,
                "evidence_count": 0,
                "surface_counts": {},
                "blocked_counts": {},
                "discovered_surface_ids": [],
                "discovery_source_refs": [
                    {
                        "source_type": "SESSION_INVENTORY",
                        "source_id": "inventory-self-test",
                        "session_id": valid_session["session_id"],
                        "snapshot_id": "snapshot-self-test",
                        "artifact_revision": 0,
                        "digest": discovery_digest,
                        "evidence_refs": [],
                    }
                ],
            },
        }
        graph_errors = validate_graph(valid_graph, valid_session)
        if graph_errors:
            raise ContractError(
                "complete graph instance self-test failed: " + "; ".join(graph_errors)
            )
        invalid_graph = json.loads(json.dumps(valid_graph))
        invalid_graph["human_review_requests"] = [
            {
                "review_id": "review-self-test",
                "status": "PENDING",
                "blocking": False,
                "affected_claim_ids": ["claim-missing"],
            }
        ]
        if not validate_graph(invalid_graph, valid_session):
            raise ContractError("human review required-field negative self-test failed")
        invalid_graph = json.loads(json.dumps(valid_graph))
        invalid_graph["investigation_items"] = [
            {
                "item_id": "item-foreign",
                "item_type": "domain-investigation",
                "owner_task_id": "task-self-test",
                "terminal_classification": "UNRESOLVED",
                "primary_container": "CURRENT_FEATURE",
                "primary_id": "feature-missing",
            }
        ]
        assignment_errors = validate_graph(invalid_graph, valid_session)
        if not any("owner task assignment" in error for error in assignment_errors):
            raise ContractError("investigation assignment closure negative self-test failed")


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
                action = next_action(session_payload, args.session_root)
                if action.get("kind") == "ASK_QUESTION":
                    question = {key: value for key, value in action.items() if key != "kind"}
                    record_event(
                        session_payload,
                        {"kind": "question-opened", "question": question},
                    )
                    append_checkpoint(args.session_root, session_payload)
                    save_session(args.session_root, session_payload)
                    action = next_action(session_payload, args.session_root)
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
        if args.command == "validate-packet":
            packet_payload = load_json(args.packet)
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
                registry = session_payload.get("task_registry")
                task = (
                    registry.get(packet_payload.get("task_id"))
                    if isinstance(registry, Mapping)
                    else None
                )
                if not isinstance(task, MutableMapping) and isinstance(registry, Mapping):
                    correction_tasks = [
                        candidate
                        for candidate in registry.values()
                        if isinstance(candidate, MutableMapping)
                        and candidate.get("status") == "CORRECTION_REQUESTED"
                    ]
                    if len(correction_tasks) == 1:
                        task = correction_tasks[0]
                packet_errors = validate_packet(packet_payload, session_payload)
                if isinstance(task, MutableMapping) and task.get("status") == "CORRECTION_REQUESTED":
                    rejected_relative = task.get("rejected_packet_path")
                    allowed_fields = task.get("correction_allowed_fields")
                    if not isinstance(rejected_relative, str) or not isinstance(allowed_fields, list):
                        packet_errors.append("correction lineage is missing")
                    else:
                        rejected_path = (Path(args.session_root).resolve() / rejected_relative).resolve()
                        try:
                            rejected_path.relative_to(Path(args.session_root).resolve())
                            rejected_packet = load_json(rejected_path)
                        except (ValueError, ContractError) as exc:
                            packet_errors.append(f"correction lineage is invalid: {exc}")
                        else:
                            packet_errors.extend(
                                _packet_correction_scope_errors(
                                    rejected_packet, packet_payload, allowed_fields
                                )
                            )
                if packet_errors:
                    if isinstance(task, MutableMapping) and task.get("status") in {
                        "SUBMITTED",
                        "CORRECTION_REQUESTED",
                    }:
                        correction_count = task.get("correction_count", 0)
                        if correction_count == 0 and task.get("status") == "SUBMITTED":
                            task["correction_count"] = 1
                            task["status"] = "CORRECTION_REQUESTED"
                            correction_fields = _packet_correction_fields(packet_errors)
                            correction_root = Path(args.session_root).resolve() / "corrections"
                            correction_root.mkdir(parents=True, exist_ok=True)
                            task_key = hashlib.sha256(
                                str(task.get("task_id", "packet")).encode("utf-8")
                            ).hexdigest()[:16]
                            rejected_path = correction_root / f"rejected-{task_key}-1.json"
                            atomic_write_json(rejected_path, packet_payload)
                            task["correction_allowed_fields"] = correction_fields
                            task["rejected_packet_path"] = rejected_path.relative_to(
                                Path(args.session_root).resolve()
                            ).as_posix()
                            task["rejected_packet_digest"] = _canonical_digest(packet_payload)
                        else:
                            task["status"] = "BLOCKED"
                            task["blocked_reason"] = "SECOND_INVALID_PACKET"
                        task["last_packet_errors"] = packet_errors
                        task["updated_at"] = _utc_now()
                        _touch_session(session_payload)
                        append_checkpoint(args.session_root, session_payload)
                        save_session(args.session_root, session_payload)
                    raise ContractError("; ".join(packet_errors))
                if not isinstance(task, MutableMapping) or task.get("status") not in {
                    "SUBMITTED",
                    "CORRECTION_REQUESTED",
                }:
                    raise PrerequisiteError(
                        "packet acceptance requires a SUBMITTED or CORRECTION_REQUESTED task"
                    )
                if task.get("status") == "CORRECTION_REQUESTED" and task.get("correction_count") != 1:
                    raise ContractError("correction transaction count is inconsistent")
                task["status"] = "ACCEPTED"
                task["accepted_packet_id"] = packet_payload["packet_id"]
                task["accepted_packet_digest"] = _canonical_digest(packet_payload)
                task["accepted_packet_artifact_revision"] = packet_payload["artifact_revision"]
                task.pop("last_packet_errors", None)
                task.pop("blocked_reason", None)
                task["processed_investigation_item_ids"] = list(
                    dict.fromkeys(
                        [
                            *task.get("processed_investigation_item_ids", []),
                            *packet_payload.get("processed_investigation_items", []),
                        ]
                    )
                )
                task["updated_at"] = _utc_now()
                _touch_session(session_payload)
                append_checkpoint(args.session_root, session_payload)
                save_session(args.session_root, session_payload)
            print(
                json.dumps(
                    {
                        "command": args.command,
                        "status": "PASS",
                        "packet_id": packet_payload["packet_id"],
                        "task_id": packet_payload["task_id"],
                    },
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "validate-graph":
            graph_payload = load_json(args.graph)
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
                mechanical_changes: list[str] = []
                if args.repair_mechanics:
                    expected_graph = (
                        Path(args.session_root).resolve() / "feature-graph.json"
                    ).resolve()
                    if Path(args.graph).resolve() != expected_graph:
                        raise ContractError(
                            "mechanical repair is restricted to session feature-graph.json"
                        )
                    mechanical_changes = repair_graph_mechanics(
                        graph_payload, session_payload
                    )
                    if mechanical_changes:
                        metadata = graph_payload.get("metadata")
                        if isinstance(metadata, MutableMapping):
                            metadata["updated_at"] = _utc_now()
                            metadata["artifact_revision"] = int(
                                session_payload.get("artifact_revision", -1)
                            ) + 1
                        atomic_write_json(args.graph, graph_payload)
                        _touch_session(session_payload)
                        append_checkpoint(args.session_root, session_payload)
                        save_session(args.session_root, session_payload)
                graph_errors = validate_graph(graph_payload, session_payload)
            if args.repair_mechanics:
                print(
                    json.dumps(
                        {
                            "command": args.command,
                            "status": "PASS",
                            "repaired": bool(mechanical_changes),
                            "mechanical_changes": mechanical_changes,
                            "remaining_validation_errors": graph_errors,
                        },
                        ensure_ascii=False,
                        sort_keys=True,
                    )
                )
                return SUCCESS
            if graph_errors:
                raise ContractError("; ".join(graph_errors))
            print(
                json.dumps(
                    {
                        "command": args.command,
                        "status": "PASS",
                        "artifact_revision": graph_payload["metadata"]["artifact_revision"],
                    },
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "render":
            snapshot_payload = load_json(args.snapshot)
            graph_payload = load_json(args.graph)
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
                context_errors = _render_context_errors(
                    snapshot_payload, graph_payload, session_payload
                )
                if context_errors:
                    raise ContractError("; ".join(context_errors))
                if Path(str(snapshot_payload.get("session_root"))).resolve() != args.session_root.resolve():
                    raise ContractError("snapshot session_root does not match command session_root")
                _validate_internal_output(args.draft, snapshot_payload)
                analysis_root = Path(str(snapshot_payload.get("analysis_root"))).resolve()
                output_path = Path(str(snapshot_payload.get("output_path"))).resolve()
                remote_root = analysis_root if snapshot_payload.get("kind") == "git" else None
                validate_cleanup_targets(args.session_root, remote_root, output_path)
                if args.publish:
                    artifact = _linted_artifact(
                        session_payload, snapshot_payload, graph_payload, args.draft
                    )
                    if artifact is None:
                        raise PrerequisiteError(
                            "publish requires the exact current linted Markdown digest"
                        )
                    try:
                        draft_bytes = args.draft.read_bytes()
                    except OSError as exc:
                        raise PrerequisiteError(f"cannot read linted Markdown draft: {exc}") from exc
                    digest = _markdown_bytes_digest(draft_bytes)
                    if digest != artifact.get("markdown_digest"):
                        raise PrerequisiteError(
                            "publish requires the exact current linted Markdown digest"
                        )
                    stability_errors = verify_stable_snapshot(
                        snapshot_payload, analysis_root
                    )
                    if stability_errors:
                        raise SnapshotDriftError("; ".join(stability_errors))
                    _publish_linted_bytes(args.draft, output_path, digest)
                    _touch_session(session_payload)
                    mutable_artifact = session_payload["artifact_registry"]["linted-output"]
                    mutable_artifact["status"] = "PUBLISHED_ATOMIC"
                    mutable_artifact["artifact_revision"] = session_payload[
                        "artifact_revision"
                    ]
                    mutable_artifact["published_at"] = _utc_now()
                    append_checkpoint(args.session_root, session_payload)
                    save_session(args.session_root, session_payload)
                    print(
                        json.dumps(
                            {
                                "command": args.command,
                                "status": "PASS",
                                "output": str(output_path),
                                "markdown_digest": digest,
                                "published": True,
                            },
                            sort_keys=True,
                        )
                    )
                    return SUCCESS
                stability_errors = verify_stable_snapshot(snapshot_payload, analysis_root)
                if stability_errors:
                    raise SnapshotDriftError("; ".join(stability_errors))
                rendered = render_markdown(snapshot_payload, graph_payload)
                atomic_write_text(args.draft, rendered)
            print(
                json.dumps(
                    {
                        "command": args.command,
                        "status": "PASS",
                        "draft": str(args.draft.resolve()),
                        "markdown_digest": _markdown_bytes_digest(
                            args.draft.read_bytes()
                        ),
                        "published": False,
                    },
                    sort_keys=True,
                )
            )
            return SUCCESS
        if args.command == "lint":
            snapshot_payload = load_json(args.snapshot)
            graph_payload = load_json(args.graph)
            with session_lock(args.session_root):
                session_payload = load_session(args.session_root)
                context_errors = _render_context_errors(
                    snapshot_payload, graph_payload, session_payload
                )
                if context_errors:
                    raise ContractError("; ".join(context_errors))
                if Path(str(snapshot_payload.get("session_root"))).resolve() != args.session_root.resolve():
                    raise ContractError("snapshot session_root does not match command session_root")
                _validate_internal_output(args.markdown, snapshot_payload)
                analysis_root = Path(str(snapshot_payload.get("analysis_root"))).resolve()
                output_path = Path(str(snapshot_payload.get("output_path"))).resolve()
                remote_root = analysis_root if snapshot_payload.get("kind") == "git" else None
                validate_cleanup_targets(args.session_root, remote_root, output_path)
                stability_errors = verify_stable_snapshot(snapshot_payload, analysis_root)
                if stability_errors:
                    raise SnapshotDriftError("; ".join(stability_errors))
                try:
                    markdown_bytes = args.markdown.read_bytes()
                    markdown_text = markdown_bytes.decode("utf-8")
                except (OSError, UnicodeError) as exc:
                    raise ContractError(f"cannot read Markdown draft: {exc}") from exc
                lint_errors = lint_markdown(
                    markdown_text, snapshot_payload, graph_payload
                )
                if lint_errors:
                    raise ContractError("; ".join(lint_errors))
                _touch_session(session_payload)
                metadata = graph_payload["metadata"]
                session_payload["artifact_registry"]["linted-output"] = _new_artifact_record(
                    session_payload,
                    artifact_id="linted-output",
                    artifact_type="linted_output",
                    status="LINTED",
                    artifact_revision=session_payload["artifact_revision"],
                    details={
                        "graph_artifact_revision": metadata["artifact_revision"],
                        "markdown_path": str(args.markdown.resolve()),
                        "markdown_digest": _markdown_bytes_digest(markdown_bytes),
                        "output_path": str(output_path),
                        "linted_at": _utc_now(),
                    },
                )
                append_checkpoint(args.session_root, session_payload)
                save_session(args.session_root, session_payload)
            print(
                json.dumps(
                    {
                        "command": args.command,
                        "status": "PASS",
                        "markdown": str(args.markdown.resolve()),
                        "markdown_digest": _markdown_bytes_digest(markdown_bytes),
                    },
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
