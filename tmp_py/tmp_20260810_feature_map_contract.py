#!/usr/bin/env python3
"""Static contract checks for the Feature Map Skill entry point."""

from __future__ import annotations

import ast
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SKILL_PATH = ROOT / "skills" / "snap-feature-map" / "SKILL.md"
LAUNCHER_PATH = ROOT / "skills" / "snap-feature-map" / "agents" / "openai.yaml"
ANALYSIS_PROTOCOL_PATH = (
    ROOT / "skills" / "snap-feature-map" / "references" / "analysis-protocol.md"
)
DISCOVERY_PLAYBOOK_PATH = (
    ROOT / "skills" / "snap-feature-map" / "references" / "discovery-playbook.md"
)
EVIDENCE_MODEL_PATH = ROOT / "skills" / "snap-feature-map" / "references" / "evidence-model.md"
DIALOGUE_STATE_MACHINE_PATH = (
    ROOT / "skills" / "snap-feature-map" / "references" / "dialogue-state-machine.md"
)
INVESTIGATION_CONTRACT_PATH = (
    ROOT / "skills" / "snap-feature-map" / "references" / "investigation-contract.md"
)
OUTPUT_CONTRACT_PATH = (
    ROOT / "skills" / "snap-feature-map" / "references" / "output-contract.md"
)
TOOL_PATH = ROOT / "skills" / "snap-feature-map" / "scripts" / "feature_map_tool.py"
TOOL_CONTRACT_PATH = ROOT / "tmp_py" / "tmp_20260810_feature_map_tool_contract.py"
SESSION_SCHEMA_PATH = ROOT / "skills" / "snap-feature-map" / "scripts" / "session.schema.json"
GRAPH_SCHEMA_PATH = ROOT / "skills" / "snap-feature-map" / "scripts" / "feature_graph.schema.json"

EXPECTED_FRONTMATTER = """name: snap-feature-map
description: Use when mapping, inventorying, discovering, or documenting all product functionality in an existing local directory or Git repository, especially when roles, channels, runtime wiring, evidence, feature states, confidence, or coverage must be reconciled into one Markdown feature map."""

EXPECTED_LAUNCHER = (
    'interface:\n'
    '  display_name: "Feature Map"\n'
    '  short_description: "Map product functionality from project evidence"\n'
    '  default_prompt: "Use $snap-feature-map to analyze an existing local directory or Git '
    'repository and produce an evidence-backed Markdown product feature map."'
)

EXPECTED_REFERENCES = {
    "references/analysis-protocol.md",
    "references/dialogue-state-machine.md",
    "references/evidence-model.md",
    "references/discovery-playbook.md",
    "references/investigation-contract.md",
    "references/output-contract.md",
}

