#!/usr/bin/env python3
"""Deterministic state and artifact tooling for the Feature Map Skill."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
PROTOCOL_VERSION = "1.0"
SUCCESS = 0
INVALID_INPUT = 2
BLOCKED_PREREQUISITE = 3
SNAPSHOT_DRIFT = 4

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
    for field in ("session_id", "snapshot_id", "current_phase", "created_at", "updated_at"):
        error = _non_empty_string_error(payload, field)
        if error:
            errors.append(error)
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
    for field in ("decisions", "degradations", "invalidations"):
        error = _type_error(payload, field, list)
        if error:
            errors.append(error)
        errors.extend(_array_item_type_errors(payload, field, Mapping))
    if "pending_question" in payload and payload["pending_question"] is not None and not isinstance(
        payload["pending_question"], Mapping
    ):
        errors.append("pending_question: expected object or null")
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
        target = Path(temporary_directory) / "atomic.json"
        atomic_write_json(target, {"status": "PASS"})
        if load_json(target) != {"status": "PASS"}:
            raise ContractError("atomic JSON self-test failed")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        if args.command == "self-test":
            _run_self_test()
            print(json.dumps({"command": "self-test", "status": "PASS"}, sort_keys=True))
            return SUCCESS
        _preflight_json_arguments(args)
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
    except ContractError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return INVALID_INPUT


if __name__ == "__main__":
    raise SystemExit(main())
