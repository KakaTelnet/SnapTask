#!/usr/bin/env python3
"""Static contract checks for the Feature Map Skill entry point."""

from __future__ import annotations

import re
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SKILL_PATH = ROOT / "skills" / "feature-map" / "SKILL.md"
LAUNCHER_PATH = ROOT / "skills" / "feature-map" / "agents" / "openai.yaml"

EXPECTED_FRONTMATTER = """name: feature-map
description: Use when mapping, inventorying, discovering, or documenting all product functionality in an existing local directory or Git repository, especially when roles, channels, runtime wiring, evidence, feature states, confidence, or coverage must be reconciled into one Markdown feature map."""

EXPECTED_LAUNCHER = (
    'interface:\n'
    '  display_name: "Feature Map"\n'
    '  short_description: "Map product functionality from project evidence"\n'
    '  default_prompt: "Use $feature-map to analyze an existing local directory or Git '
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
        self.assertTrue(SKILL_PATH.is_file(), "Missing required file: skills/feature-map/SKILL.md")
        self.assertTrue(
            LAUNCHER_PATH.is_file(),
            "Missing required file: skills/feature-map/agents/openai.yaml",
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
            "session rather than conversation memory"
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


if __name__ == "__main__":
    unittest.main(verbosity=2)
