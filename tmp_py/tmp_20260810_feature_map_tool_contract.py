#!/usr/bin/env python3
"""Focused standard-library contracts for the Feature Map deterministic tool."""

from __future__ import annotations

import copy
import importlib.util
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
TOOL_PATH = ROOT / "skills" / "snap-feature-map" / "scripts" / "feature_map_tool.py"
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


def run_git(root: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    environment = dict(os.environ)
    environment.update(
        {
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "Feature Map Contract",
            "GIT_AUTHOR_EMAIL": "feature-map@example.invalid",
            "GIT_COMMITTER_NAME": "Feature Map Contract",
            "GIT_COMMITTER_EMAIL": "feature-map@example.invalid",
            "LC_ALL": "C.UTF-8",
            "LANG": "C.UTF-8",
        }
    )
    return subprocess.run(
        ["git", "-C", str(root), *arguments],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="surrogateescape",
        env=environment,
    )


def create_git_repository(root: Path) -> str:
    root.mkdir()
    run_git(root, "init", "--initial-branch=main")
    (root / "app.py").write_text("print('stable')\n", encoding="utf-8")
    run_git(root, "add", "app.py")
    run_git(root, "commit", "-m", "initial")
    return run_git(root, "rev-parse", "HEAD").stdout.strip()


def minimal_session() -> dict[str, object]:
    return {
        "schema_version": 1,
        "protocol_version": "1.0",
        "session_id": "session-1",
        "snapshot_id": "snapshot-1",
        "artifact_revision": 0,
        "current_phase": "INPUT_CONFIRMATION",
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


def bootstrap_request(root: Path, **overrides: object) -> dict[str, object]:
    project = root / "project"
    project.mkdir(exist_ok=True)
    request: dict[str, object] = {
        "objective": "Map the product behavior.",
        "source_kind": "local",
        "project_source": str(project),
        "analysis_root": str(project),
        "evidence_base": str(project),
        "confirmed_scope": [],
        "explicit_non_goals": [],
        "permission_boundaries": {},
    }
    request.update(overrides)
    return request


def minimal_packet() -> dict[str, object]:
    return {
        "schema_version": 1,
        "protocol_version": "1.0",
        "packet_id": "packet-1",
        "session_id": "session-1",
        "snapshot_id": "snapshot-1",
        "artifact_revision": 1,
        "task_id": "task-1",
        "subagent_id": "agent-task-1",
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
        "suggested_state": "Uncertain or conflicting",
        "suggested_confidence": "Low",
        "primary_scope": ["src"],
        "authorized_lookup_scope": ["contracts"],
        "prohibited_scope": ["secrets"],
        "permissions": [
            {
                "permission_id": "permission-external",
                "decision_id": "decision-external",
                "outcome": "APPROVED",
                "action": "read-external-source",
                "target": "external/source",
                "scope": ["src/external-lead.md"],
            }
        ],
        "commands_observed": [],
        "forbidden_action_declarations": {
            "build": False,
            "test": False,
            "start_service": False,
            "install_dependency": False,
            "project_script": False,
            "direct_user_contact": False,
        },
        "independence_group": "group-a",
        "blinded_from_task_ids": ["task-0"],
        "discovered_surface_ids": [],
        "discovery_evidence_refs": [],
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
    return packet_graph_feature()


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
        "coverage": {
            "primary_container_counts": {"current": 0, "non_current": 0, "isolated": 0, "total": 0},
            "feature_count": 0,
            "evidence_count": 0,
            "surface_counts": {},
            "blocked_counts": {},
        },
    }


def packet_graph_session(*, status: str = "SUBMITTED") -> dict[str, object]:
    session = minimal_session()
    session["current_phase"] = "DOMAIN_INVESTIGATION"
    session["task_registry"] = {
        "task-1": complete_task(status="RUNNING")
    }
    tool = load_tool()
    tool.record_event(
        session,
        {
            "kind": "permission-requested",
            "permission": {
                "permission_id": "permission-external",
                "task_id": "task-1",
                "expected_decision_type": "EXTERNAL_ACCESS",
                "action": "read-external-source",
                "target": "external/source",
                "scope": ["src/external-lead.md"],
                "purpose": "Inspect a bounded external lead.",
                "expected_data": "Static external documentation.",
                "risk": "The source is outside repository evidence.",
                "requested_permission": "Read only.",
                "evidence_dependency": "feature-1:contrary",
            },
        },
    )
    session["decisions"].append(
        {
            "decision_id": "decision-external",
            "decision_key": "external-access:task-1",
            "question": "Allow the bounded external read?",
            "original_answer": "yes",
            "conclusion": "APPROVED",
            "affected_phases": ["DOMAIN_INVESTIGATION"],
            "decision_dependencies": [],
            "revision": 1,
            "valid": True,
            "confirmed_at": "2026-08-10T00:00:00Z",
            "supersedes_decision_id": None,
            "decision_type": "EXTERNAL_ACCESS",
            "task_id": "task-1",
            "action": "read-external-source",
            "target": "external/source",
            "scope": ["src/external-lead.md"],
            "outcome": "APPROVED",
        }
    )
    tool.record_event(
        session,
        {
            "kind": "permission-resolved",
            "permission_id": "permission-external",
            "decision_id": "decision-external",
            "outcome": "APPROVED",
        },
    )
    session["task_registry"]["task-1"]["status"] = status
    discovery = {
        "discovered_surface_ids": ["surface-web"],
        "discovery_evidence_refs": ["evidence-1"],
    }
    session["artifact_registry"] = {
        "inventory-1": {
            "artifact_id": "inventory-1",
            "artifact_type": "inventory",
            "status": "VALID",
            "session_id": "session-1",
            "snapshot_id": "snapshot-1",
            "schema_version": 1,
            "producing_phase": "INVENTORY",
            "artifact_revision": 0,
            "decision_dependencies": [],
            "task_dependencies": [],
            "role_dependencies": [],
            "revision": 1,
            "invalidated": False,
            **discovery,
            "digest": hashlib.sha256(
                json.dumps(discovery, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
        }
    }
    return session


def complete_task(**overrides: object) -> dict[str, object]:
    task: dict[str, object] = {
        "task_id": "task-1",
        "session_id": "session-1",
        "snapshot_id": "snapshot-1",
        "protocol_version": "1.0",
        "status": "PLANNED",
        "task_type": "domain-investigation",
        "assigned_subagent_id": "agent-task-1",
        "creation_reason": "Investigate the assigned product domain.",
        "priority": "NORMAL",
        "independence_group": "group-a",
        "blinded_from_task_ids": ["task-0"],
        "business_domain": "reporting",
        "business_objects": ["example report"],
        "target_roles": ["role-operator"],
        "assigned_investigation_item_ids": ["item-1"],
        "processed_investigation_item_ids": [],
        "invalidated_investigation_item_ids": [],
        "assigned_product_surfaces": ["surface-web"],
        "relevant_states_entities": ["report"],
        "channels": ["web"],
        "neighboring_domain_interfaces": [],
        "explicit_exclusions": [],
        "primary_scope": ["src"],
        "authorized_lookup_scope": ["contracts"],
        "prohibited_scope": ["secrets"],
        "permissions": {},
        "decision_dependencies": [],
        "correction_count": 0,
        "invalidated": False,
    }
    task.update(overrides)
    return task


def complete_chain_coverage() -> list[dict[str, object]]:
    stages = (
        "entry",
        "role-and-permission",
        "trigger-and-preconditions",
        "business-rules",
        "data-and-state-changes",
        "external-side-effects",
        "success-failure-and-boundary-results",
        "test-or-contract-evidence",
    )
    return [
        {
            "stage": stage,
            "rating": "SUPPORTED",
            "material": True,
            "evidence_refs": ["evidence-1"],
            "rationale": "Directly supported.",
        }
        for stage in stages
    ]


def packet_graph_packet() -> dict[str, object]:
    packet = minimal_packet()
    packet.update(
        {
            "suggested_state": "Uncertain or conflicting",
            "suggested_confidence": "Low",
            "artifact_revision": 1,
            "subagent_id": "agent-task-1",
            "discovered_surface_ids": [],
            "discovery_evidence_refs": [],
            "primary_scope": ["src"],
            "authorized_lookup_scope": ["contracts"],
            "prohibited_scope": ["secrets"],
            "permissions": [
                {
                    "permission_id": "permission-external",
                    "decision_id": "decision-external",
                    "outcome": "APPROVED",
                    "action": "read-external-source",
                    "target": "external/source",
                    "scope": ["src/external-lead.md"],
                }
            ],
            "commands_observed": [
                {
                    "actor": "agent-task-1",
                    "kind": "static-read",
                    "cwd": ".",
                    "argv": ["rg", "example", "src"],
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
            "independence_group": "group-a",
            "blinded_from_task_ids": ["task-0"],
            "starting_evidence_refs": [
                {
                    **minimal_evidence_reference(),
                    "evidence_id": "evidence-start",
                    "path": "contracts/example.json",
                }
            ],
            "new_evidence_refs": [minimal_evidence_reference()],
        }
    )
    return packet


def packet_graph_feature() -> dict[str, object]:
    return {
        "feature_id": "feature-1",
        "name": "Example feature",
        "feature_type": "User function",
        "domain": "reporting",
        "roles": ["role-operator"],
        "system_actor": None,
        "product_goal": "Inspect the example result.",
        "business_object": "example report",
        "observable_result": "A report is displayed.",
        "surfaces": ["surface-web"],
        "state": "Implemented",
        "confidence": "High",
        "current_behavior": "The registered route displays a report.",
        "product_intent": "The product document describes the report.",
        "intent_delta": "agreement",
        "production_reachability": {
            "status": "REACHABLE",
            "evidence_refs": ["evidence-1"],
            "dynamic": False,
        },
        "dead_code_assessment": None,
        "chain_coverage": complete_chain_coverage(),
        "availability_conditions": [],
        "paths": ["src/example.py"],
        "interactions": [
            {
                "interaction_id": "view-report",
                "observable_result": "The report is visible.",
                "independent_claims": [],
                "evidence_refs": [],
                "inherited_evidence_group_id": "feature-1-evidence",
            }
        ],
        "data_state_effects": [],
        "external_side_effects": [],
        "evidence_groups": [
            {
                "group_id": "feature-1-evidence",
                "evidence_refs": ["evidence-1"],
                "claim_ids": ["feature-1:interaction:view-report"],
            }
        ],
        "evidence_refs": ["evidence-1"],
        "contrary_evidence_refs": [],
        "coverage_refs": ["item-1"],
        "unknowns": [],
        "material_conflicts": [],
        "high_impact_assessment": {
            "is_high_impact": False,
            "risk_categories": [],
            "second_investigation_required": False,
            "rationale": "No high-impact consequence is established by current evidence.",
        },
    }


def packet_graph_graph() -> dict[str, object]:
    graph = minimal_graph()
    feature = packet_graph_feature()
    chain_claims = [
        f"feature-1:chain:{stage['stage']}" for stage in feature["chain_coverage"]
    ]
    graph.update(
        {
            "roles": [
                {
                    "role_id": "role-operator",
                    "name": "Operator",
                    "actor_type": "human",
                    "responsibilities": ["Review reports"],
                    "goals": ["Understand results"],
                    "permissions": ["report:read"],
                    "data_scope": "assigned reports",
                    "accessible_domains": ["reporting"],
                    "common_features": ["feature-1"],
                    "distinct_features": [],
                    "evidence_refs": ["evidence-1"],
                    "placeholder": False,
                    "investigation_status": "COMPLETE",
                }
            ],
            "surfaces": [
                {
                    "surface_id": "surface-web",
                    "surface_type": "web",
                    "name": "Report route",
                    "terminal_classification": "CURRENT_FEATURE",
                    "terminal_refs": ["feature-1"],
                }
            ],
            "current_features": [feature],
            "canonical_evidence": [
                {
                    **minimal_evidence_reference(),
                    "claim_ids": [
                        "feature-1",
                        "feature-1:reachability",
                        "feature-1:interaction:view-report",
                        "role:role-operator",
                        "surface-discovery:surface-web",
                        *chain_claims,
                    ],
                }
            ],
            "investigation_items": [
                {
                    "item_id": "item-1",
                    "item_type": "product-surface",
                    "owner_task_id": "task-1",
                    "terminal_classification": "MAPPED",
                    "primary_container": "CURRENT_FEATURE",
                    "primary_id": "feature-1",
                }
            ],
            "coverage": {
                "primary_container_counts": {
                    "current": 1,
                    "non_current": 0,
                    "isolated": 0,
                    "total": 1,
                },
                "feature_count": 1,
                "evidence_count": 1,
                "surface_counts": {
                    "web": {
                        "discovered": 1,
                        "scanned": 1,
                        "mapped": 1,
                        "isolated": 0,
                        "excluded": 0,
                        "blocked": 0,
                        "unresolved": 0,
                    }
                },
                "blocked_counts": {},
                "discovered_surface_ids": ["surface-web"],
                "discovery_source_refs": [
                    {
                        "source_type": "SESSION_INVENTORY",
                        "source_id": "inventory-1",
                        "session_id": "session-1",
                        "snapshot_id": "snapshot-1",
                        "artifact_revision": 0,
                        "digest": packet_graph_session()["artifact_registry"]["inventory-1"]["digest"],
                        "evidence_refs": ["evidence-1"],
                    }
                ],
            },
        }
    )
    return graph


def output_alignment_graph_and_session() -> tuple[dict[str, object], dict[str, object]]:
    """Build one valid graph that exercises every Task 11 output container and binding."""
    graph = PacketGraphHardeningRound2Contract().isolated_graph()
    session = packet_graph_session(status="ACCEPTED")
    graph["roles"][0]["accessible_domains"] = ["reporting", "billing"]

    non_current = copy.deepcopy(packet_graph_feature())
    non_current.update(
        {
            "feature_id": "feature-retired",
            "name": "Retired report export",
            "surfaces": ["surface-cli"],
            "state": "Disabled or deprecated",
            "current_behavior": "No supported registration enables the retired export.",
            "intent_delta": "retired implementation",
            "production_reachability": {
                "status": "UNREACHABLE",
                "evidence_refs": ["evidence-1"],
                "dynamic": False,
            },
            "dead_code_assessment": {
                "outcome": "NOT_DEAD",
                "checks": graph["isolated_evidence"][0]["dead_code_assessment"]["checks"],
            },
            "interactions": [],
            "evidence_groups": [],
            "contrary_evidence_refs": ["evidence-external"],
            "coverage_refs": ["item-non-current"],
        }
    )
    graph["non_current_functions"] = [non_current]
    graph["surfaces"].extend(
        [
            {
                "surface_id": "surface-cli",
                "surface_type": "cli",
                "name": "Retired report command",
                "terminal_classification": "NON_CURRENT_FUNCTION",
                "terminal_refs": ["feature-retired"],
            },
            {
                "surface_id": "surface-worker",
                "surface_type": "job",
                "name": "Disconnected report worker",
                "terminal_classification": "ISOLATED_EVIDENCE",
                "terminal_refs": ["isolated-1"],
            },
        ]
    )
    graph["investigation_items"].append(
        {
            "item_id": "item-non-current",
            "item_type": "product-surface",
            "owner_task_id": "task-1",
            "terminal_classification": "DEPRECATED",
            "primary_container": "NON_CURRENT_FUNCTION",
            "primary_id": "feature-retired",
        }
    )
    session["task_registry"]["task-1"]["assigned_investigation_item_ids"] = [
        "item-1",
        "item-non-current",
        "item-isolated",
    ]

    evidence = graph["canonical_evidence"][0]
    evidence["claim_ids"].extend(
        [
            "feature-retired",
            "feature-retired:reachability",
            "surface-discovery:surface-cli",
            "surface-discovery:surface-worker",
            *[
                f"feature-retired:chain:{stage['stage']}"
                for stage in non_current["chain_coverage"]
            ],
        ]
    )
    graph["canonical_evidence"].append(
        {
            "evidence_id": "evidence-external",
            "snapshot_id": "snapshot-1",
            "path": "src/external-lead.md",
            "symbol": "ExternalReportContract",
            "line_start": 4,
            "line_end": 12,
            "evidence_type": "product-document",
            "claim_ids": ["feature-retired:contrary"],
            "external_source": True,
            "external_access_decision_id": "decision-external",
            "external_task_id": "task-1",
            "external_action": "read-external-source",
            "external_target": "external/source",
        }
    )
    graph["human_review_requests"] = [
        {
            "review_id": "review-human",
            "status": "PENDING",
            "blocking": False,
            "question": "Confirm the retired workflow terminology.",
            "affected_claim_ids": ["feature-1"],
        }
    ]

    discovery = {
        "discovered_surface_ids": ["surface-web", "surface-cli", "surface-worker"],
        "discovery_evidence_refs": ["evidence-1"],
    }
    inventory = session["artifact_registry"]["inventory-1"]
    inventory.update(discovery)
    inventory["digest"] = hashlib.sha256(
        json.dumps(discovery, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    surface_counts = {
        surface_type: {
            field: int(field in {"discovered", "scanned", outcome})
            for field in (
                "discovered",
                "scanned",
                "mapped",
                "isolated",
                "excluded",
                "blocked",
                "unresolved",
            )
        }
        for surface_type, outcome in (("web", "mapped"), ("cli", "mapped"), ("job", "isolated"))
    }
    graph["coverage"].update(
        {
            "primary_container_counts": {
                "current": 1,
                "non_current": 1,
                "isolated": 1,
                "total": 3,
            },
            "feature_count": 2,
            "evidence_count": 2,
            "surface_counts": surface_counts,
            "discovered_surface_ids": discovery["discovered_surface_ids"],
            "discovery_source_refs": [
                {
                    "source_type": "SESSION_INVENTORY",
                    "source_id": "inventory-1",
                    "session_id": "session-1",
                    "snapshot_id": "snapshot-1",
                    "artifact_revision": 0,
                    "digest": inventory["digest"],
                    "evidence_refs": ["evidence-1"],
                }
            ],
        }
    )
    return graph, session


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
        self.assertEqual(json.loads(completed.stdout)["status"], "INVALID_INPUT")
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
        self.assertEqual(json.loads(completed.stdout)["status"], "INVALID_INPUT")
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
            invalid_missing_session = {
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
            for command, arguments in commands.items():
                with self.subTest(command=command):
                    completed = subprocess.run(
                        [sys.executable, str(TOOL_PATH), command, *arguments],
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    status = "INVALID_INPUT" if command in invalid_missing_session else "BLOCKED_PREREQUISITE"
                    expected = {"command": command, "status": status}
                    self.assertEqual(completed.returncode, 2 if command in invalid_missing_session else 3)
                    self.assertEqual(json.loads(completed.stdout), expected)
                    self.assertEqual(
                        completed.stdout,
                        json.dumps(expected, sort_keys=True) + "\n",
                    )
                    self.assertEqual(len(completed.stdout.splitlines()), 1)
                    diagnostic = "error:" if command in invalid_missing_session else "blocked prerequisite"
                    self.assertIn(diagnostic, completed.stderr)

    def test_CliSchema_load_json_rejects_non_object(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "array.json"
            source.write_text("[]\n", encoding="utf-8")
            with self.assertRaisesRegex(tool.ContractError, "JSON object"):
                tool.load_json(source)

    def test_CliSchema_load_json_accepts_utf8_bom_from_windows_powershell(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            source = Path(temp_dir) / "powershell.json"
            source.write_bytes(b"\xef\xbb\xbf" + b'{"schema_version": 1}\r\n')
            self.assertEqual(tool.load_json(source), {"schema_version": 1})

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
            {
                "investigation_packet", "chain_stage", "evidence_reference", "feature",
                "permission_binding", "observed_command", "coverage_source", "role",
                "packet_role", "candidate_function", "isolated_capability",
                "surface", "isolated_evidence", "investigation_item", "human_review_request",
                "isolated_reachability_search", "isolated_dead_code_assessment",
                "reachability_checks",
                "canonical_evidence_reference",
            },
        )

    def test_CliSchema_artifact_lineage_is_required_versioned_and_phase_bounded(self) -> None:
        tool = load_tool()
        session_schema = json.loads(SESSION_SCHEMA_PATH.read_text(encoding="utf-8"))
        artifact = session_schema["$defs"]["artifact"]
        self.assertEqual(
            set(artifact["required"]),
            {
                "artifact_id",
                "artifact_type",
                "status",
                "session_id",
                "snapshot_id",
                "schema_version",
                "producing_phase",
                "decision_dependencies",
                "task_dependencies",
                "role_dependencies",
                "artifact_revision",
                "revision",
            },
        )
        self.assertEqual(artifact["properties"]["schema_version"]["const"], 1)
        self.assertEqual(
            set(artifact["properties"]["producing_phase"]["enum"]), set(tool.PHASES)
        )
        self.assertEqual(artifact["properties"]["revision"]["minimum"], 1)

    def test_CliSchema_session_validator_accepts_minimum_and_rejects_versions(self) -> None:
        tool = load_tool()
        session = packet_graph_session()
        self.assertEqual(tool.validate_session(session), [])
        session["schema_version"] = 2
        self.assertTrue(any("schema_version" in error for error in tool.validate_session(session)))
        session = packet_graph_session()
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

    def test_CliSchema_session_validator_rejects_incomplete_or_invalid_artifact_lineage(self) -> None:
        tool = load_tool()
        session = minimal_session()
        artifact = {
            "artifact_id": "artifact-1",
            "artifact_type": "inventory",
            "status": "VALID",
            "session_id": session["session_id"],
            "snapshot_id": session["snapshot_id"],
            "schema_version": 1,
            "producing_phase": "INPUT_CONFIRMATION",
            "decision_dependencies": [],
            "task_dependencies": [],
            "role_dependencies": [],
            "artifact_revision": 0,
            "revision": 1,
        }
        session["artifact_registry"] = {"artifact-1": artifact}
        self.assertEqual(tool.validate_session(session), [])
        cases = {
            "missing schema_version": ("schema_version", None, True),
            "boolean schema_version": ("schema_version", True, False),
            "unsupported schema_version": ("schema_version", 2, False),
            "missing producing_phase": ("producing_phase", None, True),
            "unknown producing_phase": ("producing_phase", "RESEARCH", False),
            "missing decision dependencies": ("decision_dependencies", None, True),
            "missing task dependencies": ("task_dependencies", None, True),
            "missing role dependencies": ("role_dependencies", None, True),
            "missing revision": ("revision", None, True),
        }
        for label, (field, value, remove) in cases.items():
            with self.subTest(label=label):
                candidate = copy.deepcopy(session)
                if remove:
                    del candidate["artifact_registry"]["artifact-1"][field]
                else:
                    candidate["artifact_registry"]["artifact-1"][field] = value
                errors = tool.validate_session(candidate)
                self.assertTrue(any(f"artifact_registry.artifact-1.{field}" in error for error in errors), errors)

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
        session = packet_graph_session(status="ACCEPTED")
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
        session = packet_graph_session(status="ACCEPTED")
        packet = minimal_packet()
        packet["starting_evidence_refs"] = [minimal_evidence_reference()]
        packet["new_evidence_refs"] = [
            {**minimal_evidence_reference(), "evidence_id": "evidence-2"}
        ]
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
        session = packet_graph_session(status="ACCEPTED")
        graph = packet_graph_graph()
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
        session = packet_graph_session(status="ACCEPTED")
        graph = packet_graph_graph()
        packet = packet_graph_packet()
        task = session["task_registry"]["task-1"]
        task["accepted_packet_id"] = packet["packet_id"]
        task["accepted_packet_digest"] = tool._canonical_digest(packet)
        task["accepted_packet_artifact_revision"] = packet["artifact_revision"]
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


class PacketGraphContract(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = load_tool()

    def assertPacketInvalid(self, packet: dict[str, object], pattern: str) -> None:
        errors = self.tool.validate_packet(packet, packet_graph_session())
        self.assertTrue(any(pattern in error for error in errors), errors)

    def assertGraphInvalid(self, graph: dict[str, object], pattern: str) -> None:
        errors = self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))
        self.assertTrue(any(pattern in error for error in errors), errors)

    def test_PacketGraph_packet_requires_identity_scope_permissions_commands_and_attestation(self) -> None:
        packet = packet_graph_packet()
        self.assertEqual(self.tool.validate_packet(packet, packet_graph_session()), [])
        required = (
            "primary_scope",
            "authorized_lookup_scope",
            "prohibited_scope",
            "permissions",
            "commands_observed",
            "forbidden_action_declarations",
            "independence_group",
            "blinded_from_task_ids",
        )
        for field in required:
            candidate = packet_graph_packet()
            candidate.pop(field)
            with self.subTest(field=field):
                self.assertPacketInvalid(candidate, field)
        candidate = packet_graph_packet()
        candidate["task_id"] = "other-task"
        self.assertPacketInvalid(candidate, "task_id")

    def test_PacketGraph_packet_enforces_read_scope_and_main_owned_referrals(self) -> None:
        packet = packet_graph_packet()
        packet["new_evidence_refs"] = [
            {**minimal_evidence_reference(), "path": "neighbor/secret.py"}
        ]
        self.assertPacketInvalid(packet, "outside authorized read scope")

        packet = packet_graph_packet()
        packet["referrals"] = [
            {
                "referral_id": "referral-1",
                "path": "neighbor/lead.py",
                "observation": "A neighboring registration may be relevant.",
                "classification": "PENDING_MAIN",
            }
        ]
        packet["boundary_observations"] = [
            {
                "observation_id": "boundary-1",
                "path": "neighbor/lead.py",
                "referral_id": "referral-1",
            }
        ]
        self.assertEqual(self.tool.validate_packet(packet, packet_graph_session()), [])
        packet["referrals"][0]["classification"] = "NEW_TASK"
        self.assertPacketInvalid(packet, "main-Agent classification")

    def test_PacketGraph_packet_rejects_forbidden_subagent_execution_and_contact(self) -> None:
        forbidden = (
            "build",
            "test",
            "start-service",
            "install-dependency",
            "project-script",
            "direct-user-contact",
        )
        for kind in forbidden:
            packet = packet_graph_packet()
            packet["commands_observed"] = [
                {"actor": "agent-task-1", "kind": kind, "cwd": ".", "argv": [kind], "executed": True}
            ]
            with self.subTest(kind=kind):
                self.assertPacketInvalid(packet, "forbidden Subagent action")
        packet = packet_graph_packet()
        packet["forbidden_action_declarations"]["build"] = True
        self.assertPacketInvalid(packet, "forbidden_action_declarations")

    def test_PacketGraph_external_access_requires_a_resolved_valid_decision(self) -> None:
        packet = packet_graph_packet()
        packet["new_evidence_refs"] = [
            {
                **minimal_evidence_reference(),
                "path": "src/external-lead.md",
                "external_source": True,
            }
        ]
        self.assertPacketInvalid(packet, "typed EXTERNAL_ACCESS decision")
        packet["new_evidence_refs"][0]["external_access_decision_id"] = "decision-external"
        self.assertEqual(self.tool.validate_packet(packet, packet_graph_session()), [])

    def test_PacketGraph_independent_packet_must_remain_blinded(self) -> None:
        packet = packet_graph_packet()
        packet["blinded_from_task_ids"] = []
        self.assertPacketInvalid(packet, "blinded_from_task_ids")
        packet = packet_graph_packet()
        packet["starting_evidence_refs"][0]["origin_task_id"] = "task-0"
        self.assertPacketInvalid(packet, "blinded")

    def test_PacketGraph_task_lifecycle_is_exact(self) -> None:
        allowed = {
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
        self.assertEqual(self.tool.TASK_TRANSITIONS, allowed)
        session = packet_graph_session(status="PLANNED")
        self.tool.record_event(
            session, {"kind": "task-transitioned", "task_id": "task-1", "to": "READY"}
        )
        self.assertEqual(session["task_registry"]["task-1"]["status"], "READY")
        with self.assertRaises(self.tool.PrerequisiteError):
            self.tool.record_event(
                session, {"kind": "task-transitioned", "task_id": "task-1", "to": "QUEUED"}
            )

    def test_PacketGraph_task_creation_requires_full_identity_semantic_and_read_scope(self) -> None:
        session = minimal_session()
        session["snapshot_id"] = "snapshot-1"
        incomplete = complete_task()
        incomplete.pop("business_domain")
        with self.assertRaisesRegex(self.tool.ContractError, "business_domain"):
            self.tool.record_event(session, {"kind": "task-created", "task": incomplete})
        self.tool.record_event(
            session, {"kind": "task-created", "task": complete_task()}
        )
        self.assertEqual(session["task_registry"]["task-1"]["status"], "PLANNED")

    def test_PacketGraph_cli_allows_one_correction_then_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            session_root.mkdir()
            session = packet_graph_session()
            self.tool.save_session(session_root, session)
            invalid = packet_graph_packet()
            invalid.pop("conclusion")
            packet_path = root / "packet.json"
            packet_path.write_text(json.dumps(invalid), encoding="utf-8")

            first = subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(first.returncode, 2, (first.stdout, first.stderr))
            corrected = self.tool.load_session(session_root)
            self.assertEqual(corrected["task_registry"]["task-1"]["status"], "CORRECTION_REQUESTED")
            self.assertEqual(corrected["task_registry"]["task-1"]["correction_count"], 1)
            correction_task = corrected["task_registry"]["task-1"]
            self.assertEqual(correction_task["correction_allowed_fields"], ["conclusion"])
            rejected_path = session_root / correction_task["rejected_packet_path"]
            self.assertTrue(rejected_path.is_file())
            rejected_packet = json.loads(rejected_path.read_text(encoding="utf-8"))
            self.assertEqual(rejected_packet, invalid)
            packet_path.write_text(json.dumps(packet_graph_packet()), encoding="utf-8")
            accepted_process = subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(accepted_process.returncode, 0, (accepted_process.stdout, accepted_process.stderr))
            accepted = self.tool.load_session(session_root)
            self.assertEqual(accepted["task_registry"]["task-1"]["status"], "ACCEPTED")
            self.assertNotIn("last_packet_errors", accepted["task_registry"]["task-1"])

            session = packet_graph_session()
            self.tool.save_session(session_root, session)
            invalid = packet_graph_packet()
            invalid.pop("conclusion")
            packet_path.write_text(json.dumps(invalid), encoding="utf-8")
            first = subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(first.returncode, 2)
            lossy = packet_graph_packet()
            lossy["new_evidence_refs"] = []
            lossy["candidate_functions"] = []
            packet_path.write_text(json.dumps(lossy), encoding="utf-8")
            rejected_loss = subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(rejected_loss.returncode, 2, (rejected_loss.stdout, rejected_loss.stderr))
            self.assertIn("outside correction scope", rejected_loss.stderr)
            blocked_loss = self.tool.load_session(session_root)
            self.assertEqual(blocked_loss["task_registry"]["task-1"]["status"], "BLOCKED")

            session = packet_graph_session()
            self.tool.save_session(session_root, session)
            invalid.pop("conclusion", None)
            packet_path.write_text(json.dumps(invalid), encoding="utf-8")
            subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            second = subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(second.returncode, 2, (second.stdout, second.stderr))
            blocked = self.tool.load_session(session_root)
            self.assertEqual(blocked["task_registry"]["task-1"]["status"], "BLOCKED")

    def test_PacketGraph_graph_validates_canonical_evidence_reverse_links_and_inheritance(self) -> None:
        graph = packet_graph_graph()
        self.assertEqual(
            self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED")), []
        )
        duplicate = dict(graph["canonical_evidence"][0])
        duplicate["evidence_id"] = "evidence-duplicate"
        graph["canonical_evidence"].append(duplicate)
        self.assertGraphInvalid(graph, "duplicate canonical evidence")

        graph = packet_graph_graph()
        graph["canonical_evidence"][0]["claim_ids"].remove("feature-1")
        self.assertGraphInvalid(graph, "reverse link")

        graph = packet_graph_graph()
        interaction = graph["current_features"][0]["interactions"][0]
        interaction["independent_claims"] = ["data-state-change"]
        self.assertGraphInvalid(graph, "direct evidence")

    def test_PacketGraph_graph_enforces_feature_role_dead_code_availability_and_chain(self) -> None:
        graph = packet_graph_graph()
        graph["current_features"][0]["roles"] = ["missing-role"]
        self.assertGraphInvalid(graph, "unknown role")

        graph = packet_graph_graph()
        feature = graph["current_features"][0]
        feature["availability_conditions"] = [
            {
                "dimension": "feature-flag",
                "condition": "reports=true",
                "supported": True,
                "evidence_refs": ["evidence-1"],
            }
        ]
        graph["canonical_evidence"][0]["claim_ids"].append("feature-1:availability:0")
        self.assertEqual(self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED")), [])

        graph = packet_graph_graph()
        feature = graph["current_features"][0]
        feature["production_reachability"]["status"] = "UNKNOWN"
        feature["dead_code_assessment"] = None
        self.assertGraphInvalid(graph, "dead_code_assessment")

        graph = packet_graph_graph()
        graph["current_features"][0]["chain_coverage"].pop()
        self.assertGraphInvalid(graph, "chain_coverage")

    def test_PacketGraph_state_confidence_and_code_fact_priority_are_consistent(self) -> None:
        graph = packet_graph_graph()
        feature = graph["current_features"][0]
        feature["chain_coverage"][3]["rating"] = "MISSING"
        self.assertGraphInvalid(graph, "Implemented")
        feature["state"] = "Partially implemented"
        self.assertEqual(self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED")), [])

        graph = packet_graph_graph()
        feature = graph["current_features"][0]
        feature["chain_coverage"][2]["rating"] = "UNKNOWN"
        feature["confidence"] = "High"
        self.assertGraphInvalid(graph, "Low confidence")
        feature["confidence"] = "Low"
        self.assertGraphInvalid(graph, "deep-research")

        graph = packet_graph_graph()
        feature = graph["current_features"][0]
        feature["intent_delta"] = "documentation denies reachable behavior"
        feature["contrary_evidence_refs"] = ["evidence-doc"]
        graph["canonical_evidence"].append(
            {
                **minimal_evidence_reference(),
                "evidence_id": "evidence-doc",
                "path": "docs/product.md",
                "evidence_type": "product-document",
                "claim_ids": ["feature-1:contrary"],
            }
        )
        graph["coverage"]["evidence_count"] = 2
        self.assertEqual(self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED")), [])

    def test_PacketGraph_primary_containers_ids_and_surface_terminals_are_exclusive(self) -> None:
        graph = packet_graph_graph()
        graph["non_current_functions"] = [dict(graph["current_features"][0])]
        self.assertGraphInvalid(graph, "primary container")

        graph = packet_graph_graph()
        graph["surfaces"][0]["terminal_refs"] = []
        self.assertGraphInvalid(graph, "exactly one terminal")

        graph = packet_graph_graph()
        graph["current_features"].append(dict(graph["current_features"][0]))
        self.assertGraphInvalid(graph, "duplicate feature_id")

    def test_PacketGraph_blocked_taxonomy_and_count_reconciliation_are_complete(self) -> None:
        graph = packet_graph_graph()
        graph["investigation_items"] = [
            {
                "item_id": "blocked-1",
                "item_type": "external-evidence-lead",
                "owner_task_id": "task-1",
                "terminal_classification": "BLOCKED",
                "primary_container": "CURRENT_FEATURE",
                "primary_id": "feature-1",
                "blocked": {
                    "reason_category": "UNAVAILABLE_EXTERNAL_SOURCE",
                    "affected_paths": ["docs/external.md"],
                    "affected_surfaces": ["surface-web"],
                    "roles": ["role-operator"],
                    "domains": ["reporting"],
                    "affected_claim_ids": ["feature-1"],
                    "evidence_chain_ids": ["feature-1:chain:entry"],
                    "attempted_static_alternatives": ["searched local docs"],
                    "residual_impact": "External intent remains unknown.",
                    "supporting_ids": ["decision-external"],
                },
            }
        ]
        graph["current_features"][0]["coverage_refs"] = ["blocked-1"]
        graph["coverage"]["blocked_counts"] = {"UNAVAILABLE_EXTERNAL_SOURCE": 1}
        graph["coverage"]["primary_container_counts"]["total"] = 1
        blocked_session = packet_graph_session(status="ACCEPTED")
        blocked_session["task_registry"]["task-1"]["assigned_investigation_item_ids"] = [
            "blocked-1"
        ]
        self.assertEqual(self.tool.validate_graph(graph, blocked_session), [])
        graph["investigation_items"][0]["blocked"]["reason_category"] = "MISC"
        self.assertGraphInvalid(graph, "reason_category")

        graph = packet_graph_graph()
        graph["coverage"]["feature_count"] = 99
        self.assertGraphInvalid(graph, "feature_count")
        graph = packet_graph_graph()
        graph["coverage"]["surface_counts"]["web"]["mapped"] = 0
        self.assertGraphInvalid(graph, "surface_counts")

    def test_PacketGraph_human_review_is_nonblocking_without_explicit_override(self) -> None:
        graph = packet_graph_graph()
        graph["human_review_requests"] = [
            {
                "review_id": "review-1",
                "status": "PENDING",
                "blocking": False,
                "question": "Confirm the external product intent.",
                "affected_claim_ids": ["feature-1"],
            }
        ]
        self.assertEqual(self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED")), [])
        graph["human_review_requests"][0]["blocking"] = True
        self.assertGraphInvalid(graph, "typed HUMAN_REVIEW_BLOCKING decision")

    def test_PacketGraph_validate_cli_commands_return_machine_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            session_root.mkdir()
            session = packet_graph_session()
            self.tool.save_session(session_root, session)
            packet_path = root / "packet.json"
            packet_path.write_text(json.dumps(packet_graph_packet()), encoding="utf-8")
            packet_result = subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(packet_result.returncode, 0, (packet_result.stdout, packet_result.stderr))
            self.assertEqual(json.loads(packet_result.stdout)["status"], "PASS")

            accepted = self.tool.load_session(session_root)
            self.assertEqual(accepted["task_registry"]["task-1"]["status"], "ACCEPTED")
            graph_path = root / "graph.json"
            graph = packet_graph_graph()
            graph["accepted_packets"] = [packet_graph_packet()]
            graph_path.write_text(json.dumps(graph), encoding="utf-8")
            graph_result = subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-graph", "--session-root", str(session_root), "--graph", str(graph_path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(graph_result.returncode, 0, (graph_result.stdout, graph_result.stderr))
            self.assertEqual(json.loads(graph_result.stdout)["status"], "PASS")


class PacketGraphHardeningRound1Contract(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = load_tool()

    @staticmethod
    def _permission_decision(outcome: str) -> dict[str, object]:
        return {
            "decision_id": f"decision-permission-{outcome.lower()}",
            "decision_key": "permission:permission-run",
            "question": "Allow the bounded generated-source read?",
            "original_answer": outcome.lower(),
            "conclusion": outcome,
            "affected_phases": ["DOMAIN_INVESTIGATION"],
            "decision_dependencies": [],
            "revision": 1,
            "valid": True,
            "confirmed_at": "2026-08-10T00:00:00Z",
            "supersedes_decision_id": None,
            "decision_type": "PERMISSION",
            "task_id": "task-1",
            "action": "read-generated-source",
            "target": "generated/report.py",
            "scope": ["generated/report.py"],
            "outcome": outcome,
        }

    @staticmethod
    def _accepted_packet_graph() -> tuple[dict[str, object], dict[str, object]]:
        session = packet_graph_session(status="ACCEPTED")
        packet = packet_graph_packet()
        digest = hashlib.sha256(
            json.dumps(packet, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        task = session["task_registry"]["task-1"]
        task["accepted_packet_id"] = packet["packet_id"]
        task["accepted_packet_digest"] = digest
        task["accepted_packet_artifact_revision"] = packet["artifact_revision"]
        graph = packet_graph_graph()
        graph["accepted_packets"] = [packet]
        return session, graph

    def test_PacketGraphHardening_privileged_task_edges_are_transaction_owned(self) -> None:
        privileged = (
            ("RUNNING", "WAITING_PERMISSION"),
            ("SUBMITTED", "ACCEPTED"),
            ("SUBMITTED", "CORRECTION_REQUESTED"),
            ("CORRECTION_REQUESTED", "SUBMITTED"),
        )
        for source, target in privileged:
            session = packet_graph_session(status=source)
            with self.subTest(source=source, target=target), self.assertRaises(
                self.tool.PrerequisiteError
            ):
                self.tool.record_event(
                    session,
                    {"kind": "task-transitioned", "task_id": "task-1", "to": target},
                )

        session = packet_graph_session(status="RUNNING")
        request = {
            "permission_id": "permission-run",
            "task_id": "task-1",
            "expected_decision_type": "PERMISSION",
            "action": "read-generated-source",
            "target": "generated/report.py",
            "scope": ["generated/report.py"],
            "purpose": "Trace the registered report path.",
            "expected_data": "Static generated source.",
            "risk": "low",
            "requested_permission": "read-only",
            "evidence_dependency": "feature-1:reachability",
        }
        self.tool.record_event(session, {"kind": "permission-requested", "permission": request})
        self.assertEqual(session["task_registry"]["task-1"]["status"], "WAITING_PERMISSION")
        session["decisions"].append(self._permission_decision("APPROVED"))
        self.tool.record_event(
            session,
            {
                "kind": "permission-resolved",
                "permission_id": "permission-run",
                "decision_id": "decision-permission-approved",
                "outcome": "APPROVED",
            },
        )
        self.assertEqual(session["task_registry"]["task-1"]["status"], "RUNNING")

        session = packet_graph_session(status="RUNNING")
        self.tool.record_event(session, {"kind": "permission-requested", "permission": request})
        session["decisions"].append(self._permission_decision("DENIED"))
        self.tool.record_event(
            session,
            {
                "kind": "permission-resolved",
                "permission_id": "permission-run",
                "decision_id": "decision-permission-denied",
                "outcome": "DENIED",
            },
        )
        self.assertEqual(session["task_registry"]["task-1"]["status"], "BLOCKED")

    def test_PacketGraphHardening_correction_is_atomic_and_cannot_be_looped(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            session_root.mkdir()
            session = packet_graph_session()
            self.tool.save_session(session_root, session)
            invalid = packet_graph_packet()
            invalid.pop("conclusion")
            packet_path = root / "packet.json"
            packet_path.write_text(json.dumps(invalid), encoding="utf-8")
            first = subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(first.returncode, 2)
            corrected = self.tool.load_session(session_root)
            self.assertEqual(corrected["task_registry"]["task-1"]["status"], "CORRECTION_REQUESTED")
            packet_path.write_text(json.dumps(packet_graph_packet()), encoding="utf-8")
            accepted = subprocess.run(
                [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(accepted.returncode, 0, (accepted.stdout, accepted.stderr))
            final = self.tool.load_session(session_root)["task_registry"]["task-1"]
            self.assertEqual(final["status"], "ACCEPTED")
            self.assertEqual(final["correction_count"], 1)

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            session_root.mkdir()
            self.tool.save_session(session_root, packet_graph_session())
            invalid = packet_graph_packet()
            invalid.pop("conclusion")
            packet_path = root / "packet.json"
            packet_path.write_text(json.dumps(invalid), encoding="utf-8")
            for expected_status in ("CORRECTION_REQUESTED", "BLOCKED"):
                subprocess.run(
                    [sys.executable, str(TOOL_PATH), "validate-packet", "--session-root", str(session_root), "--packet", str(packet_path)],
                    capture_output=True, text=True, encoding="utf-8",
                )
                actual = self.tool.load_session(session_root)["task_registry"]["task-1"]["status"]
                self.assertEqual(actual, expected_status)

    def test_PacketGraphHardening_typed_decisions_are_bound_and_denial_never_authorizes(self) -> None:
        packet = packet_graph_packet()
        session = packet_graph_session()
        session["decisions"][0]["decision_type"] = "GENERIC"
        self.assertTrue(any("typed event chain" in error for error in self.tool.validate_packet(packet, session)))
        session = packet_graph_session()
        session["decisions"][0]["scope"] = ["other/path"]
        self.assertTrue(any("action, target, and scope" in error for error in self.tool.validate_packet(packet, session)))
        session = packet_graph_session()
        session["decisions"][0]["outcome"] = "DENIED"
        session["decisions"][0]["conclusion"] = "DENIED"
        self.assertTrue(any("APPROVED" in error for error in self.tool.validate_packet(packet, session)))

        graph = packet_graph_graph()
        graph["human_review_requests"] = [{
            "review_id": "review-1", "status": "PENDING", "blocking": True,
            "question": "Wait?", "affected_claim_ids": ["feature-1"],
            "blocking_decision_id": "decision-external",
        }]
        self.assertTrue(any("typed HUMAN_REVIEW_BLOCKING" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))

    def test_PacketGraphHardening_packet_and_graph_evidence_paths_are_snapshot_bound(self) -> None:
        for path in ("/absolute/file.py", "src/../secret.py", "secrets/key.txt"):
            packet = packet_graph_packet()
            packet["new_evidence_refs"][0]["path"] = path
            with self.subTest(path=path):
                self.assertTrue(self.tool.validate_packet(packet, packet_graph_session()))
        packet = packet_graph_packet()
        packet["new_evidence_refs"][0]["snapshot_id"] = "snapshot-other"
        self.assertTrue(any("snapshot_id" in error for error in self.tool.validate_packet(packet, packet_graph_session())))

        graph = packet_graph_graph()
        graph["canonical_evidence"][0]["path"] = "../outside.py"
        self.assertTrue(any("normalized relative path" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["canonical_evidence"][0]["external_source"] = True
        self.assertTrue(any("external access" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))

    def test_PacketGraphHardening_accepted_packets_are_unique_digest_bound_and_immutable(self) -> None:
        session, graph = self._accepted_packet_graph()
        self.assertEqual(self.tool.validate_graph(graph, session), [])
        duplicate = dict(graph["accepted_packets"][0])
        duplicate["packet_id"] = "packet-2"
        graph["accepted_packets"].append(duplicate)
        self.assertTrue(any("one accepted packet" in error for error in self.tool.validate_graph(graph, session)))
        session, graph = self._accepted_packet_graph()
        graph["accepted_packets"][0]["conclusion"] = "tampered"
        self.assertTrue(any("digest" in error for error in self.tool.validate_graph(graph, session)))
        session, graph = self._accepted_packet_graph()
        session["task_registry"]["task-1"]["accepted_packet_id"] = "other"
        self.assertTrue(any("accepted_packet_id" in error for error in self.tool.validate_graph(graph, session)))

    def test_PacketGraphHardening_coverage_comes_from_bound_authoritative_sources(self) -> None:
        graph = packet_graph_graph()
        graph["coverage"]["discovery_source_refs"] = []
        graph["coverage"]["discovered_surface_ids"] = []
        graph["surfaces"] = []
        graph["coverage"]["surface_counts"] = {}
        self.assertTrue(any("authoritative discovery source" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))

        graph = packet_graph_graph()
        graph["surfaces"] = []
        graph["coverage"]["surface_counts"] = {}
        self.assertTrue(any("authoritative discovered surface" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["coverage"]["discovery_source_refs"][0]["digest"] = "0" * 64
        self.assertTrue(any("digest" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))

    def test_PacketGraphHardening_all_primary_records_and_references_close(self) -> None:
        graph = packet_graph_graph()
        graph["roles"][0]["actor_type"] = "FREE_TEXT"
        self.assertTrue(any("actor_type" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["current_features"][0]["surfaces"] = ["surface-missing"]
        self.assertTrue(any("unknown surface" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["current_features"][0]["coverage_refs"] = ["item-missing"]
        self.assertTrue(any("coverage_refs" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["current_features"][0]["availability_conditions"] = [{
            "dimension": "flag", "condition": "x", "supported": True,
            "evidence_refs": ["missing-evidence"],
        }]
        self.assertTrue(any("availability" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["isolated_evidence"] = [{"item_id": "isolated-1"}]
        graph["coverage"]["primary_container_counts"] = {"current": 1, "non_current": 0, "isolated": 1, "total": 2}
        self.assertTrue(any("isolated_evidence" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["investigation_items"][0]["terminal_classification"] = "FREE_TEXT"
        self.assertTrue(any("terminal_classification" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))

    def test_PacketGraphHardening_feature_state_container_and_surface_targets_are_consistent(self) -> None:
        graph = packet_graph_graph()
        graph["current_features"][0]["production_reachability"]["status"] = "UNKNOWN"
        graph["current_features"][0]["dead_code_assessment"] = {
            "outcome": "UNKNOWN",
            "checks": {name: True for name in ("production_callers", "registration", "exports", "supported_builds", "configuration", "dynamic_loading", "external_surfaces")},
        }
        self.assertTrue(any("Implemented requires REACHABLE" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["surfaces"][0]["terminal_refs"] = ["missing-feature"]
        self.assertTrue(any("terminal reference" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["surfaces"][0]["terminal_classification"] = "BLOCKED"
        graph["surfaces"][0]["terminal_refs"] = ["item-1"]
        graph["coverage"]["surface_counts"]["web"] = {
            "discovered": 1, "scanned": 1, "mapped": 0, "isolated": 0,
            "excluded": 0, "blocked": 1, "unresolved": 0,
        }
        self.assertTrue(any("terminal taxonomy" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))

    def test_PacketGraphHardening_commands_are_actor_and_argv_classified(self) -> None:
        cases = (
            ("agent-other", "static-read", ["rg", "x"], "actor"),
            ("agent-task-1", "made-up", ["rg", "x"], "kind"),
            ("agent-task-1", "static-read", ["pytest", "-q"], "forbidden"),
            ("agent-task-1", "static-read", ["npm", "run", "build"], "forbidden"),
            ("agent-task-1", "static-read", ["curl", "https://example.invalid"], "external"),
            ("agent-task-1", "static-read", ["scripts/check.cmd"], "project-script"),
            ("agent-task-1", "static-read", ["ssh", "example.invalid"], "external"),
        )
        for actor, kind, argv, expected in cases:
            packet = packet_graph_packet()
            packet["commands_observed"] = [{"actor": actor, "kind": kind, "cwd": ".", "argv": argv, "executed": True}]
            with self.subTest(argv=argv):
                errors = self.tool.validate_packet(packet, packet_graph_session())
                self.assertTrue(any(expected in error for error in errors), errors)

    def test_PacketGraphHardening_claim_evidence_referral_and_group_ids_are_closed_and_unique(self) -> None:
        graph = packet_graph_graph()
        graph["canonical_evidence"][0]["claim_ids"].append("free text claim")
        self.assertTrue(any("claim registry" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["canonical_evidence"][0]["claim_ids"].append("feature-1")
        self.assertTrue(any("duplicate claim_id" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["current_features"][0]["evidence_groups"].append(dict(graph["current_features"][0]["evidence_groups"][0]))
        self.assertTrue(any("duplicate group_id" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        packet = packet_graph_packet()
        referral = {"referral_id": "r1", "path": "neighbor/a.py", "observation": "lead", "classification": "PENDING_MAIN"}
        packet["referrals"] = [referral, dict(referral)]
        self.assertTrue(any("duplicate referral_id" in error for error in self.tool.validate_packet(packet, packet_graph_session())))
        packet = packet_graph_packet()
        packet["starting_evidence_refs"] = [dict(packet["new_evidence_refs"][0])]
        self.assertTrue(any("duplicate evidence_id" in error for error in self.tool.validate_packet(packet, packet_graph_session())))
        packet = packet_graph_packet()
        packet["discovery_evidence_refs"] = ["missing-evidence"]
        self.assertTrue(any("discovery_evidence_refs" in error for error in self.tool.validate_packet(packet, packet_graph_session())))

    def test_PacketGraphHardening_schema_runtime_domains_are_negative_self_tested(self) -> None:
        graph_schema = json.loads(GRAPH_SCHEMA_PATH.read_text(encoding="utf-8"))
        session_schema = json.loads(SESSION_SCHEMA_PATH.read_text(encoding="utf-8"))
        packet_required = set(graph_schema["$defs"]["investigation_packet"]["required"])
        self.assertTrue({"artifact_revision", "subagent_id", "discovered_surface_ids", "discovery_evidence_refs"}.issubset(packet_required))
        task_required = set(session_schema["$defs"]["task"]["required"])
        self.assertIn("assigned_subagent_id", task_required)
        coverage_required = set(graph_schema["properties"]["coverage"]["required"])
        self.assertTrue({"discovered_surface_ids", "discovery_source_refs"}.issubset(coverage_required))
        self.assertGreaterEqual(len(graph_schema["$defs"]), 8)
        session = packet_graph_session()
        session["created_at"] = "not-a-date"
        self.assertTrue(any("date-time" in error for error in self.tool.validate_session(session)))
        graph = packet_graph_graph()
        graph["current_features"][0]["chain_coverage"][0]["rationale"] = ""
        self.assertTrue(any("rationale" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))


class PacketGraphHardeningRound2Contract(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = load_tool()

    def external_chain(self, outcome: str = "APPROVED") -> dict[str, object]:
        session = packet_graph_session(status="RUNNING")
        session["decisions"] = []
        session["task_registry"]["task-1"]["permissions"] = {}
        request = {
            "permission_id": "permission-external",
            "task_id": "task-1",
            "expected_decision_type": "EXTERNAL_ACCESS",
            "action": "read-external-source",
            "target": "external/source",
            "scope": ["src/external-lead.md"],
            "purpose": "Inspect a bounded external lead.",
            "expected_data": "Static external documentation.",
            "risk": "The source is outside repository evidence.",
            "requested_permission": "Read only.",
            "evidence_dependency": "feature-1:contrary",
        }
        self.tool.record_event(session, {"kind": "permission-requested", "permission": request})
        decision = {
            "decision_id": "decision-external",
            "decision_key": "external-access:task-1",
            "question": "Allow the bounded external read?",
            "original_answer": outcome.lower(),
            "conclusion": outcome,
            "affected_phases": ["DOMAIN_INVESTIGATION"],
            "decision_dependencies": [],
            "revision": 1,
            "valid": True,
            "confirmed_at": "2026-08-10T00:00:00Z",
            "supersedes_decision_id": None,
            "decision_type": "EXTERNAL_ACCESS",
            "task_id": "task-1",
            "action": "read-external-source",
            "target": "external/source",
            "scope": ["src/external-lead.md"],
            "outcome": outcome,
        }
        session["decisions"].append(decision)
        self.tool.record_event(
            session,
            {
                "kind": "permission-resolved",
                "permission_id": "permission-external",
                "decision_id": "decision-external",
                "outcome": outcome,
            },
        )
        return session

    def isolated_graph(self) -> dict[str, object]:
        graph = packet_graph_graph()
        graph["isolated_evidence"] = [
            {
                "item_id": "isolated-1",
                "artifact_type": "UNREACHABLE_CODE",
                "discovered_behavior": "Formats a retired report payload.",
                "production_reachability_search": {
                    "status": "UNREACHABLE",
                    "evidence_refs": ["evidence-1"],
                    "checks": {name: True for name in (
                        "production_callers", "registration", "exports", "supported_builds",
                        "configuration", "dynamic_loading", "external_surfaces",
                    )},
                },
                "dead_code_assessment": {
                    "outcome": "DEAD_CODE",
                    "checks": {name: True for name in (
                        "production_callers", "registration", "exports", "supported_builds",
                        "configuration", "dynamic_loading", "external_surfaces",
                    )},
                },
                "missing_product_link": "No supported registration or caller exists.",
                "role_ids": ["role-operator"],
                "evidence_refs": ["evidence-1"],
                "investigation_outcome": "DEAD_CODE",
                "confidence": "High",
                "terminal_classification": "DEAD_CODE",
            }
        ]
        graph["canonical_evidence"][0]["claim_ids"].append("isolated:isolated-1")
        graph["investigation_items"].append(
            {
                "item_id": "item-isolated",
                "item_type": "isolated-capability",
                "owner_task_id": "task-1",
                "terminal_classification": "TECHNICAL_ONLY",
                "primary_container": "ISOLATED_EVIDENCE",
                "primary_id": "isolated-1",
            }
        )
        graph["coverage"]["primary_container_counts"] = {
            "current": 1, "non_current": 0, "isolated": 1, "total": 2,
        }
        return graph

    def test_PacketGraphRound2_external_authorization_requires_real_typed_event_chain(self) -> None:
        approved = self.external_chain("APPROVED")
        self.assertEqual(approved["task_registry"]["task-1"]["status"], "RUNNING")
        self.tool.record_event(
            approved,
            {"kind": "task-transitioned", "task_id": "task-1", "to": "SUBMITTED"},
        )
        self.assertEqual(self.tool.validate_packet(packet_graph_packet(), approved), [])
        denied = self.external_chain("DENIED")
        self.assertEqual(denied["task_registry"]["task-1"]["status"], "BLOCKED")
        fake = packet_graph_session()
        fake["task_registry"]["task-1"]["permissions"]["permission-external"].pop(
            "expected_decision_type", None
        )
        self.assertTrue(any("event chain" in error for error in self.tool.validate_packet(packet_graph_packet(), fake)))

    def test_PacketGraphRound2_commands_use_strict_safe_read_argv_allowlist(self) -> None:
        safe = (
            ["rg", "feature", "src"],
            ["Get-Content", "-LiteralPath", "src/example.py"],
            ["git", "status", "--short", "--", "example.py"],
            ["git", "-C", ".", "diff", "--", "example.py"],
        )
        for argv in safe:
            packet = packet_graph_packet()
            command_cwd = "src" if argv[0] == "git" else "."
            packet["commands_observed"] = [{"actor": "agent-task-1", "kind": "static-read", "cwd": command_cwd, "argv": argv, "executed": True}]
            with self.subTest(safe=argv):
                self.assertEqual(self.tool.validate_packet(packet, packet_graph_session()), [])
        unsafe = (
            ["unknown-tool", "src"],
            ["cmd", "/c", "type src\\example.py"],
            ["powershell", "-Command", "Get-Content src/example.py"],
            ["sh", "-c", "cat src/example.py"],
            ["python", "-c", "print('x')"],
            ["py", "-m", "pytest"],
            ["rg", "--pre", "hook.exe", "feature", "src"],
        )
        for argv in unsafe:
            packet = packet_graph_packet()
            packet["commands_observed"] = [{"actor": "agent-task-1", "kind": "git-local-read", "cwd": ".", "argv": argv, "executed": True}]
            with self.subTest(unsafe=argv):
                self.assertTrue(any("safe-read allowlist" in error for error in self.tool.validate_packet(packet, packet_graph_session())))

    def test_PacketGraphRound2_isolated_evidence_is_fully_typed_closed_and_owned(self) -> None:
        def session() -> dict[str, object]:
            value = packet_graph_session(status="ACCEPTED")
            value["task_registry"]["task-1"]["assigned_investigation_item_ids"].append(
                "item-isolated"
            )
            return value

        graph = self.isolated_graph()
        self.assertEqual(self.tool.validate_graph(graph, session()), [])
        mutations = (
            ("artifact enum", lambda item: item.update(artifact_type="FREE_TEXT"), "artifact_type"),
            ("role closure", lambda item: item.update(role_ids=["role-missing"]), "role_ids"),
            ("reachability", lambda item: item["production_reachability_search"].update(status="REACHABLE"), "isolated"),
            ("outcome", lambda item: item.update(investigation_outcome="FREE_TEXT"), "investigation_outcome"),
        )
        for label, mutate, expected in mutations:
            graph = self.isolated_graph()
            mutate(graph["isolated_evidence"][0])
            with self.subTest(label=label):
                self.assertTrue(any(expected in error for error in self.tool.validate_graph(graph, session())))
        graph = self.isolated_graph()
        graph["investigation_items"].pop()
        self.assertTrue(any("ownership" in error for error in self.tool.validate_graph(graph, session())))

    def test_PacketGraphRound2_roles_surfaces_investigations_and_reviews_close(self) -> None:
        graph = packet_graph_graph()
        graph["roles"][0]["common_features"] = ["feature-missing"]
        self.assertTrue(any("common_features" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["roles"][0]["distinct_features"] = ["feature-1"]
        self.assertTrue(any("role feature sets" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["surfaces"][0]["name"] = ""
        self.assertTrue(any("surface" in error and "name" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["investigation_items"][0]["owner_task_id"] = "task-missing"
        self.assertTrue(any("owner_task_id" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))
        graph = packet_graph_graph()
        graph["human_review_requests"] = [{
            "review_id": "review-1", "status": "PENDING", "blocking": False,
            "affected_claim_ids": ["feature-1"],
        }]
        self.assertTrue(any("question" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))

    def test_PacketGraphRound2_reverse_links_reject_extra_one_way_claims(self) -> None:
        graph = packet_graph_graph()
        graph["canonical_evidence"].append({
            **minimal_evidence_reference(),
            "evidence_id": "evidence-extra",
            "path": "src/extra.py",
            "claim_ids": ["feature-1"],
        })
        graph["coverage"]["evidence_count"] = 2
        self.assertTrue(any("owner forward link" in error for error in self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED"))))

    def test_PacketGraphRound2_processed_items_are_unique_assigned_and_fresh(self) -> None:
        packet = packet_graph_packet()
        packet["processed_investigation_items"] = ["item-1", "item-1"]
        self.assertTrue(any("processed_investigation_items" in error for error in self.tool.validate_packet(packet, packet_graph_session())))
        packet = packet_graph_packet()
        packet["processed_investigation_items"] = ["item-missing"]
        self.assertTrue(any("assigned" in error for error in self.tool.validate_packet(packet, packet_graph_session())))
        packet = packet_graph_packet()
        packet["processed_investigation_items"] = ["item-1"]
        session = packet_graph_session()
        session["task_registry"]["task-1"]["processed_investigation_item_ids"] = ["item-1"]
        self.assertTrue(any("already processed" in error for error in self.tool.validate_packet(packet, session)))
        session = packet_graph_session()
        session["task_registry"]["task-1"]["invalidated_investigation_item_ids"] = ["item-1"]
        self.assertTrue(any("invalidated" in error for error in self.tool.validate_packet(packet, session)))

    def test_PacketGraphRound2_schema_and_self_test_cover_nested_acceptance_domains(self) -> None:
        graph_schema = json.loads(GRAPH_SCHEMA_PATH.read_text(encoding="utf-8"))
        packet = graph_schema["$defs"]["investigation_packet"]
        self.assertTrue(packet["properties"]["processed_investigation_items"].get("uniqueItems"))
        isolated = graph_schema["$defs"]["isolated_evidence"]
        self.assertIn("artifact_type", isolated["properties"])
        self.assertIn("enum", isolated["properties"]["artifact_type"])
        review = graph_schema["$defs"]["human_review_request"]
        self.assertTrue({"question", "affected_claim_ids"}.issubset(review["required"]))
        self.assertEqual(self.tool.main(["self-test"]), 0)


class PacketGraphHardeningRound3Contract(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = load_tool()

    @staticmethod
    def command_packet(argv: list[str], *, cwd: str = ".", kind: str = "static-read") -> dict[str, object]:
        packet = packet_graph_packet()
        packet["commands_observed"] = [{
            "actor": "agent-task-1",
            "kind": kind,
            "cwd": cwd,
            "argv": argv,
            "executed": True,
        }]
        return packet

    def test_PacketGraphRound3_commands_bind_cwd_and_every_read_target_to_scope(self) -> None:
        safe = (
            (["rg", "example", "src"], ".", "static-read"),
            (["Get-Content", "-LiteralPath", "example.py"], "src", "static-read"),
            (["Get-ChildItem", "-LiteralPath", ".", "-File"], "src", "filesystem-observation"),
            (["Select-String", "-Pattern", "example", "-LiteralPath", "example.py"], "src", "static-read"),
            (["git", "-C", ".", "diff", "--", "example.py"], "src", "git-local-read"),
        )
        for argv, cwd, kind in safe:
            with self.subTest(safe=argv):
                self.assertEqual(
                    self.tool.validate_packet(
                        self.command_packet(argv, cwd=cwd, kind=kind),
                        packet_graph_session(),
                    ),
                    [],
                )
        unsafe = (
            (["Get-Content", "-LiteralPath", "secrets/key.txt"], "."),
            (["rg", "example", "../outside"], "."),
            (["git", "-C", "../outside", "status", "--short"], "."),
            (["Select-String", "example", "src/example.py"], "."),
            (["Get-ChildItem", "-LiteralPath", "C:/absolute"], "."),
            (["rg", "example"], "secrets"),
        )
        for argv, cwd in unsafe:
            with self.subTest(unsafe=argv, cwd=cwd):
                errors = self.tool.validate_packet(
                    self.command_packet(argv, cwd=cwd), packet_graph_session()
                )
                self.assertTrue(any("command read target" in error or "cwd" in error for error in errors), errors)
        packet = packet_graph_packet()
        packet["commands_observed"][0].pop("cwd", None)
        self.assertTrue(any("cwd" in error for error in self.tool.validate_packet(packet, packet_graph_session())))

    def test_PacketGraphRound3_investigation_items_are_task_assigned_and_bidirectional(self) -> None:
        graph = packet_graph_graph()
        graph["investigation_items"][0]["owner_task_id"] = "task-foreign"
        session = packet_graph_session(status="ACCEPTED")
        session["task_registry"]["task-foreign"] = complete_task(
            task_id="task-foreign",
            status="ACCEPTED",
            assigned_investigation_item_ids=["item-1"],
        )
        self.assertTrue(any("owner task assignment" in error for error in self.tool.validate_graph(graph, session)))
        graph = packet_graph_graph()
        session = packet_graph_session(status="ACCEPTED")
        session["task_registry"]["task-1"]["assigned_investigation_item_ids"] = []
        self.assertTrue(any("owner task assignment" in error for error in self.tool.validate_graph(graph, session)))
        graph = packet_graph_graph()
        session = packet_graph_session(status="ACCEPTED")
        session["task_registry"]["task-1"]["invalidated_investigation_item_ids"] = ["item-1"]
        self.assertTrue(any("invalidated" in error for error in self.tool.validate_graph(graph, session)))

    def test_PacketGraphRound3_discovered_surface_ids_are_unique_nonempty_strings(self) -> None:
        for values in (["surface-a", "surface-a"], [""], [1]):
            packet = packet_graph_packet()
            packet["discovered_surface_ids"] = values
            with self.subTest(values=values):
                self.assertTrue(any("discovered_surface_ids" in error for error in self.tool.validate_packet(packet, packet_graph_session())))

    def test_PacketGraphRound3_schema_and_self_test_publish_path_and_typed_decision_domain(self) -> None:
        graph_schema = json.loads(GRAPH_SCHEMA_PATH.read_text(encoding="utf-8"))
        session_schema = json.loads(SESSION_SCHEMA_PATH.read_text(encoding="utf-8"))
        command = graph_schema["$defs"]["observed_command"]
        self.assertIn("cwd", command["required"])
        self.assertEqual(command["properties"]["cwd"]["type"], "string")
        self.assertTrue(
            graph_schema["$defs"]["investigation_packet"]["properties"]
            ["discovered_surface_ids"]["uniqueItems"]
        )
        decision = session_schema["$defs"]["decision"]
        conditionals = decision.get("allOf", [])
        self.assertTrue(conditionals)
        required = set(conditionals[0]["then"]["required"])
        self.assertTrue({"decision_type", "task_id", "action", "target", "scope", "outcome"}.issubset(required))
        self.assertEqual(self.tool.main(["self-test"]), 0)


class PacketGraphHardeningRound4Contract(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = load_tool()

    @staticmethod
    def scoped_command(
        argv: list[str], *, cwd: str = ".", kind: str = "static-read"
    ) -> tuple[dict[str, object], dict[str, object]]:
        packet = packet_graph_packet()
        session = packet_graph_session()
        packet["prohibited_scope"] = ["src/secrets"]
        session["task_registry"]["task-1"]["prohibited_scope"] = ["src/secrets"]
        packet["commands_observed"] = [{
            "actor": "agent-task-1",
            "kind": kind,
            "cwd": cwd,
            "argv": argv,
            "executed": True,
        }]
        return packet, session

    def assertCommandInvalid(self, argv: list[str], *, cwd: str = ".") -> None:
        packet, session = self.scoped_command(argv, cwd=cwd)
        errors = self.tool.validate_packet(packet, session)
        self.assertTrue(any("command read target" in error for error in errors), errors)

    def assertCommandValid(self, argv: list[str], *, cwd: str = ".") -> None:
        packet, session = self.scoped_command(argv, cwd=cwd)
        self.assertEqual(self.tool.validate_packet(packet, session), [])

    def test_PacketGraphRound4_git_show_object_selector_path_is_scope_checked(self) -> None:
        self.assertCommandInvalid(["git", "show", "HEAD:src/secrets/key.txt"])
        self.assertCommandValid(["git", "show", "HEAD:src/example.py"])

    def test_PacketGraphRound4_git_cat_file_plain_object_fails_closed(self) -> None:
        self.assertCommandInvalid(["git", "cat-file", "-p", "HEAD"])
        self.assertCommandValid(["git", "cat-file", "-p", "HEAD:src/example.py"])

    def test_PacketGraphRound4_directory_reads_reject_ancestor_of_prohibited_scope(self) -> None:
        unsafe = (
            ["rg", "feature", "src"],
            ["Select-String", "-Pattern", "feature", "-LiteralPath", "src"],
            ["Get-ChildItem", "-LiteralPath", "src", "-Recurse"],
        )
        for argv in unsafe:
            with self.subTest(argv=argv):
                self.assertCommandInvalid(argv)
        safe = (
            ["rg", "feature", "src/public"],
            ["Select-String", "-Pattern", "feature", "-LiteralPath", "src/public/example.py"],
            ["Get-ChildItem", "-LiteralPath", "src/public", "-Recurse"],
        )
        for argv in safe:
            with self.subTest(argv=argv):
                self.assertCommandValid(argv)

    def test_PacketGraphRound4_wildcard_read_targets_fail_closed(self) -> None:
        self.assertCommandInvalid(["Get-Content", "-Path", "src/*/*"])
        self.assertCommandValid(["Get-Content", "-LiteralPath", "src/public/example.py"])

    def test_PacketGraphRound4_git_repo_scan_and_pathspec_use_overlap_checks(self) -> None:
        self.assertCommandInvalid(["git", "show", "HEAD"])
        self.assertCommandInvalid(["git", "diff", "--", "src"])
        self.assertCommandValid(["git", "show", "HEAD", "--", "src/public/example.py"])


class PacketGraphHardeningRound5Contract(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = load_tool()

    def validate(self, argv: list[str], *, cwd: str = ".") -> list[str]:
        packet, session = PacketGraphHardeningRound4Contract.scoped_command(
            argv, cwd=cwd, kind="git-local-read"
        )
        return self.tool.validate_packet(packet, session)

    def test_PacketGraphRound5_rev_parse_exact_selector_is_repo_root_scoped(self) -> None:
        self.assertEqual(
            self.validate(["git", "rev-parse", "--verify", "HEAD:src/public/example.py"]),
            [],
        )
        errors = self.validate(
            ["git", "rev-parse", "--verify", "HEAD:src/secrets/key.txt"]
        )
        self.assertTrue(any("command read target" in error for error in errors), errors)

    def test_PacketGraphRound5_all_allowed_semantic_selectors_are_path_checked(self) -> None:
        for command in ("diff", "log", "describe", "name-rev"):
            with self.subTest(command=command, scope="safe"):
                self.assertEqual(
                    self.validate(["git", command, "HEAD:src/public/example.py"]), []
                )
            with self.subTest(command=command, scope="secret"):
                errors = self.validate(
                    ["git", command, "HEAD:src/secrets/example.py"]
                )
                self.assertTrue(
                    any("command read target" in error for error in errors), errors
                )

    def test_PacketGraphRound5_pathspec_magic_wildcard_and_colon_variants_fail_closed(self) -> None:
        unsafe = (
            ["git", "diff", "--", ":(top)src/public/example.py"],
            ["git", "diff", "--", "src/public/*.py"],
            ["git", "diff", "--", "src/public/example.py:variant"],
            ["git", "rev-parse", "--verify", "HEAD:src/public/*.py"],
            ["git", "rev-parse", "--verify", "HEAD:src/public/example.py:variant"],
            ["git", "symbolic-ref", "HEAD:src/public/example.py"],
        )
        for argv in unsafe:
            with self.subTest(argv=argv):
                errors = self.validate(argv)
                self.assertTrue(
                    any("command read target" in error for error in errors), errors
                )

    def test_PacketGraphRound5_drive_tokens_reject_without_misclassifying_plain_revisions(self) -> None:
        self.assertEqual(
            self.validate(["git", "rev-parse", "--verify", "HEAD"], cwd="src/public"),
            [],
        )
        for token in ("C:/outside/repo", "C:\\outside\\repo"):
            with self.subTest(token=token):
                errors = self.validate(
                    ["git", "rev-parse", "--verify", token], cwd="src/public"
                )
                self.assertTrue(
                    any("command read target" in error for error in errors), errors
                )


class SessionStateContract(unittest.TestCase):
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
    EVENT_KINDS = {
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

    def setUp(self) -> None:
        self.tool = load_tool()

    def _initialized(self, root: Path, **overrides: object) -> tuple[Path, dict[str, object]]:
        session_root = root / "session"
        request = bootstrap_request(
            root,
            output_path=str(root / "feature-map.md"),
            output_language="English",
            requested_ref=None,
            **overrides,
        )
        return session_root, self.tool.init_session(request, session_root)

    def _record_artifact(
        self,
        session: dict[str, object],
        artifact_id: str,
        artifact_type: str,
        **values: object,
    ) -> None:
        event = {
            "kind": "artifact-recorded",
            "artifact": {
                "artifact_id": artifact_id,
                "artifact_type": artifact_type,
                "status": "VALID",
                "session_id": session["session_id"],
                "snapshot_id": session["snapshot_id"],
                "schema_version": 1,
                "artifact_revision": session["artifact_revision"] + 1,
                "producing_phase": session["current_phase"],
                "decision_dependencies": [],
                "task_dependencies": [],
                "role_dependencies": [],
                "revision": 1,
                **values,
            },
        }
        self.tool.record_event(session, event)

    def test_SessionState_bootstrap_starts_before_output_ref_or_language_are_known(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            session = self.tool.init_session(bootstrap_request(root), session_root)

            self.assertEqual(session["current_phase"], "INPUT_CONFIRMATION")
            self.assertIsNone(session["snapshot_id"])
            self.assertIsNone(session["focus_lock"]["output_path"])
            self.assertIsNone(session["focus_lock"]["requested_ref"])
            self.assertIsNone(session["focus_lock"]["output_language"])
            self.assertEqual(session["pending_question"]["decision_key"], "output_path")
            self.assertEqual(
                session["pending_question"]["recommended_output_path"],
                str((root / "project" / "feature-map.md").resolve()),
            )
            self.assertIn(
                str((root / "project" / "feature-map.md").resolve()),
                session["pending_question"]["prompt"],
            )
            self.assertEqual(self.tool.load_session(session_root), session)
            self.assertTrue((session_root / "checkpoint.jsonl").is_file())
            self.assertEqual(self.tool.validate_session(session), [])

    def test_SessionState_allows_only_one_pending_question_and_never_reasks_valid_decision(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            session = self.tool.init_session(bootstrap_request(root), session_root)
            with self.assertRaises(self.tool.PrerequisiteError):
                self.tool.record_event(
                    session,
                    {
                        "kind": "question-opened",
                        "question": {
                            "question_id": "question-language",
                            "decision_key": "output_language",
                            "prompt": "Which language?",
                        },
                    },
                )

            decision = {
                "kind": "decision-recorded",
                "decision": {
                    "decision_id": "decision-output-1",
                    "decision_key": "output_path",
                    "question": "Where should the map be written?",
                    "original_answer": str(root / "feature-map.md"),
                    "conclusion": str(root / "feature-map.md"),
                    "focus_field": "output_path",
                    "affected_phases": ["INPUT_CONFIRMATION"],
                },
            }
            self.tool.record_event(session, decision)
            first_revision = session["artifact_revision"]
            self.tool.record_event(session, decision)
            self.assertEqual(len(session["decisions"]), 1)
            self.assertEqual(session["artifact_revision"], first_revision)
            self.assertNotEqual(self.tool.next_action(session).get("decision_key"), "output_path")

    def test_SessionState_conflicting_decision_requires_explicit_supersession(self) -> None:
        session = minimal_session()
        session["focus_lock"] = {
            "output_language": None,
            "input_resolution": {
                "output_path": True,
                "requested_ref": True,
                "output_language": False,
            },
        }
        original = {
            "decision_id": "decision-language-1",
            "decision_key": "output_language",
            "question": "Which language?",
            "original_answer": "English",
            "conclusion": "English",
            "focus_field": "output_language",
            "affected_phases": ["RENDER"],
        }
        self.tool.record_event(session, {"kind": "decision-recorded", "decision": original})
        conflicting = {**original, "decision_id": "decision-language-2", "conclusion": "Chinese"}
        with self.assertRaises(self.tool.PrerequisiteError):
            self.tool.record_event(session, {"kind": "decision-recorded", "decision": conflicting})

        self.tool.record_event(
            session,
            {
                "kind": "decision-superseded",
                "decision": conflicting,
                "supersedes_decision_id": "decision-language-1",
            },
        )
        self.assertEqual([item["revision"] for item in session["decisions"]], [1, 2])
        self.assertFalse(session["decisions"][0]["valid"])
        self.assertTrue(session["decisions"][1]["valid"])
        self.assertEqual(session["focus_lock"]["output_language"], "Chinese")

    def test_SessionState_transition_order_and_each_required_prerequisite(self) -> None:
        session = minimal_session()
        session["snapshot_id"] = "snapshot-1"
        session["focus_lock"] = {
            "project_source": "project",
            "source_kind": "local",
            "output_path": "feature-map.md",
            "requested_ref": None,
            "output_language": "English",
        }
        for current, target in zip(self.PHASES, self.PHASES[1:]):
            session["current_phase"] = current
            if target == "GOVERNANCE":
                self.assertIn("stable recorded snapshot", " ".join(self.tool.allowed_transition(session, target)))
                self._record_artifact(session, "snapshot-1", "snapshot", status="STABLE", stable=True)
            elif target == "INITIAL_RECONNAISSANCE":
                self.assertIn("valid deterministic inventory", " ".join(self.tool.allowed_transition(session, target)))
                self._record_artifact(session, "inventory-1", "inventory", status="VALID")
            elif target == "PRODUCT_MODEL":
                self.assertIn("accepted reconnaissance", " ".join(self.tool.allowed_transition(session, target)))
                self._record_artifact(session, "recon-1", "reconnaissance", status="ACCEPTED")
            elif target == "NORMALIZATION":
                self.assertIn("closed investigation plan", " ".join(self.tool.allowed_transition(session, target)))
                self._record_artifact(session, "plan-1", "investigation_plan", status="CLOSED")
            elif target == "OMISSION_AUDIT":
                for task_id, category in (
                    ("low-1", "low-confidence"),
                    ("conflict-1", "conflict"),
                    ("impact-1", "high-impact-required"),
                ):
                    self.tool.record_event(
                        session,
                        {
                            "kind": "task-created",
                            "task": complete_task(task_id=task_id, category=category),
                        },
                    )
                self.assertIn("incomplete required research", " ".join(self.tool.allowed_transition(session, target)))
                for task_id in ("low-1", "conflict-1", "impact-1"):
                    for status in ("READY", "RUNNING", "SUBMITTED"):
                        self.tool.record_event(
                            session,
                            {"kind": "task-transitioned", "task_id": task_id, "to": status},
                        )
                    session["task_registry"][task_id]["status"] = "ACCEPTED"
                self._record_artifact(
                    session,
                    "deep-research-1",
                    "deep_research",
                    status="COMPLETE",
                )
            elif target == "FINAL_VALIDATION":
                self.assertIn("clear comparative audit", " ".join(self.tool.allowed_transition(session, target)))
                self._record_artifact(session, "audit-1", "omission_audit", outcome="CLEAR")
            elif target == "RENDER":
                session["focus_lock"]["snapshot_stable"] = False
                self.assertIn("stable snapshot", " ".join(self.tool.allowed_transition(session, target)))
                session["focus_lock"]["snapshot_stable"] = True
                self._record_artifact(session, "graph-1", "feature_graph", status="VALID")
            elif target == "COMPLETE":
                self.assertIn("linted atomic output", " ".join(self.tool.allowed_transition(session, target)))
                self._record_artifact(session, "output-1", "linted_output", status="PUBLISHED_ATOMIC")
            errors = self.tool.allowed_transition(session, target)
            self.assertEqual(errors, [], (current, target, errors))
            self.assertTrue(self.tool.allowed_transition(session, current))
            if target != self.PHASES[-1]:
                self.assertTrue(self.tool.allowed_transition(session, self.PHASES[-1]))

    def test_SessionState_next_action_supplies_executable_reconnaissance_workflow(self) -> None:
        session = minimal_session()
        session["current_phase"] = "INITIAL_RECONNAISSANCE"
        session["snapshot_id"] = "snapshot-1"
        session["focus_lock"]["snapshot_identity"] = "snapshot-1"
        session["focus_lock"]["snapshot_stable"] = True
        action = self.tool.next_action(session)
        self.assertEqual(action["kind"], "CREATE_RECONNAISSANCE_TASK")
        event = action["event_template"]
        self.assertEqual(event["kind"], "task-created")
        self.assertEqual(self.tool.validate_session(session), [])
        self.tool.record_event(session, event)
        task_id = event["task"]["task_id"]
        self.assertEqual(session["task_registry"][task_id]["permissions"], {})
        ready = self.tool.next_action(session)
        self.assertEqual(ready["kind"], "TRANSITION_TASK")
        self.assertEqual(
            ready["event_template"],
            {"kind": "task-transitioned", "task_id": task_id, "to": "READY"},
        )
        self.tool.record_event(session, ready["event_template"])
        running = self.tool.next_action(session)
        self.assertEqual(running["kind"], "TRANSITION_TASK")
        self.assertEqual(
            running["event_template"],
            {"kind": "task-transitioned", "task_id": task_id, "to": "RUNNING"},
        )
        self.tool.record_event(session, running["event_template"])
        dispatch = self.tool.next_action(session)
        self.assertEqual(dispatch["kind"], "DISPATCH_SUBAGENT_AND_SUBMIT")
        self.assertEqual(dispatch["task_id"], task_id)
        self.assertEqual(dispatch["packet_path"], f"packets/{task_id}.json")
        packet_required = set(
            json.loads(GRAPH_SCHEMA_PATH.read_text(encoding="utf-8"))["$defs"]
            ["investigation_packet"]["required"]
        )
        self.assertEqual(set(dispatch["packet_template"]), packet_required)
        self.assertEqual(dispatch["packet_template"]["permissions"], [])
        self.assertIsNone(dispatch["packet_template"]["conclusion"])
        self.assertEqual(dispatch["packet_template"]["suggested_state"], "Uncertain or conflicting")
        self.assertEqual(dispatch["packet_template"]["suggested_confidence"], "Low")
        self.assertIn("empty", dispatch["commands_observed_rule"])
        item_templates = dispatch["packet_item_templates"]
        self.assertEqual(
            set(item_templates),
            {
                "evidence_reference",
                "referral",
                "boundary_observation",
                "role",
                "candidate_function",
                "isolated_capability",
                "surface_rule",
            },
        )
        self.assertEqual(item_templates["referral"]["classification"], "PENDING_MAIN")
        self.assertEqual(
            set(item_templates["evidence_reference"]),
            {"evidence_id", "snapshot_id", "path", "symbol", "line_start", "line_end", "evidence_type"},
        )
        self.assertEqual(
            dispatch["packet_template"]["primary_scope"],
            event["task"]["primary_scope"],
        )
        self.assertEqual(
            dispatch["submission_event_template"],
            {"kind": "task-transitioned", "task_id": task_id, "to": "SUBMITTED"},
        )
        with tempfile.TemporaryDirectory(prefix="feature-map-existing-packet-") as raw:
            root = Path(raw)
            (root / "packets").mkdir()
            (root / "packets" / f"{task_id}.json").write_text("{}\n", encoding="utf-8")
            existing = self.tool.next_action(session, root)
            self.assertEqual(existing["kind"], "SUBMIT_EXISTING_PACKET")
            self.assertEqual(existing["packet_path"], f"packets/{task_id}.json")
            self.assertEqual(existing["event_template"], dispatch["submission_event_template"])
        session["task_registry"][task_id].update(
            status="CORRECTION_REQUESTED",
            correction_count=1,
            last_packet_errors=["conclusion: expected str"],
        )
        correction = self.tool.next_action(session)
        self.assertEqual(correction["kind"], "CORRECT_AND_VALIDATE_PACKET")
        self.assertEqual(correction["packet_template"], dispatch["packet_template"])
        self.assertEqual(correction["validation_errors"], ["conclusion: expected str"])

    def test_SessionState_product_model_and_dynamic_investigation_plan_are_executable(self) -> None:
        session = minimal_session()
        session["snapshot_id"] = "snapshot-1"
        session["focus_lock"]["snapshot_identity"] = "snapshot-1"
        session["focus_lock"]["snapshot_stable"] = True
        session["current_phase"] = "PRODUCT_MODEL"
        session["task_registry"]["initial-reconnaissance"] = complete_task(
            task_id="initial-reconnaissance",
            status="ACCEPTED",
            task_type="reconnaissance",
            accepted_packet_id="packet-initial-reconnaissance",
            accepted_packet_digest="a" * 64,
        )
        with tempfile.TemporaryDirectory(prefix="feature-map-planning-") as raw:
            root = Path(raw)
            (root / "packets").mkdir()
            (root / "packets" / "initial-reconnaissance.json").write_text(
                json.dumps({"packet_id": "packet-initial-reconnaissance", "referrals": []}),
                encoding="utf-8",
            )
            product = self.tool.next_action(session, root)
            self.assertEqual(product["kind"], "BUILD_PRODUCT_MODEL")
            self.assertEqual(product["input_packet_path"], "packets/initial-reconnaissance.json")
            self.assertEqual(
                set(product["product_model_template"]),
                {
                    "schema_version", "protocol_version", "session_id", "snapshot_id",
                    "product_boundary", "roles", "domains", "surface_candidates",
                    "capability_candidates", "referrals", "unresolved_questions",
                    "fanout_recommendation",
                },
            )
            self.tool.record_event(session, product["artifact_event_template"])
            self.assertEqual(self.tool.next_action(session, root), {"kind": "TRANSITION", "target": "INVESTIGATION_PLANNING"})
            session["current_phase"] = "INVESTIGATION_PLANNING"
            planning = self.tool.next_action(session, root)
            self.assertEqual(planning["kind"], "PLAN_INVESTIGATIONS")
            self.assertEqual(planning["product_model_path"], "product-model.json")
            self.assertEqual(planning["output_path"], "investigation-plan.json")
            self.assertEqual(planning["plan_template"]["tasks"], [])
            self.assertEqual(planning["task_item_template"]["status"], "PLANNED")
            (root / "product-model.json").write_text(
                json.dumps(product["product_model_template"]), encoding="utf-8"
            )
            zero_plan = dict(planning["plan_template"])
            zero_plan.update(
                fanout_decision="RECONNAISSANCE_ONLY",
                rationale="One small semantic product boundary; main Agent retains normalization.",
            )
            (root / "investigation-plan.json").write_text(json.dumps(zero_plan), encoding="utf-8")
            self.assertEqual(self.tool.next_action(session, root), {"kind": "TRANSITION", "target": "DOMAIN_INVESTIGATION"})
            session["current_phase"] = "DOMAIN_INVESTIGATION"
            close = self.tool.next_action(session, root)
            self.assertEqual(close["kind"], "CLOSE_INVESTIGATION_PLAN")
            self.assertEqual(close["event_template"]["artifact"]["status"], "CLOSED")
            self.tool.record_event(session, close["event_template"])
            self.assertEqual(self.tool.next_action(session, root), {"kind": "TRANSITION", "target": "NORMALIZATION"})

            packet = packet_graph_packet()
            packet.update(
                packet_id="packet-initial-reconnaissance",
                task_id="initial-reconnaissance",
                session_id=session["session_id"],
                snapshot_id=session["snapshot_id"],
                subagent_id=session["task_registry"]["initial-reconnaissance"]["assigned_subagent_id"],
                artifact_revision=7,
                permissions=[],
                discovered_surface_ids=["surface-api"],
                discovery_evidence_refs=["evidence-1"],
                roles=[
                    {
                        "role_id": "role-operator",
                        "capabilities": ["function-api"],
                        "evidence_refs": ["evidence-1"],
                    }
                ],
                candidate_functions=[
                    {
                        "function_id": "function-api",
                        "name": "Use the API capability",
                        "domain": "operations",
                        "surface_ids": ["surface-api"],
                        "roles": ["role-operator"],
                        "state": "Reachable",
                        "production_reachability": "REACHABLE",
                        "evidence_refs": ["evidence-1"],
                    }
                ],
            )
            packet_digest = hashlib.sha256(
                json.dumps(packet, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()
            session["task_registry"]["initial-reconnaissance"].update(
                accepted_packet_id=packet["packet_id"],
                accepted_packet_digest=packet_digest,
                accepted_packet_artifact_revision=packet["artifact_revision"],
            )
            (root / "packets" / "initial-reconnaissance.json").write_text(
                json.dumps(packet), encoding="utf-8"
            )
            session["current_phase"] = "NORMALIZATION"
            normalization = self.tool.next_action(session, root)
            self.assertEqual(normalization["kind"], "INITIALIZE_FEATURE_GRAPH_DRAFT", normalization)
            self.assertEqual(normalization["output_path"], "feature-graph.json")
            self.assertNotIn("graph_template", normalization)
            self.assertEqual(set(normalization["graph_draft"]), set(self.tool.GRAPH_REQUIRED_FIELDS))
            self.assertEqual(normalization["graph_draft"]["accepted_packets"], [packet])
            self.assertEqual(
                normalization["graph_draft"]["coverage"]["discovered_surface_ids"],
                packet["discovered_surface_ids"],
            )
            source = normalization["graph_draft"]["coverage"]["discovery_source_refs"][0]
            self.assertEqual(source["source_type"], "ACCEPTED_PACKET")
            self.assertEqual(source["source_id"], packet["packet_id"])
            self.assertEqual(source["digest"], packet_digest)
            self.assertEqual(
                {item["evidence_id"] for item in normalization["graph_draft"]["canonical_evidence"]},
                {
                    item["evidence_id"]
                    for field in ("starting_evidence_refs", "new_evidence_refs")
                    for item in packet[field]
                },
            )
            self.assertEqual(normalization["draft_policy"], "MECHANICAL_STRUCTURE_NOT_PRODUCT_ADJUDICATION")
            self.assertEqual(
                set(normalization["item_templates"]),
                {
                    "role", "surface", "feature", "isolated_evidence",
                    "canonical_evidence", "investigation_item", "human_review_request",
                    "availability_condition", "interaction", "evidence_group",
                    "material_conflict", "input", "dependency",
                    "non_functional_characteristic",
                },
            )
            (root / "feature-graph.json").write_text(
                json.dumps(normalization["graph_draft"]), encoding="utf-8"
            )
            surface_action = self.tool.next_action(session, root)
            self.assertEqual(surface_action["kind"], "NORMALIZE_FEATURE_SURFACE", surface_action)
            self.assertEqual(surface_action["surface_id"], packet["discovered_surface_ids"][0])
            self.assertEqual(
                {item["function_id"] for item in surface_action["candidate_functions"]},
                {
                    item["function_id"]
                    for item in packet["candidate_functions"]
                    if packet["discovered_surface_ids"][0] in item["surface_ids"]
                },
            )
            self.assertEqual(surface_action["graph_path"], "feature-graph.json")
            self.assertIn("one authoritative surface", surface_action["completion_rule"])
            graph = normalization["graph_draft"]
            graph["surfaces"] = [
                {
                    "surface_id": surface_id,
                    "surface_type": "test-surface",
                    "name": surface_id,
                    "terminal_classification": "ISOLATED_EVIDENCE",
                    "terminal_refs": [f"isolated-{index}"],
                }
                for index, surface_id in enumerate(packet["discovered_surface_ids"], 1)
            ]
            (root / "feature-graph.json").write_text(json.dumps(graph), encoding="utf-8")
            self.assertEqual(
                self.tool.next_action(session, root),
                {"kind": "TRANSITION", "target": "EVIDENCE_ADJUDICATION"},
            )

            session2 = minimal_session()
            session2["snapshot_id"] = "snapshot-1"
            session2["focus_lock"]["snapshot_identity"] = "snapshot-1"
            session2["focus_lock"]["snapshot_stable"] = True
            session2["current_phase"] = "DOMAIN_INVESTIGATION"
            session2["task_registry"]["initial-reconnaissance"] = copy.deepcopy(
                session["task_registry"]["initial-reconnaissance"]
            )
            planning2 = self.tool._investigation_plan_action(session2)
            task = dict(planning2["task_item_template"])
            task.update(task_id="domain-orders", business_domain="orders", creation_reason="Trace order outcomes.")
            nonzero = dict(planning2["plan_template"])
            nonzero.update(fanout_decision="DOMAIN_TASKS", rationale="Material domain split.", tasks=[task])
            (root / "investigation-plan.json").write_text(json.dumps(nonzero), encoding="utf-8")
            create = self.tool.next_action(session2, root)
            self.assertEqual(create["kind"], "CREATE_PLANNED_INVESTIGATION_TASK", create)
            self.assertEqual(create["event_template"]["task"]["task_id"], "domain-orders")

    def test_SessionState_evidence_adjudication_validates_and_records_the_graph(self) -> None:
        session = packet_graph_session(status="ACCEPTED")
        session["current_phase"] = "EVIDENCE_ADJUDICATION"
        with tempfile.TemporaryDirectory(prefix="feature-map-adjudication-") as raw:
            root = Path(raw)
            graph_path = root / "feature-graph.json"
            graph_path.write_text("{}\n", encoding="utf-8")
            correction = self.tool.next_action(session, root)
            self.assertEqual(correction["kind"], "CORRECT_FEATURE_GRAPH")
            self.assertEqual(correction["graph_path"], "feature-graph.json")
            self.assertTrue(correction["validation_errors"])

            graph = packet_graph_graph()
            graph_path.write_text(json.dumps(graph), encoding="utf-8")
            accept = self.tool.next_action(session, root)
            self.assertEqual(accept["kind"], "RECORD_VALID_FEATURE_GRAPH")
            self.assertEqual(accept["graph_digest"], self.tool._canonical_digest(graph))
            artifact = accept["artifact_event_template"]["artifact"]
            self.assertEqual(artifact["artifact_type"], "feature_graph")
            self.assertEqual(artifact["status"], "VALID")
            self.tool.record_event(session, accept["artifact_event_template"])
            self.assertEqual(
                self.tool.next_action(session, root),
                {"kind": "TRANSITION", "target": "DEEP_RESEARCH"},
            )

    def test_SessionState_low_confidence_graph_plans_deep_research_before_audit(self) -> None:
        session = packet_graph_session(status="ACCEPTED")
        session["current_phase"] = "EVIDENCE_ADJUDICATION"
        graph = packet_graph_graph()
        feature = graph["current_features"][0]
        feature["state"] = "Uncertain or conflicting"
        feature["confidence"] = "Low"
        feature["chain_coverage"][2]["rating"] = "UNKNOWN"
        with tempfile.TemporaryDirectory(prefix="feature-map-deep-research-") as raw:
            root = Path(raw)
            graph_path = root / "feature-graph.json"
            graph_path.write_text(json.dumps(graph), encoding="utf-8")
            self.assertEqual(self.tool.validate_graph(graph, session), [])
            accept = self.tool.next_action(session, root)
            self.tool.record_event(session, accept["artifact_event_template"])
            session["current_phase"] = "DEEP_RESEARCH"

            planning = self.tool.next_action(session, root)
            self.assertEqual(planning["kind"], "PLAN_DEEP_RESEARCH")
            self.assertEqual(planning["output_path"], "deep-research-plan.json")
            self.assertEqual(
                planning["plan_template"]["requirements"][0]["category"],
                "LOW_CONFIDENCE",
            )
            task = planning["plan_template"]["tasks"][0]
            self.assertEqual(task["task_type"], "low-confidence")
            self.assertEqual(
                task["assigned_investigation_item_ids"],
                ["research-item-research-low-confidence-feature-1"],
            )
            self.assertIn("feature-1", task["creation_reason"])
            (root / "deep-research-plan.json").write_text(
                json.dumps(planning["plan_template"]), encoding="utf-8"
            )
            create = self.tool.next_action(session, root)
            self.assertEqual(create["kind"], "CREATE_DEEP_RESEARCH_TASK")
            self.assertEqual(create["event_template"]["task"]["task_id"], task["task_id"])

    def test_SessionState_conflict_and_high_impact_require_independent_research(self) -> None:
        conflict_graph = packet_graph_graph()
        conflict_feature = conflict_graph["current_features"][0]
        conflict_feature["material_conflicts"] = [
            {
                "conflict_id": "role-access-conflict",
                "comparable_claim": "feature-1.role-access",
                "material": True,
                "evidence_refs": ["evidence-1"],
            }
        ]
        conflict_feature["high_impact_assessment"] = {
            "is_high_impact": True,
            "risk_categories": ["authorization-and-tenant-isolation"],
            "second_investigation_required": False,
            "rationale": "The material conflict already requires two blinded investigations.",
        }
        conflict_requirements = self.tool._deep_research_requirements(conflict_graph)
        conflict = next(item for item in conflict_requirements if item["category"] == "MATERIAL_CONFLICT")
        self.assertEqual(conflict["required_investigation_count"], 2)
        self.assertEqual(len(conflict["task_ids"]), 2)
        self.assertFalse(any(item["category"] == "HIGH_IMPACT" for item in conflict_requirements))

        high_graph = packet_graph_graph()
        high_feature = high_graph["current_features"][0]
        high_feature["material_conflicts"] = []
        high_feature["high_impact_assessment"] = {
            "is_high_impact": True,
            "risk_categories": ["money-or-billing", "irreversible-data-operations"],
            "second_investigation_required": True,
            "rationale": "An incorrect conclusion would affect money and irreversible state.",
        }
        high_requirements = self.tool._deep_research_requirements(high_graph)
        high = next(item for item in high_requirements if item["category"] == "HIGH_IMPACT")
        self.assertEqual(high["required_investigation_count"], 2)
        self.assertEqual(len(high["task_ids"]), 2)
        self.assertEqual(
            high["risk_categories"],
            ["money-or-billing", "irreversible-data-operations"],
        )

    def test_SessionState_deep_research_dispatches_independent_tasks_as_one_wave(self) -> None:
        session = packet_graph_session(status="ACCEPTED")
        session["current_phase"] = "EVIDENCE_ADJUDICATION"
        graph = packet_graph_graph()
        feature = graph["current_features"][0]
        feature["material_conflicts"] = []
        feature["high_impact_assessment"] = {
            "is_high_impact": True,
            "risk_categories": ["money-or-billing"],
            "second_investigation_required": True,
            "rationale": "Independent verification is required for a money-impacting path.",
        }
        with tempfile.TemporaryDirectory(prefix="feature-map-deep-wave-") as raw:
            root = Path(raw)
            (root / "feature-graph.json").write_text(json.dumps(graph), encoding="utf-8")
            accept = self.tool.next_action(session, root)
            self.tool.record_event(session, accept["artifact_event_template"])
            session["current_phase"] = "DEEP_RESEARCH"
            planning = self.tool.next_action(session, root)
            self.assertEqual(len(planning["plan_template"]["tasks"]), 2)
            (root / "deep-research-plan.json").write_text(
                json.dumps(planning["plan_template"]), encoding="utf-8"
            )
            for _ in range(12):
                action = self.tool.next_action(session, root)
                if action["kind"] == "DISPATCH_SUBAGENT_WAVE_AND_SUBMIT":
                    break
                self.assertIn(
                    action["kind"],
                    {"CREATE_DEEP_RESEARCH_TASK", "TRANSITION_TASK"},
                    action,
                )
                self.tool.record_event(session, action["event_template"])
            else:
                self.fail("deep research never reached a bounded dispatch wave")
            self.assertEqual(len(action["wave"]), 2)
            self.assertEqual(
                {item["task"]["task_id"] for item in action["wave"]},
                {task["task_id"] for task in planning["plan_template"]["tasks"]},
            )
            self.assertTrue(all(item["task"]["status"] == "RUNNING" for item in action["wave"]))
            self.assertTrue(all(item["submission_event_template"]["to"] == "SUBMITTED" for item in action["wave"]))
            first, second = action["wave"]
            self.assertEqual(first["task"]["blinded_from_task_ids"], [second["task_id"]])
            self.assertEqual(second["task"]["blinded_from_task_ids"], [first["task_id"]])

    def test_SessionState_blocked_deep_research_becomes_nonblocking_review_and_continues(self) -> None:
        session = packet_graph_session(status="ACCEPTED")
        session["current_phase"] = "DEEP_RESEARCH"
        graph = packet_graph_graph()
        feature = graph["current_features"][0]
        feature["state"] = "Uncertain or conflicting"
        feature["confidence"] = "Low"
        feature["chain_coverage"][2]["rating"] = "UNKNOWN"
        with tempfile.TemporaryDirectory(prefix="feature-map-blocked-research-") as raw:
            root = Path(raw)
            (root / "feature-graph.json").write_text(json.dumps(graph), encoding="utf-8")
            artifact = self.tool._new_artifact_record(
                session,
                artifact_id="feature-graph-valid",
                artifact_type="feature_graph",
                status="VALID",
                artifact_revision=session["artifact_revision"] + 1,
                details={"graph_path": "feature-graph.json", "graph_digest": self.tool._canonical_digest(graph)},
            )
            self.tool.record_event(session, {"kind": "artifact-recorded", "artifact": artifact})
            planning = self.tool.next_action(session, root)
            (root / "deep-research-plan.json").write_text(
                json.dumps(planning["plan_template"]), encoding="utf-8"
            )
            planned = planning["plan_template"]["tasks"][0]
            blocked = copy.deepcopy(planned)
            blocked.update(status="BLOCKED", blocked_reason="SECOND_INVALID_PACKET")
            session["task_registry"][blocked["task_id"]] = blocked

            merge = self.tool.next_action(session, root)
            self.assertEqual(merge["kind"], "MERGE_DEEP_RESEARCH", merge)
            self.assertEqual(merge["accepted_packet_paths"], [])
            item = merge["investigation_item_templates"][0]
            self.assertEqual(item["terminal_classification"], "BLOCKED")
            self.assertEqual(item["owner_task_id"], blocked["task_id"])
            self.assertEqual(item["blocked"]["reason_category"], "UNREADABLE_OR_CORRUPT_CONTENT")
            review = merge["human_review_request_templates"][0]
            self.assertFalse(review["blocking"])
            self.assertEqual(review["affected_claim_ids"], ["feature-1"])
            self.assertIn("does not block", merge["completion_rule"])

            graph["investigation_items"].append(item)
            graph["human_review_requests"].append(review)
            graph["current_features"][0]["coverage_refs"].append(item["item_id"])
            graph["coverage"]["blocked_counts"] = {"UNREADABLE_OR_CORRUPT_CONTENT": 1}
            (root / "feature-graph.json").write_text(json.dumps(graph), encoding="utf-8")
            complete = self.tool.next_action(session, root)
            self.assertEqual(complete["kind"], "RECORD_DEEP_RESEARCH_COMPLETE", complete)
            self.tool.record_event(session, complete["artifact_event_template"])
            self.assertEqual(self.tool.allowed_transition(session, "OMISSION_AUDIT"), [])

    def test_SessionState_reopened_product_model_uses_a_fresh_artifact_identity(self) -> None:
        session = minimal_session()
        session["snapshot_id"] = "snapshot-1"
        session["focus_lock"]["snapshot_identity"] = "snapshot-1"
        session["focus_lock"]["snapshot_stable"] = True
        session["current_phase"] = "PRODUCT_MODEL"
        session["task_registry"]["initial-reconnaissance"] = complete_task(
            task_id="initial-reconnaissance",
            status="ACCEPTED",
            task_type="reconnaissance",
            accepted_packet_id="packet-initial-reconnaissance",
            accepted_packet_digest="a" * 64,
        )

        first = self.tool.next_action(session)
        self.assertEqual(first["kind"], "BUILD_PRODUCT_MODEL")
        self.tool.record_event(session, first["artifact_event_template"])
        session["artifact_registry"]["product-model"]["status"] = "INVALIDATED"

        reopened = self.tool.next_action(session)
        reopened_id = reopened["artifact_event_template"]["artifact"]["artifact_id"]
        self.assertNotEqual(reopened_id, "product-model")
        self.assertNotIn(reopened_id, session["artifact_registry"])
        self.tool.record_event(session, reopened["artifact_event_template"])
        self.assertIn(reopened_id, session["artifact_registry"])

    def test_SessionState_omission_audit_runs_blind_then_comparative_and_records_clear(self) -> None:
        session = packet_graph_session(status="ACCEPTED")
        session["current_phase"] = "OMISSION_AUDIT"
        graph = packet_graph_graph()
        with tempfile.TemporaryDirectory(prefix="feature-map-omission-audit-") as raw:
            root = Path(raw)
            (root / "feature-graph.json").write_text(json.dumps(graph), encoding="utf-8")
            blind = self.tool.next_action(session, root)
            self.assertEqual(blind["kind"], "DISPATCH_BLIND_OMISSION_AUDIT")
            self.assertNotIn("graph_path", blind)
            self.assertEqual(blind["output_path"], "omission-audit-blind.json")
            self.assertEqual(blind["dispatch_contract"]["sequence"][0], "spawn_agent")
            self.assertIn("receiver id", blind["dispatch_contract"]["sequence"][1])
            self.assertNotIn("feature-graph.json", json.dumps(blind["subagent_task"]))
            blind_record = dict(blind["blind_template"])
            blind_record.update(
                candidate_inventory=[],
                evidence_refs=[],
                conclusion="Blind discovery found no additional product candidates.",
            )
            (root / blind["output_path"]).write_text(json.dumps(blind_record), encoding="utf-8")

            comparative = self.tool.next_action(session, root)
            self.assertEqual(comparative["kind"], "DISPATCH_COMPARATIVE_OMISSION_AUDIT")
            self.assertEqual(comparative["graph_path"], "feature-graph.json")
            self.assertEqual(comparative["blind_path"], "omission-audit-blind.json")
            self.assertEqual(comparative["dispatch_contract"]["sequence"][0], "send_message")
            self.assertEqual(
                comparative["subagent_task"]["auditor_subagent_id"],
                blind["auditor_subagent_id"],
            )
            comparison = dict(comparative["comparison_template"])
            comparison.update(outcome="CLEAR", findings=[], coverage_checks={"all": "CLEAR"})
            (root / comparative["output_path"]).write_text(json.dumps(comparison), encoding="utf-8")

            record = self.tool.next_action(session, root)
            self.assertEqual(record["kind"], "RECORD_CLEAR_OMISSION_AUDIT")
            self.assertEqual(record["artifact_event_template"]["artifact"]["outcome"], "CLEAR")
            self.tool.record_event(session, record["artifact_event_template"])
            self.assertEqual(
                self.tool.next_action(session, root),
                {"kind": "TRANSITION", "target": "FINAL_VALIDATION"},
            )

            session2 = packet_graph_session(status="ACCEPTED")
            session2["current_phase"] = "OMISSION_AUDIT"
            comparison["outcome"] = "GAPS_FOUND"
            comparison["findings"] = [
                {"finding_id": "gap-1", "affected_phase": "DEEP_RESEARCH", "summary": "A missed role branch."}
            ]
            (root / comparative["output_path"]).write_text(json.dumps(comparison), encoding="utf-8")
            reopen = self.tool.next_action(session2, root)
            self.assertEqual(reopen["kind"], "INVALIDATE_OMISSION_GAPS")
            self.assertEqual(
                reopen["cause_template"]["affected_phases"],
                ["INITIAL_RECONNAISSANCE", "DEEP_RESEARCH"],
            )
            remediation = reopen["cause_template"]["remediation"]
            self.assertEqual(remediation["finding_ids"], ["gap-1"])
            self.assertEqual(remediation["findings"], comparison["findings"])
            session2["artifact_registry"]["late-graph"] = self.tool._new_artifact_record(
                session2,
                artifact_id="late-graph",
                artifact_type="feature_graph",
                status="VALID",
                artifact_revision=session2["artifact_revision"],
                details={"graph_digest": "a" * 64},
            )
            session2["artifact_registry"]["late-graph"]["producing_phase"] = "DEEP_RESEARCH"
            self.tool.invalidate_dependents(session2, reopen["cause_template"])
            self.assertEqual(session2["current_phase"], "INITIAL_RECONNAISSANCE")
            self.assertEqual(session2["artifact_registry"]["late-graph"]["status"], "INVALIDATED")
            self.assertEqual(session2["artifact_registry"]["inventory-1"]["status"], "VALID")

    def test_SessionState_omission_gaps_create_a_bounded_remediation_task(self) -> None:
        session = minimal_session()
        session["snapshot_id"] = "snapshot-1"
        session["focus_lock"]["snapshot_identity"] = "snapshot-1"
        session["focus_lock"]["snapshot_stable"] = True
        session["current_phase"] = "INITIAL_RECONNAISSANCE"
        session["invalidations"] = [
            {
                "invalidation_id": "invalidation-gap-1",
                "cause": {
                    "kind": "omission-audit-gaps",
                    "decision_ids": [],
                    "task_ids": [],
                    "affected_phases": ["INITIAL_RECONNAISSANCE"],
                    "snapshot_id": "snapshot-1",
                    "remediation": {
                        "remediation_id": "remediation-a1b2c3d4",
                        "comparison_digest": "a" * 64,
                        "blind_digest": "b" * 64,
                        "finding_ids": ["gap-role", "gap-route"],
                        "candidate_ids": ["role-approver", "api-export-v1"],
                        "evidence_paths": ["src/routes/api.ts", "config/roles.json"],
                        "findings": [
                            {
                                "finding_id": "gap-role",
                                "affected_phase": "INITIAL_RECONNAISSANCE",
                                "summary": "A role-specific branch was omitted.",
                            },
                            {
                                "finding_id": "gap-route",
                                "affected_phase": "INITIAL_RECONNAISSANCE",
                                "summary": "A registered route was omitted.",
                            },
                        ],
                    },
                },
                "artifact_ids": ["initial-reconnaissance"],
                "task_ids": [],
                "recorded_at": "2026-08-12T00:00:00Z",
            }
        ]

        action = self.tool.next_action(session)
        self.assertEqual(action["kind"], "CREATE_OMISSION_REMEDIATION_TASK", action)
        task = action["event_template"]["task"]
        self.assertEqual(task["task_type"], "omission-remediation")
        self.assertEqual(task["assigned_investigation_item_ids"], ["gap-role", "gap-route"])
        self.assertEqual(task["primary_scope"], ["config/roles.json", "src/routes/api.ts"])
        self.assertEqual(task["remediation_candidate_ids"], ["api-export-v1", "role-approver"])
        self.assertIn("A role-specific branch was omitted", task["investigation_question"])
        self.assertIn("do not repeat the whole-project reconnaissance", task["creation_reason"])

    def test_SessionState_normalization_requires_semantic_merge_for_a_new_accepted_packet(self) -> None:
        session = packet_graph_session(status="ACCEPTED")
        session["current_phase"] = "NORMALIZATION"
        base_packet = packet_graph_packet()
        base_digest = self.tool._canonical_digest(base_packet)
        session["task_registry"]["task-1"].update(
            task_type="reconnaissance",
            accepted_packet_id=base_packet["packet_id"],
            accepted_packet_digest=base_digest,
            accepted_packet_artifact_revision=base_packet["artifact_revision"],
        )
        remediation_task = complete_task(
            task_id="omission-remediation-a1b2c3d4",
            status="ACCEPTED",
            task_type="omission-remediation",
            assigned_subagent_id="subagent-omission-remediation-a1b2c3d4",
            creation_reason="Resolve only the omission-audit findings.",
            independence_group="omission-remediation-a1b2c3d4",
            blinded_from_task_ids=[],
            assigned_investigation_item_ids=["gap-route"],
            processed_investigation_item_ids=["gap-route"],
            assigned_product_surfaces=[],
            primary_scope=["src/routes/api.ts"],
            authorized_lookup_scope=[],
            prohibited_scope=[".agents/skills/snap-feature-map"],
        )
        remediation_packet = packet_graph_packet()
        remediation_packet.update(
            packet_id="packet-omission-remediation-a1b2c3d4",
            task_id="omission-remediation-a1b2c3d4",
            task_summary=remediation_task["creation_reason"],
            subagent_id=remediation_task["assigned_subagent_id"],
            processed_investigation_items=["gap-route"],
            permissions=[],
            commands_observed=[],
            independence_group=remediation_task["independence_group"],
            blinded_from_task_ids=[],
            primary_scope=["src/routes/api.ts"],
            authorized_lookup_scope=[],
            prohibited_scope=[".agents/skills/snap-feature-map"],
            discovered_surface_ids=["surface-api-v1"],
            discovery_evidence_refs=["evidence-remediation"],
            starting_evidence_refs=[],
            new_evidence_refs=[
                {
                    **minimal_evidence_reference(),
                    "evidence_id": "evidence-remediation",
                    "path": "src/routes/api.ts",
                }
            ],
        )
        remediation_digest = self.tool._canonical_digest(remediation_packet)
        remediation_task.update(
            accepted_packet_id=remediation_packet["packet_id"],
            accepted_packet_digest=remediation_digest,
            accepted_packet_artifact_revision=remediation_packet["artifact_revision"],
        )
        session["task_registry"][remediation_task["task_id"]] = remediation_task
        with tempfile.TemporaryDirectory(prefix="feature-map-remediation-delta-") as raw:
            root = Path(raw)
            (root / "packets").mkdir()
            (root / "packets" / "task-1.json").write_text(json.dumps(base_packet), encoding="utf-8")
            (root / "packets" / f"{remediation_task['task_id']}.json").write_text(
                json.dumps(remediation_packet), encoding="utf-8"
            )
            (root / "feature-graph.json").write_text(
                json.dumps(packet_graph_graph()), encoding="utf-8"
            )

            planning = self.tool._investigation_plan_action(session)
            self.assertEqual(
                [item["task_id"] for item in planning["plan_template"]["source_packets"]],
                ["omission-remediation-a1b2c3d4", "task-1"],
            )
            stale_plan = copy.deepcopy(planning["plan_template"])
            stale_plan.update(
                source_packets=stale_plan["source_packets"][1:],
                fanout_decision="RECONNAISSANCE_ONLY",
                rationale="Stale plan intentionally omits the remediation packet.",
            )
            (root / "investigation-plan.json").write_text(json.dumps(stale_plan), encoding="utf-8")
            loaded, plan_errors = self.tool._load_investigation_plan(session, root)
            self.assertIsNone(loaded)
            self.assertIn("source packet set is stale", " ".join(plan_errors))

            action = self.tool.next_action(session, root)
            self.assertEqual(action["kind"], "NORMALIZE_ACCEPTED_PACKET_DELTA", action)
            self.assertEqual(action["packet_path"], "packets/omission-remediation-a1b2c3d4.json")
            self.assertEqual(action["packet"]["packet_id"], remediation_packet["packet_id"])
            self.assertTrue(action["normalization_rules"]["main_agent_owns_semantics"])
            self.assertIn("existing surfaces", action["completion_rule"])

    def test_SessionState_snapshot_and_inventory_actions_are_executable_and_persistent(self) -> None:
        with tempfile.TemporaryDirectory(prefix="feature-map-final-workflow-") as raw:
            root = Path(raw)
            project = root / "project"
            project.mkdir()
            (project / "app.py").write_text("def feature():\n    return True\n", encoding="utf-8")
            output = root / "feature-map.md"
            session_root = root / "session"
            request = {
                "source_kind": "local",
                "project_source": str(project),
                "analysis_root": str(project),
                "evidence_base": str(project),
                "session_root": str(session_root),
                "output_path": str(output),
                "output_language": "English",
                "requested_ref": None,
            }
            session = self.tool.init_session(request, session_root)
            session["current_phase"] = "SNAPSHOT"
            self.tool.append_checkpoint(session_root, session)
            self.tool.save_session(session_root, session)

            capture = self.tool.next_action(session, session_root)
            self.assertEqual(capture["kind"], "CAPTURE_INITIAL_SNAPSHOT")
            self.assertEqual(capture["snapshot_path"], "snapshot.json")
            snapshot = self.tool.create_snapshot(capture["request_template"])
            session = self.tool.resume_session(session_root, snapshot)
            self.assertEqual(self.tool.load_json(session_root / "snapshot.json"), snapshot)

            record = self.tool.next_action(session, session_root)
            self.assertEqual(record["kind"], "RECORD_INITIAL_SNAPSHOT")
            self.tool.record_event(session, record["artifact_event_template"])
            self.assertEqual(
                self.tool.next_action(session, session_root),
                {"kind": "TRANSITION", "target": "GOVERNANCE"},
            )

            session["current_phase"] = "INVENTORY"
            build = self.tool.next_action(session, session_root)
            self.assertEqual(build["kind"], "BUILD_INVENTORY")
            inventory = self.tool.build_inventory(project, snapshot)
            self.tool.atomic_write_json(session_root / build["output_path"], inventory)
            inventory_record = self.tool.next_action(session, session_root)
            self.assertEqual(inventory_record["kind"], "RECORD_INVENTORY")
            self.tool.record_event(session, inventory_record["artifact_event_template"])
            self.assertEqual(
                self.tool.next_action(session, session_root),
                {"kind": "TRANSITION", "target": "INITIAL_RECONNAISSANCE"},
            )

    def test_SessionState_resume_does_not_promote_a_noncanonical_source_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory(prefix="feature-map-fingerprint-") as raw:
            root = Path(raw)
            session_root = root / "session"
            session = self.tool.init_session(bootstrap_request(root), session_root)
            session["pending_question"] = None
            session["focus_lock"]["input_resolution"] = {
                "output_path": True,
                "requested_ref": True,
                "output_language": True,
            }
            self.tool.append_checkpoint(session_root, session)
            self.tool.save_session(session_root, session)
            resumed = self.tool.resume_session(
                session_root,
                {"schema_version": 1, "snapshot_id": "evaluator-source-fingerprint", "files": []},
            )
            self.assertEqual(resumed["snapshot_id"], "evaluator-source-fingerprint")
            self.assertFalse((session_root / "snapshot.json").exists())

    def test_SessionState_final_validation_and_render_actions_are_executable(self) -> None:
        with tempfile.TemporaryDirectory(prefix="feature-map-render-workflow-") as raw:
            root = Path(raw)
            renderer = RenderLintCleanupContract()
            renderer.setUp()
            snapshot = renderer.snapshot(root)
            session_root = Path(str(snapshot["session_root"]))
            session = packet_graph_session(status="ACCEPTED")
            session["current_phase"] = "FINAL_VALIDATION"
            session["focus_lock"].update(
                {
                    "analysis_root": snapshot["analysis_root"],
                    "session_root": snapshot["session_root"],
                    "output_path": snapshot["output_path"],
                    "snapshot_stable": True,
                }
            )
            graph = packet_graph_graph()
            graph["metadata"]["artifact_revision"] = session["artifact_revision"] + 1
            self.tool.atomic_write_json(session_root / "snapshot.json", snapshot)
            self.tool.atomic_write_json(session_root / "feature-graph.json", graph)

            validate = self.tool.next_action(session, session_root)
            self.assertEqual(validate["kind"], "RECORD_FINAL_VALID_FEATURE_GRAPH")
            self.tool.record_event(session, validate["artifact_event_template"])
            self.assertEqual(
                self.tool.next_action(session, session_root),
                {"kind": "TRANSITION", "target": "RENDER"},
            )

            session["current_phase"] = "RENDER"
            render = self.tool.next_action(session, session_root)
            self.assertEqual(render["kind"], "RENDER_DRAFT")
            draft = session_root / render["draft_path"]
            self.tool.atomic_write_text(draft, self.tool.render_markdown(snapshot, graph))
            lint = self.tool.next_action(session, session_root)
            self.assertEqual(lint["kind"], "LINT_DRAFT")

            linted = self.tool._new_artifact_record(
                session,
                artifact_id="linted-output",
                artifact_type="linted_output",
                status="LINTED",
                artifact_revision=session["artifact_revision"] + 1,
                details={
                    "graph_artifact_revision": graph["metadata"]["artifact_revision"],
                    "markdown_path": str(draft.resolve()),
                    "markdown_digest": self.tool._markdown_bytes_digest(draft.read_bytes()),
                    "output_path": snapshot["output_path"],
                },
            )
            self.tool.record_event(
                session, {"kind": "artifact-recorded", "artifact": linted}
            )
            publish = self.tool.next_action(session, session_root)
            self.assertEqual(publish["kind"], "PUBLISH_MARKDOWN")
            session["artifact_registry"]["linted-output"]["status"] = "PUBLISHED_ATOMIC"
            self.assertEqual(
                self.tool.next_action(session, session_root),
                {"kind": "TRANSITION", "target": "COMPLETE"},
            )

    def test_SessionState_exact_event_allowlist_and_unknown_event_rejected(self) -> None:
        self.assertEqual(set(self.tool.EVENT_KINDS), self.EVENT_KINDS)
        with self.assertRaises(self.tool.ContractError):
            self.tool.record_event(minimal_session(), {"kind": "graph-mutated"})

    def test_SessionState_human_review_artifact_uses_complete_current_phase_lineage(self) -> None:
        session = minimal_session()
        session["current_phase"] = "DEEP_RESEARCH"
        self.tool.record_event(
            session,
            {
                "kind": "human-review-requested",
                "review": {"review_id": "review-1", "question": "Resolve the actor?"},
            },
        )
        artifact = session["artifact_registry"]["review-1"]
        self.assertEqual(
            {field: artifact.get(field) for field in (
                "schema_version",
                "producing_phase",
                "decision_dependencies",
                "task_dependencies",
                "role_dependencies",
                "artifact_revision",
                "revision",
            )},
            {
                "schema_version": 1,
                "producing_phase": "DEEP_RESEARCH",
                "decision_dependencies": [],
                "task_dependencies": [],
                "role_dependencies": [],
                "artifact_revision": 1,
                "revision": 1,
            },
        )

    def test_SessionState_supersession_invalidates_decision_dependents(self) -> None:
        session = minimal_session()
        session["current_phase"] = "FINAL_VALIDATION"
        decision = {
            "decision_id": "decision-scope-1",
            "decision_key": "confirmed_scope",
            "question": "Use all packages?",
            "original_answer": "yes",
            "conclusion": ["all"],
            "focus_field": "confirmed_scope",
            "affected_phases": ["INVENTORY"],
        }
        self.tool.record_event(session, {"kind": "decision-recorded", "decision": decision})
        session["artifact_registry"]["graph-1"] = {
            "artifact_id": "graph-1",
            "artifact_type": "feature_graph",
            "status": "VALID",
            "session_id": session["session_id"],
            "snapshot_id": session["snapshot_id"],
            "schema_version": 1,
            "producing_phase": "FINAL_VALIDATION",
            "artifact_revision": session["artifact_revision"],
            "decision_dependencies": ["decision-scope-1"],
            "task_dependencies": [],
            "role_dependencies": [],
            "revision": 1,
        }
        session["task_registry"]["task-1"] = complete_task(
            status="ACCEPTED", decision_dependencies=["decision-scope-1"]
        )
        self.tool.record_event(
            session,
            {
                "kind": "decision-superseded",
                "supersedes_decision_id": "decision-scope-1",
                "decision": {**decision, "decision_id": "decision-scope-2", "conclusion": ["src"]},
            },
        )
        self.assertEqual(session["current_phase"], "INVENTORY")
        self.assertEqual(session["artifact_registry"]["graph-1"]["status"], "INVALIDATED")
        self.assertEqual(session["task_registry"]["task-1"]["status"], "ACCEPTED")
        self.assertIs(session["task_registry"]["task-1"]["invalidated"], True)
        self.assertIn("graph-1", session["invalidations"][-1]["artifact_ids"])

    def test_SessionState_placeholder_merge_invalidates_roles_features_counts_and_draft(self) -> None:
        session = minimal_session()
        for artifact_id, artifact_type in (
            ("roles-1", "role_matrix"),
            ("features-1", "feature_slices"),
            ("counts-1", "coverage_counts"),
            ("draft-1", "draft"),
        ):
            session["artifact_registry"][artifact_id] = {
                "artifact_id": artifact_id,
                "artifact_type": artifact_type,
                "status": "VALID",
                "session_id": session["session_id"],
                "snapshot_id": session["snapshot_id"],
                "schema_version": 1,
                "producing_phase": "INPUT_CONFIRMATION",
                "artifact_revision": session["artifact_revision"],
                "decision_dependencies": [],
                "task_dependencies": [],
                "role_dependencies": ["role-placeholder-1"],
                "revision": 1,
            }
        affected = self.tool.invalidate_dependents(
            session,
            {
                "kind": "placeholder-role-merged",
                "placeholder_role_id": "role-placeholder-1",
                "resolved_role_id": "role-operator",
                "affected_phases": ["PRODUCT_MODEL"],
            },
        )
        self.assertEqual(set(affected), {"roles-1", "features-1", "counts-1", "draft-1"})
        self.assertTrue(all(item["status"] == "INVALIDATED" for item in session["artifact_registry"].values()))

    def test_SessionState_checkpoint_resume_retains_task_and_permission(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root, session = self._initialized(root)
            session["snapshot_id"] = "snapshot-1"
            self.tool.record_event(
                session,
                {
                    "kind": "task-created",
                    "task": complete_task(session_id=session["session_id"]),
                },
            )
            for status in ("READY", "RUNNING"):
                self.tool.record_event(
                    session,
                    {"kind": "task-transitioned", "task_id": "task-1", "to": status},
                )
            self.tool.record_event(
                session,
                {
                    "kind": "permission-requested",
                    "permission": {
                        "permission_id": "permission-1",
                        "task_id": "task-1",
                        "expected_decision_type": "PERMISSION",
                        "action": "read generated source",
                        "target": "generated/",
                        "purpose": "Inspect generated evidence.",
                        "expected_data": "Generated source text.",
                        "risk": "May expose generated code outside the primary scope.",
                        "requested_permission": "Read only.",
                        "evidence_dependency": "Required to close the generated behavior claim.",
                        "scope": ["generated/"],
                    },
                },
            )
            session["decisions"].append(
                {
                    "decision_id": "decision-permission-1",
                    "decision_key": "permission:permission-1",
                    "question": "Allow the generated source read?",
                    "original_answer": "yes",
                    "conclusion": "APPROVED",
                    "affected_phases": ["DOMAIN_INVESTIGATION"],
                    "decision_dependencies": [],
                    "revision": 1,
                    "valid": True,
                    "confirmed_at": "2026-08-10T00:00:00Z",
                    "supersedes_decision_id": None,
                    "decision_type": "PERMISSION",
                    "task_id": "task-1",
                    "action": "read generated source",
                    "target": "generated/",
                    "scope": ["generated/"],
                    "outcome": "APPROVED",
                }
            )
            self.tool.record_event(
                session,
                {
                    "kind": "permission-resolved",
                    "permission_id": "permission-1",
                    "decision_id": "decision-permission-1",
                    "outcome": "APPROVED",
                    "granted_scope": "generated/",
                },
            )
            self.tool.save_session(session_root, session)
            self.tool.append_checkpoint(session_root, session)
            resumed = self.tool.resume_session(session_root, {"snapshot_id": "snapshot-1"})
            task = resumed["task_registry"]["task-1"]
            self.assertEqual(task["status"], "RUNNING")
            self.assertEqual(task["permissions"]["permission-1"]["outcome"], "APPROVED")
            self.assertEqual(task["permissions"]["permission-1"]["decision_id"], "decision-permission-1")

    def test_SessionState_corrupt_last_checkpoint_falls_back_but_never_across_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root, session = self._initialized(root)
            session["snapshot_id"] = "snapshot-1"
            session["artifact_revision"] = 7
            self.tool.save_session(session_root, session)
            self.tool.append_checkpoint(session_root, session)
            with (session_root / "checkpoint.jsonl").open("a", encoding="utf-8") as handle:
                handle.write('{"truncated":')
            resumed = self.tool.resume_session(session_root, {"snapshot_id": "snapshot-1"})
            self.assertEqual(resumed["artifact_revision"], 7)

            other = {**session, "snapshot_id": "snapshot-2", "artifact_revision": 8}
            self.tool.append_checkpoint(session_root, other)
            with self.assertRaises(self.tool.SnapshotDriftError):
                self.tool.resume_session(session_root, {"snapshot_id": "snapshot-1"})

    def test_SessionState_snapshot_mismatch_and_cross_snapshot_events_are_drift(self) -> None:
        session = minimal_session()
        with self.assertRaises(self.tool.SnapshotDriftError):
            self.tool.record_event(
                session,
                {
                    "kind": "artifact-recorded",
                    "artifact": {
                        "artifact_id": "artifact-foreign",
                        "artifact_type": "inventory",
                        "session_id": "session-1",
                        "snapshot_id": "snapshot-foreign",
                        "artifact_revision": 1,
                        "status": "VALID",
                    },
                },
            )

    def test_SessionState_cli_session_commands_are_canonical_and_persistent(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            request_path = root / "request.json"
            event_path = root / "event.json"
            snapshot_path = root / "snapshot.json"
            cause_path = root / "cause.json"
            request_path.write_text(
                json.dumps(bootstrap_request(root, output_language="English", requested_ref=None)),
                encoding="utf-8",
            )
            event_path.write_text(
                json.dumps(
                    {
                        "kind": "decision-recorded",
                        "decision": {
                            "decision_id": "decision-output-1",
                            "decision_key": "output_path",
                            "question": "Where?",
                            "original_answer": str(root / "feature-map.md"),
                            "conclusion": str(root / "feature-map.md"),
                            "focus_field": "output_path",
                            "affected_phases": ["INPUT_CONFIRMATION"],
                        },
                    }
                ),
                encoding="utf-8",
            )
            snapshot_path.write_text(json.dumps({"snapshot_id": "snapshot-1"}), encoding="utf-8")
            cause_path.write_text(json.dumps({"kind": "manual", "affected_phases": []}), encoding="utf-8")

            commands = (
                ("session-init", "--request", request_path, "--session-root", session_root),
                ("session-status", "--session-root", session_root),
                ("session-next", "--session-root", session_root),
                ("session-record", "--session-root", session_root, "--event", event_path),
                ("session-checkpoint", "--session-root", session_root),
                ("session-transition", "--session-root", session_root, "--to", "SNAPSHOT"),
                ("session-resume", "--session-root", session_root, "--snapshot", snapshot_path),
                ("session-invalidate", "--session-root", session_root, "--cause", cause_path),
            )
            for command in commands:
                completed = subprocess.run(
                    [sys.executable, str(TOOL_PATH), *(str(item) for item in command)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
                self.assertEqual(completed.returncode, 0, (command, completed.stdout, completed.stderr))
                payload = json.loads(completed.stdout)
                self.assertIsInstance(payload, dict)
                self.assertEqual(payload["status"], "PASS")
                self.assertEqual(completed.stdout.count("\n"), 1)


class SessionHardeningRound1Contract(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = load_tool()

    @staticmethod
    def _copy(payload: object) -> object:
        return json.loads(json.dumps(payload))

    def _ready_session(self) -> dict[str, object]:
        session = minimal_session()
        session["focus_lock"] = {
            "project_source": "project",
            "source_kind": "local",
            "analysis_root": "project",
            "session_root": "session",
            "output_path": "feature-map.md",
            "requested_ref": None,
            "output_language": "English",
            "snapshot_stable": True,
            "input_resolution": {
                "output_path": True,
                "requested_ref": True,
                "output_language": True,
            },
        }
        return session

    def test_SessionHardening_artifact_recording_rejects_missing_invalid_or_mismatched_lineage(self) -> None:
        session = self._ready_session()
        session["current_phase"] = "INITIAL_RECONNAISSANCE"
        artifact = {
            "artifact_id": "recon-1",
            "artifact_type": "reconnaissance",
            "status": "ACCEPTED",
            "session_id": session["session_id"],
            "snapshot_id": session["snapshot_id"],
            "schema_version": 1,
            "producing_phase": "INITIAL_RECONNAISSANCE",
            "decision_dependencies": [],
            "task_dependencies": [],
            "role_dependencies": [],
            "artifact_revision": session["artifact_revision"] + 1,
            "revision": 1,
        }
        cases = {
            "missing schema_version": ("schema_version", None, True),
            "boolean schema_version": ("schema_version", True, False),
            "unsupported schema_version": ("schema_version", 2, False),
            "missing producing_phase": ("producing_phase", None, True),
            "unknown producing_phase": ("producing_phase", "RESEARCH", False),
            "mismatched producing_phase": ("producing_phase", "PRODUCT_MODEL", False),
            "missing decision dependencies": ("decision_dependencies", None, True),
            "missing task dependencies": ("task_dependencies", None, True),
            "missing role dependencies": ("role_dependencies", None, True),
            "missing revision": ("revision", None, True),
        }
        for label, (field, value, remove) in cases.items():
            with self.subTest(label=label):
                candidate = copy.deepcopy(artifact)
                if remove:
                    del candidate[field]
                else:
                    candidate[field] = value
                candidate_session = copy.deepcopy(session)
                before = copy.deepcopy(candidate_session)
                with self.assertRaises(self.tool.ContractError):
                    self.tool.record_event(
                        candidate_session,
                        {"kind": "artifact-recorded", "artifact": candidate},
                    )
                self.assertEqual(candidate_session, before)

        self.tool.record_event(
            session, {"kind": "artifact-recorded", "artifact": artifact}
        )
        recorded = session["artifact_registry"]["recon-1"]
        self.assertTrue(all(recorded[field] == value for field, value in artifact.items()))
        self.assertIsInstance(recorded["recorded_at"], str)

    def test_SessionHardening_artifact_ids_and_missing_fields_cannot_unlock_any_gate(self) -> None:
        cases = (
            ("INITIAL_RECONNAISSANCE", "PRODUCT_MODEL", "reconnaissance", {"status": "ACCEPTED"}),
            ("DOMAIN_INVESTIGATION", "NORMALIZATION", "investigation_plan", {"status": "CLOSED"}),
            ("OMISSION_AUDIT", "FINAL_VALIDATION", "omission_audit", {"outcome": "CLEAR"}),
            ("FINAL_VALIDATION", "RENDER", "feature_graph", {"status": "VALID"}),
            ("RENDER", "COMPLETE", "linted_output", {"status": "PUBLISHED_ATOMIC"}),
        )
        for current, target, artifact_type, required in cases:
            with self.subTest(target=target):
                session = self._ready_session()
                session["current_phase"] = current
                session["artifact_registry"] = {
                    artifact_type: {
                        "artifact_id": artifact_type,
                        "artifact_type": "forged-draft",
                        **required,
                    }
                }
                self.assertTrue(self.tool.allowed_transition(session, target))
                session["artifact_registry"] = {
                    "real-id": {
                        "artifact_id": "real-id",
                        "artifact_type": artifact_type,
                    }
                }
                self.assertTrue(self.tool.allowed_transition(session, target))
                session["artifact_registry"]["real-id"].update(required)
                session["artifact_registry"]["real-id"].update(
                    {
                        "session_id": session["session_id"],
                        "snapshot_id": session["snapshot_id"],
                        "status": required.get("status", "VALID"),
                        "schema_version": 1,
                        "producing_phase": current,
                        "artifact_revision": session["artifact_revision"],
                        "decision_dependencies": [],
                        "task_dependencies": [],
                        "role_dependencies": [],
                        "revision": 1,
                    }
                )
                self.assertEqual(self.tool.allowed_transition(session, target), [])

    def test_SessionHardening_minimal_local_bootstrap_normalizes_outside_project(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            project.mkdir()
            marker = project / "keep.txt"
            marker.write_text("unchanged\n", encoding="utf-8")
            request = {"source_kind": "local", "project_source": str(project)}
            session_root = root / "session"
            session = self.tool.init_session(request, session_root)
            self.assertEqual(session["focus_lock"]["analysis_root"], str(project.resolve()))
            self.assertEqual(session["focus_lock"]["evidence_base"], str(project.resolve()))
            self.assertEqual(list(project.iterdir()), [marker])
            self.assertEqual(
                {path.name for path in session_root.iterdir()},
                {"session.json", "checkpoint.jsonl", ".feature-map-session-owner.json"},
            )

            with self.assertRaises(self.tool.ContractError):
                self.tool.init_session(request, project / ".feature-map-session")
            self.assertFalse((project / ".feature-map-session").exists())

            other = root / "other"
            other.mkdir()
            with self.assertRaises(self.tool.ContractError):
                self.tool.init_session(
                    {**request, "analysis_root": str(other)}, root / "session-other"
                )
            self.assertFalse((root / "session-other").exists())

    def test_SessionHardening_invalid_decisions_are_transactional_and_pending_bound(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session = self.tool.init_session(
                bootstrap_request(root, output_language="English", requested_ref=None),
                root / "session",
            )
            base = {
                "decision_id": "decision-output-1",
                "decision_key": "output_path",
                "question": "Where?",
                "original_answer": str(root / "feature-map.md"),
                "conclusion": str(root / "feature-map.md"),
                "focus_field": "output_path",
                "affected_phases": ["INPUT_CONFIRMATION"],
                "decision_dependencies": [],
            }
            invalid = (
                {key: value for key, value in base.items() if key != "focus_field"},
                {**base, "decision_id": "bad-key", "decision_key": "output_language"},
                {**base, "decision_id": "bad-focus", "focus_field": "output_language"},
                {**base, "decision_id": "bad-revision", "revision": "two"},
                {**base, "decision_id": "bad-dependencies", "decision_dependencies": {}},
                {**base, "decision_id": "bad-value", "conclusion": ["not", "a", "path"]},
            )
            for decision in invalid:
                with self.subTest(decision=decision["decision_id"]):
                    before = self._copy(session)
                    with self.assertRaises(self.tool.ContractError):
                        self.tool.record_event(
                            session, {"kind": "decision-recorded", "decision": decision}
                        )
                    self.assertEqual(session, before)

            self.tool.record_event(
                session, {"kind": "decision-recorded", "decision": base}
            )
            self.assertIsNone(session["pending_question"])
            self.assertTrue(session["focus_lock"]["input_resolution"]["output_path"])
            session["focus_lock"]["input_resolution"]["output_path"] = False
            self.assertNotEqual(self.tool.next_action(session).get("decision_key"), "output_path")
            session["pending_question"] = {
                "question_id": "stale-output",
                "decision_key": "output_path",
                "prompt": "Where?",
            }
            self.assertNotEqual(self.tool.next_action(session).get("kind"), "ANSWER_QUESTION")
            self.assertTrue(self.tool.validate_session(session))

    def test_SessionHardening_decisions_cannot_rewrite_trusted_session_addresses(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session = self.tool.init_session(
                bootstrap_request(
                    root,
                    output_path=str(root / "feature-map.md"),
                    output_language="English",
                    requested_ref=None,
                ),
                root / "session",
            )
            replacements = {
                "project_source": str(root / "other-project"),
                "analysis_root": str(root / "other-project"),
                "session_root": str(root / "project" / "forged-session"),
                "evidence_base": str(root / "other-project"),
                "output_path": str(root / "changed-feature-map.md"),
                "requested_ref": "other-ref",
            }
            for field, conclusion in replacements.items():
                with self.subTest(field=field):
                    candidate = self._copy(session)
                    before = self._copy(candidate)
                    with self.assertRaises(self.tool.ContractError):
                        self.tool.record_event(
                            candidate,
                            {
                                "kind": "decision-recorded",
                                "decision": {
                                    "decision_id": f"decision-{field}",
                                    "decision_key": field,
                                    "question": f"Change {field}?",
                                    "original_answer": candidate["focus_lock"].get(field),
                                    "conclusion": conclusion,
                                    "focus_field": field,
                                    "affected_phases": ["INPUT_CONFIRMATION"],
                                    "decision_dependencies": [],
                                },
                            },
                        )
                    self.assertEqual(candidate, before)

    def test_SessionHardening_artifact_gate_requires_current_session_snapshot_revision(self) -> None:
        session = self._ready_session()
        session["current_phase"] = "INITIAL_RECONNAISSANCE"
        base = {
            "artifact_id": "recon-current",
            "artifact_type": "reconnaissance",
            "status": "ACCEPTED",
            "session_id": session["session_id"],
            "snapshot_id": session["snapshot_id"],
            "schema_version": 1,
            "artifact_revision": session["artifact_revision"] + 1,
            "producing_phase": "INITIAL_RECONNAISSANCE",
            "decision_dependencies": [],
            "task_dependencies": [],
            "role_dependencies": [],
            "revision": 1,
        }
        for field, value in (
            ("session_id", "session-foreign"),
            ("snapshot_id", "snapshot-foreign"),
            ("artifact_revision", session["artifact_revision"]),
        ):
            candidate = self._copy(session)
            before = self._copy(candidate)
            with self.assertRaises((self.tool.ContractError, self.tool.SnapshotDriftError)):
                self.tool.record_event(
                    candidate,
                    {"kind": "artifact-recorded", "artifact": {**base, field: value}},
                )
            self.assertEqual(candidate, before)
        missing = dict(base)
        del missing["artifact_revision"]
        with self.assertRaises(self.tool.ContractError):
            self.tool.record_event(
                self._copy(session), {"kind": "artifact-recorded", "artifact": missing}
            )

        self.tool.record_event(session, {"kind": "artifact-recorded", "artifact": base})
        self.assertEqual(self.tool.allowed_transition(session, "PRODUCT_MODEL"), [])
        self.tool.record_event(
            session,
            {
                "kind": "failure-recorded",
                "failure": {"failure_id": "later-event", "phase": "INITIAL_RECONNAISSANCE"},
            },
        )
        self.assertTrue(self.tool.allowed_transition(session, "PRODUCT_MODEL"))

    def test_SessionHardening_artifact_rejection_never_partially_binds_snapshot(self) -> None:
        session = minimal_session()
        session["snapshot_id"] = None
        session["artifact_registry"] = {
            "snapshot-artifact": {
                "artifact_id": "snapshot-artifact",
                "artifact_type": "draft",
                "status": "VALID",
                "session_id": session["session_id"],
                "snapshot_id": None,
                "artifact_revision": 0,
                "decision_dependencies": [],
                "task_dependencies": [],
                "role_dependencies": [],
            }
        }
        events = (
            {
                "kind": "artifact-recorded",
                "artifact": {
                    "artifact_id": "invalid-dependencies",
                    "artifact_type": "inventory",
                    "status": "VALID",
                    "snapshot_id": None,
                    "decision_dependencies": {},
                },
            },
            {
                "kind": "artifact-recorded",
                "artifact": {
                    "artifact_id": "snapshot-artifact",
                    "artifact_type": "snapshot",
                    "status": "VALID",
                    "snapshot_id": "snapshot-new",
                    "decision_dependencies": [],
                    "task_dependencies": [],
                    "role_dependencies": [],
                },
            },
        )
        for event in events:
            before = self._copy(session)
            with self.assertRaises(self.tool.ContractError):
                self.tool.record_event(session, event)
            self.assertEqual(session, before)

    def test_SessionHardening_nested_runtime_and_schema_contracts_fail_closed(self) -> None:
        invalid_sessions = (
            {**minimal_session(), "pending_question": {"question_id": "q", "decision_key": "x"}},
            {**minimal_session(), "decisions": [{"decision_id": "d", "decision_key": "x", "revision": "1"}]},
            {**minimal_session(), "task_registry": {"t": {"task_id": "t", "permissions": []}}},
            {**minimal_session(), "artifact_registry": {"a": {"artifact_id": "a", "decision_dependencies": {}}}},
            {**minimal_session(), "invalidations": [{"cause": []}]},
        )
        for payload in invalid_sessions:
            self.assertTrue(self.tool.validate_session(payload), payload)

        schema = json.loads(SESSION_SCHEMA_PATH.read_text(encoding="utf-8"))
        self.assertTrue(
            {"decision", "pending_question", "task", "permission", "artifact", "invalidation"}
            .issubset(schema.get("$defs", {}))
        )
        self.assertEqual(schema["properties"]["decisions"]["items"]["$ref"], "#/$defs/decision")
        self.assertEqual(
            schema["properties"]["pending_question"]["anyOf"][1]["$ref"],
            "#/$defs/pending_question",
        )

    def test_SessionHardening_all_event_and_cause_nesting_is_canonical_exit_two(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            self.tool.init_session(
                bootstrap_request(
                    root,
                    output_path=str(root / "feature-map.md"),
                    output_language="English",
                    requested_ref=None,
                ),
                session_root,
            )
            malformed_events = {
                "question-opened": {"question": []},
                "decision-recorded": {"decision": []},
                "decision-superseded": {"decision": [], "supersedes_decision_id": []},
                "permission-requested": {"permission": []},
                "permission-resolved": {"permission_id": [], "outcome": []},
                "artifact-recorded": {"artifact": []},
                "task-created": {"task": []},
                "task-transitioned": {"task_id": [], "to": []},
                "failure-recorded": {"failure": []},
                "degradation-approved": {"degradation": []},
                "human-review-requested": {"review": []},
                "human-review-recorded": {"review_id": [], "result": []},
            }
            for index, (kind, body) in enumerate(malformed_events.items()):
                event_path = root / f"event-{index}.json"
                event_path.write_text(json.dumps({"kind": kind, **body}), encoding="utf-8")
                completed = subprocess.run(
                    [
                        sys.executable,
                        str(TOOL_PATH),
                        "session-record",
                        "--session-root",
                        str(session_root),
                        "--event",
                        str(event_path),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
                self.assertEqual(completed.returncode, 2, (kind, completed.stdout, completed.stderr))
                self.assertEqual(json.loads(completed.stdout)["status"], "INVALID_INPUT")
                self.assertEqual(len(completed.stdout.splitlines()), 1)
                self.assertNotIn("Traceback", completed.stderr)

            cause_path = root / "cause.json"
            cause_path.write_text(
                json.dumps(
                    {
                        "kind": "decision-superseded",
                        "decision_ids": [{}],
                        "task_ids": {},
                        "affected_phases": "INVENTORY",
                    }
                ),
                encoding="utf-8",
            )
            completed = subprocess.run(
                [
                    sys.executable,
                    str(TOOL_PATH),
                    "session-invalidate",
                    "--session-root",
                    str(session_root),
                    "--cause",
                    str(cause_path),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(completed.returncode, 2, (completed.stdout, completed.stderr))
            self.assertEqual(json.loads(completed.stdout)["status"], "INVALID_INPUT")
            self.assertNotIn("Traceback", completed.stderr)

    def test_SessionHardening_checkpoint_envelope_binds_every_identity_field(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            session = self.tool.init_session(
                bootstrap_request(
                    root,
                    output_path=str(root / "feature-map.md"),
                    output_language="English",
                    requested_ref=None,
                ),
                session_root,
            )
            session["snapshot_id"] = "snapshot-1"
            self.tool.save_session(session_root, session)
            self.tool.append_checkpoint(session_root, session)
            lines = (session_root / "checkpoint.jsonl").read_text(encoding="utf-8").splitlines()
            envelope = json.loads(lines[-1])
            self.assertEqual(
                set(envelope),
                {
                    "schema_version",
                    "protocol_version",
                    "session_id",
                    "snapshot_id",
                    "artifact_revision",
                    "session",
                    "digest",
                },
            )
            for field in (
                "schema_version",
                "protocol_version",
                "session_id",
                "snapshot_id",
                "artifact_revision",
            ):
                self.assertEqual(envelope[field], envelope["session"][field])

            corrupt = dict(envelope)
            corrupt["snapshot_id"] = "snapshot-corrupt-tail"
            with (session_root / "checkpoint.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(corrupt) + "\n")
            resumed = self.tool.resume_session(session_root, {"snapshot_id": "snapshot-1"})
            self.assertEqual(resumed["snapshot_id"], "snapshot-1")

            malformed_envelope = dict(envelope)
            malformed_envelope["snapshot_id"] = "snapshot-structural-tail"
            malformed_envelope["unexpected"] = True
            with (session_root / "checkpoint.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(malformed_envelope) + "\n")
            resumed = self.tool.resume_session(session_root, {"snapshot_id": "snapshot-1"})
            self.assertEqual(resumed["snapshot_id"], "snapshot-1")

            foreign = dict(envelope)
            foreign["snapshot_id"] = "snapshot-foreign"
            unsigned = {key: value for key, value in foreign.items() if key != "digest"}
            foreign["digest"] = hashlib.sha256(
                json.dumps(
                    unsigned,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            with (session_root / "checkpoint.jsonl").open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(foreign) + "\n")
            with self.assertRaises(self.tool.SnapshotDriftError):
                self.tool.resume_session(session_root, {"snapshot_id": "snapshot-1"})

    def test_SessionHardening_foreign_checkpoint_cli_is_exit_four_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            session = self.tool.init_session(
                bootstrap_request(
                    root,
                    output_path=str(root / "feature-map.md"),
                    output_language="English",
                    requested_ref=None,
                ),
                session_root,
            )
            session["snapshot_id"] = "snapshot-1"
            self.tool.save_session(session_root, session)
            self.tool.append_checkpoint(session_root, session)
            journal = session_root / "checkpoint.jsonl"
            envelope = json.loads(journal.read_text(encoding="utf-8").splitlines()[-1])
            envelope["snapshot_id"] = "snapshot-foreign"
            unsigned = {key: value for key, value in envelope.items() if key != "digest"}
            envelope["digest"] = hashlib.sha256(
                json.dumps(
                    unsigned,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            with journal.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(envelope) + "\n")
            snapshot_path = root / "snapshot.json"
            snapshot_path.write_text(json.dumps({"snapshot_id": "snapshot-1"}), encoding="utf-8")
            completed = subprocess.run(
                [
                    sys.executable,
                    str(TOOL_PATH),
                    "session-resume",
                    "--session-root",
                    str(session_root),
                    "--snapshot",
                    str(snapshot_path),
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(completed.returncode, 4, (completed.stdout, completed.stderr))
            self.assertEqual(json.loads(completed.stdout)["status"], "SNAPSHOT_DRIFT")
            self.assertNotIn("Traceback", completed.stderr)

    def test_SessionHardening_twenty_four_processes_do_not_lose_updates(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            session = self.tool.init_session(
                bootstrap_request(
                    root,
                    output_path=str(root / "feature-map.md"),
                    output_language="English",
                    requested_ref=None,
                ),
                session_root,
            )
            initial_revision = session["artifact_revision"]
            event_paths = []
            for index in range(24):
                path = root / f"failure-{index}.json"
                path.write_text(
                    json.dumps(
                        {
                            "kind": "failure-recorded",
                            "failure": {
                                "failure_id": f"failure-{index}",
                                "phase": "INPUT_CONFIRMATION",
                            },
                        }
                    ),
                    encoding="utf-8",
                )
                event_paths.append(path)

            def invoke(path: Path) -> subprocess.CompletedProcess[str]:
                return subprocess.run(
                    [
                        sys.executable,
                        str(TOOL_PATH),
                        "session-record",
                        "--session-root",
                        str(session_root),
                        "--event",
                        str(path),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )

            with ThreadPoolExecutor(max_workers=24) as executor:
                completed = list(executor.map(invoke, event_paths))
            self.assertTrue(
                all(result.returncode == 0 for result in completed),
                [(result.returncode, result.stdout, result.stderr) for result in completed],
            )
            final = self.tool.load_session(session_root)
            self.assertEqual(len(final["failure_registry"]), 24)
            self.assertEqual(final["artifact_revision"], initial_revision + 24)


class SessionContractAlignmentRound2Contract(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = load_tool()
        self.schema = json.loads(SESSION_SCHEMA_PATH.read_text(encoding="utf-8"))

    @staticmethod
    def _task(**overrides: object) -> dict[str, object]:
        task: dict[str, object] = {
            "task_id": "task-1",
            "status": "PLANNED",
            "decision_dependencies": [],
            "permissions": {},
        }
        task.update(overrides)
        return task

    def test_SessionContractAlignment_task_permissions_is_required_by_runtime_and_schema(self) -> None:
        task = self._task()
        task.pop("permissions")
        session = minimal_session()
        session["task_registry"] = {"task-1": task}

        self.assertTrue(self.tool.validate_session(session))
        self.assertIn("permissions", self.schema["$defs"]["task"]["required"])

    def test_SessionContractAlignment_permission_decision_id_is_string_in_runtime_and_schema(self) -> None:
        session = minimal_session()
        session["task_registry"] = {
            "task-1": self._task(
                permissions={
                    "permission-1": {
                        "permission_id": "permission-1",
                        "task_id": "task-1",
                        "status": "RESOLVED",
                        "decision_id": 7,
                    }
                }
            )
        }

        self.assertTrue(self.tool.validate_session(session))
        self.assertEqual(
            self.schema["$defs"]["permission"]["properties"]["decision_id"]["type"],
            "string",
        )

    def test_SessionContractAlignment_affected_phases_uses_runtime_phase_domain_in_schema(self) -> None:
        session = minimal_session()
        session["decisions"] = [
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
                "confirmed_at": "2026-08-10T00:00:00Z",
                "supersedes_decision_id": None,
            }
        ]

        self.assertTrue(self.tool.validate_session(session))
        self.assertEqual(
            self.schema["$defs"]["decision"]["properties"]["affected_phases"]["items"]["enum"],
            list(self.tool.PHASES),
        )


class AddressSnapshotInventoryContract(unittest.TestCase):
    maxDiff = None

    def local_request(
        self,
        project: Path,
        session: Path,
        output_target: Path,
    ) -> dict[str, object]:
        return {
            "source_kind": "local",
            "project_source": str(project),
            "requested_ref": None,
            "analysis_root": str(project),
            "session_root": str(session),
            "output_target": str(output_target),
            "evidence_base": str(project),
            "capabilities": {
                "multi_agent": {"available": True, "evidence": "test inventory"},
                "live_eval": {"available": False, "evidence": "not requested"},
            },
            "remote_access_check": None,
        }

    def test_AddressSnapshotInventory_local_addresses_keep_five_fields_and_local_time(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            project.mkdir()
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            local_now = datetime(2026, 8, 10, 12, 34).astimezone()
            with mock.patch.object(tool, "_local_now", return_value=local_now, create=True):
                normalized = tool.normalize_addresses(
                    self.local_request(project, session, output)
                )
            self.assertEqual(
                {field: normalized[field] for field in (
                    "project_source",
                    "analysis_root",
                    "session_root",
                    "output_path",
                    "evidence_base",
                )},
                {
                    "project_source": str(project.resolve()),
                    "analysis_root": str(project.resolve()),
                    "session_root": str(session.resolve()),
                    "output_path": str((output / "feature-map-20260810-1234.md").resolve()),
                    "evidence_base": str(project.resolve()),
                },
            )

    def test_AddressSnapshotInventory_generated_collisions_and_named_file_rules(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            project.mkdir()
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            local_now = datetime(2026, 8, 10, 12, 0).astimezone()
            (output / "feature-map-20260810-1200.md").write_text("old\n", encoding="utf-8")
            (output / "feature-map-20260810-1200-02.md").write_text("old\n", encoding="utf-8")
            with mock.patch.object(tool, "_local_now", return_value=local_now, create=True):
                normalized = tool.normalize_addresses(
                    self.local_request(project, session, output)
                )
            self.assertEqual(Path(normalized["output_path"]).name, "feature-map-20260810-1200-03.md")

            pre_normalized = {
                **self.local_request(project, session, output),
                "output_path": str(output / "feature-map-20260810-1200.md"),
            }
            self.assertEqual(
                Path(tool.normalize_addresses(pre_normalized)["output_path"]).name,
                "feature-map-20260810-1200-03.md",
            )

            named = output / "chosen.md"
            request = self.local_request(project, session, named)
            self.assertEqual(Path(tool.normalize_addresses(request)["output_path"]), named.resolve())
            named.write_text("keep\n", encoding="utf-8")
            with self.assertRaisesRegex(tool.ContractError, "already exists"):
                tool.normalize_addresses(request)

    def test_AddressSnapshotInventory_rejects_overlap_and_invalid_output_target(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            project.mkdir()
            session = root / "session"
            session.mkdir()
            for target in (session, session / "map.md"):
                with self.subTest(target=target):
                    with self.assertRaisesRegex(tool.ContractError, "session_root"):
                        tool.normalize_addresses(self.local_request(project, session, target))

            remote_root = root / "remote-clone"
            remote_root.mkdir()
            git_request = {
                **self.local_request(remote_root, session, remote_root),
                "source_kind": "git",
                "project_source": "https://example.invalid/org/repo.git",
                "temporary_analysis_root": True,
            }
            with self.assertRaisesRegex(tool.ContractError, "temporary remote analysis_root"):
                tool.normalize_addresses(git_request)

            missing_parent = root / "missing" / "named.md"
            with self.assertRaisesRegex(tool.ContractError, "output parent"):
                tool.normalize_addresses(self.local_request(project, session, missing_parent))

    def test_AddressSnapshotInventory_git_redaction_and_credential_rejection(self) -> None:
        tool = load_tool()
        self.assertEqual(
            tool.redact_git_source("https://user:secret@example.invalid/org/repo.git?token=x#frag"),
            "https://example.invalid/org/repo.git",
        )
        self.assertEqual(
            tool.redact_git_source("ssh://git@example.invalid/org/repo.git#main"),
            "ssh://git@example.invalid/org/repo.git",
        )
        self.assertEqual(
            tool.redact_git_source("git@example.invalid:org/repo.git"),
            "git@example.invalid:org/repo.git",
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            clone = root / "clone"
            clone.mkdir()
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            request = {
                **self.local_request(clone, session, output),
                "source_kind": "git",
                "project_source": "https://user:secret@example.invalid/org/repo.git",
                "temporary_analysis_root": True,
            }
            with self.assertRaisesRegex(tool.ContractError, "credential"):
                tool.normalize_addresses(request)

    def test_AddressSnapshotInventory_git_command_allowlist(self) -> None:
        tool = load_tool()
        cases = {
            ("git", "ls-remote", "https://example.invalid/repo.git"): "remote-read",
            ("git", "clone", "--no-checkout", "https://example.invalid/repo.git", "dest"): "remote-read",
            ("git", "clone", "-c", "credential.helper=!print-secret", "https://example.invalid/repo.git"): "forbidden",
            ("git", "clone", "https://user:secret@example.invalid/repo.git"): "forbidden",
            ("git", "fetch", "origin", "main"): "forbidden",
            ("git", "status", "--porcelain=v1"): "local-read",
            ("git", "rev-parse", "HEAD"): "local-read",
            ("git", "checkout", "--detach", "abc123"): "forbidden",
            ("git", "diff", "--output=stolen", "HEAD"): "forbidden",
            ("git", "diff", "--ext-diff", "HEAD"): "forbidden",
            ("git", "diff", "--textconv", "HEAD"): "forbidden",
            ("git", "cat-file", "--filters", "HEAD:file"): "forbidden",
            ("git", "push", "origin", "main"): "forbidden",
            ("git", "branch", "-D", "main"): "forbidden",
            ("git", "tag", "-d", "v1"): "forbidden",
            ("git", "config", "--get", "credential.helper"): "forbidden",
            ("git", "credential", "fill"): "forbidden",
            ("sh", "-c", "git status"): "forbidden",
        }
        for argv, expected in cases.items():
            with self.subTest(argv=argv):
                self.assertEqual(tool.classify_git_command(argv), expected)

    def test_AddressSnapshotInventory_manifest_tracks_ties_hashes_drift_and_exclusions(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "src").mkdir()
            first = root / "src" / "a.py"
            second = root / "src" / "b.py"
            first.write_text("a = 1\n", encoding="utf-8")
            second.write_text("b = 2\n", encoding="utf-8")
            old_map = root / "feature-map-20260810-1200.md"
            old_map.write_text("ignore me\n", encoding="utf-8")
            agent_skill = root / ".agents" / "skills" / "feature-map" / "SKILL.md"
            agent_skill.parent.mkdir(parents=True)
            agent_skill.write_text("coordinator configuration\n", encoding="utf-8")
            exact_ns = 1_786_352_400_123_456_700
            os.utime(first, ns=(exact_ns, exact_ns))
            os.utime(second, ns=(exact_ns, exact_ns))
            os.utime(old_map, ns=(exact_ns + 100, exact_ns + 100))
            before = tool.scan_manifest(root, [])
            self.assertEqual(before["newest_paths"], ["src/a.py", "src/b.py"])
            self.assertEqual({entry["path"] for entry in before["entries"]}, {"src/a.py", "src/b.py"})
            self.assertTrue(all(len(entry["content_sha256"]) == 64 for entry in before["entries"]))
            self.assertRegex(before["newest_mtime"], r"^20\d\d-.*[+-]\d\d:\d\d$")
            self.assertEqual(len(before["digest"]), 64)

            first.write_text("a = 10\n", encoding="utf-8")
            os.utime(first, ns=(exact_ns, exact_ns))
            after = tool.scan_manifest(root, [])
            self.assertNotEqual(before["digest"], after["digest"])

    def test_AddressSnapshotInventory_escaped_links_never_enter_manifest(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            parent = Path(temp_dir)
            root = parent / "project"
            root.mkdir()
            outside = parent / "secret.txt"
            outside.write_text("secret\n", encoding="utf-8")
            link = root / "escape.txt"
            try:
                link.symlink_to(outside)
            except OSError:
                link.write_text("placeholder\n", encoding="utf-8")
                real_resolve = tool.Path.resolve
                real_is_symlink = tool.Path.is_symlink

                def deterministic_resolve(path: Path, *args: object, **kwargs: object) -> Path:
                    if path == link:
                        return outside.resolve()
                    return real_resolve(path, *args, **kwargs)

                def deterministic_is_symlink(path: Path) -> bool:
                    if path == link:
                        return True
                    return real_is_symlink(path)

                with mock.patch.object(tool.Path, "resolve", deterministic_resolve), mock.patch.object(
                    tool.Path, "is_symlink", deterministic_is_symlink
                ):
                    manifest = tool.scan_manifest(root, [])
            else:
                manifest = tool.scan_manifest(root, [])
            self.assertNotIn("escape.txt", {entry["path"] for entry in manifest["entries"]})

    def test_AddressSnapshotInventory_git_clean_dirty_branch_tag_and_detached_commit(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repository = root / "repo"
            commit = create_git_repository(repository)
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            request = self.local_request(repository, session, output)
            snapshot = tool.create_snapshot(request)
            self.assertEqual(snapshot["kind"], "git")
            self.assertEqual(snapshot["commit_id"], commit)
            self.assertEqual(snapshot["resolved_ref"], {"type": "branch", "name": "main"})
            self.assertFalse(snapshot["dirty"])
            self.assertTrue(snapshot["uncommitted_files_included"])

            run_git(repository, "tag", "v1")
            run_git(repository, "checkout", "--detach", "v1")
            tagged = tool.create_snapshot({**request, "requested_ref": "v1"})
            self.assertEqual(tagged["resolved_ref"], {"type": "tag", "name": "v1"})
            (repository / "app.py").write_text("print('dirty')\n", encoding="utf-8")
            dirty = tool.create_snapshot({**request, "requested_ref": commit})
            self.assertEqual(dirty["resolved_ref"], {"type": "commit", "name": commit})
            self.assertTrue(dirty["dirty"])

    def test_AddressSnapshotInventory_git_shallow_submodule_and_lfs_availability(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            origin = root / "origin"
            create_git_repository(origin)
            (origin / "app.py").write_text("print('second')\n", encoding="utf-8")
            run_git(origin, "add", "app.py")
            run_git(origin, "commit", "-m", "second")
            clone = root / "shallow"
            subprocess.run(
                ["git", "clone", "--depth", "1", origin.as_uri(), str(clone)],
                check=True,
                capture_output=True,
                text=True,
                env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"},
            )
            (clone / ".gitmodules").write_text(
                '[submodule "missing"]\n\tpath = vendor/missing\n\turl = ../missing.git\n',
                encoding="utf-8",
            )
            (clone / ".gitattributes").write_text("assets/*.bin filter=lfs diff=lfs merge=lfs -text\n", encoding="utf-8")
            (clone / "assets").mkdir()
            (clone / "assets" / "report.bin").write_text(
                "version https://git-lfs.github.com/spec/v1\noid sha256:" + "0" * 64 + "\nsize 1\n",
                encoding="utf-8",
            )
            run_git(clone, "add", ".gitattributes", "assets/report.bin")
            run_git(clone, "commit", "-m", "track lfs pointer")
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            snapshot = tool.create_snapshot(self.local_request(clone, session, output))
            self.assertTrue(snapshot["shallow"])
            self.assertEqual(snapshot["submodules"], [])
            self.assertTrue(snapshot["lfs"]["required"])
            self.assertIsInstance(snapshot["lfs"]["tool_available"], bool)
            self.assertEqual(snapshot["lfs"]["content_state"], "missing-or-pointer")
            self.assertEqual(snapshot["lfs"]["pointer_files"], ["assets/report.bin"])
            (clone / "assets" / "report.bin").write_bytes(b"hydrated\x00content")
            hydrated = tool.create_snapshot(self.local_request(clone, session, output))
            self.assertEqual(hydrated["lfs"]["content_state"], "hydrated")
            self.assertEqual(hydrated["lfs"]["hydrated_files"], ["assets/report.bin"])

    def test_AddressSnapshotInventory_non_git_snapshot_records_manifest_and_drift(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            project.mkdir()
            (project / "a.txt").write_text("one\n", encoding="utf-8")
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            request = self.local_request(project, session, output)
            snapshot = tool.create_snapshot(request)
            self.assertEqual(snapshot["kind"], "non-git")
            self.assertEqual(snapshot["newest_paths"], ["a.txt"])
            self.assertEqual(snapshot["manifest_digest"], snapshot["manifest"]["digest"])
            (project / "a.txt").write_text("two\n", encoding="utf-8")
            changed = tool.create_snapshot(request)
            self.assertNotEqual(snapshot["snapshot_id"], changed["snapshot_id"])

    def test_AddressSnapshotInventory_git_url_requires_main_agent_access_record(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory(prefix="feature-map-remote-") as temp_dir:
            root = Path(temp_dir)
            clone = root / "clone"
            create_git_repository(clone)
            run_git(clone, "remote", "add", "origin", "https://example.invalid/private/repo.git")
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            request = {
                **self.local_request(clone, session, output),
                "source_kind": "git",
                "project_source": "https://example.invalid/private/repo.git",
                "temporary_analysis_root": True,
            }
            with self.assertRaises(tool.PrerequisiteError):
                tool.doctor_request(request)
            with self.assertRaises(tool.PrerequisiteError):
                tool.create_snapshot(request)

            commit = run_git(clone, "rev-parse", "HEAD").stdout.strip()
            checked = {
                **request,
                "remote_access_check": {
                    "argv": ["git", "ls-remote", "https://example.invalid/private/repo.git", "HEAD"],
                    "source": "https://example.invalid/private/repo.git",
                    "requested_ref": None,
                    "exit_code": 0,
                    "resolved_commit": commit,
                },
            }
            result = tool.doctor_request(checked)
            self.assertEqual(result["remote_access_check"]["resolved_commit"], commit)
            self.assertNotIn("secret", json.dumps(result))
            snapshot = tool.create_snapshot(checked)
            self.assertEqual(snapshot["commit_id"], commit)

            mismatched = {
                **checked,
                "remote_access_check": {
                    **checked["remote_access_check"],
                    "resolved_commit": "0" * 40,
                },
            }
            with self.assertRaisesRegex(tool.ContractError, "resolved commit"):
                tool.create_snapshot(mismatched)

    def test_AddressSnapshotInventory_inventory_is_snapshot_bound_and_structural(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            (project / "src").mkdir(parents=True)
            (project / "src" / "app.py").write_text("def main(): pass\n", encoding="utf-8")
            (project / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
            (project / "README.md").write_text("# Demo\n", encoding="utf-8")
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            snapshot = tool.create_snapshot(self.local_request(project, session, output))
            inventory = tool.build_inventory(project, snapshot)
            self.assertEqual(inventory["snapshot_id"], snapshot["snapshot_id"])
            self.assertEqual(inventory["manifest_digest"], snapshot["manifest_digest"])
            self.assertIn("pyproject.toml", inventory["manifests"])
            self.assertIn("README.md", inventory["product_documents"])
            self.assertIn("src/app.py", inventory["source_files"])
            self.assertEqual(inventory["file_count"], 3)

    def test_AddressSnapshotInventory_doctor_snapshot_inventory_cli_write_atomic_json(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            project.mkdir()
            (project / "app.py").write_text("print('ok')\n", encoding="utf-8")
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            request_payload = self.local_request(project, session, output)
            request = root / "request.json"
            request.write_text(json.dumps(request_payload), encoding="utf-8")
            snapshot_path = session / "snapshot.json"
            inventory_path = session / "inventory.json"

            doctor = subprocess.run(
                [sys.executable, str(TOOL_PATH), "doctor", "--request", str(request)],
                check=False,
                capture_output=True,
                text=True,
            )
            snapshot = subprocess.run(
                [sys.executable, str(TOOL_PATH), "snapshot", "--request", str(request), "--output", str(snapshot_path)],
                check=False,
                capture_output=True,
                text=True,
            )
            inventory = subprocess.run(
                [sys.executable, str(TOOL_PATH), "inventory", "--analysis-root", str(project), "--snapshot", str(snapshot_path), "--output", str(inventory_path)],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual([doctor.returncode, snapshot.returncode, inventory.returncode], [0, 0, 0])
            self.assertEqual(json.loads(doctor.stdout)["status"], "PASS")
            self.assertEqual(json.loads(snapshot.stdout)["status"], "PASS")
            self.assertEqual(json.loads(inventory.stdout)["status"], "PASS")
            self.assertTrue(snapshot_path.is_file())
            self.assertTrue(inventory_path.is_file())
            self.assertEqual(list(root.glob(".*.tmp")), [])

            (project / "app.py").write_text("print('drift')\n", encoding="utf-8")
            drift = subprocess.run(
                [sys.executable, str(TOOL_PATH), "inventory", "--analysis-root", str(project), "--snapshot", str(snapshot_path), "--output", str(session / "drift.json")],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(drift.returncode, 4)
            self.assertEqual(json.loads(drift.stdout)["status"], "SNAPSHOT_DRIFT")
            self.assertFalse((session / "drift.json").exists())


class SnapshotBoundaryHardeningContract(unittest.TestCase):
    def local_request(self, project: Path, session: Path, output_target: Path) -> dict[str, object]:
        return AddressSnapshotInventoryContract.local_request(
            self, project, session, output_target
        )

    def test_SnapshotBoundary_git_context_and_local_identity_are_fail_closed(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory(prefix="feature-map-remote-") as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            create_git_repository(project)
            run_git(project, "remote", "add", "origin", "https://example.invalid/org/repo.git")
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            request = self.local_request(project, session, output)
            with self.assertRaisesRegex(tool.ContractError, "project_source.*analysis_root"):
                tool.normalize_addresses({**request, "analysis_root": str(root)})
            self.assertEqual(
                tool.validate_git_command_context(
                    ["git", "fetch", "origin", "main"],
                    project,
                    temporary_clone=False,
                ),
                "forbidden",
            )
            self.assertEqual(
                tool.validate_git_command_context(
                    ["git", "checkout", "--detach", "a" * 40],
                    project,
                    temporary_clone=True,
                ),
                "local-read",
            )

    def test_SnapshotBoundary_remote_record_origin_ref_and_commit_are_bound(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory(prefix="feature-map-remote-") as temp_dir:
            root = Path(temp_dir)
            clone = root / "clone"
            commit = create_git_repository(clone)
            source = "https://example.invalid/org/repo.git"
            run_git(clone, "remote", "add", "origin", source)
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            request = {
                **self.local_request(clone, session, output),
                "source_kind": "git",
                "project_source": source,
                "temporary_analysis_root": True,
                "requested_ref": "main",
                "remote_access_check": {
                    "argv": ["git", "ls-remote", source, "main"],
                    "source": source,
                    "requested_ref": "main",
                    "exit_code": 0,
                    "resolved_commit": commit,
                },
            }
            self.assertEqual(tool.doctor_request(request)["remote_access_check"]["resolved_commit"], commit)
            for field, value in (("source", "https://example.invalid/other.git"), ("requested_ref", "other")):
                broken = {**request, "remote_access_check": {**request["remote_access_check"], field: value}}
                with self.subTest(field=field), self.assertRaises(tool.ContractError):
                    tool.doctor_request(broken)

    def test_SnapshotBoundary_snapshot_keeps_addresses_and_outputs_stay_in_session(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            project.mkdir()
            (project / "a.txt").write_text("a", encoding="utf-8")
            session = root / "session"
            session.mkdir()
            output = root / "final.md"
            request = self.local_request(project, session, output)
            snapshot = tool.create_snapshot(request)
            for field in ("project_source", "analysis_root", "session_root", "output_path", "evidence_base"):
                self.assertIn(field, snapshot)
            request_path = root / "request.json"
            request_path.write_text(json.dumps(request), encoding="utf-8")
            for forbidden in (root / "snapshot.json", project / "snapshot.json", output):
                completed = subprocess.run(
                    [sys.executable, str(TOOL_PATH), "snapshot", "--request", str(request_path), "--output", str(forbidden)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(completed.returncode, 2)

    def test_SnapshotBoundary_output_contract_rejects_non_markdown_and_conflicts(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            project.mkdir()
            session = root / "session"
            session.mkdir()
            with self.assertRaisesRegex(tool.ContractError, "Markdown"):
                tool.normalize_addresses(self.local_request(project, session, root / "map.txt"))
            with self.assertRaisesRegex(tool.ContractError, "Markdown"):
                tool.normalize_addresses({
                    **self.local_request(project, session, root),
                    "output_path": str(root / "map.txt"),
                })
            named = root / "named.md"
            with self.assertRaisesRegex(tool.ContractError, "conflict"):
                tool.normalize_addresses({
                    **self.local_request(project, session, named),
                    "output_path": str(root / "other.md"),
                })

    def test_SnapshotBoundary_git_identity_drift_catches_same_tree_commit(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            repository = root / "repo"
            create_git_repository(repository)
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            snapshot = tool.create_snapshot(self.local_request(repository, session, output))
            run_git(repository, "commit", "--allow-empty", "-m", "identity drift")
            with self.assertRaises(tool.SnapshotDriftError):
                tool.build_inventory(repository, snapshot)

    def test_SnapshotBoundary_credentials_cover_scp_and_token_queries(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            clone = root / "clone"
            clone.mkdir()
            session = root / "session"
            session.mkdir()
            output = root / "maps"
            output.mkdir()
            for source in (
                "user@example.invalid:org/repo.git",
                "git@example.invalid:org/repo.git?token=secret",
                "https://example.invalid/org/repo.git?access_token=secret",
                "https://example.invalid/org/repo.git?x=1&token=secret",
            ):
                request = {**self.local_request(clone, session, output), "source_kind": "git", "project_source": source, "temporary_analysis_root": True}
                with self.subTest(source=source), self.assertRaisesRegex(tool.ContractError, "credential"):
                    tool.normalize_addresses(request)

    def test_SnapshotBoundary_all_invalid_cli_results_are_machine_readable(self) -> None:
        completed = subprocess.run(
            [sys.executable, str(TOOL_PATH), "doctor"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(json.loads(completed.stdout), {"command": "doctor", "status": "INVALID_INPUT"})
        self.assertIn("required", completed.stderr)


class GitInspectionRound2Contract(unittest.TestCase):
    def test_GitInspection_context_rejects_evil_executable_and_unmanaged_clone(self) -> None:
        tool = load_tool()
        self.assertEqual(tool.classify_git_command(["evil/git", "status"]), "forbidden")
        for option in ("--separate-git-dir=x", "--template=x", "--reference=x"):
            self.assertEqual(
                tool.classify_git_command(
                    ["git", "clone", option, "https://example.invalid/repo.git", "dest"]
                ),
                "forbidden",
            )
        with tempfile.TemporaryDirectory() as temp_dir:
            unmanaged = Path(temp_dir) / "clone"
            create_git_repository(unmanaged)
            run_git(unmanaged, "remote", "add", "origin", "https://example.invalid/repo.git")
            self.assertEqual(
                tool.validate_git_command_context(
                    ["git", "checkout", "--detach", "a" * 40],
                    unmanaged,
                    temporary_clone=True,
                ),
                "forbidden",
            )
        with tempfile.TemporaryDirectory(prefix="feature-map-remote-") as temp_dir:
            managed = Path(temp_dir) / "clone"
            commit = create_git_repository(managed)
            source = "https://example.invalid/repo.git"
            run_git(managed, "remote", "add", "origin", source)
            self.assertEqual(
                tool.validate_git_command_context(
                    ["git", "clone", "--no-checkout", source, str(managed)],
                    managed,
                    temporary_clone=True,
                ),
                "remote-read",
            )
            self.assertEqual(
                tool.validate_git_command_context(
                    ["git", "clone", "--no-checkout", source, str(Path(temp_dir) / "other")],
                    managed,
                    temporary_clone=True,
                ),
                "forbidden",
            )
            session = Path(temp_dir) / "session"
            output = Path(temp_dir) / "output"
            session.mkdir()
            output.mkdir()
            request = {
                "source_kind": "git",
                "project_source": source,
                "requested_ref": None,
                "analysis_root": str(managed),
                "session_root": str(session),
                "output_target": str(output),
                "evidence_base": str(managed),
                "temporary_analysis_root": True,
                "capabilities": {"multi_agent": {"available": True, "evidence": "test"}},
                "remote_access_check": {
                    "argv": ["git", "clone", "--no-checkout", source, str(managed)],
                    "source": source,
                    "requested_ref": None,
                    "exit_code": 0,
                    "resolved_commit": commit,
                },
            }
            self.assertEqual(tool.doctor_request(request)["remote_access_check"]["resolved_commit"], commit)
            bad = {
                **request,
                "remote_access_check": {
                    **request["remote_access_check"],
                    "argv": ["git", "clone", "--no-checkout", source, str(Path(temp_dir) / "other")],
                },
            }
            with self.assertRaises(tool.ContractError):
                tool.doctor_request(bad)
            self.assertTrue(commit)

    def test_GitInspection_submodules_come_only_from_safe_tracked_gitlinks(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            parent = root / "parent"
            create_git_repository(parent)
            child = root / "child-source"
            child_commit = create_git_repository(child)
            run_git(parent, "-c", "protocol.file.allow=always", "submodule", "add", child.as_uri(), "vendor/child")
            states = tool._submodule_state(parent)
            self.assertEqual(states[0]["target_commit"], child_commit)
            self.assertEqual(states[0]["actual_commit"], child_commit)
            self.assertTrue(states[0]["matches_target"])

            malicious_entries = [
                {
                    "mode": "160000",
                    "object_id": child_commit,
                    "stage": "0",
                    "path": "../escape",
                }
            ]
            with mock.patch.object(tool, "_tracked_index_entries", return_value=malicious_entries):
                with self.assertRaisesRegex(tool.ContractError, "submodule path"):
                    tool._submodule_state(parent)

    def test_GitInspection_lfs_uses_tracked_files_and_git_attribute_resolution(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "repo"
            create_git_repository(root)
            (root / ".gitattributes").write_text("*.bin filter=lfs\n", encoding="utf-8")
            (root / "nested").mkdir()
            (root / "nested" / ".gitattributes").write_text("override.bin -filter\n", encoding="utf-8")
            pointer = "version https://git-lfs.github.com/spec/v1\noid sha256:" + "0" * 64 + "\nsize 1\n"
            (root / "tracked.bin").write_text(pointer, encoding="utf-8")
            (root / "nested" / "override.bin").write_bytes(b"ordinary")
            run_git(root, "add", ".gitattributes", "nested/.gitattributes", "tracked.bin", "nested/override.bin")
            run_git(root, "commit", "-m", "track attributes")
            (root / "untracked.bin").write_text(pointer, encoding="utf-8")
            state = tool._lfs_state(root)
            self.assertEqual(state["pointer_files"], ["tracked.bin"])
            self.assertNotIn("untracked.bin", state["pointer_files"])
            self.assertNotIn("nested/override.bin", state["hydrated_files"])


class GitPathRound3Contract(unittest.TestCase):
    def test_GitPath_submodule_gitdir_cannot_escape_parent_common_modules(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            parent = root / "parent"
            create_git_repository(parent)
            outside = root / "outside"
            outside_commit = create_git_repository(outside)
            candidate = parent / "vendor" / "child"
            candidate.mkdir(parents=True)
            (candidate / ".git").write_text(f"gitdir: {outside / '.git'}\n", encoding="utf-8")
            run_git(parent, "update-index", "--add", "--cacheinfo", f"160000,{outside_commit},vendor/child")
            with self.assertRaisesRegex(tool.ContractError, "gitdir"):
                tool._submodule_state(parent)

    def test_GitPath_standard_submodule_and_unicode_gitlink_parse_from_nul_stage(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            child = root / "来源"
            child_commit = create_git_repository(child)
            parent = root / "parent"
            create_git_repository(parent)
            run_git(
                parent,
                "-c",
                "protocol.file.allow=always",
                "submodule",
                "add",
                child.as_uri(),
                "模块/子仓库",
            )
            states = tool._submodule_state(parent)
            self.assertEqual(states[0]["path"], "模块/子仓库")
            self.assertEqual(states[0]["target_commit"], child_commit)
            self.assertEqual(states[0]["actual_commit"], child_commit)
            self.assertTrue(states[0]["matches_target"])

    def test_GitPath_lfs_tracked_symlink_is_never_read_and_unicode_is_preserved(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "repo"
            create_git_repository(root)
            (root / ".gitattributes").write_text("*.bin filter=lfs\n", encoding="utf-8")
            unicode_path = root / "资料文件.bin"
            unicode_path.write_text(
                "version https://git-lfs.github.com/spec/v1\noid sha256:" + "0" * 64 + "\nsize 1\n",
                encoding="utf-8",
            )
            run_git(root, "add", ".gitattributes", "资料文件.bin")
            blob = subprocess.run(
                ["git", "-C", str(root), "hash-object", "-w", "--stdin"],
                input="outside-target",
                check=True,
                capture_output=True,
                text=True,
            ).stdout.strip()
            run_git(root, "update-index", "--add", "--cacheinfo", f"120000,{blob},linked.bin")
            real_read_bytes = tool.Path.read_bytes
            def guarded_read(path: Path) -> bytes:
                if path.name == "linked.bin":
                    raise AssertionError("tracked symlink target must not be read")
                return real_read_bytes(path)
            with mock.patch.object(tool.Path, "read_bytes", guarded_read):
                state = tool._lfs_state(root)
            self.assertEqual(state["pointer_files"], ["资料文件.bin"])
            self.assertEqual(state["unsupported_files"], ["linked.bin"])
            self.assertIn({"path": "linked.bin", "state": "symlink-unsupported"}, state["files"])


class ReparseGuardRound4Contract(unittest.TestCase):
    def test_ReparseGuard_submodule_rejects_common_modules_parent_reparse_before_git(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            child = root / "child"
            create_git_repository(child)
            parent = root / "parent"
            create_git_repository(parent)
            run_git(parent, "-c", "protocol.file.allow=always", "submodule", "add", child.as_uri(), "vendor/child")
            real_reparse = tool._is_reparse
            def modules_is_reparse(path: Path) -> bool:
                return path.name == "modules" or real_reparse(path)
            with mock.patch.object(tool, "_is_reparse", modules_is_reparse):
                with self.assertRaisesRegex(tool.ContractError, "reparse"):
                    tool._submodule_state(parent)
            modules = parent / ".git" / "modules"
            outside_modules = root / "outside-modules"
            modules.rename(outside_modules)
            try:
                modules.symlink_to(outside_modules, target_is_directory=True)
            except OSError:
                pass
            else:
                with self.assertRaisesRegex(tool.ContractError, "reparse"):
                    tool._submodule_state(parent)

    def test_ReparseGuard_lfs_rejects_parent_reparse_without_reading_target(self) -> None:
        tool = load_tool()
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir) / "repo"
            create_git_repository(root)
            (root / ".gitattributes").write_text("assets/*.bin filter=lfs\n", encoding="utf-8")
            (root / "assets").mkdir()
            (root / "assets" / "data.bin").write_bytes(b"hydrated")
            run_git(root, "add", ".gitattributes", "assets/data.bin")
            run_git(root, "commit", "-m", "track lfs content")
            real_reparse = tool._is_reparse
            def assets_is_reparse(path: Path) -> bool:
                return path.name == "assets" or real_reparse(path)
            real_read = tool.Path.read_bytes
            def guarded_read(path: Path) -> bytes:
                if path.name == "data.bin":
                    raise AssertionError("LFS content behind parent reparse must not be read")
                return real_read(path)
            with mock.patch.object(tool, "_is_reparse", assets_is_reparse), mock.patch.object(
                tool.Path, "read_bytes", guarded_read
            ):
                state = tool._lfs_state(root)
            self.assertEqual(state["unsupported_files"], ["assets/data.bin"])
            self.assertIn(
                {"path": "assets/data.bin", "state": "reparse-unsupported"},
                state["files"],
            )
            assets = root / "assets"
            outside_assets = root.parent / "outside-assets"
            assets.rename(outside_assets)
            try:
                assets.symlink_to(outside_assets, target_is_directory=True)
            except OSError:
                pass
            else:
                actual = tool._lfs_state(root)
                self.assertEqual(actual["unsupported_files"], ["assets/data.bin"])


class GraphMechanicalRepairContract(unittest.TestCase):
    def setUp(self) -> None:
        self.tool = load_tool()

    @staticmethod
    def mechanically_corrupt(
        graph: dict[str, object], session: dict[str, object]
    ) -> None:
        graph["canonical_evidence"][0]["claim_ids"] = ["made-up-claim"]
        graph["current_features"][0]["coverage_refs"] = ["packet-1"]
        graph["coverage"]["primary_container_counts"] = {
            "current": 0,
            "non_current": 0,
            "isolated": 0,
            "total": 0,
        }
        graph["coverage"]["feature_count"] = 0
        graph["coverage"]["evidence_count"] = 0
        graph["coverage"]["surface_counts"] = {}
        session["task_registry"]["task-1"]["assigned_investigation_item_ids"] = []

    def test_GraphMechanicalRepair_repairs_only_uniquely_derived_fields(self) -> None:
        graph = packet_graph_graph()
        session = packet_graph_session(status="ACCEPTED")
        self.mechanically_corrupt(graph, session)
        semantic_feature = copy.deepcopy(graph["current_features"][0])
        semantic_feature.pop("coverage_refs")
        semantic_evidence = copy.deepcopy(graph["canonical_evidence"][0])
        semantic_evidence.pop("claim_ids")
        semantic_surface = copy.deepcopy(graph["surfaces"])
        semantic_items = copy.deepcopy(graph["investigation_items"])
        semantic_packets = copy.deepcopy(graph["accepted_packets"])

        changes = self.tool.repair_graph_mechanics(graph, session)

        self.assertTrue(changes)
        repaired_feature = copy.deepcopy(graph["current_features"][0])
        repaired_feature.pop("coverage_refs")
        repaired_evidence = copy.deepcopy(graph["canonical_evidence"][0])
        repaired_evidence.pop("claim_ids")
        self.assertEqual(repaired_feature, semantic_feature)
        self.assertEqual(repaired_evidence, semantic_evidence)
        self.assertEqual(graph["surfaces"], semantic_surface)
        self.assertEqual(graph["investigation_items"], semantic_items)
        self.assertEqual(graph["accepted_packets"], semantic_packets)
        self.assertEqual(
            session["task_registry"]["task-1"]["assigned_investigation_item_ids"],
            ["item-1"],
        )
        self.assertEqual(graph["current_features"][0]["coverage_refs"], ["item-1"])
        self.assertEqual(self.tool.validate_graph(graph, session), [])

    def test_GraphMechanicalRepair_is_a_separate_action_before_semantic_correction(self) -> None:
        graph = packet_graph_graph()
        session = packet_graph_session(status="ACCEPTED")
        session["current_phase"] = "EVIDENCE_ADJUDICATION"
        self.mechanically_corrupt(graph, session)
        graph["current_features"][0]["state"] = "invented-state"
        with tempfile.TemporaryDirectory(prefix="feature-map-mechanical-") as raw:
            root = Path(raw)
            graph_path = root / "feature-graph.json"
            graph_path.write_text(json.dumps(graph), encoding="utf-8")
            action = self.tool.next_action(session, root)
            self.assertEqual(action["kind"], "REPAIR_GRAPH_MECHANICS")
            self.assertIn("--repair-mechanics", action["command"])

            self.tool.save_session(root, session)
            result = self.tool.main(
                [
                    "validate-graph",
                    "--session-root",
                    str(root),
                    "--graph",
                    str(graph_path),
                    "--repair-mechanics",
                ]
            )
            self.assertEqual(result, 0)
            repaired_session = self.tool.load_session(root)
            repaired_graph = self.tool.load_json(graph_path)
            self.assertNotEqual(self.tool.validate_graph(repaired_graph, repaired_session), [])
            correction = self.tool.next_action(repaired_session, root)
            self.assertEqual(correction["kind"], "CORRECT_FEATURE_GRAPH")
            self.assertIn("EVERY", correction["completion_rule"])
            self.assertIn("direct file-edit", correction["write_rule"])
            self.assertIn("shell-generated", correction["write_rule"])
            self.assertTrue(
                any("state" in error for error in correction["validation_errors"]),
                correction,
            )

    def test_GraphMechanicalRepair_action_exposes_exact_nested_shapes_and_enums(self) -> None:
        session = packet_graph_session(status="ACCEPTED")
        session["current_phase"] = "NORMALIZATION"
        with tempfile.TemporaryDirectory(prefix="feature-map-templates-") as raw:
            root = Path(raw)
            (root / "packets").mkdir()
            packet = packet_graph_packet()
            packet["permissions"] = []
            packet["task_id"] = "task-1"
            packet["subagent_id"] = session["task_registry"]["task-1"]["assigned_subagent_id"]
            packet["artifact_revision"] = 1
            digest = self.tool._canonical_digest(packet)
            session["task_registry"]["task-1"].update(
                accepted_packet_id=packet["packet_id"],
                accepted_packet_digest=digest,
                accepted_packet_artifact_revision=packet["artifact_revision"],
            )
            (root / "packets" / "task-1.json").write_text(
                json.dumps(packet), encoding="utf-8"
            )
            action = self.tool.next_action(session, root)
            self.assertIn("direct file-edit", action["write_rule"])
            self.assertIn("shell-generated", action["write_rule"])
            templates = action["item_templates"]
            self.assertTrue(
                {
                    "availability_condition",
                    "interaction",
                    "evidence_group",
                    "material_conflict",
                    "input",
                    "dependency",
                    "non_functional_characteristic",
                }.issubset(templates)
            )
            self.assertEqual(
                set(templates["availability_condition"]),
                {"dimension", "condition", "supported", "evidence_refs"},
            )
            self.assertEqual(
                set(templates["material_conflict"]),
                {"conflict_id", "comparable_claim", "material", "evidence_refs"},
            )
            self.assertIn("feature_state", action["enum_contract"])
            self.assertIn("production_reachability", action["enum_contract"])
            self.assertIn("isolated_outcome", action["enum_contract"])

    def test_GraphMechanicalRepair_packet_requires_granular_surface_and_role_bindings(self) -> None:
        session = packet_graph_session(status="SUBMITTED")
        packet = packet_graph_packet()
        packet["commands_observed"] = []
        packet["discovered_surface_ids"] = ["surface-api"]
        packet["discovery_evidence_refs"] = ["evidence-1"]
        packet["roles"] = [
            {
                "role_id": "role-operator",
                "capabilities": ["feature-a", "feature-b"],
                "evidence_refs": ["evidence-1"],
            }
        ]
        packet["candidate_functions"] = [
            {
                "function_id": function_id,
                "name": name,
                "domain": "reporting",
                "surface_ids": ["surface-api"],
                "roles": ["role-operator"],
                "state": "Reachable",
                "production_reachability": "REACHABLE",
                "evidence_refs": ["evidence-1"],
            }
            for function_id, name in (
                ("feature-a", "First API capability"),
                ("feature-b", "Second API capability"),
            )
        ]
        shared_errors = self.tool.validate_packet(packet, session)
        self.assertTrue(any("granular" in error for error in shared_errors), shared_errors)

        packet["discovered_surface_ids"] = ["surface-api-a", "surface-api-b"]
        packet["candidate_functions"][0]["surface_ids"] = ["surface-api-a"]
        packet["candidate_functions"][1]["surface_ids"] = ["surface-api-b"]
        self.assertEqual(self.tool.validate_packet(packet, session), [])

    def test_GraphMechanicalRepair_reachable_packet_candidates_cannot_be_erased_into_isolated_evidence(self) -> None:
        templates = self.tool._reconnaissance_packet_item_templates(
            packet_graph_session(), packet_graph_session()["task_registry"]["task-1"]
        )
        self.assertEqual(
            templates["candidate_function"]["production_reachability"],
            "UNKNOWN",
        )
        packet = packet_graph_packet()
        packet["commands_observed"] = []
        packet["discovered_surface_ids"] = ["surface-web"]
        packet["discovery_evidence_refs"] = ["evidence-1"]
        packet["roles"] = [
            {
                "role_id": "role-operator",
                "capabilities": ["candidate-report"],
                "evidence_refs": ["evidence-1"],
            }
        ]
        packet["candidate_functions"] = [
            {
                "function_id": "candidate-report",
                "name": "View a report",
                "domain": "reporting",
                "surface_ids": ["surface-web"],
                "roles": ["role-operator"],
                "state": "Current product capability",
                "production_reachability": "REACHABLE",
                "evidence_refs": ["evidence-1"],
            }
        ]
        session = packet_graph_session(status="ACCEPTED")
        session["task_registry"]["task-1"]["assigned_investigation_item_ids"].append(
            "item-isolated"
        )
        task = session["task_registry"]["task-1"]
        task["accepted_packet_id"] = packet["packet_id"]
        task["accepted_packet_digest"] = self.tool._canonical_digest(packet)
        task["accepted_packet_artifact_revision"] = packet["artifact_revision"]
        graph = PacketGraphHardeningRound2Contract().isolated_graph()
        graph["accepted_packets"] = [packet]
        self.assertEqual(self.tool.validate_graph(graph, session), [])

        graph["surfaces"][0].update(
            terminal_classification="ISOLATED_EVIDENCE",
            terminal_refs=["isolated-1"],
        )
        errors = self.tool.validate_graph(graph, session)
        self.assertTrue(
            any("REACHABLE candidate" in error and "surface-web" in error for error in errors),
            errors,
        )


class RenderLintCleanupContract(unittest.TestCase):
    SECTION_TITLES = (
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

    def setUp(self) -> None:
        self.tool = load_tool()

    def snapshot(
        self,
        root: Path,
        *,
        output_path: Path | None = None,
        kind: str = "non-git",
    ) -> dict[str, object]:
        project = root / "project"
        project.mkdir(parents=True, exist_ok=True)
        source = project / "src" / "example.py"
        source.parent.mkdir(exist_ok=True)
        source.write_text("def example():\n    return 'report'\n", encoding="utf-8")
        session_root = root / "session"
        session_root.mkdir(exist_ok=True)
        output = output_path or root / "maps" / "feature-map.md"
        output.parent.mkdir(parents=True, exist_ok=True)
        manifest = self.tool.scan_manifest(project, [])
        snapshot: dict[str, object] = {
            "schema_version": 1,
            "protocol_version": "1.0",
            "snapshot_id": "snapshot-1",
            "kind": kind,
            "source": str(project.resolve()),
            "project_source": str(project.resolve()),
            "requested_ref": None,
            "analysis_root": str(project.resolve()),
            "evidence_base": str(project.resolve()),
            "session_root": str(session_root.resolve()),
            "output_path": str(output.resolve()),
            "exclusions": [],
            "manifest": manifest,
            "manifest_digest": manifest["digest"],
            "stable_at_start": True,
        }
        if kind == "git":
            snapshot.update(
                {
                    "commit_id": "a" * 40,
                    "resolved_ref": {
                        "requested": "main",
                        "resolved_kind": "branch",
                        "resolved_name": "main",
                    },
                    "dirty": False,
                    "shallow": False,
                    "uncommitted_files_included": True,
                    "submodules": [],
                    "lfs": {"required": False, "files": [], "unsupported_files": []},
                }
            )
        else:
            snapshot.update(
                {
                    "newest_paths": manifest["newest_paths"],
                    "newest_mtime": manifest["newest_mtime"],
                }
            )
        return snapshot

    def cli_case(self, root: Path) -> tuple[dict[str, object], dict[str, object], Path, Path, Path]:
        snapshot = self.snapshot(root)
        session_root = Path(str(snapshot["session_root"]))
        graph = packet_graph_graph()
        initialized = self.tool.init_session(
            {
                "source_kind": "local",
                "project_source": snapshot["project_source"],
                "analysis_root": snapshot["analysis_root"],
                "evidence_base": snapshot["evidence_base"],
                "output_path": snapshot["output_path"],
                "output_language": "English",
                "requested_ref": None,
            },
            session_root,
        )
        session = packet_graph_session(status="ACCEPTED")
        session["session_id"] = initialized["session_id"]
        session["focus_lock"] = initialized["focus_lock"]
        session["task_registry"]["task-1"]["session_id"] = initialized["session_id"]
        session["artifact_registry"]["inventory-1"]["session_id"] = initialized["session_id"]
        graph["metadata"]["session_id"] = initialized["session_id"]
        graph["coverage"]["discovery_source_refs"][0]["session_id"] = initialized["session_id"]
        session["current_phase"] = "RENDER"
        self.tool.save_session(session_root, session)
        snapshot_path = session_root / "snapshot.json"
        graph_path = session_root / "graph.json"
        draft_path = session_root / "draft.md"
        self.tool.atomic_write_json(snapshot_path, snapshot)
        self.tool.atomic_write_json(graph_path, graph)
        return snapshot, graph, snapshot_path, graph_path, draft_path

    def bind_accepted_packet(
        self, graph: dict[str, object], packet: dict[str, object]
    ) -> dict[str, object]:
        session = packet_graph_session(status="ACCEPTED")
        packet_digest = hashlib.sha256(
            json.dumps(
                packet,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()
        session["task_registry"]["task-1"].update(
            {
                "accepted_packet_id": packet["packet_id"],
                "accepted_packet_digest": packet_digest,
                "accepted_packet_artifact_revision": packet["artifact_revision"],
            }
        )
        graph["accepted_packets"] = [packet]
        return session

    def test_RenderLintCleanup_render_has_all_sections_indexes_details_counts_and_one_evidence_record(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = self.snapshot(root)
            graph = packet_graph_graph()
            graph["current_features"][0]["name"] = "Route | API `Report.get`"
            graph["current_features"][0]["external_side_effects"] = [
                {"effect": "Sends an audit event", "evidence_refs": ["evidence-1"]}
            ]
            graph["investigation_items"][0].update(
                {
                    "terminal_classification": "BLOCKED",
                    "blocked": {
                        "reason_category": "PERMISSION_DENIED",
                        "affected_paths": ["src/private"],
                        "affected_surfaces": ["surface-web"],
                        "roles": ["role-operator"],
                        "domains": ["reporting"],
                        "affected_claim_ids": ["feature-1"],
                        "evidence_chain_ids": ["feature-1:chain:entry"],
                        "attempted_static_alternatives": ["Inspected public route registration"],
                        "supporting_ids": ["decision-denied"],
                        "residual_impact": "Private route behavior remains unknown.",
                    },
                }
            )
            graph["coverage"]["blocked_counts"] = {"PERMISSION_DENIED": 1}

            text = self.tool.render_markdown(snapshot, graph)

            headings = [line[3:] for line in text.splitlines() if line.startswith("## ")]
            self.assertEqual(headings, list(self.SECTION_TITLES))
            self.assertIn("Route \\| API `Report.get`", text)
            self.assertIn("role-operator", text)
            self.assertIn("surface-web", text)
            for required_field in (
                "Current behavior",
                "Product intent",
                "Intent delta",
                "Production reachability",
                "Chain coverage",
                "External side effects",
            ):
                self.assertIn(required_field, text)
            self.assertIn("Primary-container counts", text)
            self.assertIn("Private route behavior remains unknown.", text)
            evidence_section = text.split("## Evidence index", 1)[1]
            self.assertEqual(evidence_section.count("evidence-1"), 1)

    def test_Task11Output_role_catalog_renders_responsibilities_and_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            graph, session = output_alignment_graph_and_session()
            self.assertEqual(self.tool.validate_graph(graph, session), [])
            text = self.tool.render_markdown(self.snapshot(Path(temp_dir)), graph)

        role_section = text.split("## Role and permission map", 1)[1].split(
            "## Product-surface map", 1
        )[0]
        self.assertIn(
            "| Role ID | Name | Actor type | Responsibilities | Goals | Permissions | "
            "Data scope | Domains | Current common features | Current distinct features | "
            "Evidence references | Placeholder | Investigation status |",
            role_section,
        )
        role_row = next(
            line for line in role_section.splitlines() if line.startswith("| role-operator |")
        )
        self.assertIn("Review reports", role_row)
        self.assertIn("evidence-1", role_row)

    def test_Task11Output_domain_surface_index_covers_all_three_primary_containers(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            graph, session = output_alignment_graph_and_session()
            self.assertEqual(self.tool.validate_graph(graph, session), [])
            text = self.tool.render_markdown(self.snapshot(Path(temp_dir)), graph)

        index = text.split("### Domain-by-surface coverage", 1)[1].split(
            "### Surface outcome counts", 1
        )[0]
        self.assertIn(
            "| Domain | Surface type | Surface IDs | Current feature IDs | "
            "Non-current feature IDs | Isolated item IDs |",
            index,
        )
        rows = {
            (cells[0], cells[1]): cells
            for line in index.splitlines()
            if line.startswith("| reporting |") or line.startswith("| Not applicable |")
            for cells in ([cell.strip() for cell in line.strip("|").split("|")],)
        }
        self.assertEqual(rows[("reporting", "web")][3], "feature-1")
        self.assertEqual(rows[("reporting", "cli")][4], "feature-retired")
        self.assertIn(("Not applicable", "job"), rows)
        self.assertEqual(rows[("Not applicable", "job")][2], "surface-worker")
        self.assertEqual(rows[("Not applicable", "job")][5], "isolated-1")
        self.assertEqual(index.count("feature-1"), 1)
        self.assertEqual(index.count("feature-retired"), 1)
        self.assertEqual(index.count("isolated-1"), 1)
        for line in index.splitlines():
            if line.startswith("| reporting |") or line.startswith("| billing |"):
                self.assertNotIn("isolated-1", line)
        self.assertNotIn("Formats a retired report payload.", index)

    def test_Task11Output_role_domain_index_uses_one_na_bucket_for_isolated_items(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            graph, session = output_alignment_graph_and_session()
            self.assertEqual(self.tool.validate_graph(graph, session), [])
            text = self.tool.render_markdown(self.snapshot(Path(temp_dir)), graph)

        indexes = (
            text.split("### Role-by-domain index", 1)[1].split(
                "## Product-surface map", 1
            )[0],
            text.split("### Role-by-domain coverage", 1)[1].split(
                "### Domain-by-surface coverage", 1
            )[0],
        )
        for index in indexes:
            rows = {
                cells[1]: cells
                for line in index.splitlines()
                if line.startswith("| role-operator |")
                for cells in ([cell.strip() for cell in line.strip("|").split("|")],)
            }
            self.assertEqual(rows["reporting"][2], "feature-1")
            self.assertEqual(rows["reporting"][3], "feature-retired")
            self.assertNotIn("isolated-1", rows["reporting"])
            self.assertNotIn("isolated-1", rows["billing"])
            self.assertNotIn("feature-", rows["billing"][2])
            self.assertNotIn("feature-", rows["billing"][3])
            self.assertNotIn("feature-", rows["Not applicable"][2])
            self.assertNotIn("feature-", rows["Not applicable"][3])
            self.assertEqual(rows["Not applicable"][4], "isolated-1")
            self.assertEqual(index.count("isolated-1"), 1)

        graph, session = output_alignment_graph_and_session()
        graph["roles"][0]["accessible_domains"] = []
        self.assertEqual(self.tool.validate_graph(graph, session), [])
        with tempfile.TemporaryDirectory() as temp_dir:
            text = self.tool.render_markdown(self.snapshot(Path(temp_dir)), graph)
        indexes = (
            text.split("### Role-by-domain index", 1)[1].split(
                "## Product-surface map", 1
            )[0],
            text.split("### Role-by-domain coverage", 1)[1].split(
                "### Domain-by-surface coverage", 1
            )[0],
        )
        for index in indexes:
            self.assertEqual(
                sum(
                    line.startswith("| role-operator | Not applicable |")
                    for line in index.splitlines()
                ),
                1,
            )
            self.assertEqual(index.count("isolated-1"), 1)

    def test_Task11Output_scope_uses_external_authorization_not_human_review(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            graph, session = output_alignment_graph_and_session()
            self.assertEqual(self.tool.validate_graph(graph, session), [])
            text = self.tool.render_markdown(self.snapshot(Path(temp_dir)), graph)

        scope = text.split("## Scope and boundaries", 1)[1].split(
            "## Method and evidence rules", 1
        )[0]
        external_row = next(
            line for line in scope.splitlines() if line.startswith("| External-source decisions |")
        )
        for value in (
            "decision-external",
            "task-1",
            "read-external-source",
            "external/source",
        ):
            self.assertIn(value, external_row)
        self.assertNotIn("review-human", external_row)
        review_section = text.split("### Human-review requests", 1)[1].split(
            "## Coverage report", 1
        )[0]
        self.assertIn("review-human", review_section)

    def test_Task11Output_evidence_index_renders_external_binding_once(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            graph, session = output_alignment_graph_and_session()
            self.assertEqual(self.tool.validate_graph(graph, session), [])
            text = self.tool.render_markdown(self.snapshot(Path(temp_dir)), graph)

        evidence = text.split("## Evidence index", 1)[1]
        self.assertIn(
            "| Evidence ID | Evidence-base-relative path | Symbol or location | Lines | "
            "Evidence type | Associated claim IDs | External source | External decision ID | "
            "External task ID | External action | External target |",
            evidence,
        )
        external_rows = [
            line
            for line in evidence.splitlines()
            if line.startswith("| evidence-external |")
        ]
        self.assertEqual(len(external_rows), 1)
        for value in (
            "Yes",
            "decision-external",
            "task-1",
            "read-external-source",
            "external/source",
        ):
            self.assertIn(value, external_rows[0])

    def test_RenderLintCleanup_render_uses_git_commit_or_non_git_newest_file_identity(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            graph = packet_graph_graph()
            non_git = self.tool.render_markdown(self.snapshot(root / "nongit"), graph)
            self.assertIn("Newest file paths", non_git)
            self.assertIn("src/example.py", non_git)
            git = self.tool.render_markdown(self.snapshot(root / "git", kind="git"), graph)
            self.assertIn("Commit ID", git)
            self.assertIn("a" * 40, git)
            self.assertNotIn("Newest file paths", git)

    def test_RenderCompleteness_detailed_feature_fields_render_independent_validated_values(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = self.snapshot(root)
            graph = packet_graph_graph()
            feature = graph["current_features"][0]
            feature["availability_conditions"] = [
                {
                    "dimension": "feature flag",
                    "condition": "reports-enabled",
                    "supported": True,
                    "evidence_refs": ["evidence-1"],
                }
            ]
            feature["interactions"][0]["independent_claims"] = ["report filter input"]
            feature["interactions"][0]["evidence_refs"] = ["evidence-1"]
            graph["canonical_evidence"][0]["claim_ids"].append(
                "feature-1:availability:0"
            )
            feature["data_state_effects"] = ["read-only report query"]
            feature["unknowns"] = ["unknown-permission-branch"]
            feature["chain_coverage"][2]["rationale"] = "A report ID triggers loading after flag evaluation."
            feature["chain_coverage"][3]["rationale"] = "The operator requires report:read permission."
            feature["chain_coverage"][6]["rationale"] = "Permission denial returns a 403 boundary result."
            packet = packet_graph_packet()
            packet["discovered_surface_ids"] = ["surface-web"]
            packet["discovery_evidence_refs"] = ["evidence-1"]
            packet["roles"] = [
                {
                    "role_id": "role-operator",
                    "capabilities": ["feature-1"],
                    "evidence_refs": ["evidence-1"],
                }
            ]
            packet["candidate_functions"] = [
                {
                    "function_id": "feature-1",
                    "name": "Example feature",
                    "domain": "reporting",
                    "surface_ids": ["surface-web"],
                    "roles": ["role-operator"],
                    "state": "Reachable",
                    "production_reachability": "REACHABLE",
                    "evidence_refs": ["evidence-1"],
                }
            ]
            packet["excluded_hypotheses"] = ["candidate-excluded-by-registration-search"]
            session = self.bind_accepted_packet(graph, packet)
            self.assertEqual(self.tool.validate_graph(graph, session), [])

            text = self.tool.render_markdown(snapshot, graph)
            detail = text.split("## Detailed feature map", 1)[1].split(
                "## Cross-cutting product functions", 1
            )[0]

            expected_labels = (
                "Entries and channels",
                "Trigger and preconditions",
                "Inputs",
                "Outputs and observable results",
                "Normal flow",
                "Branches, failures, and boundaries",
                "Page interaction",
                "Permissions and business rules",
                "Role and channel differences",
                "Related and dependent functions",
                "Implementation, test, contract, and product evidence",
                "Contrary evidence and conflicts",
                "Rejected hypotheses",
                "Residual unknowns",
            )
            for label in expected_labels:
                with self.subTest(label=label):
                    self.assertIn(label, detail)
            for literal in (
                "reports-enabled",
                "report filter input",
                "read-only report query",
                "Permission denial returns a 403 boundary result.",
                "report:read",
                "surface-web",
                "candidate-excluded-by-registration-search",
                "unknown-permission-branch",
            ):
                with self.subTest(literal=literal):
                    self.assertIn(literal, detail)

    def test_RenderCompleteness_shared_surface_is_not_inferred_as_a_feature_dependency(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            graph = packet_graph_graph()
            neighbor = copy.deepcopy(graph["current_features"][0])
            neighbor["feature_id"] = "feature-billing"
            neighbor["name"] = "Billing"
            graph["current_features"].append(neighbor)

            text = self.tool.render_markdown(self.snapshot(root), graph)
        detail = text.split("### feature-1", 1)[1].split("### feature-billing", 1)[0]
        dependency_line = next(
            line
            for line in detail.splitlines()
            if line.startswith("- Related and dependent functions:")
        )

        self.assertNotIn("feature-billing", dependency_line)

    def test_RenderCompleteness_inputs_and_dependencies_use_only_structured_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = self.snapshot(root)
            graph = packet_graph_graph()
            feature = graph["current_features"][0]
            feature["interactions"][0]["independent_claims"] = [
                "unrelated interaction-side-effect claim"
            ]
            feature["interactions"][0]["evidence_refs"] = ["evidence-1"]
            feature["inputs"] = [
                {
                    "input_id": "input-report-id",
                    "name": "Report identifier",
                    "source": "route parameter",
                    "required": True,
                    "evidence_refs": ["evidence-1"],
                }
            ]
            feature["dependencies"] = [
                {
                    "dependency_id": "dependency-authorization",
                    "name": "Authorization check",
                    "relationship": "required before report loading",
                    "evidence_refs": ["evidence-1"],
                }
            ]
            graph["canonical_evidence"][0]["claim_ids"].extend(
                [
                    "feature-1:input:input-report-id",
                    "feature-1:dependency:dependency-authorization",
                ]
            )
            self.assertEqual(self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED")), [])

            detail = self.tool.render_markdown(snapshot, graph).split(
                "## Detailed feature map", 1
            )[1].split("## Cross-cutting product functions", 1)[0]
            input_line = next(line for line in detail.splitlines() if line.startswith("- Inputs:"))
            dependency_line = next(
                line
                for line in detail.splitlines()
                if line.startswith("- Related and dependent functions:")
            )

            self.assertIn("input-report-id", input_line)
            self.assertNotIn("unrelated interaction-side-effect claim", input_line)
            self.assertIn("dependency-authorization", dependency_line)

    def test_RenderCompleteness_unsupported_semantics_are_explicitly_non_applicable(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            graph = packet_graph_graph()
            graph["current_features"][0]["interactions"][0]["independent_claims"] = [
                "interaction claim is not an input"
            ]
            graph["current_features"][0]["interactions"][0]["evidence_refs"] = [
                "evidence-1"
            ]

            text = self.tool.render_markdown(self.snapshot(root), graph)
        detail = text.split("## Detailed feature map", 1)[1].split(
            "## Cross-cutting product functions", 1
        )[0]
        non_functional = text.split("## Non-functional product characteristics", 1)[1].split(
            "## Non-current functions and isolated evidence", 1
        )[0]
        input_line = next(line for line in detail.splitlines() if line.startswith("- Inputs:"))
        dependency_line = next(
            line
            for line in detail.splitlines()
            if line.startswith("- Related and dependent functions:")
        )

        self.assertIn("Not applicable", input_line)
        self.assertNotIn("interaction claim is not an input", input_line)
        self.assertIn("Not applicable", dependency_line)
        self.assertNotIn("feature-1", non_functional)
        self.assertIn("Not applicable", non_functional)

    def test_RenderCompleteness_cross_cutting_and_non_functional_sections_index_supported_records(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = self.snapshot(root)
            graph = packet_graph_graph()
            feature = graph["current_features"][0]
            feature["feature_type"] = "Cross-cutting product function"
            feature["current_behavior"] = "Authorization applies report:read to every report surface."
            feature["product_intent"] = "Reports must preserve tenant isolation."
            feature["intent_delta"] = "tenant-isolation-validation-gap"
            feature["unknowns"] = ["cross-tenant negative case"]
            feature["non_functional_characteristics"] = [
                {
                    "characteristic_id": "nfr-tenant-isolation",
                    "category": "security",
                    "scope": "report data access",
                    "current_characteristic": "Tenant filters are applied before report lookup.",
                    "product_intent": "Cross-tenant report access must be denied.",
                    "intent_delta": "negative-case-not-validated",
                    "metric_or_constraint": "zero cross-tenant disclosures",
                    "validation": "static authorization call-chain inspection",
                    "state": "Implemented",
                    "evidence_refs": ["evidence-1"],
                    "unknowns": ["cross-tenant runtime negative case"],
                }
            ]
            graph["canonical_evidence"][0]["claim_ids"].append(
                "feature-1:nfr:nfr-tenant-isolation"
            )
            self.assertEqual(self.tool.validate_graph(graph, packet_graph_session(status="ACCEPTED")), [])

            text = self.tool.render_markdown(snapshot, graph)
            cross_cutting = text.split("## Cross-cutting product functions", 1)[1].split(
                "## Non-functional product characteristics", 1
            )[0]
            non_functional = text.split("## Non-functional product characteristics", 1)[1].split(
                "## Non-current functions and isolated evidence", 1
            )[0]

            self.assertIn("feature-1", cross_cutting)
            self.assertIn("Authorization applies report:read", cross_cutting)
            for label in (
                "Scope",
                "Current characteristic",
                "Documented commitment or intent",
                "Delta",
                "State",
                "Evidence",
                "Unverified areas",
            ):
                self.assertIn(label, non_functional)
            self.assertIn("nfr-tenant-isolation", non_functional)
            self.assertIn("negative-case-not-validated", non_functional)
            self.assertIn("cross-tenant runtime negative case", non_functional)
            self.assertNotIn("Authorization applies report:read", non_functional)

    def test_RenderCompleteness_structured_semantic_records_are_graph_validated(self) -> None:
        invalid_cases = {
            "inputs": {"unexpected": True},
            "dependencies": {"unexpected": True},
            "non_functional_characteristics": {"unexpected": True},
        }
        for field, value in invalid_cases.items():
            graph = packet_graph_graph()
            graph["current_features"][0][field] = value
            with self.subTest(field=field):
                self.assertTrue(
                    any(
                        field in error
                        for error in self.tool.validate_graph(
                            graph, packet_graph_session(status="ACCEPTED")
                        )
                    )
                )

        graph = packet_graph_graph()
        graph["current_features"][0]["inputs"] = [
            {
                "input_id": "input-report-id",
                "name": "Report identifier",
                "source": "route parameter",
                "required": True,
                "evidence_refs": ["missing-evidence"],
            }
        ]
        self.assertTrue(
            any(
                "unknown canonical evidence" in error
                for error in self.tool.validate_graph(
                    graph, packet_graph_session(status="ACCEPTED")
                )
            )
        )

    def test_RenderLintCleanup_git_preclone_bootstrap_registers_remote_at_snapshot(self) -> None:
        with tempfile.TemporaryDirectory(prefix="feature-map-remote-") as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            output_parent = root / "maps"
            output_parent.mkdir()
            output = output_parent / "feature-map.md"
            source = "https://example.invalid/org/repo.git"
            bootstrap = {
                "source_kind": "git",
                "project_source": source,
                "output_path": str(output),
                "output_language": "English",
                "requested_ref": None,
            }

            try:
                session = self.tool.init_session(bootstrap, session_root)
            except self.tool.ContractError as exc:
                self.fail(f"pre-clone Git bootstrap must initialize before acquisition: {exc}")
            self.assertIsNone(session["focus_lock"]["analysis_root"])
            owner = self.tool.load_json(session_root / self.tool.SESSION_CLEANUP_OWNER_FILE)
            self.assertIsNone(owner["remote_root"])

            remote = root / "clone"
            commit = create_git_repository(remote)
            run_git(remote, "remote", "add", "origin", source)
            snapshot = self.tool.create_snapshot(
                {
                    **bootstrap,
                    "analysis_root": str(remote),
                    "evidence_base": str(remote),
                    "session_root": str(session_root),
                    "temporary_analysis_root": True,
                    "remote_access_check": {
                        "argv": ["git", "ls-remote", source, "HEAD"],
                        "source": source,
                        "requested_ref": None,
                        "exit_code": 0,
                        "resolved_commit": commit,
                    },
                }
            )

            self.assertEqual(snapshot["commit_id"], commit)
            registered = self.tool.load_json(
                session_root / self.tool.SESSION_CLEANUP_OWNER_FILE
            )
            self.assertEqual(registered["remote_root"], str(remote.resolve()))
            resumed = self.tool.load_session(session_root)
            self.assertEqual(resumed["focus_lock"]["analysis_root"], str(remote.resolve()))
            self.assertEqual(
                self.tool.validate_cleanup_targets(session_root, remote, output),
                [str(session_root.resolve()), str(remote.resolve())],
            )

    def test_RenderLintCleanup_interrupted_remote_registration_recovers_on_identical_retry(self) -> None:
        with tempfile.TemporaryDirectory(prefix="feature-map-remote-") as temp_dir:
            root = Path(temp_dir)
            session_root = root / "session"
            output_parent = root / "maps"
            output_parent.mkdir()
            output = output_parent / "feature-map.md"
            source = "https://example.invalid/org/repo.git"
            self.tool.init_session(
                {
                    "source_kind": "git",
                    "project_source": source,
                    "output_path": str(output),
                    "output_language": "English",
                    "requested_ref": None,
                },
                session_root,
            )
            remote = root / "clone"
            create_git_repository(remote)
            run_git(remote, "remote", "add", "origin", source)
            checkpoint = session_root / "checkpoint.jsonl"
            checkpoint_lines_before = checkpoint.read_bytes().splitlines()

            with mock.patch.object(
                self.tool,
                "append_checkpoint",
                side_effect=self.tool.ContractError("injected checkpoint interruption"),
            ):
                with self.assertRaisesRegex(
                    self.tool.ContractError, "injected checkpoint interruption"
                ):
                    self.tool._register_remote_cleanup_owner(
                        session_root, remote, source, output
                    )

            owner = self.tool.load_json(
                session_root / self.tool.SESSION_CLEANUP_OWNER_FILE
            )
            self.assertEqual(owner["remote_root"], str(remote.resolve()))
            interrupted_session = self.tool.load_session(session_root)
            self.assertIsNone(interrupted_session["focus_lock"]["analysis_root"])
            self.assertEqual(checkpoint.read_bytes().splitlines(), checkpoint_lines_before)
            self.assertFalse(
                (remote / ".git" / "feature-map-cleanup-owner.json").exists()
            )
            self.assertEqual(run_git(remote, "status", "--porcelain=v1").stdout, "")

            self.tool._register_remote_cleanup_owner(session_root, remote, source, output)

            recovered = self.tool.load_session(session_root)
            self.assertEqual(
                recovered["focus_lock"]["analysis_root"], str(remote.resolve())
            )
            self.assertEqual(
                recovered["focus_lock"]["evidence_base"], str(remote.resolve())
            )
            checkpoint_lines_after = checkpoint.read_bytes().splitlines()
            self.assertEqual(len(checkpoint_lines_after), len(checkpoint_lines_before) + 1)
            checkpoint_record = json.loads(checkpoint_lines_after[-1].decode("utf-8"))
            checkpoint_session = self.tool._checkpoint_session(checkpoint_record)
            self.assertIsNotNone(checkpoint_session)
            self.assertEqual(
                checkpoint_session["focus_lock"]["analysis_root"],
                str(remote.resolve()),
            )
            self.assertFalse(
                (remote / ".git" / "feature-map-cleanup-owner.json").exists()
            )
            self.assertEqual(run_git(remote, "status", "--porcelain=v1").stdout, "")

            other = root / "other-clone"
            create_git_repository(other)
            run_git(other, "remote", "add", "origin", source)
            with self.assertRaisesRegex(
                self.tool.ContractError, "different remote_root"
            ):
                self.tool._register_remote_cleanup_owner(
                    session_root, other, source, output
                )
            unchanged_owner = self.tool.load_json(
                session_root / self.tool.SESSION_CLEANUP_OWNER_FILE
            )
            self.assertEqual(unchanged_owner["remote_root"], str(remote.resolve()))
            self.assertFalse(
                (other / ".git" / "feature-map-cleanup-owner.json").exists()
            )
            self.assertEqual(run_git(other, "status", "--porcelain=v1").stdout, "")

    def test_RenderCompleteness_snapshot_investigation_and_coverage_views_are_reconciled(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = self.snapshot(root)
            graph = packet_graph_graph()
            packet = packet_graph_packet()
            packet["excluded_hypotheses"] = ["rejected-route-hypothesis"]
            packet["referrals"] = [
                {
                    "referral_id": "referral-billing",
                    "path": "neighbor/billing.py",
                    "observation": "Neighboring billing scope was not opened.",
                    "classification": "PENDING_MAIN",
                }
            ]
            packet["boundary_observations"] = [
                {
                    "observation_id": "boundary-billing",
                    "path": "neighbor/billing.py",
                    "referral_id": "referral-billing",
                }
            ]
            packet["coverage"] = {"paths_scanned": ["src/example.py"]}
            session = self.bind_accepted_packet(graph, packet)
            self.assertEqual(self.tool.validate_graph(graph, session), [])

            text = self.tool.render_markdown(snapshot, graph)
            project_snapshot = text.split("## Project snapshot", 1)[1].split(
                "## Scope and boundaries", 1
            )[0]
            investigation = text.split("## Investigation and validation record", 1)[1].split(
                "## Coverage report", 1
            )[0]
            coverage = text.split("## Coverage report", 1)[1].split(
                "## Evidence index", 1
            )[0]

            self.assertIn("Stable at analysis start", project_snapshot)
            self.assertIn("rejected-route-hypothesis", investigation)
            self.assertIn("Neighboring billing scope was not opened.", investigation)
            self.assertIn("paths_scanned", investigation)
            for view in (
                "Role-by-domain coverage",
                "Domain-by-surface coverage",
                "Surface outcome counts",
                "Investigation-item terminal counts",
                "Feature outcome counts",
                "Production reachability and intent deltas",
                "Chain-stage outcome counts",
                "Placeholder-role coverage",
                "Snapshot stability",
                "Exclusions and project exceptions",
                "Dynamic-validation coverage",
                "External-evidence coverage",
                "Subagent, audit, and review outcomes",
            ):
                with self.subTest(view=view):
                    self.assertIn(view, coverage)
            for literal in ("role-operator", "reporting", "surface-web", "SUPPORTED", "Implemented"):
                with self.subTest(literal=literal):
                    self.assertIn(literal, coverage)

    def test_RenderLintCleanup_lint_rejects_sensitive_values_placeholders_and_structural_drift(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = self.snapshot(root)
            graph = packet_graph_graph()
            clean = self.tool.render_markdown(snapshot, graph)
            self.assertEqual(self.tool.lint_markdown(clean, snapshot, graph), [])
            sensitive = clean + "\nBearer ghp_123456789012345678901234567890123456\n"
            self.assertTrue(any("sensitive" in error.lower() for error in self.tool.lint_markdown(sensitive, snapshot, graph)))
            placeholder = clean.replace("The registered route displays a report.", "TBD")
            self.assertTrue(any("placeholder" in error.lower() for error in self.tool.lint_markdown(placeholder, snapshot, graph)))
            missing_section = clean.replace("## Coverage report", "## Coverage summary", 1)
            self.assertTrue(any("section" in error.lower() for error in self.tool.lint_markdown(missing_section, snapshot, graph)))

    def test_RenderLintCleanup_lint_rejects_raw_provider_tokens_without_bearer_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = self.snapshot(root)
            graph = packet_graph_graph()
            clean = self.tool.render_markdown(snapshot, graph)
            tokens = (
                "glpat-0123456789abcdefghij",
                "ghp_0123456789abcdefghijklmnopqrstuv",
                "github_pat_0123456789abcdefghijklmnopqrstuv",
            )
            for token in tokens:
                with self.subTest(token=token.split("_", 1)[0]):
                    errors = self.tool.lint_markdown(clean + f"\n{token}\n", snapshot, graph)
                    self.assertTrue(any("sensitive" in error.lower() for error in errors), errors)

    def test_RenderLintCleanup_evidence_ids_with_shared_prefix_are_counted_as_table_cells(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = self.snapshot(root)
            graph = packet_graph_graph()
            graph["canonical_evidence"].append(
                {
                    **graph["canonical_evidence"][0],
                    "evidence_id": "evidence-10",
                    "path": "src/second.py",
                }
            )
            graph["coverage"]["evidence_count"] = 2
            clean = self.tool.render_markdown(snapshot, graph)
            self.assertEqual(self.tool.lint_markdown(clean, snapshot, graph), [])

    def test_RenderLintCleanup_choose_output_path_suffixes_generated_collisions_and_rejects_named_collision(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            now = datetime(2026, 8, 10, 12, 0)
            self.assertEqual(self.tool.choose_output_path(root, now).name, "feature-map-20260810-1200.md")
            (root / "feature-map-20260810-1200.md").write_text("old\n", encoding="utf-8")
            (root / "feature-map-20260810-1200-02.md").write_text("old\n", encoding="utf-8")
            self.assertEqual(self.tool.choose_output_path(root, now).name, "feature-map-20260810-1200-03.md")
            named = root / "chosen.md"
            self.assertEqual(self.tool.choose_output_path(named, now), named.resolve())
            named.write_text("keep\n", encoding="utf-8")
            with self.assertRaisesRegex(self.tool.ContractError, "user-named"):
                self.tool.choose_output_path(named, now)

    def test_RenderLintCleanup_non_git_stability_uses_final_manifest_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot = self.snapshot(root)
            project = Path(str(snapshot["analysis_root"]))
            self.assertEqual(self.tool.verify_stable_snapshot(snapshot, project), [])
            (project / "src" / "example.py").write_text("changed\n", encoding="utf-8")
            errors = self.tool.verify_stable_snapshot(snapshot, project)
            self.assertTrue(any("manifest" in error.lower() for error in errors), errors)

    def test_RenderLintCleanup_stability_ignores_only_the_approved_output_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            output = project / "feature-map.md"
            snapshot = self.snapshot(root, output_path=output)
            output.write_text("# Published map\n", encoding="utf-8")
            self.assertEqual(
                self.tool.verify_stable_snapshot(snapshot, project), []
            )
            (project / "unexpected.md").write_text("changed\n", encoding="utf-8")
            self.assertTrue(
                self.tool.verify_stable_snapshot(snapshot, project)
            )

    def test_RenderLintCleanup_cleanup_returns_only_exact_disjoint_roots(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir).resolve()
            session = root / "session"
            remote = root / "feature-map-remote-contract"
            output = root / "maps" / "feature-map.md"
            create_git_repository(remote)
            run_git(remote, "remote", "add", "origin", "https://example.invalid/org/repo.git")
            output.parent.mkdir()
            self.tool.init_session(
                {
                    "source_kind": "git",
                    "project_source": "https://example.invalid/org/repo.git",
                    "analysis_root": str(remote),
                    "evidence_base": str(remote),
                    "output_path": str(output),
                    "output_language": "English",
                    "requested_ref": None,
                    "temporary_analysis_root": True,
                },
                session,
            )
            self.assertEqual(self.tool.validate_cleanup_targets(session, remote, output), [str(session), str(remote)])
            for unsafe_session, unsafe_remote, unsafe_output in (
                (root, None, output),
                (session, None, session / "feature-map.md"),
                (session, remote, remote / "feature-map.md"),
                (session, output.parent, output),
                (Path(root.anchor), None, output),
            ):
                with self.subTest(session=unsafe_session, remote=unsafe_remote, output=unsafe_output):
                    with self.assertRaises(self.tool.ContractError):
                        self.tool.validate_cleanup_targets(unsafe_session, unsafe_remote, unsafe_output)
            with self.assertRaises(self.tool.ContractError):
                self.tool.validate_cleanup_targets(session / "*", None, output)
            arbitrary_workspace = root / "arbitrary-workspace"
            arbitrary_workspace.mkdir()
            with self.assertRaisesRegex(self.tool.ContractError, "managed temporary clone"):
                self.tool.validate_cleanup_targets(session, arbitrary_workspace, output)

    def test_RenderLintCleanup_cleanup_rejects_disjoint_workspace_without_session_ownership(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            workspace = root / "ordinary-workspace"
            workspace.mkdir()
            (workspace / "notes.txt").write_text("user owned\n", encoding="utf-8")
            output = root / "maps" / "feature-map.md"
            output.parent.mkdir()
            with self.assertRaisesRegex(self.tool.ContractError, "session ownership"):
                self.tool.validate_cleanup_targets(workspace, None, output)

    def test_RenderLintCleanup_cleanup_rejects_spoofed_remote_prefix_without_session_registration(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            project = root / "project"
            project.mkdir()
            output = root / "maps" / "feature-map.md"
            output.parent.mkdir()
            session_root = root / "session"
            self.tool.init_session(
                {
                    "source_kind": "local",
                    "project_source": str(project),
                    "output_path": str(output),
                    "output_language": "English",
                    "requested_ref": None,
                },
                session_root,
            )
            spoofed_remote = root / "feature-map-remote-spoofed" / "clone"
            spoofed_remote.mkdir(parents=True)
            (spoofed_remote / ".git").mkdir()
            with self.assertRaisesRegex(self.tool.ContractError, "registered by session"):
                self.tool.validate_cleanup_targets(session_root, spoofed_remote, output)

    def test_RenderLintCleanup_remote_cleanup_registration_does_not_write_into_analyzed_clone(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            remote = root / "feature-map-remote-owned" / "clone"
            remote.parent.mkdir()
            create_git_repository(remote)
            run_git(remote, "remote", "add", "origin", "https://example.invalid/org/repo.git")
            output = root / "maps" / "feature-map.md"
            output.parent.mkdir()
            session_root = root / "session"
            self.tool.init_session(
                {
                    "source_kind": "git",
                    "project_source": "https://example.invalid/org/repo.git",
                    "analysis_root": str(remote),
                    "evidence_base": str(remote),
                    "output_path": str(output),
                    "output_language": "English",
                    "requested_ref": None,
                    "temporary_analysis_root": True,
                },
                session_root,
            )
            self.assertFalse((remote / ".git" / "feature-map-cleanup-owner.json").exists())
            self.assertEqual(
                self.tool.validate_cleanup_targets(session_root, remote, output),
                [str(session_root.resolve()), str(remote.resolve())],
            )

    def test_RenderLintCleanup_render_lint_publish_uses_exact_digest_and_atomic_output(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot, _, snapshot_path, graph_path, draft_path = self.cli_case(root)
            common = ["--session-root", str(snapshot["session_root"]), "--snapshot", str(snapshot_path), "--graph", str(graph_path)]
            self.assertEqual(self.tool.main(["render", *common, "--draft", str(draft_path)]), 0)
            rendered = draft_path.read_bytes()
            self.assertFalse(Path(str(snapshot["output_path"])).exists())
            self.assertEqual(self.tool.main(["lint", *common, "--markdown", str(draft_path)]), 0)
            self.assertEqual(self.tool.main(["render", *common, "--draft", str(draft_path), "--publish"]), 0)
            self.assertEqual(Path(str(snapshot["output_path"])).read_bytes(), rendered)
            session = self.tool.load_session(Path(str(snapshot["session_root"])))
            artifacts = list(session["artifact_registry"].values())
            linted = next(item for item in artifacts if item.get("artifact_type") == "linted_output")
            self.assertEqual(linted["status"], "PUBLISHED_ATOMIC")
            self.assertEqual(
                {field: linted.get(field) for field in (
                    "schema_version",
                    "producing_phase",
                    "decision_dependencies",
                    "task_dependencies",
                    "role_dependencies",
                    "revision",
                )},
                {
                    "schema_version": 1,
                    "producing_phase": "RENDER",
                    "decision_dependencies": [],
                    "task_dependencies": [],
                    "role_dependencies": [],
                    "revision": 1,
                },
            )

    def test_RenderLintCleanup_lint_failure_preserves_existing_output_and_publish_requires_exact_linted_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot, _, snapshot_path, graph_path, draft_path = self.cli_case(root)
            common = ["--session-root", str(snapshot["session_root"]), "--snapshot", str(snapshot_path), "--graph", str(graph_path)]
            self.assertEqual(self.tool.main(["render", *common, "--draft", str(draft_path)]), 0)
            output = Path(str(snapshot["output_path"]))
            output.write_bytes(b"preserve me\n")
            draft_path.write_text(draft_path.read_text(encoding="utf-8") + "\nTBD\n", encoding="utf-8")
            self.assertEqual(self.tool.main(["lint", *common, "--markdown", str(draft_path)]), 2)
            self.assertEqual(self.tool.main(["render", *common, "--draft", str(draft_path), "--publish"]), 3)
            self.assertEqual(output.read_bytes(), b"preserve me\n")

    def test_RenderLintCleanup_publish_preserves_competing_file_created_after_reservation_check(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            draft = root / "draft.md"
            output = root / "feature-map.md"
            draft_bytes = b"# Linted feature map\n"
            competitor_bytes = b"user-created collision\n"
            draft.write_bytes(draft_bytes)
            expected_digest = hashlib.sha256(draft_bytes).hexdigest()
            real_mkstemp = self.tool.tempfile.mkstemp

            def inject_collision(*args: object, **kwargs: object) -> tuple[int, str]:
                descriptor, temporary_name = real_mkstemp(*args, **kwargs)
                output.write_bytes(competitor_bytes)
                return descriptor, temporary_name

            with mock.patch.object(self.tool.tempfile, "mkstemp", side_effect=inject_collision):
                with self.assertRaisesRegex(self.tool.ContractError, "reservation"):
                    self.tool._publish_linted_bytes(draft, output, expected_digest)
            self.assertEqual(output.read_bytes(), competitor_bytes)

    def test_RenderLintCleanup_publish_retries_transient_windows_file_identity_observation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            draft = root / "draft.md"
            output = root / "feature-map.md"
            draft_bytes = b"# Linted feature map\n"
            draft.write_bytes(draft_bytes)
            expected_digest = hashlib.sha256(draft_bytes).hexdigest()
            real_stat = self.tool.Path.stat
            transient_observations = 0
            resolved_output = output.resolve()

            def transient_stat(path: Path, *args: object, **kwargs: object) -> object:
                nonlocal transient_observations
                observed = real_stat(path, *args, **kwargs)
                if Path(path) == resolved_output and observed.st_size == 32 and transient_observations < 2:
                    transient_observations += 1
                    class TransientStat:
                        st_dev = observed.st_dev
                        st_ino = observed.st_ino + 1
                    return TransientStat()
                return observed

            with mock.patch.object(self.tool.Path, "stat", transient_stat):
                self.tool._publish_linted_bytes(draft, output, expected_digest)
            self.assertEqual(transient_observations, 2)
            self.assertEqual(output.read_bytes(), draft_bytes)

    def test_RenderLintCleanup_snapshot_drift_exits_four_before_render_or_publish(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            snapshot, _, snapshot_path, graph_path, draft_path = self.cli_case(root)
            common = ["--session-root", str(snapshot["session_root"]), "--snapshot", str(snapshot_path), "--graph", str(graph_path)]
            project_file = Path(str(snapshot["analysis_root"])) / "src" / "example.py"
            project_file.write_text("drift\n", encoding="utf-8")
            self.assertEqual(self.tool.main(["render", *common, "--draft", str(draft_path)]), 4)
            self.assertFalse(draft_path.exists())


if __name__ == "__main__":
    unittest.main()
