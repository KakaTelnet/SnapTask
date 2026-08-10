#!/usr/bin/env python3
"""Focused standard-library contracts for the Feature Map deterministic tool."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = ROOT / "skills" / "feature-map" / "scripts" / "feature_map_tool.py"
SESSION_SCHEMA_PATH = TOOL_PATH.with_name("session.schema.json")
GRAPH_SCHEMA_PATH = TOOL_PATH.with_name("feature_graph.schema.json")

COMMANDS = {
    "doctor",
    "self-test",
    "snapshot",
    "inventory",
    "session-init",
    "session-status",
    "session-next",
    "session-record",
    "session-checkpoint",
    "session-transition",
    "session-resume",
    "session-invalidate",
    "validate-packet",
    "validate-graph",
    "render",
    "lint",
}


def load_tool():
    if not TOOL_PATH.is_file():
        raise AssertionError(f"missing tool: {TOOL_PATH}")
    spec = importlib.util.spec_from_file_location("feature_map_tool", TOOL_PATH)
    if spec is None or spec.loader is None:
        raise AssertionError(f"cannot import tool: {TOOL_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def minimal_session() -> dict[str, object]:
    return {
        "schema_version": 1,
        "protocol_version": "1.0",
        "session_id": "session-1",
        "snapshot_id": "snapshot-1",
        "artifact_revision": 0,
        "current_phase": "preflight",
        "focus_lock": {},
        "decisions": [],
        "pending_question": None,
        "task_registry": {},
        "failure_registry": {},
        "artifact_registry": {},
        "degradations": [],
        "invalidations": [],
        "created_at": "2026-08-10T00:00:00Z",
        "updated_at": "2026-08-10T00:00:00Z",
    }


def minimal_packet() -> dict[str, object]:
    return {
        "schema_version": 1,
        "protocol_version": "1.0",
        "packet_id": "packet-1",
        "session_id": "session-1",
        "snapshot_id": "snapshot-1",
        "task_id": "task-1",
        "task_summary": "Inspect the bounded scope.",
        "investigation_question": "What behavior is reachable?",
        "starting_evidence_refs": [],
        "new_evidence_refs": [],
        "processed_investigation_items": [],
        "roles": [],
        "candidate_functions": [],
        "isolated_capabilities": [],
        "referrals": [],
        "permission_requests": [],
        "boundary_observations": [],
        "excluded_hypotheses": [],
        "conclusion": "No supported conclusion yet.",
        "remaining_unknowns": [],
        "coverage": {},
        "suggested_state": "UNCERTAIN",
        "suggested_confidence": "LOW",
    }


def minimal_evidence_reference() -> dict[str, object]:
    return {
        "evidence_id": "evidence-1",
        "snapshot_id": "snapshot-1",
        "path": "src/example.py",
        "symbol": "example",
        "line_start": 1,
        "line_end": 2,
        "evidence_type": "production-code",
    }


def minimal_chain_stage() -> dict[str, object]:
    return {
        "stage": "entry",
        "rating": "SUPPORTED",
        "evidence_refs": ["evidence-1"],
        "rationale": "The entry is directly registered.",
    }


def minimal_feature() -> dict[str, object]:
    return {
        "feature_id": "feature-1",
        "name": "Example feature",
        "roles": ["operator"],
        "surfaces": ["web"],
        "state": "Implemented",
        "confidence": "HIGH",
        "current_behavior": "Performs the example outcome.",
        "product_intent": "Retain the example outcome.",
        "intent_delta": "none",
        "production_reachability": {},
        "chain_coverage": [minimal_chain_stage()],
        "evidence_refs": ["evidence-1"],
        "coverage_refs": ["coverage-1"],
    }


def minimal_graph() -> dict[str, object]:
    return {
        "schema_version": 1,
        "protocol_version": "1.0",
        "metadata": {
            "session_id": "session-1",
            "snapshot_id": "snapshot-1",
            "artifact_revision": 0,
            "created_at": "2026-08-10T00:00:00Z",
            "updated_at": "2026-08-10T00:00:00Z",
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
        "coverage": {},
    }


class CliSchemaContract(unittest.TestCase):
    maxDiff = None

    def test_CliSchema_all_canonical_commands_are_registered(self) -> None:
        tool = load_tool()
        parser = tool.build_parser()
        subparser_actions = [
            action for action in parser._actions if hasattr(action, "choices") and action.choices
        ]
        self.assertEqual(len(subparser_actions), 1)
        self.assertEqual(set(subparser_actions[0].choices), COMMANDS)

    def test_CliSchema_all_command_shapes_parse(self) -> None:
        tool = load_tool()
        parser = tool.build_parser()
        examples = [
            ["doctor", "--request", "request.json"],
            ["self-test"],
            ["snapshot", "--request", "request.json", "--output", "snapshot.json"],
            ["inventory", "--analysis-root", ".", "--snapshot", "snapshot.json", "--output", "inventory.json"],
            ["session-init", "--request", "request.json", "--session-root", "session"],
            ["session-status", "--session-root", "session"],
            ["session-next", "--session-root", "session"],
            ["session-record", "--session-root", "session", "--event", "event.json"],
            ["session-checkpoint", "--session-root", "session"],
            ["session-transition", "--session-root", "session", "--to", "inventory"],
            ["session-resume", "--session-root", "session", "--snapshot", "snapshot.json"],
            ["session-invalidate", "--session-root", "session", "--cause", "cause.json"],
            ["validate-packet", "--session-root", "session", "--packet", "packet.json"],
            ["validate-graph", "--session-root", "session", "--graph", "graph.json"],
            ["render", "--session-root", "session", "--snapshot", "snapshot.json", "--graph", "graph.json", "--draft", "draft.md", "--publish"],
            ["lint", "--session-root", "session", "--snapshot", "snapshot.json", "--graph", "graph.json", "--markdown", "draft.md"],
        ]
        parsed_commands = [parser.parse_args(argv).command for argv in examples]
        self.assertEqual(len(parsed_commands), len(COMMANDS))
        self.assertEqual(set(parsed_commands), COMMANDS)

    def test_CliSchema_exit_code_mapping(self) -> None:
        tool = load_tool()
        self.assertEqual(
            {
                "success": tool.SUCCESS,
                "invalid_input": tool.INVALID_INPUT,
                "blocked_prerequisite": tool.BLOCKED_PREREQUISITE,
                "snapshot_drift": tool.SNAPSHOT_DRIFT,
            },
            {"success": 0, "invalid_input": 2, "blocked_prerequisite": 3, "snapshot_drift": 4},
        )
        self.assertEqual(tool.main(["self-test"]), 0)
        self.assertEqual(tool.main(["doctor"]), 2)
        with tempfile.TemporaryDirectory() as temp_dir:
            request = Path(temp_dir) / "request.json"
            request.write_text("{}\n", encoding="utf-8")
            self.assertEqual(tool.main(["doctor", "--request", str(request)]), 3)

    def test_CliSchema_malformed_json_is_invalid_input(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            malformed = Path(temp_dir) / "malformed.json"
            malformed.write_text('{"broken":', encoding="utf-8")
            with self.assertRaises(tool.ContractError):
                tool.load_json(malformed)
            completed = subprocess.run(
                [sys.executable, str(TOOL_PATH), "doctor", "--request", str(malformed)],
                check=False,
                capture_output=True,
                text=True,
            )
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(completed.stdout, "")
        self.assertIn("malformed JSON", completed.stderr)

    def test_CliSchema_non_object_json_cli_is_invalid_input(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "array.json"
            source.write_text("[]\n", encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(TOOL_PATH), "doctor", "--request", str(source)],
                check=False,
                capture_output=True,
                text=True,
            )
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(completed.stdout, "")
        self.assertIn("JSON object", completed.stderr)

    def test_CliSchema_blocked_commands_emit_one_stable_json_object(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            inputs = {
                name: root / f"{name}.json"
                for name in ("request", "snapshot", "event", "cause", "packet", "graph")
            }
            for path in inputs.values():
                path.write_text("{}\n", encoding="utf-8")
            commands = {
                "doctor": ["--request", str(inputs["request"])],
                "snapshot": ["--request", str(inputs["request"]), "--output", str(root / "out.json")],
                "inventory": ["--analysis-root", str(root), "--snapshot", str(inputs["snapshot"]), "--output", str(root / "inventory.json")],
                "session-init": ["--request", str(inputs["request"]), "--session-root", str(root / "session")],
                "session-status": ["--session-root", str(root / "session")],
                "session-next": ["--session-root", str(root / "session")],
                "session-record": ["--session-root", str(root / "session"), "--event", str(inputs["event"])],
                "session-checkpoint": ["--session-root", str(root / "session")],
                "session-transition": ["--session-root", str(root / "session"), "--to", "inventory"],
                "session-resume": ["--session-root", str(root / "session"), "--snapshot", str(inputs["snapshot"])],
                "session-invalidate": ["--session-root", str(root / "session"), "--cause", str(inputs["cause"])],
                "validate-packet": ["--session-root", str(root / "session"), "--packet", str(inputs["packet"])],
                "validate-graph": ["--session-root", str(root / "session"), "--graph", str(inputs["graph"])],
                "render": ["--session-root", str(root / "session"), "--snapshot", str(inputs["snapshot"]), "--graph", str(inputs["graph"]), "--draft", str(root / "draft.md")],
                "lint": ["--session-root", str(root / "session"), "--snapshot", str(inputs["snapshot"]), "--graph", str(inputs["graph"]), "--markdown", str(root / "draft.md")],
            }
            self.assertEqual(len(commands), 15)
            for command, arguments in commands.items():
                with self.subTest(command=command):
                    completed = subprocess.run(
                        [sys.executable, str(TOOL_PATH), command, *arguments],
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    expected = {"command": command, "status": "BLOCKED_PREREQUISITE"}
                    self.assertEqual(completed.returncode, 3)
                    self.assertEqual(json.loads(completed.stdout), expected)
                    self.assertEqual(
                        completed.stdout,
                        json.dumps(expected, sort_keys=True) + "\n",
                    )
                    self.assertEqual(len(completed.stdout.splitlines()), 1)
                    self.assertIn("blocked prerequisite", completed.stderr)

    def test_CliSchema_load_json_rejects_non_object(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "array.json"
            source.write_text("[]\n", encoding="utf-8")
            with self.assertRaisesRegex(tool.ContractError, "JSON object"):
                tool.load_json(source)

    def test_CliSchema_atomic_text_failure_preserves_destination_and_cleans_temp(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "artifact.md"
            destination.write_text("original\n", encoding="utf-8")
            with mock.patch.object(tool.os, "replace", side_effect=OSError("replace denied")):
                with self.assertRaises(OSError):
                    tool.atomic_write_text(destination, "replacement\n")
            self.assertEqual(destination.read_text(encoding="utf-8"), "original\n")
            self.assertEqual(list(Path(temp_dir).iterdir()), [destination])

    def test_CliSchema_atomic_json_failure_preserves_destination_and_cleans_temp(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "artifact.json"
            destination.write_text('{"before": true}\n', encoding="utf-8")
            with mock.patch.object(tool.os, "replace", side_effect=OSError("replace denied")):
                with self.assertRaises(OSError):
                    tool.atomic_write_json(destination, {"after": True})
            self.assertEqual(json.loads(destination.read_text(encoding="utf-8")), {"before": True})
            self.assertEqual(list(Path(temp_dir).iterdir()), [destination])

    def test_CliSchema_invalid_json_payload_preserves_destination(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "artifact.json"
            destination.write_text('{"before": true}\n', encoding="utf-8")
            with self.assertRaises(tool.ContractError):
                tool.atomic_write_json(destination, {"unsupported": object()})
            self.assertEqual(json.loads(destination.read_text(encoding="utf-8")), {"before": True})
            self.assertEqual(list(Path(temp_dir).iterdir()), [destination])

    def test_CliSchema_atomic_writes_replace_complete_payloads(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            text_path = Path(temp_dir) / "artifact.md"
            json_path = Path(temp_dir) / "artifact.json"
            tool.atomic_write_text(text_path, "complete\n")
            tool.atomic_write_json(json_path, {"z": 1, "a": [2]})
            self.assertEqual(text_path.read_text(encoding="utf-8"), "complete\n")
            self.assertEqual(json.loads(json_path.read_text(encoding="utf-8")), {"a": [2], "z": 1})
            self.assertEqual(list(Path(temp_dir).glob("*.tmp")), [])

    def test_CliSchema_schema_documents_publish_required_contracts(self) -> None:
        session_schema = json.loads(SESSION_SCHEMA_PATH.read_text(encoding="utf-8"))
        graph_schema = json.loads(GRAPH_SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertEqual(session_schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(session_schema["properties"]["schema_version"]["const"], 1)
        self.assertEqual(session_schema["properties"]["protocol_version"]["const"], "1.0")
        self.assertEqual(set(session_schema["required"]), set(minimal_session()))
        self.assertEqual(graph_schema["properties"]["schema_version"]["const"], 1)
        self.assertEqual(graph_schema["properties"]["protocol_version"]["const"], "1.0")
        self.assertEqual(set(graph_schema["required"]), set(minimal_graph()))
        self.assertEqual(
            set(graph_schema["$defs"]),
            {"investigation_packet", "chain_stage", "evidence_reference", "feature"},
        )

    def test_CliSchema_session_validator_accepts_minimum_and_rejects_versions(self) -> None:
        tool = load_tool()
        session = minimal_session()
        self.assertEqual(tool.validate_session(session), [])
        session["schema_version"] = 2
        self.assertTrue(any("schema_version" in error for error in tool.validate_session(session)))
        session = minimal_session()
        session["protocol_version"] = "2.0"
        self.assertTrue(any("protocol_version" in error for error in tool.validate_session(session)))

    def test_CliSchema_session_validator_matches_published_structure(self) -> None:
        tool = load_tool()
        invalid_cases = {
            "boolean schema version": {**minimal_session(), "schema_version": True},
            "unexpected top level": {**minimal_session(), "unexpected": True},
            "non-object decision": {**minimal_session(), "decisions": [1]},
            "non-object degradation": {**minimal_session(), "degradations": [1]},
            "non-object invalidation": {**minimal_session(), "invalidations": [1]},
            "empty session id": {**minimal_session(), "session_id": ""},
            "non-string timestamp": {**minimal_session(), "created_at": 42},
        }
        for label, payload in invalid_cases.items():
            with self.subTest(label=label):
                self.assertTrue(tool.validate_session(payload), label)

    def test_CliSchema_session_validator_reports_every_missing_top_level_field(self) -> None:
        tool = load_tool()
        required = set(minimal_session())
        errors = tool.validate_session({})
        self.assertEqual(
            {field for field in required if any(field in error for error in errors)},
            required,
        )

    def test_CliSchema_packet_validator_checks_required_fields_versions_and_identity(self) -> None:
        tool = load_tool()
        session = minimal_session()
        packet = minimal_packet()
        self.assertEqual(tool.validate_packet(packet, session), [])
        for field in packet:
            candidate = minimal_packet()
            del candidate[field]
            self.assertTrue(
                any(field in error for error in tool.validate_packet(candidate, session)),
                field,
            )
        for field, value in (("schema_version", 2), ("protocol_version", "2.0"), ("session_id", "other"), ("snapshot_id", "other")):
            candidate = minimal_packet()
            candidate[field] = value
            self.assertTrue(any(field in error for error in tool.validate_packet(candidate, session)), field)

    def test_CliSchema_packet_validator_matches_published_recursive_structure(self) -> None:
        tool = load_tool()
        session = minimal_session()
        packet = minimal_packet()
        packet["starting_evidence_refs"] = [minimal_evidence_reference()]
        packet["new_evidence_refs"] = [minimal_evidence_reference()]
        packet["extension"] = {"allowed": True}
        self.assertEqual(tool.validate_packet(packet, session), [])

        invalid_cases = {
            "boolean schema version": {**packet, "schema_version": True},
            "empty packet id": {**packet, "packet_id": ""},
            "non-string summary": {**packet, "task_summary": 42},
            "non-array roles": {**packet, "roles": {}},
            "non-object coverage": {**packet, "coverage": []},
            "missing evidence fields": {**packet, "starting_evidence_refs": [{}]},
            "boolean evidence line": {
                **packet,
                "new_evidence_refs": [{**minimal_evidence_reference(), "line_start": True}],
            },
            "empty evidence path": {
                **packet,
                "new_evidence_refs": [{**minimal_evidence_reference(), "path": ""}],
            },
        }
        for label, payload in invalid_cases.items():
            with self.subTest(label=label):
                self.assertTrue(tool.validate_packet(payload, session), label)

    def test_CliSchema_graph_validator_checks_required_fields_versions_and_identity(self) -> None:
        tool = load_tool()
        session = minimal_session()
        graph = minimal_graph()
        self.assertEqual(tool.validate_graph(graph, session), [])
        for field in graph:
            candidate = minimal_graph()
            del candidate[field]
            self.assertTrue(
                any(field in error for error in tool.validate_graph(candidate, session)),
                field,
            )
        for field, value in (("schema_version", 2), ("protocol_version", "2.0")):
            candidate = minimal_graph()
            candidate[field] = value
            self.assertTrue(any(field in error for error in tool.validate_graph(candidate, session)), field)
        for field in ("session_id", "snapshot_id"):
            candidate = minimal_graph()
            candidate["metadata"] = dict(candidate["metadata"], **{field: "other"})
            self.assertTrue(any(field in error for error in tool.validate_graph(candidate, session)), field)

    def test_CliSchema_graph_validator_matches_published_recursive_structure(self) -> None:
        tool = load_tool()
        session = minimal_session()
        graph = minimal_graph()
        packet = minimal_packet()
        packet["starting_evidence_refs"] = [minimal_evidence_reference()]
        graph["current_features"] = [minimal_feature()]
        graph["canonical_evidence"] = [minimal_evidence_reference()]
        graph["accepted_packets"] = [packet]
        graph["metadata"] = {**graph["metadata"], "extension": True}
        self.assertEqual(tool.validate_graph(graph, session), [])

        object_array_fields = (
            "roles",
            "surfaces",
            "isolated_evidence",
            "investigation_items",
            "human_review_requests",
        )
        invalid_cases = {
            "boolean schema version": {**graph, "schema_version": True},
            "unexpected top level": {**graph, "unexpected": True},
            "non-string metadata timestamp": {
                **graph,
                "metadata": {**graph["metadata"], "created_at": 42},
            },
            "empty metadata session": {
                **graph,
                "metadata": {**graph["metadata"], "session_id": ""},
            },
            "empty feature": {**graph, "current_features": [{}]},
            "null packet": {**graph, "accepted_packets": [None]},
            "missing canonical evidence fields": {**graph, "canonical_evidence": [{}]},
            "empty chain stage": {
                **graph,
                "current_features": [{**minimal_feature(), "chain_coverage": [{}]}],
            },
            "invalid chain rating": {
                **graph,
                "current_features": [
                    {
                        **minimal_feature(),
                        "chain_coverage": [
                            {**minimal_chain_stage(), "rating": "NOT_IN_SCHEMA"}
                        ],
                    }
                ],
            },
            "non-scalar chain rating": {
                **graph,
                "current_features": [
                    {
                        **minimal_feature(),
                        "chain_coverage": [
                            {**minimal_chain_stage(), "rating": {"invalid": True}}
                        ],
                    }
                ],
            },
            "non-string feature role": {
                **graph,
                "current_features": [{**minimal_feature(), "roles": [1]}],
            },
        }
        invalid_cases.update(
            {
                f"non-object {field} item": {**graph, field: [1]}
                for field in object_array_fields
            }
        )
        for label, payload in invalid_cases.items():
            with self.subTest(label=label):
                self.assertTrue(tool.validate_graph(payload, session), label)


if __name__ == "__main__":
    unittest.main()