EXPECTED_PHASES = (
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

EXPECTED_PHASE_MAPPING = (
    (
        "INPUT_CONFIRMATION",
        ("references/analysis-protocol.md", "references/dialogue-state-machine.md"),
        ("doctor", "session-init"),
    ),
    (
        "SNAPSHOT",
        ("references/analysis-protocol.md", "references/dialogue-state-machine.md"),
        ("snapshot",),
    ),
    ("GOVERNANCE", ("references/analysis-protocol.md",), ("session-record",)),
    (
        "INVENTORY",
        ("references/analysis-protocol.md", "references/discovery-playbook.md"),
        ("inventory",),
    ),
    (
        "INITIAL_RECONNAISSANCE",
        ("references/investigation-contract.md", "references/discovery-playbook.md"),
        ("validate-packet",),
    ),
    (
        "PRODUCT_MODEL",
        ("references/evidence-model.md", "references/investigation-contract.md"),
        ("session-record",),
    ),
    (
        "INVESTIGATION_PLANNING",
        ("references/investigation-contract.md", "references/dialogue-state-machine.md"),
        ("session-record",),
    ),
    (
        "DOMAIN_INVESTIGATION",
        (
            "references/investigation-contract.md",
            "references/discovery-playbook.md",
            "references/evidence-model.md",
        ),
        ("validate-packet",),
    ),
    ("NORMALIZATION", ("references/evidence-model.md",), ("validate-graph",)),
    (
        "EVIDENCE_ADJUDICATION",
        ("references/evidence-model.md", "references/analysis-protocol.md"),
        ("validate-graph",),
    ),
    (
        "DEEP_RESEARCH",
        ("references/investigation-contract.md", "references/evidence-model.md"),
        ("validate-packet", "validate-graph"),
    ),
    ("OMISSION_AUDIT", ("references/investigation-contract.md",), ("validate-packet",)),
    (
        "FINAL_VALIDATION",
        (
            "references/analysis-protocol.md",
            "references/evidence-model.md",
            "references/output-contract.md",
        ),
        ("snapshot", "validate-graph"),
    ),
    (
        "RENDER",
        ("references/output-contract.md", "references/analysis-protocol.md"),
        ("render", "lint"),
    ),
    (
        "COMPLETE",
        (
            "references/dialogue-state-machine.md",
            "references/output-contract.md",
            "references/analysis-protocol.md",
        ),
        ("session-checkpoint",),
    ),
)

EXPECTED_TOOL_COMMANDS = (
    "doctor",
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
)

EXPECTED_LOOP = """load session -> validate snapshot -> session-status -> session-next
-> load only phase-required references and graph slice
-> perform one allowed action -> session-record -> session-checkpoint -> respond"""

EXPECTED_FEATURE_STATES = (
    "Implemented",
    "Partially implemented",
    "Declared",
    "Planned",
    "Disabled or deprecated",
    "Uncertain or conflicting",
)

EXPECTED_CONFIDENCE_LEVELS = ("High", "Medium", "Low")

EXPECTED_DISCOVERY_SURFACES = (
    "Web",
    "admin",
    "API",
    "RPC/schema",
    "webhook",
    "CLI",
    "SDK",
    "plugin",
    "job",
    "event",
    "consumer",
    "notification",
    "import/export",
    "integration",
    "permissions",
    "flags",
    "builds",
    "versions",
    "platforms",
    "state machines",
    "data effects",
    "external effects",
    "documents",
)

EXPECTED_CHAIN_STAGES = (
    "entry",
    "role-and-permission",
    "trigger-and-preconditions",
    "business-rules",
    "data-and-state-changes",
    "external-side-effects",
    "success-failure-and-boundary-results",
    "test-or-contract-evidence",
)

EXPECTED_BLOCKED_REASONS = (
    "PERMISSION_DENIED",
    "UNREADABLE_OR_CORRUPT_CONTENT",
    "MISSING_DEPENDENCY_OR_GENERATED_CONTENT",
    "MISSING_SUBMODULE_OR_LFS_DATA",
    "UNAUTHORIZED_EXECUTION",
    "UNAVAILABLE_EXTERNAL_SOURCE",
)

EXPECTED_FOCUS_FIELDS = (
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
)

EXPECTED_DECISION_FIELDS = (
    "decision_id",
    "decision_key",
    "question",
    "original_answer",
    "conclusion",
    "affected_phases",
    "decision_dependencies",
    "revision",
    "valid",
    "confirmed_at",
    "supersedes_decision_id",
)

EXPECTED_ARTIFACT_FIELDS = (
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
)

EXPECTED_TASK_FIELDS = (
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

EXPECTED_PACKET_FIELDS = (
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

EXPECTED_TASK_STATUSES = (
    "PLANNED",
    "READY",
    "RUNNING",
    "WAITING_PERMISSION",
    "SUBMITTED",
    "CORRECTION_REQUESTED",
    "REFERRED",
    "ACCEPTED",
    "BLOCKED",
)

EXPECTED_INVESTIGATION_TERMINALS = (
    "MAPPED",
    "TECHNICAL_ONLY",
    "DEPRECATED",
    "EXCLUDED",
    "BLOCKED",
    "UNRESOLVED",
)

EXPECTED_PRIMARY_CONTAINERS = (
    "CURRENT_FEATURE",
    "NON_CURRENT_FUNCTION",
    "ISOLATED_EVIDENCE",
)

EXPECTED_HIGH_IMPACT_RISKS = (
    "authorization-and-tenant-isolation",
    "money-or-billing",
    "irreversible-data-operations",
    "security-and-privacy",
    "critical-approval",
    "major-external-state-transitions",
)

EXPECTED_OUTPUT_SECTIONS = (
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

EXPECTED_FEATURE_FIELDS = (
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

EXPECTED_EVIDENCE_FIELDS = (
    "evidence_id",
    "snapshot_id",
    "path",
    "symbol",
    "line_start",
    "line_end",
    "evidence_type",
    "claim_ids",
)


def read_required(path: Path) -> str:
    if not path.is_file():
        raise AssertionError(f"Missing required file: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def split_skill(text: str) -> tuple[str, str]:
    match = re.fullmatch(r"---\r?\n(.*?)\r?\n---\r?\n(.*)", text, re.DOTALL)
    if match is None:
        raise AssertionError("SKILL.md must have one leading YAML frontmatter block")
    return match.group(1), match.group(2)


def normalize_prose(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def read_python_constant(path: Path, name: str) -> object:
    tree = ast.parse(read_required(path), filename=str(path))
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            continue
        value = node.value
        if (
            isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name)
            and value.func.id == "frozenset"
            and len(value.args) == 1
            and not value.keywords
        ):
            return frozenset(ast.literal_eval(value.args[0]))
        return ast.literal_eval(value)
    raise AssertionError(f"Missing Python constant {name} in {path.relative_to(ROOT)}")


def read_json_object(path: Path) -> dict[str, object]:
    payload = json.loads(read_required(path))
    if not isinstance(payload, dict):
        raise AssertionError(f"Expected JSON object: {path.relative_to(ROOT)}")
    return payload


class ReferenceContractMixin:
    reference_path: Path

    def reference_text(self) -> str:
        return read_required(self.reference_path)

    def assert_reference_clauses(self, *clauses: str) -> None:
        normalized = normalize_prose(self.reference_text())
        for clause in clauses:
            with self.subTest(clause=clause):
                self.assertIn(normalize_prose(clause), normalized)

    def assert_reference_headings(self, *headings: str) -> None:
        text = self.reference_text()
        actual = tuple(re.findall(r"^## (.+)$", text, re.MULTILINE))
        self.assertEqual(actual, headings)

    def assert_enum_values(self, *values: str) -> None:
        text = self.reference_text()
        for value in values:
            with self.subTest(value=value):
                self.assertRegex(text, rf"`{re.escape(value)}`")

    def assert_table_first_column(self, header: str, values: tuple[str, ...]) -> None:
        text = self.reference_text()
        pattern = re.compile(
            rf"^\| {re.escape(header)} \|.*\r?\n"
            rf"^\| [-: ]+\|.*\r?\n"
            rf"((?:^\|.*\r?\n)+)",
            re.MULTILINE,
        )
        match = pattern.search(text)
        self.assertIsNotNone(match, f"Missing Markdown table headed by {header}")
        actual = tuple(
            row.group(1)
            for row in re.finditer(r"^\| `([^`]+)` \|", match.group(1), re.MULTILINE)
        )
        self.assertEqual(actual, values)


class AnalysisProtocolContract(ReferenceContractMixin, unittest.TestCase):
    reference_path = ANALYSIS_PROTOCOL_PATH

    def test_structure_separates_orchestration_responsibilities(self) -> None:
        self.assert_reference_headings(
            "Contents",
            "Input and address confirmation",
            "Safe acquisition and snapshot",
            "Governance and deterministic inventory",
            "Permission-bearing actions",
            "Artifact lineage and transactional writes",
            "Failure, retry, and invalidation",
            "Degraded modes and completion",
            "Final validation, render, and cleanup",
        )

    def test_address_and_snapshot_contract_is_complete(self) -> None:
        self.assert_reference_clauses(
            "Keep project_source, analysis_root, session_root, output_path, and evidence_base "
            "as distinct normalized addresses",
            "For local input, read the working tree in place, include stable uncommitted content, "
            "and never switch, reset, clean, or otherwise alter the repository",
            "For Git-address input, resolve the requested ref or remote default branch to one exact "
            "commit in an isolated temporary clone",
            "Record the credential-free source address, requested ref, resolved branch, tag, or "
            "commit, exact commit ID, shallow status, submodule availability, Git LFS availability, "
            "dirty state, uncommitted-content inclusion, and start and completion stability",
            "For non-Git input, identify the snapshot with a deterministic ordinary-file manifest "
            "fingerprint plus every newest project-relative path and its ISO 8601 modification time",
            "Use identical exclusions for the initial and final non-Git scans",
            "Do not initialize missing submodules or Git LFS content without explicit user approval",
            "Never combine results from different snapshots",
        )

    def test_governance_permission_and_external_access_boundaries(self) -> None:
        self.assert_reference_clauses(
            "Read AGENTS.md, README files, contributor guidance, workspace configuration, and "
            "project-designated sources of truth before interpretation",
            "The main Agent executes or mediates every permission-bearing action",
            "Subagents never install dependencies, build, run tests, start services, execute "
            "repository or project scripts, expand assigned scope, directly address the user, or "
            "access external sources without approval",
            "Ask separately before installing dependencies, building, running tests, starting "
            "services, or running repository scripts",
            "External source access always requires an explicit user decision",
            "Human review is non-blocking by default and occurs only after required deep research",
        )

    def test_artifact_failure_and_degradation_contract_matches_state_model(self) -> None:
        self.assert_reference_clauses(
            "Every internal artifact records session_id, snapshot_id, schema_version, "
            "producing_phase, decision_dependencies, task_dependencies, and artifact_revision",
            "Every failure records failure_id, phase and time, operation and scope, redacted error "
            "summary, severity, retry eligibility, affected roles, domains, surfaces, evidence, and "
            "artifacts, user-decision requirement, resolution state, and invalidated downstream "
            "artifacts",
            "Record source coverage, investigation mode, omission audit, validation, external "
            "evidence, and snapshot status as independent degradation dimensions",
            "Ask for explicit approval before losing a core source area, state enforcement, "
            "independent investigation, or independent omission audit",
            "Retry only idempotent, plausibly transient operations",
            "An upstream change invalidates every dependent graph section, audit, statistic, and draft",
        )
        self.assert_enum_values(
            "CRITICAL",
            "MAJOR",
            "MINOR",
            "NOTICE",
            "RESOLVED",
            "WAITING_USER",
            "DEGRADED_APPROVED",
            "INVALIDATED",
            "TERMINAL",
            "CLEANUP_PENDING",
        )

    def test_final_validation_render_and_cleanup_preserve_output(self) -> None:
        self.assert_reference_clauses(
            "`CAPTURE_INITIAL_SNAPSHOT`: write the returned `request_template` to the returned request path, run the returned `snapshot` command template, then run the returned `session-resume` template",
            "Never substitute an evaluator or host source fingerprint for this canonical snapshot",
            "`BUILD_INVENTORY`: run the returned deterministic `inventory` command arguments and do not synthesize inventory fields manually",
            "`RECORD_FINAL_VALID_FEATURE_GRAPH`: record the returned current-snapshot graph artifact unchanged",
            "`RENDER_DRAFT`, `LINT_DRAFT`, and `PUBLISH_MARKDOWN`: execute the returned command arguments in that exact order",
            "Validate the session, task graph, evidence graph, feature IDs, evidence, chain_coverage, "
            "state, confidence, coverage, and statistics",
            "Render and lint a temporary Markdown file before atomically moving it to output_path",
            "Delete only the exact validated session_root and temporary remote analysis_root",
            "Never delete, overwrite, or include output_path in cleanup",
            "If cleanup fails, retain the final Markdown and record CLEANUP_PENDING with the exact "
            "validated residual path",
        )

    def test_opposite_or_unsafe_orchestration_semantics_are_absent(self) -> None:
        normalized = normalize_prose(self.reference_text())
        forbidden = (
            r"subagents (?:may|can|must) (?:install dependencies|build|run tests|start services|execute repository or project scripts|directly address the user)",
            r"external source access (?:never|does not|doesn't|must not) require .*user decision",
            r"(?:may|can|must) (?:combine|merge) results from different snapshots",
            r"human review (?:is|remains|must be) blocking by default",
            r"(?:enter|accept|use) .*degraded mode without approval",
            r"cleanup (?:may|can|must) .*output_path",
        )
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertNotRegex(normalized, re.compile(pattern))


class DiscoveryPlaybookContract(ReferenceContractMixin, unittest.TestCase):
    reference_path = DISCOVERY_PLAYBOOK_PATH

    def test_structure_separates_discovery_responsibilities(self) -> None:
        self.assert_reference_headings(
            "Contents",
            "Discovery loop",
            "Top-down product-entry tracing",
            "Bottom-up runtime-wiring tracing",
            "Surface checklist",
            "Reachability and dead-code search",
            "Documents, roles, conditions, and old maps",
            "Exclusions, blocked scope, and coverage",
        )

    def test_two_direction_discovery_and_required_surfaces(self) -> None:
        self.assert_reference_clauses(
            "Trace both product-entry chains and runtime-wiring chains for every candidate domain",
            "Top-down discovery starts from product-visible entries and follows role and permission, "
            "trigger and preconditions, business rules, data and state effects, external effects, "
            "observable results, and failure boundaries",
            "Bottom-up discovery starts from runtime registrations, exports, consumers, jobs, events, "
            "configuration, and supported builds and traces toward a product actor, goal, business "
            "object, and observable result",
        )
        self.assert_table_first_column("Surface", EXPECTED_DISCOVERY_SURFACES)

    def test_reachability_documents_roles_conditions_and_old_maps(self) -> None:
        self.assert_reference_clauses(
            "Search routes, APIs, commands, SDK exports, plugin registration, scheduled jobs, event "
            "subscriptions, message consumers, framework discovery, startup registration, and calls "
            "from another reachable production chain",
            "Before calling implementation dead code, check production callers, registration, exports, "
            "supported builds, configuration, reflection or dynamic loading, and external invocation surfaces",
            "Use production code and runtime wiring for current behavior",
            "Use documents for product_intent and intent_delta, never to override reachable, non-dead "
            "production behavior",
            "Treat roles as a first-class discovery axis rather than an availability condition",
            "Record version, platform, deployment, configuration, feature flag, license, plan, and "
            "edition separately from roles and state",
            "Treat old feature-map*.md files as non-authoritative leads only",
        )

    def test_exclusions_blocked_taxonomy_and_coverage_are_explicit(self) -> None:
        self.assert_reference_clauses(
            "Exclude third-party dependencies, version-control metadata, caches, build outputs, "
            "coverage results, generated files, and large binaries from deep analysis by default",
            "Still inspect manifests, lock files, build configuration, and deployment configuration",
            "Every inventoried product surface receives exactly one terminal classification",
            "For blocked items, record reason_category, affected_paths, affected_surfaces, roles, "
            "domains, affected_claim_ids, evidence_chain_ids, attempted_static_alternatives, "
            "residual_impact, and supporting_ids",
        )
        self.assert_enum_values(*EXPECTED_BLOCKED_REASONS)


class EvidenceModelContract(ReferenceContractMixin, unittest.TestCase):
    reference_path = EVIDENCE_MODEL_PATH

    def test_structure_separates_evidence_responsibilities(self) -> None:
        self.assert_reference_headings(
            "Contents",
            "Semantic feature identity and granularity",
            "Primary containers",
            "Feature and role records",
            "Executable normalization",
            "Current behavior and product intent",
            "Reachability, dead code, and chain coverage",
            "State and confidence adjudication",
            "Evidence hierarchy, conflicts, and sensitivity",
        )

    def test_feature_identity_containers_and_required_fields(self) -> None:
        self.assert_reference_clauses(
            "Identify a feature by role or system actor + product goal + business object + observable result",
            "The smallest feature is an independently verifiable product behavior",
            "Normalize the same product outcome across Web, API, CLI, SDK, and plugin channels into one feature",
            "Preserve channel-specific entries, rules, failures, and implementation states as subdetails",
            "Assign each feature or evidence item to exactly one primary container",
            "Current feature tree contains reachable Implemented and Partially implemented functions",
            "Non-current function register contains product-identified functions that are not currently usable",
            "Isolated evidence register contains implementation or artifacts that do not establish an "
            "independently verifiable product function",
            "Every detailed feature records feature_id, name, feature_type, domain, roles, system_actor, "
            "product_goal, business_object, observable_result, surfaces, state, confidence, "
            "current_behavior, product_intent, intent_delta, production_reachability, "
            "dead_code_assessment, chain_coverage, availability_conditions, paths, interactions, "
            "data_state_effects, external_side_effects, evidence_groups, evidence_refs, "
            "contrary_evidence_refs, coverage_refs, and unknowns",
        )

    def test_role_catalog_and_placeholder_lifecycle_are_first_class(self) -> None:
        self.assert_reference_clauses(
            "The role catalog records role_id, name, actor_type, responsibilities, goals, permissions, "
            "data_scope, accessible_domains, common_features, distinct_features, evidence_refs, "
            "placeholder, and investigation_status",
            "Create a stable placeholder role when a material role or permission branch is proven but "
            "the actor remains unidentified",
            "Keep a placeholder separate from generic users, administrators, and system actors",
            "After focused role investigation, keep confidence Low while the actor remains unidentified",
            "When evidence identifies the actor, supersede or merge the placeholder and invalidate "
            "dependent role matrices, feature splits, statistics, and rendered sections before recomputing them",
        )

    def test_executable_normalization_uses_the_runtime_graph_contract(self) -> None:
        self.assert_reference_clauses(
            "`INITIALIZE_FEATURE_GRAPH_DRAFT` is a deterministic state action",
            "`NORMALIZE_FEATURE_SURFACE` is the executable semantic unit",
            "Normalize exactly the named authoritative surface in one work cycle",
            "Only after every authoritative surface has a terminal record may the workflow enter graph validation",
            "When a later accepted packet is absent from the current graph, `NORMALIZE_ACCEPTED_PACKET_DELTA` precedes surface-by-surface work",
            "Do not erase the first reconnaissance or rebuild the graph from the remediation packet",
            "The normalization action is complete only after accepted packet evidence has been synthesized into canonical evidence, roles, surfaces, current or non-current features, isolated evidence where needed, terminal investigation items, reverse references, and reconciled coverage counts",
            "Do not validate or record the graph while it still contains template markers",
            "Every accepted packet remains immutable inside `accepted_packets`; normalization deduplicates product capabilities without rewriting Subagent evidence",
            "Every detailed feature also records `material_conflicts` and `high_impact_assessment`; the latter binds the main-Agent risk decision, canonical risk categories, second-investigation decision, and rationale",
            "Use `item_templates` and `enum_contract` as the executable shape and vocabulary for every nested record",
            "When `session-next` returns `REPAIR_GRAPH_MECHANICS`, run its exact command as one state action",
            "The deterministic tool may derive only canonical evidence reverse links, reconciled counts, unambiguous feature-to-investigation-item coverage links, and owner-task assignment bookkeeping",
            "It must not choose feature identity, state, confidence, role meaning, terminal classification, conflict materiality, or any other product semantics",
            "For `CORRECT_FEATURE_GRAPH`, correct every returned `validation_errors` entry in the same action, then run `validate-graph` and checkpoint before responding",
            "For `RECORD_VALID_FEATURE_GRAPH`, record `artifact_event_template` unchanged and checkpoint before transitioning to deep research",
        )

    def test_reachability_chain_state_and_confidence_rules_are_complete(self) -> None:
        self.assert_reference_clauses(
            "Every detailed feature has exactly eight chain_coverage stages",
            "Each stage is exactly SUPPORTED, NOT_APPLICABLE, MISSING, or UNKNOWN",
            "Any material UNKNOWN stage prevents High confidence and enters deep research",
            "Low confidence always enters deep research before final output",
            "A code-versus-document mismatch is intent_delta rather than Uncertain or conflicting by itself",
            "Availability conditions include version, platform, deployment, configuration, feature "
            "flag, license, plan, and edition and remain separate from roles and feature state",
        )
        self.assert_enum_values(*EXPECTED_CHAIN_STAGES)
        self.assert_table_first_column("State", EXPECTED_FEATURE_STATES)
        self.assert_table_first_column("Confidence", EXPECTED_CONFIDENCE_LEVELS)

    def test_evidence_priority_hierarchy_conflicts_and_sensitivity(self) -> None:
        self.assert_reference_clauses(
            "Prioritize reachable production surface or runtime registration, production call chain "
            "and runtime configuration, supported build, deployment, and availability conditions, "
            "executable tests or contracts, product documents, then naming or structural inference",
            "Every material feature claim has direct evidence or a named evidence group containing direct evidence",
            "Give each canonical evidence reference one stable evidence_id and attach claim_ids without "
            "duplicating the evidence record",
            "An inherited interaction must share the same verified call chain and have no independent "
            "state, permission, data, failure, or external-side-effect claim",
            "Preserve both sides of comparable production conflicts and equal-authority product-intent conflicts",
            "Every evidence path is relative to evidence_base and remote evidence is bound to the analyzed commit",
            "Never copy secrets, tokens, keys, credentials, or personal data into evidence",
        )

    def test_opposite_evidence_semantics_are_absent(self) -> None:
        normalized = normalize_prose(self.reference_text())
        forbidden = (
            r"documents? (?:override|replace|supersede) .*current_behavior",
            r"roles? (?:are|is) (?:only|just|merely) .*availability condition",
            r"low confidence .*skip(?:s)? deep research",
            r"test-only evidence .*establishes? .*current function",
            r"(?:merge|combine) (?:web|api|cli|sdk|plugin).*different product outcome",
            r"(?:may|can|must) copy .*?(?:secrets|tokens|keys|credentials|personal data).*evidence",
        )
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertNotRegex(normalized, re.compile(pattern))


class DialogueStateMachineContract(ReferenceContractMixin, unittest.TestCase):
    reference_path = DIALOGUE_STATE_MACHINE_PATH

    def test_structure_separates_cross_turn_responsibilities(self) -> None:
        self.assert_reference_headings(
            "Contents",
            "Session authority and bootstrap",
            "Focus lock and decision register",
            "One pending question",
            "Per-turn protocol",
            "Phase transitions",
            "Supersession and targeted invalidation",
            "Artifact lineage and recovery",
        )

    def test_session_bootstrap_focus_and_fresh_agent_recovery(self) -> None:
        self.assert_reference_clauses(
            "Create the bootstrap session with session-init as soon as project_source is available; "
            "unresolved optional input remains represented by pending_question",
            "Across turns, session.json and checkpoint.jsonl, not conversation memory, are authoritative",
            "A fresh Agent runs session-resume, validates the snapshot, then runs session-status and "
            "session-next before interpreting or acting",
            "Restore focus_lock, current_phase, decisions, pending_question, task_registry, artifact_registry, "
            "degradations, and invalidations from the session",
            "Retain valid permission and external-access decisions and resolved task permissions; never ask "
            "the same valid decision again",
        )
        self.assert_table_first_column("Focus field", EXPECTED_FOCUS_FIELDS)

    def test_decisions_one_question_and_per_turn_protocol(self) -> None:
        self.assert_table_first_column("Decision field", EXPECTED_DECISION_FIELDS)
        self.assert_reference_clauses(
            "Allow at most one pending_question and record question-opened before asking the user",
            "When pending_question exists, interpret the next user answer only against its decision_key and prompt",
            "Load only the active phase references and a bounded graph slice for the active domain or task",
            "Perform exactly one action returned or permitted by session-next, persist it with session-record, "
            "then run session-checkpoint before every response",
            "A response never precedes its checkpoint",
        )

    def test_legal_phase_order_and_transition_gates(self) -> None:
        self.assert_table_first_column("Phase", EXPECTED_PHASES)
        self.assert_reference_clauses(
            "session-transition permits only the exact next phase in canonical order",
            "A pending_question blocks every phase transition",
            "PRODUCT_MODEL requires an ACCEPTED reconnaissance artifact",
            "NORMALIZATION requires a CLOSED investigation_plan artifact",
            "OMISSION_AUDIT requires every low-confidence, conflict, and required high-impact task to be ACCEPTED",
            "FINAL_VALIDATION requires a comparative omission_audit with outcome CLEAR",
            "RENDER requires snapshot_stable true and a VALID feature_graph",
            "COMPLETE requires linted_output with status PUBLISHED_ATOMIC",
        )

    def test_supersession_invalidation_and_artifact_lineage_are_targeted(self) -> None:
        self.assert_table_first_column("Artifact field", EXPECTED_ARTIFACT_FIELDS)
        self.assert_reference_clauses(
            "A conflicting answer does not silently replace a valid decision; ask whether to supersede it",
            "Record decision-superseded with the current valid decision ID, create a new revision, and invalidate "
            "only artifacts and tasks whose declared dependencies match the superseded decision",
            "Snapshot drift invalidates snapshot-dependent artifacts and tasks; never combine snapshots",
            "Do not restart from conversation recall or discard unrelated valid decisions",
            "schema_version is exactly 1, producing_phase is the current canonical phase, and revision and "
            "artifact_revision are explicit",
            "Invalidated artifacts and tasks are never consumed by later phases",
        )

    def test_opposite_cross_turn_semantics_are_absent(self) -> None:
        normalized = normalize_prose(self.reference_text())
        forbidden = (
            r"conversation memory (?:is|remains|becomes) authoritative",
            r"(?:may|can|must) ask (?:more than|multiple) .*pending questions",
            r"respond before .*session-checkpoint",
            r"(?:restart|reset) (?:the )?(?:whole|entire) analysis .*conversation",
            r"invalidated artifacts? (?:may|can|must) be (?:read|consumed|reused)",
            r"producing_phase (?:may|can|must) (?:differ|not match) .*current",
        )
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertNotRegex(normalized, re.compile(pattern))


class InvestigationContract(ReferenceContractMixin, unittest.TestCase):
    reference_path = INVESTIGATION_CONTRACT_PATH

    def test_structure_separates_investigation_responsibilities(self) -> None:
        self.assert_reference_headings(
            "Contents",
            "Reconnaissance and planning",
            "Investigation-item ownership",
            "Main-Agent task contract",
            "Subagent packet contract",
            "Permissions and hard boundaries",
            "Task lifecycle, referrals, and waves",
            "Low-confidence and independent research",
            "Human review and omission audit",
            "Convergence",
        )

    def test_reconnaissance_precedes_semantic_fanout(self) -> None:
        self.assert_reference_clauses(
            "After deterministic inventory, dispatch exactly one reconnaissance Subagent before any ordinary "
            "domain Subagent",
            "Reconnaissance covers candidate products, roles, domains, surfaces, integrations, flags, and system capabilities",
            "Trace at least one representative end-to-end chain for every candidate domain",
            "The main Agent compares the reconnaissance packet with deterministic inventory before deciding fanout",
            "A small monolith may use zero ordinary domain Subagents after reconnaissance",
            "The main Agent sizes and partitions tasks by product semantics, never by file count or directory layout",
        )

    def test_investigation_items_have_runtime_ownership_and_terminals(self) -> None:
        self.assert_table_first_column("Item terminal", EXPECTED_INVESTIGATION_TERMINALS)
        self.assert_table_first_column("Primary container", EXPECTED_PRIMARY_CONTAINERS)
        self.assert_reference_clauses(
            "Every investigation item has exactly one owner_task_id",
            "Every item records item_id, item_type, owner_task_id, terminal_classification, primary_container, and primary_id",
            "Secondary tasks may contribute evidence but never replace the primary owner",
            "A BLOCKED item records the complete blocked-impact taxonomy and supporting IDs",
        )

    def test_task_and_packet_shapes_match_current_runtime(self) -> None:
        self.assert_table_first_column("Task field", EXPECTED_TASK_FIELDS)
        self.assert_table_first_column("Packet field", EXPECTED_PACKET_FIELDS)
        self.assert_reference_clauses(
            "Task protocol_version is exactly 1.0 and every task belongs to the current session_id and snapshot_id",
            "Packet schema_version is exactly 1 and protocol_version is exactly 1.0",
            "A packet reports suggested_state and suggested_confidence only; the main Agent assigns global feature IDs "
            "and makes every final state and confidence judgment",
            "validate-packet rejects missing fields, cross-snapshot evidence, unauthorized paths or commands, and "
            "evidence outside primary_scope or authorized_lookup_scope",
            "Every referral emitted by a packet has classification PENDING_MAIN until the main Agent classifies it",
        )

    def test_runtime_guidance_is_executable_without_reverse_engineering(self) -> None:
        self.assert_reference_clauses(
            "Treat `session-next` as the executable authority for the next state action",
            "When `session-next` returns `event_template`, write that exact object to the event file and change only fields explicitly marked for main-Agent input",
            "The initial reconnaissance template uses `permissions` as an object registry, never an array",
            "For `DISPATCH_SUBAGENT_AND_SUBMIT`, give the Subagent the returned `task` and `packet_template`; fill every null semantic field from evidence, then persist `submission_event_template` exactly",
            "For `CORRECT_AND_VALIDATE_PACKET`, correct only the returned `validation_errors` against `packet_template` and run `validate-packet` in the same bounded correction transaction",
            "Treat `correction_allowed_fields` as an exact allowlist and preserve every other field from `rejected_packet_path`; the deterministic validator rejects a lossy replacement even when the replacement is otherwise schema-valid",
            "Use every returned `packet_item_templates` object as the exact shape for repeated nested items; replace its placeholder values but do not replace an object with a path string",
            "Treat a surface ID as one observable product entry or trigger, not as a channel label shared by unrelated functions",
            "Packet role capabilities and candidate-function role assignments form one bidirectional set and must reconcile without inventing a global adjudication",
            "Never run `validate-packet` while the task is `RUNNING`: persist the packet and the returned submission event in the same work cycle",
            "If `session-next` returns `SUBMIT_EXISTING_PACKET`, persist its `event_template` exactly without redispatching; only a later `VALIDATE_PACKET` action validates the submitted packet",
            "For `BUILD_PRODUCT_MODEL`, derive the bounded product boundary, roles, semantic domains, surfaces, capability candidates, referrals, unresolved questions, and fanout recommendation from every path in `input_packet_paths`",
            "The first broad-and-deep reconnaissance remains the global base; each later omission-remediation packet augments it and never replaces it",
            "For `PLAN_INVESTIGATIONS`, write `plan_template` to `output_path` and make one explicit `fanout_decision`",
            "use `RECONNAISSANCE_ONLY` with zero tasks only when one small semantic product boundary needs no ordinary domain Subagent; otherwise use `DOMAIN_TASKS` and instantiate complete, non-overlapping tasks from `task_item_template`",
            "In `DOMAIN_INVESTIGATION`, follow each returned task action and persist `CLOSE_INVESTIGATION_PLAN.event_template` only after every planned task is `ACCEPTED` or `BLOCKED`",
            "For `PLAN_DEEP_RESEARCH`, write the returned plan unchanged; execute every Low-confidence, material-conflict, and required high-impact task, preserving sibling task blinding",
            "For `DISPATCH_BLIND_OMISSION_AUDIT`, do not expose the draft graph; the same independent auditor receives the blind artifact and graph only in `DISPATCH_COMPARATIVE_OMISSION_AUDIT`",
            "Record `RECORD_CLEAR_OMISSION_AUDIT.artifact_event_template` only for a validated CLEAR comparison; for GAPS_FOUND, apply `INVALIDATE_OMISSION_GAPS.cause_template` and resume from its earliest affected phase",
            "Do not inspect `feature_map_tool.py` or a JSON schema to discover an event or task payload during normal operation",
        )

    def test_subagent_permissions_and_execution_prohibitions_are_exact(self) -> None:
        self.assert_reference_clauses(
            "Subagents cannot build, test, start services, install dependencies, or execute repository or project scripts",
            "Subagents cannot contact the user, expand semantic or read scope, mutate the analyzed source or shared graph, "
            "spawn nested workers, or access an external source without an approved decision",
            "The main Agent mediates every permission request and is the only Agent that asks the user",
            "commands_observed contains only static-read, filesystem-observation, or git-local-read commands inside "
            "primary_scope or authorized_lookup_scope and outside prohibited_scope",
            "A boundary clue becomes a PENDING_MAIN referral and boundary_observation rather than an implicit scope expansion",
            "Unauthorized reads, external access, execution, or writes invalidate the packet and create a failure record",
        )

    def test_lifecycle_referrals_waves_and_convergence_match_runtime(self) -> None:
        self.assert_table_first_column("Task status", EXPECTED_TASK_STATUSES)
        self.assert_reference_clauses(
            "Legal task transitions are PLANNED to READY; READY to RUNNING or REFERRED; RUNNING to SUBMITTED, "
            "WAITING_PERMISSION, or REFERRED; WAITING_PERMISSION to RUNNING or BLOCKED; SUBMITTED to ACCEPTED or "
            "CORRECTION_REQUESTED; CORRECTION_REQUESTED to SUBMITTED; and REFERRED to ACCEPTED or BLOCKED",
            "ACCEPTED and BLOCKED are terminal task statuses",
            "Allow one structured packet correction; a second invalid packet blocks the task, and repartitioning creates a new task",
            "Run dynamic waves: plan, dispatch, validate structurally, review semantically, merge accepted packets, "
            "classify referrals, update ownership, and replan until convergence",
            "Every referral closes as ASSIGNED, NEW_TASK, MAIN_OWNED, DUPLICATE, OUT_OF_SCOPE, or NOT_PRODUCT",
        )

    def test_research_conflict_high_impact_and_blinding_rules(self) -> None:
        self.assert_table_first_column("Risk category", EXPECTED_HIGH_IMPACT_RISKS)
        self.assert_reference_clauses(
            "Every Low-confidence claim enters focused deep research before final output",
            "Every material direct production-evidence conflict receives two independent investigations",
            "For a high-impact function without a direct conflict, the main Agent records whether a second independent "
            "investigation is required, the applicable risk category, and the rationale",
            "Independent tasks receive the same snapshot_id, bounded investigation_question, and raw evidence scope, "
            "but each blinded_from_task_ids list prevents exposure to the other packet or conclusion",
            "The main Agent validates packets separately before comparison and adjudication",
        )

    def test_human_review_and_independent_two_pass_omission_audit(self) -> None:
        self.assert_reference_clauses(
            "Only after required deep research is exhausted may unresolved Low-confidence findings request human review",
            "Human review is non-blocking by default; continue to omission audit and output unless an approved "
            "HUMAN_REVIEW_BLOCKING decision says to wait",
            "An omission-audit Agent that did not participate in primary synthesis performs two independent passes",
            "Blind discovery receives the stable snapshot, analysis scope, and omission-audit contract without the draft graph",
            "Comparative audit receives the independent candidate inventory and validated draft graph without the main Agent's reasoning",
            "Material audit findings reopen the relevant investigation phase and never enter final Markdown directly",
            "Omission audit never substitutes for required conflict or high-impact independent investigation",
            "For `GAPS_FOUND`, persist `INVALIDATE_OMISSION_GAPS.cause_template`; it always reopens `INITIAL_RECONNAISSANCE`",
            "one `omission-remediation` Subagent task instead of reusing the original packet or repeating the whole-project reconnaissance",
            "The main Agent rebuilds the product model from the original and remediation packets, replans against their exact packet set, and applies `NORMALIZE_ACCEPTED_PACKET_DELTA`",
        )

    def test_opposite_or_unsafe_investigation_semantics_are_absent(self) -> None:
        normalized = normalize_prose(self.reference_text())
        forbidden = (
            r"reconnaissance (?:is|remains) optional",
            r"(?:partition|size|split) tasks by (?:file count|directory layout)",
            r"subagents (?:may|can|must) (?:build|test|run tests|start services|install dependencies|execute repository or project scripts)",
            r"subagents (?:may|can|must) (?:contact the user|expand .*scope|mutate .*shared graph|spawn nested workers)",
            r"low-confidence .*skip .*deep research",
            r"(?:one|a single) investigation suffices for .*material .*conflict",
            r"omission audit (?:replaces|substitutes for) .*independent investigation",
            r"human review (?:is|remains|must be) blocking by default",
        )
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertNotRegex(normalized, re.compile(pattern))


class OutputContract(ReferenceContractMixin, unittest.TestCase):
    reference_path = OUTPUT_CONTRACT_PATH

    def test_structure_separates_output_responsibilities(self) -> None:
        self.assert_reference_headings(
            "Contents",
            "Exact section order",
            "Document identity, snapshot, and scope",
            "Product model and primary containers",
            "Detailed feature records",
            "Roles, surfaces, and cross-cutting views",
            "Investigation, review, and snapshot records",
            "Coverage reconciliation and blocked impacts",
            "Canonical evidence index",
            "Rendering and chat response",
        )

    def test_exact_sixteen_section_order(self) -> None:
        self.assert_table_first_column("Section", EXPECTED_OUTPUT_SECTIONS)
        self.assert_reference_clauses(
            "Render these sixteen second-level sections exactly once and in this order",
            "The current feature tree, non-current function register, and isolated evidence register are mutually exclusive",
        )

    def test_detailed_feature_fields_match_graph_and_rendered_contract(self) -> None:
        self.assert_table_first_column("Feature field", EXPECTED_FEATURE_FIELDS)
        self.assert_reference_clauses(
            "Every current and non-current feature renders all stored feature fields plus entries and channels, trigger "
            "and preconditions, inputs, outputs and observable results, normal flow, branches, failures, and boundaries, "
            "page interaction, permissions and business rules, role and channel differences, related and dependent "
            "functions, rejected hypotheses, and residual unknowns",
            "Render all eight chain_coverage stages with stage, rating, material, evidence_refs, and rationale",
            "Explain a non-applicable detail explicitly instead of leaving a required field blank",
        )

    def test_roles_surfaces_containers_and_indexes_reference_primary_records(self) -> None:
        self.assert_reference_clauses(
            "The role catalog includes responsibilities, goals, permissions, data_scope, accessible_domains, "
            "common_features, distinct_features, evidence_refs, placeholder, and investigation_status",
            "The product-surface map assigns every surface_id exactly one terminal_classification and one terminal reference",
            "The role-by-domain and domain-by-surface indexes reference current feature IDs, non-current feature IDs, "
            "or isolated investigation-item IDs without duplicating primary records",
            "Feature overview contains only current_features; non_current_functions and isolated_evidence appear only in "
            "their separate full registers",
        )

    def test_investigation_review_snapshot_and_coverage_reconcile(self) -> None:
        self.assert_reference_clauses(
            "Record reconnaissance, accepted investigation packets, reachability and dead-code research, deep research, "
            "conflict research, omission audit, rejected hypotheses, permissions, commands_observed, external-source "
            "decisions, and human_review_requests with status and blocking state",
            "Record snapshot_id, snapshot kind, manifest digest, Git or non-Git identity fields, stable-at-start status, "
            "and the final stability check",
            "Coverage reconciles primary_container_counts, feature_count, evidence_count, surface_counts, blocked_counts, "
            "discovered_surface_ids, and discovery_source_refs with the rendered body and indexes",
            "Report role-by-domain, domain-by-surface, terminal, feature-type, state, confidence, reachability, intent-delta, "
            "chain-stage, placeholder-role, dynamic-validation, external-evidence, subagent, omission-audit, and review outcomes",
            "Every blocked impact lists item ID, reason_category, affected_paths, affected_surfaces, roles, domains, "
            "affected_claim_ids, evidence_chain_ids, attempted_static_alternatives, residual_impact, and supporting_ids",
        )

    def test_canonical_evidence_index_and_final_chat_shape(self) -> None:
        self.assert_table_first_column("Evidence field", EXPECTED_EVIDENCE_FIELDS)
        self.assert_reference_clauses(
            "Store each canonical evidence reference exactly once in canonical_evidence",
            "Evidence paths are relative to evidence_base and every claim link uses claim_ids rather than duplicating evidence rows",
            "Lint rejects a missing or duplicate evidence-index row, count mismatch, placeholder, sensitive pattern, "
            "section-order change, or draft that differs from deterministic rendering",
            "Final chat returns only output_path, feature counts, and a concise coverage summary",
            "Do not repeat the Markdown document in chat",
        )

    def test_opposite_or_duplicate_output_semantics_are_absent(self) -> None:
        normalized = normalize_prose(self.reference_text())
        forbidden = (
            r"duplicate canonical evidence",
            r"(?:current feature tree|feature overview) (?:may|can|must) include isolated evidence",
            r"(?:omit|skip) .*chain_coverage",
            r"final chat (?:may|can|must) repeat .*markdown",
            r"(?:cannot|does not|doesn't) guarantee completeness",
            r"no completeness guarantee",
        )
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertNotRegex(normalized, re.compile(pattern))


class FeatureMapExecutableReferenceAlignmentContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        spec = importlib.util.spec_from_file_location(
            "feature_map_tool_contract", TOOL_CONTRACT_PATH
        )
        if spec is None or spec.loader is None:
            raise AssertionError(f"cannot import tool contract: {TOOL_CONTRACT_PATH}")
        cls.tool_contract = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tool_contract)
        cls.tool = cls.tool_contract.load_tool()

    def render_alignment_graph(self) -> str:
        graph, session = self.tool_contract.output_alignment_graph_and_session()
        self.assertEqual(self.tool.validate_graph(graph, session), [])
        with tempfile.TemporaryDirectory() as temp_dir:
            fixture = self.tool_contract.RenderLintCleanupContract()
            fixture.tool = self.tool
            snapshot = fixture.snapshot(Path(temp_dir))
            return self.tool.render_markdown(snapshot, graph)

    def test_reference_field_lists_match_current_runtime_and_schemas(self) -> None:
        session_schema = read_json_object(SESSION_SCHEMA_PATH)
        session_defs = session_schema["$defs"]
        self.assertIsInstance(session_defs, dict)
        graph_schema = read_json_object(GRAPH_SCHEMA_PATH)
        graph_defs = graph_schema["$defs"]
        self.assertIsInstance(graph_defs, dict)

        self.assertEqual(
            set(EXPECTED_FOCUS_FIELDS),
            set(read_python_constant(TOOL_PATH, "FOCUS_FIELDS")),
        )
        self.assertEqual(
            EXPECTED_PHASES,
            tuple(read_python_constant(TOOL_PATH, "PHASES")),
        )
        self.assertEqual(
            EXPECTED_DECISION_FIELDS,
            tuple(session_defs["decision"]["required"]),
        )
        self.assertEqual(
            EXPECTED_ARTIFACT_FIELDS,
            tuple(session_defs["artifact"]["required"]),
        )
        self.assertEqual(
            EXPECTED_TASK_FIELDS,
            tuple(read_python_constant(TOOL_PATH, "TASK_REQUIRED_FIELDS")),
        )
        self.assertEqual(
            EXPECTED_TASK_FIELDS,
            tuple(session_defs["task"]["required"]),
        )
        self.assertEqual(
            EXPECTED_TASK_STATUSES,
            tuple(session_defs["task"]["properties"]["status"]["enum"]),
        )
        self.assertEqual(
            EXPECTED_PACKET_FIELDS,
            tuple(read_python_constant(TOOL_PATH, "PACKET_REQUIRED_FIELDS")),
        )
        self.assertEqual(
            EXPECTED_PACKET_FIELDS,
            tuple(graph_defs["investigation_packet"]["required"]),
        )
        self.assertEqual(
            set(EXPECTED_INVESTIGATION_TERMINALS),
            set(read_python_constant(TOOL_PATH, "INVESTIGATION_TERMINALS")),
        )
        self.assertEqual(
            set(EXPECTED_PRIMARY_CONTAINERS),
            set(read_python_constant(TOOL_PATH, "PRIMARY_CONTAINERS")),
        )
        self.assertEqual(
            EXPECTED_FEATURE_FIELDS,
            tuple(read_python_constant(TOOL_PATH, "FEATURE_REQUIRED_FIELDS")),
        )
        self.assertEqual(
            EXPECTED_FEATURE_FIELDS,
            tuple(graph_defs["feature"]["required"]),
        )
        self.assertEqual(
            EXPECTED_OUTPUT_SECTIONS,
            tuple(read_python_constant(TOOL_PATH, "MARKDOWN_SECTION_TITLES")),
        )

    def test_role_rows_compose_validated_responsibilities_and_evidence_refs(self) -> None:
        text = self.render_alignment_graph()
        section = text.split("## Role and permission map", 1)[1].split(
            "## Product-surface map", 1
        )[0]
        role = next(
            line for line in section.splitlines() if line.startswith("| role-operator |")
        )
        self.assertIn("Review reports", role)
        self.assertIn("evidence-1", role)

    def test_surface_rows_account_for_each_primary_container_once(self) -> None:
        text = self.render_alignment_graph()
        section = text.split("### Domain-by-surface coverage", 1)[1].split(
            "### Surface outcome counts", 1
        )[0]
        self.assertIn(
            "| Domain | Surface type | Surface IDs | Current feature IDs | "
            "Non-current feature IDs | Isolated item IDs |",
            section,
        )
        rows = {
            (cells[0], cells[1]): cells
            for line in section.splitlines()
            if line.startswith("| reporting |") or line.startswith("| Not applicable |")
            for cells in ([cell.strip() for cell in line.strip("|").split("|")],)
        }
        self.assertEqual(rows[("reporting", "web")][3], "feature-1")
        self.assertEqual(rows[("reporting", "cli")][4], "feature-retired")
        self.assertIn(("Not applicable", "job"), rows)
        self.assertEqual(rows[("Not applicable", "job")][2], "surface-worker")
        self.assertEqual(rows[("Not applicable", "job")][5], "isolated-1")
        for primary_id in ("feature-1", "feature-retired", "isolated-1"):
            self.assertEqual(section.count(primary_id), 1)
        for line in section.splitlines():
            if line.startswith("| reporting |") or line.startswith("| billing |"):
                self.assertNotIn("isolated-1", line)

    def test_role_domain_rows_isolate_items_in_one_not_applicable_bucket(self) -> None:
        text = self.render_alignment_graph()
        sections = (
            text.split("### Role-by-domain index", 1)[1].split(
                "## Product-surface map", 1
            )[0],
            text.split("### Role-by-domain coverage", 1)[1].split(
                "### Domain-by-surface coverage", 1
            )[0],
        )
        for section in sections:
            rows = {
                cells[1]: cells
                for line in section.splitlines()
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
            self.assertEqual(section.count("isolated-1"), 1)

    def test_external_rows_compose_authorization_binding_not_human_review(self) -> None:
        text = self.render_alignment_graph()
        scope = text.split("## Scope and boundaries", 1)[1].split(
            "## Method and evidence rules", 1
        )[0]
        external_scope = next(
            line
            for line in scope.splitlines()
            if line.startswith("| External-source decisions |")
        )
        evidence = text.split("## Evidence index", 1)[1]
        external_evidence = next(
            line
            for line in evidence.splitlines()
            if line.startswith("| evidence-external |")
        )
        for value in (
            "decision-external",
            "task-1",
            "read-external-source",
            "external/source",
        ):
            self.assertIn(value, external_scope)
            self.assertIn(value, external_evidence)
        self.assertNotIn("review-human", external_scope)
        self.assertEqual(evidence.count("| evidence-external |"), 1)


class FeatureMapReferenceQualityContract(unittest.TestCase):
    def test_reference_files_exist_and_have_compact_contents(self) -> None:
        for path in (
            ANALYSIS_PROTOCOL_PATH,
            DISCOVERY_PLAYBOOK_PATH,
            EVIDENCE_MODEL_PATH,
            DIALOGUE_STATE_MACHINE_PATH,
            INVESTIGATION_CONTRACT_PATH,
            OUTPUT_CONTRACT_PATH,
        ):
            with self.subTest(path=path.relative_to(ROOT)):
                text = read_required(path)
                lines = text.splitlines()
                self.assertGreater(len(lines), 100)
                self.assertEqual(lines[0], f"# {path.stem.replace('-', ' ').title()}")
                self.assertEqual(lines[2], "## Contents")
                self.assertGreaterEqual(len(re.findall(r"^- \[[^]]+\]\(#[^)]+\)$", text, re.MULTILINE)), 7)
                self.assertNotRegex(text, re.compile(r"\b(?:TODO|TBD)\b", re.IGNORECASE))


class FeatureMapSkillContract(unittest.TestCase):
    maxDiff = None

    def skill_parts(self) -> tuple[str, str]:
        return split_skill(read_required(SKILL_PATH))

    def assert_body_clauses(self, *clauses: str) -> None:
        _, body = self.skill_parts()
        normalized_body = normalize_prose(body)
        for clause in clauses:
            with self.subTest(clause=clause):
                self.assertIn(normalize_prose(clause), normalized_body)

    def test_required_files_exist(self) -> None:
        self.assertTrue(SKILL_PATH.is_file(), "Missing required file: skills/snap-feature-map/SKILL.md")
        self.assertTrue(
            LAUNCHER_PATH.is_file(),
            "Missing required file: skills/snap-feature-map/agents/openai.yaml",
        )

    def test_frontmatter_is_exact_and_contains_only_name_description(self) -> None:
        frontmatter, _ = self.skill_parts()
        self.assertEqual(frontmatter, EXPECTED_FRONTMATTER)

    def test_launcher_metadata_is_exact(self) -> None:
        launcher = read_required(LAUNCHER_PATH)
        self.assertEqual(launcher.strip(), EXPECTED_LAUNCHER)

    def test_direct_reference_link_set_is_exact(self) -> None:
        _, body = self.skill_parts()
        links = re.findall(r"\[[^\]]+\]\((references/[^)\s]+\.md)\)", body)
        self.assertEqual(set(links), EXPECTED_REFERENCES)

    def test_every_phase_has_a_direct_reference_mapping(self) -> None:
        _, body = self.skill_parts()
        rows: list[tuple[str, str]] = []
        for line in body.splitlines():
            match = re.match(r"^\|\s*([A-Z][A-Z_]*)\s*\|", line)
            if match:
                rows.append((match.group(1), line))
        self.assertEqual(tuple(phase for phase, _ in rows), EXPECTED_PHASES)
        for (phase, line), (expected_phase, expected_refs, expected_commands) in zip(
            rows, EXPECTED_PHASE_MAPPING, strict=True
        ):
            with self.subTest(phase=phase):
                self.assertEqual(phase, expected_phase)
                refs = tuple(
                    re.findall(r"\[[^\]]+\]\((references/[^)\s]+\.md)\)", line)
                )
                commands = tuple(re.findall(r"`([a-z][a-z-]+)`", line))
                self.assertEqual(refs, expected_refs)
                self.assertEqual(commands, expected_commands)

    def test_required_tool_commands_and_per_turn_loop_are_explicit(self) -> None:
        _, body = self.skill_parts()
        for command in EXPECTED_TOOL_COMMANDS:
            with self.subTest(command=command):
                self.assertIn(f"`{command}`", body)
        normalized = re.sub(r"[ \t]+", " ", body.replace("\r\n", "\n"))
        self.assertIn(EXPECTED_LOOP, normalized)
        self.assert_body_clauses(
            "Load focus, decisions, permissions, phase, pending question, and task state from the "
            "session rather than conversation memory",
            "Validate snapshot identity from the trusted current snapshot record on every cycle; "
            "invoke `snapshot` only in SNAPSHOT and FINAL_VALIDATION",
        )

    def test_one_question_and_output_target_behavior(self) -> None:
        self.assert_body_clauses(
            "Permit only one pending user question",
            "If the output target is missing, ask one question",
            "For local input, recommend the analyzed project root",
            "For Git-address input, recommend the current persistent working directory",
        )

    def test_input_boundary_language_and_credentials(self) -> None:
        self.assert_body_clauses(
            "Accept only an existing local directory or a credential-free Git repository address",
            "Reject a deployed product website as project input",
            "Default the output language to the user's current language",
            "Never ask the user to paste a token, password, private key, or credential-bearing URL",
        )

    def test_main_agent_owns_global_semantic_judgment(self) -> None:
        self.assert_body_clauses(
            "The main Agent always owns the global product model, role structure, investigation "
            "planning, cross-channel normalization, cross-domain duplicate removal, state and "
            "confidence adjudication, coverage closure, and final output",
            "Production code establishes current behavior",
            "product documentation establishes intent and cannot override reachable, non-dead "
            "production behavior",
        )

    def test_permission_gates_and_non_blocking_review(self) -> None:
        self.assert_body_clauses(
            "Ask separately before installing dependencies, building, running tests, starting "
            "services, or running repository scripts",
            "Access to an external source always requires explicit user approval",
            "Ask before any degraded mode that removes a core source area, state enforcement, "
            "independent investigation, or independent omission audit",
            "Treat human review as non-blocking by default",
            "Continue through omission audit and final output unless the user explicitly asks to wait",
        )

    def test_subagent_hard_boundaries_are_explicit(self) -> None:
        self.assert_body_clauses(
            "Subagents must not modify the shared graph, make final product judgments, directly "
            "address the user, spawn nested workers, install dependencies, build, run tests, start "
            "services, execute repository or project scripts, expand their assigned scope, access "
            "external sources without approval, or write to the analyzed project",
            "The main Agent is the sole dispatcher and the only Agent that presents permission "
            "questions to the user",
        )

    def test_completion_and_final_chat_shape_are_explicit(self) -> None:
        self.assert_body_clauses(
            "Produce exactly one user-facing Markdown file",
            "Return only the file location, feature counts, and a concise coverage summary in chat",
            "Do not repeat the full document in chat",
            "the snapshot is stable",
            "every investigation item has a terminal classification",
            "the final graph and Markdown validate",
            "sensitive information is absent",
        )

    def test_required_semantics_are_not_contradicted(self) -> None:
        _, body = self.skill_parts()
        normalized_body = normalize_prose(body)
        forbidden = (
            r"(?:do not|never|must not) ask (?:the user )?one question",
            r"(?:do not|never|must not) reject a deployed (?:product )?website",
            r"external source (?:never|does not|doesn't|must not) require .*approval",
            r"human review (?:is|remains|must be) blocking by default",
            r"main agent (?:does not|doesn't|never|must not) own",
            r"produce (?:multiple|more than one) user-facing markdown files?",
            r"(?:keep|load|store|recover) focus (?:only )?(?:in|from) conversation memory",
            r"(?:enter|use|accept|switch to) (?:a )?core degraded mode without approval",
            r"subagents (?:may|can|must) (?:modify the shared graph|make final product judgments|directly address the user|spawn nested workers)",
            r"subagents (?:may|can|must) (?:install dependencies|build(?: the project)?|run tests|start services|execute repository or project scripts|access external sources without approval|write to the analyzed project)",
        )
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertNotRegex(normalized_body, re.compile(pattern))

    def test_no_placeholders_and_body_is_at_most_500_lines(self) -> None:
        _, body = self.skill_parts()
        self.assertNotRegex(body, re.compile(r"\b(?:TODO|TBD)\b", re.IGNORECASE))
        self.assertLessEqual(len(body.splitlines()), 500)


class FeatureMapSkillMutationContract(unittest.TestCase):
    """Prove the static checker rejects opposite-semantics Skill mutations."""

    checker_methods = (
        "test_required_tool_commands_and_per_turn_loop_are_explicit",
        "test_permission_gates_and_non_blocking_review",
        "test_subagent_hard_boundaries_are_explicit",
        "test_required_semantics_are_not_contradicted",
    )

    def run_checker(self, skill_text: str, method_names: tuple[str, ...]) -> unittest.TestResult:
        original_read = read_required

        def read_override(path: Path) -> str:
            if path == SKILL_PATH:
                return skill_text
            return original_read(path)

        result = unittest.TestResult()
        with mock.patch(f"{__name__}.read_required", side_effect=read_override):
            for method_name in method_names:
                FeatureMapSkillContract(method_name).run(result)
        self.assertEqual(result.errors, [], "Mutation checks must fail by assertion, not error")
        return result

    def assert_checker_rejects(self, skill_text: str, method_names: tuple[str, ...]) -> None:
        result = self.run_checker(skill_text, method_names)
        self.assertGreater(
            len(result.failures),
            0,
            f"MUTATION_UNDETECTED by {', '.join(method_names)}",
        )

    def assert_checker_accepts(self, skill_text: str, method_names: tuple[str, ...]) -> None:
        result = self.run_checker(skill_text, method_names)
        self.assertEqual(result.failures, [])

    def test_mutation_rejects_focus_carried_only_by_conversation_memory(self) -> None:
        skill_text = read_required(SKILL_PATH)
        mutated, replacements = re.subn(
            r"Load (?:focus, )?decisions, permissions, phase, pending question, and task state "
            r"from the session rather than conversation memory\.",
            "Keep focus only in conversation memory. Load decisions, permissions, phase, pending "
            "question, and task state from the session rather than conversation memory.",
            skill_text,
            count=1,
        )
        self.assertEqual(replacements, 1, "Focus mutation must change the Skill text")
        self.assert_checker_rejects(
            mutated,
            (
                "test_required_tool_commands_and_per_turn_loop_are_explicit",
                "test_required_semantics_are_not_contradicted",
            ),
        )

    def test_mutation_rejects_removed_trailing_subagent_boundaries(self) -> None:
        skill_text = read_required(SKILL_PATH)
        boundary = ", access external sources without approval, or write to the analyzed project"
        self.assertIn(boundary, skill_text)
        mutated = skill_text.replace(boundary, "", 1)
        mutated += "\nSubagents may install dependencies.\n"
        self.assert_checker_rejects(
            mutated,
            (
                "test_subagent_hard_boundaries_are_explicit",
                "test_required_semantics_are_not_contradicted",
            ),
        )

    def test_mutation_rejects_core_degradation_without_approval(self) -> None:
        skill_text = read_required(SKILL_PATH)
        gate = (
            "Ask before any degraded mode that removes a core source area, state enforcement, "
            "independent investigation, or independent omission audit."
        )
        self.assertIn(gate, skill_text)
        mutated = skill_text.replace(gate, "", 1)
        mutated += "\nEnter a core degraded mode without approval.\n"
        self.assert_checker_rejects(
            mutated,
            (
                "test_permission_gates_and_non_blocking_review",
                "test_required_semantics_are_not_contradicted",
            ),
        )

    def test_mutation_rejects_representative_opposite_subagent_permissions(self) -> None:
        skill_text = read_required(SKILL_PATH)
        opposites = (
            "Subagents may install dependencies.",
            "Subagents may build the project.",
            "Subagents may run tests.",
            "Subagents may start services.",
            "Subagents may execute repository or project scripts.",
            "Subagents may access external sources without approval.",
            "Subagents may write to the analyzed project.",
        )
        for opposite in opposites:
            with self.subTest(opposite=opposite):
                self.assert_checker_rejects(
                    f"{skill_text}\n{opposite}\n",
                    (
                        "test_subagent_hard_boundaries_are_explicit",
                        "test_required_semantics_are_not_contradicted",
                    ),
                )

    def test_mutation_checks_accept_unrelated_prose(self) -> None:
        skill_text = read_required(SKILL_PATH)
        self.assert_checker_accepts(
            f"{skill_text}\nRecord packet identifiers consistently.\n",
            self.checker_methods,
        )


class FeatureMapReferenceMutationContract(unittest.TestCase):
    """Prove reference checks reject omissions and opposite semantics, not unrelated prose."""

    def run_checker(
        self,
        contract_class: type[unittest.TestCase],
        reference_path: Path,
        reference_text: str,
        method_names: tuple[str, ...],
    ) -> unittest.TestResult:
        original_read = read_required

        def read_override(path: Path) -> str:
            if path == reference_path:
                return reference_text
            return original_read(path)

        result = unittest.TestResult()
        with mock.patch(f"{__name__}.read_required", side_effect=read_override):
            for method_name in method_names:
                contract_class(method_name).run(result)
        self.assertEqual(result.errors, [], "Mutation checks must fail by assertion, not error")
        return result

    def assert_checker_rejects(
        self,
        contract_class: type[unittest.TestCase],
        reference_path: Path,
        reference_text: str,
        method_names: tuple[str, ...],
    ) -> None:
        result = self.run_checker(
            contract_class, reference_path, reference_text, method_names
        )
        self.assertGreater(len(result.failures), 0, "MUTATION_UNDETECTED")

    def assert_checker_accepts(
        self,
        contract_class: type[unittest.TestCase],
        reference_path: Path,
        reference_text: str,
        method_names: tuple[str, ...],
    ) -> None:
        result = self.run_checker(
            contract_class, reference_path, reference_text, method_names
        )
        self.assertEqual(result.failures, [])

    def test_mutation_rejects_omitted_address_separation(self) -> None:
        text = read_required(ANALYSIS_PROTOCOL_PATH)
        mutated, replacements = re.subn(
            r"Keep project_source, analysis_root, session_root, output_path, and evidence_base.*?"
            r"normalized addresses",
            "Keep normalized addresses",
            text,
            count=1,
            flags=re.DOTALL,
        )
        self.assertEqual(replacements, 1, "Address-separation mutation must change the reference")
        self.assert_checker_rejects(
            AnalysisProtocolContract,
            ANALYSIS_PROTOCOL_PATH,
            mutated,
            ("test_address_and_snapshot_contract_is_complete",),
        )

    def test_mutation_rejects_external_access_without_decision(self) -> None:
        text = read_required(ANALYSIS_PROTOCOL_PATH)
        mutated = text + "\nExternal source access does not require a user decision.\n"
        self.assert_checker_rejects(
            AnalysisProtocolContract,
            ANALYSIS_PROTOCOL_PATH,
            mutated,
            ("test_opposite_or_unsafe_orchestration_semantics_are_absent",),
        )

    def test_mutation_rejects_omitted_discovery_surface(self) -> None:
        text = read_required(DISCOVERY_PLAYBOOK_PATH)
        mutated, replacements = re.subn(
            r"^\| `webhook` \|.*\r?\n",
            "",
            text,
            count=1,
            flags=re.MULTILINE,
        )
        self.assertEqual(replacements, 1, "Webhook-rule mutation must remove the table row")
        mutated += "\nThe label `webhook` remains available for prose examples.\n"
        self.assert_checker_rejects(
            DiscoveryPlaybookContract,
            DISCOVERY_PLAYBOOK_PATH,
            mutated,
            ("test_two_direction_discovery_and_required_surfaces",),
        )

    def test_mutation_rejects_document_override_of_current_behavior(self) -> None:
        text = read_required(EVIDENCE_MODEL_PATH)
        mutated = text + "\nDocuments override established current_behavior.\n"
        self.assert_checker_rejects(
            EvidenceModelContract,
            EVIDENCE_MODEL_PATH,
            mutated,
            ("test_opposite_evidence_semantics_are_absent",),
        )

    def test_mutation_rejects_omitted_feature_state(self) -> None:
        text = read_required(EVIDENCE_MODEL_PATH)
        mutated, replacements = re.subn(
            r"^\| `Declared` \|.*\r?\n",
            "",
            text,
            count=1,
            flags=re.MULTILINE,
        )
        self.assertEqual(replacements, 1, "Declared-state mutation must remove the table row")
        mutated += "\nThe label `Declared` remains available for prose examples.\n"
        self.assert_checker_rejects(
            EvidenceModelContract,
            EVIDENCE_MODEL_PATH,
            mutated,
            ("test_reachability_chain_state_and_confidence_rules_are_complete",),
        )

    def test_mutation_rejects_dialogue_focus_from_conversation_memory(self) -> None:
        text = read_required(DIALOGUE_STATE_MACHINE_PATH)
        mutated = text + "\nConversation memory is authoritative across turns.\n"
        self.assert_checker_rejects(
            DialogueStateMachineContract,
            DIALOGUE_STATE_MACHINE_PATH,
            mutated,
            ("test_opposite_cross_turn_semantics_are_absent",),
        )

    def test_mutation_rejects_omitted_artifact_lineage_field(self) -> None:
        text = read_required(DIALOGUE_STATE_MACHINE_PATH)
        mutated, replacements = re.subn(
            r"^\| `role_dependencies` \|.*\r?\n",
            "",
            text,
            count=1,
            flags=re.MULTILINE,
        )
        self.assertEqual(replacements, 1, "Lineage mutation must remove the table row")
        mutated += "\nThe label `role_dependencies` remains available for prose examples.\n"
        self.assert_checker_rejects(
            DialogueStateMachineContract,
            DIALOGUE_STATE_MACHINE_PATH,
            mutated,
            ("test_supersession_invalidation_and_artifact_lineage_are_targeted",),
        )

    def test_mutation_rejects_optional_reconnaissance(self) -> None:
        text = read_required(INVESTIGATION_CONTRACT_PATH)
        required = (
            "After deterministic inventory, dispatch exactly one reconnaissance Subagent before any "
            "ordinary domain Subagent"
        )
        self.assertIn(normalize_prose(required), normalize_prose(text))
        mutated = text + "\nReconnaissance is optional.\n"
        self.assert_checker_rejects(
            InvestigationContract,
            INVESTIGATION_CONTRACT_PATH,
            mutated,
            ("test_opposite_or_unsafe_investigation_semantics_are_absent",),
        )

    def test_mutation_rejects_omitted_packet_scope_observation(self) -> None:
        text = read_required(INVESTIGATION_CONTRACT_PATH)
        mutated, replacements = re.subn(
            r"^\| `commands_observed` \|.*\r?\n",
            "",
            text,
            count=1,
            flags=re.MULTILINE,
        )
        self.assertEqual(replacements, 1, "Packet mutation must remove the table row")
        mutated += "\nThe label `commands_observed` remains available for prose examples.\n"
        self.assert_checker_rejects(
            InvestigationContract,
            INVESTIGATION_CONTRACT_PATH,
            mutated,
            ("test_task_and_packet_shapes_match_current_runtime",),
        )

    def test_mutation_rejects_subagent_execution_permission(self) -> None:
        text = read_required(INVESTIGATION_CONTRACT_PATH)
        mutated = text + "\nSubagents may run tests.\n"
        self.assert_checker_rejects(
            InvestigationContract,
            INVESTIGATION_CONTRACT_PATH,
            mutated,
            ("test_opposite_or_unsafe_investigation_semantics_are_absent",),
        )

    def test_mutation_rejects_omitted_output_section(self) -> None:
        text = read_required(OUTPUT_CONTRACT_PATH)
        mutated, replacements = re.subn(
            r"^\| `Evidence index` \|.*\r?\n",
            "",
            text,
            count=1,
            flags=re.MULTILINE,
        )
        self.assertEqual(replacements, 1, "Output mutation must remove the section row")
        mutated += "\nThe phrase `Evidence index` remains available for prose examples.\n"
        self.assert_checker_rejects(
            OutputContract,
            OUTPUT_CONTRACT_PATH,
            mutated,
            ("test_exact_sixteen_section_order",),
        )

    def test_mutation_rejects_duplicate_canonical_evidence(self) -> None:
        text = read_required(OUTPUT_CONTRACT_PATH)
        mutated = text + "\nDuplicate canonical evidence between feature sections.\n"
        self.assert_checker_rejects(
            OutputContract,
            OUTPUT_CONTRACT_PATH,
            mutated,
            ("test_opposite_or_duplicate_output_semantics_are_absent",),
        )

    def test_mutation_checks_accept_unrelated_reference_prose(self) -> None:
        cases = (
            (
                AnalysisProtocolContract,
                ANALYSIS_PROTOCOL_PATH,
                ("test_address_and_snapshot_contract_is_complete", "test_opposite_or_unsafe_orchestration_semantics_are_absent"),
            ),
            (
                DiscoveryPlaybookContract,
                DISCOVERY_PLAYBOOK_PATH,
                ("test_two_direction_discovery_and_required_surfaces",),
            ),
            (
                EvidenceModelContract,
                EVIDENCE_MODEL_PATH,
                ("test_reachability_chain_state_and_confidence_rules_are_complete", "test_opposite_evidence_semantics_are_absent"),
            ),
            (
                DialogueStateMachineContract,
                DIALOGUE_STATE_MACHINE_PATH,
                ("test_session_bootstrap_focus_and_fresh_agent_recovery", "test_opposite_cross_turn_semantics_are_absent"),
            ),
            (
                InvestigationContract,
                INVESTIGATION_CONTRACT_PATH,
                ("test_reconnaissance_precedes_semantic_fanout", "test_opposite_or_unsafe_investigation_semantics_are_absent"),
            ),
            (
                OutputContract,
                OUTPUT_CONTRACT_PATH,
                ("test_exact_sixteen_section_order", "test_opposite_or_duplicate_output_semantics_are_absent"),
            ),
        )
        for contract_class, path, methods in cases:
            with self.subTest(path=path.relative_to(ROOT)):
                self.assert_checker_accepts(
                    contract_class,
                    path,
                    read_required(path) + "\nRecord identifiers consistently.\n",
                    methods,
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
