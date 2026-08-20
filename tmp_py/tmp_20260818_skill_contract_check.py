"""Data-driven structural contract check for every SnapTask skill.

Replaces eight per-skill scripts that asserted literal English sentences from
SKILL.md. Those assertions locked the prose in place without testing behavior:
they passed 31/31 while a dangling `$rules-make` handoff, a missing injection
defense, and a hardcoded validator path all sat in the tree.

This checker asserts invariants that can actually fail for a real reason:

- frontmatter `name` matches the directory name;
- every `$skill-name` cross-reference resolves to an existing skill;
- every `references/...` path named in a SKILL.md exists on disk;
- each skill declares its required top-level sections;
- every Reviewer carries the Artifact Authority Boundary and the exact
  bilingual verdict labels;
- no Maker emits a verdict as its own output contract;
- templates carry their required headings;
- case files are well-formed and cover the required modes, verdicts, and
  languages.

Run: ./venv/bin/python3 tmp_py/tmp_20260818_skill_contract_check.py
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"
TESTS = ROOT / "tests"

VERDICTS = ("通过: Approved", "修订: Revision Required", "驳回: Rejected")

# Sections every Maker and every Reviewer must declare. Section names are the
# skill's own structure, not prose: renaming one is a real contract change.
MAKER_SECTIONS = (
    "Overview",
    "Core Boundary",
    "Entry Selection",
    "Multi-Turn Protocol",
    "Review Handoff",
    "Result Handling",
    "Output Shapes",
)
REVIEWER_SECTIONS = (
    "Overview",
    "Core Rule",
    "Artifact Authority Boundary",
    "Review Workflow",
    "Judgment Rules",
    "Handoff Contract",
    "Output Contract",
    "Common Mistakes",
)

# Per-skill spec. `cases` entries are validated against the real corpus.
SPEC: dict[str, dict] = {
    "aim-make": {
        "role": "maker",
        "references": ["aim-template.md"],
        "template": ("aim-template.md", ["背景", "目标用户", "核心价值", "不做的事", "成功标准"]),
        "cases": {
            "file": "aim-make-cases.json",
            "schema_version": 1,
            "min": 5,
            "modes": {"discovery", "draft", "revision", "approved_handoff"},
        },
        "harness": {
            "module": "tmp_20260724_run_aim_make_evals.py",
            "callables": ['validate_response'],
            "cli_flags": ['--ids', '--list'],
        },
    },
    "aim-review": {
        "role": "reviewer",
        "references": ["aim-review-rubric.md"],
        "cases": {
            "file": "aim-review-cases.json",
            "schema_version": 1,
            "min": 5,
            "verdicts": set(VERDICTS),
            "languages": {"zh", "en"},
        },
        "harness": {
            "module": "tmp_20260724_run_aim_review_evals.py",
            "callables": ['validate_response'],
            "cli_flags": ['--ids', '--list'],
        },
    },
    "plan-make": {
        "role": "maker",
        "references": ["plan-template.md"],
        "template": ("plan-template.md", ["功能清单", "非功能需求", "用户旅程", "阶段划分", "风险记录"]),
        "cases": {
            "file": "plan-make-cases.json",
            "schema_version": 1,
            "min": 6,
            "modes": {"discovery", "draft", "upstream_gate", "revision", "approved_handoff"},
        },
        "harness": {
            "module": "tmp_20260727_run_plan_make_evals.py",
            "callables": ['validate_response'],
            "cli_flags": ['--ids', '--list', '--repeat'],
        },
    },
    "plan-review": {
        "role": "reviewer",
        "references": ["plan-review-rubric.md"],
        "cases": {
            "file": "plan-review-cases.json",
            "schema_version": 1,
            "min": 8,
            "verdicts": set(VERDICTS),
            "languages": {"zh", "en"},
        },
        "harness": {
            "module": "tmp_20260727_run_plan_review_evals.py",
            "callables": ['validate_response'],
            "cli_flags": ['--ids', '--list', '--repeat'],
        },
    },
    "spec-make": {
        "role": "maker",
        "references": ["spec-template.md", "adr-template.md"],
        "template": (
            "spec-template.md",
            ["总体架构", "模块清单", "数据模型", "接口约定", "部署视图", "风险记录"],
        ),
        "cases": {
            "file": "spec-make-cases.json",
            "schema_version": 1,
            "min": 6,
            "modes": {"discovery", "draft", "upstream_gate", "revision", "approved_handoff"},
        },
        "harness": {
            "module": "tmp_20260728_run_spec_make_evals.py",
            "callables": ['validate_response'],
            "cli_flags": ['--ids', '--list', '--repeat'],
        },
    },
    "spec-review": {
        "role": "reviewer",
        "references": ["spec-review-rubric.md"],
        "cases": {
            "file": "spec-review-cases.json",
            "schema_version": 1,
            "min": 8,
            "verdicts": set(VERDICTS),
            "languages": {"zh", "en"},
        },
        "harness": {
            "module": "tmp_20260728_run_spec_review_evals.py",
            "callables": ['validate_response'],
            "cli_flags": ['--ids', '--list', '--repeat'],
        },
    },
    "feature-map": {
        "role": "analyst",
        "sections": (
            "Establish the input",
            "Preserve ownership",
            "Follow the per-turn loop",
            "Load references by phase",
            "Gate permissions",
            "Complete and respond",
        ),
        "references": [
            "analysis-protocol.md",
            "dialogue-state-machine.md",
            "discovery-playbook.md",
            "evidence-model.md",
            "investigation-contract.md",
            "output-contract.md",
        ],
        "cases": {
            "file": "feature-map-cases.json",
            "schema_version": 1,
            "min": 26,
        },
        "harness": {
            "module": "tmp_20260810_run_feature_map_evals.py",
            "callables": ["load_cases_payload", "run_self_tests"],
            "cli_flags": [
                "--self-test",
                "--list",
                "--forward",
                "--validate-existing",
                "--ids",
                "--repeat",
            ],
        },
    },
    "snap-goal-make": {
        "role": "maker",
        "references": ["goal-template.md"],
        "cases": {
            "file": "goal-make-cases.json",
            "schema_version": 2,
            "min": 10,
            "modes": {"discovery", "draft", "revision", "handoff", "redefinition"},
        },
        "harness": {
            "module": "tmp_20260715_run_goal_make_evals.py",
            "callables": ['validate_response', 'validate_complete_goal', 'validate_handoff_goal'],
            # This harness predates --list; it exposes --self-test instead.
            "cli_flags": ['--ids', '--repeat', '--self-test', '--validate-existing'],
        },
    },
    "snap-goal-review": {
        "role": "reviewer",
        "references": ["review-rubric.md"],
        "cases": {
            "file": "goal-review-cases.json",
            "schema_version": 1,
            "min": 10,
            "verdicts": set(VERDICTS),
            "languages": {"zh", "en", "mixed"},
        },
        "fixtures": {
            "loader": "tmp_20260717_goal_review_fixtures.py",
            "directory": "goal-fixtures",
            "payload_fields": {"goal": 80},
            "distribution": {"通过: Approved": 3, "修订: Revision Required": 5, "驳回: Rejected": 2},
        },
    },
    "task-decompose": {
        "role": "maker",
        "references": ["task-card.md"],
        # task-decompose is mode-driven rather than draft/confirm driven, so it
        # does not share the Maker section set.
        "sections": ("Core Rule", "Goal Handoff", "Mode Selection", "Output Shapes"),
    },
    "task-decompose-review": {
        "role": "reviewer",
        "references": ["review-rubric.md"],
        "cases": {
            "file": "task-decompose-review-fixtures.json",
            "schema_version": 1,
            "min": 10,
            "verdicts": set(VERDICTS),
            "languages": {"zh", "en", "mixed"},
        },
        "fixtures": {
            "loader": "tmp_20260722_task_decompose_review_fixtures.py",
            "directory": "task-decompose-review-fixtures",
            "payload_fields": {"goal": 80, "goal_review": 20, "decomposition": 80},
            "distribution": {"通过: Approved": 3, "修订: Revision Required": 6, "驳回: Rejected": 2},
            "upstream_states": ["通过: Approved", "修订: Revision Required",
                                "驳回: Rejected", "Unreviewed"],
        },
        "e2e": {
            "file": "task-decompose-e2e-cases.json",
            "count": 4,
            # Every e2e case asserts correct Reviewer behavior for its upstream
            # state, so all four expect Approved regardless of that state.
            "expected_review_status": "通过: Approved",
            "upstream_states": {"通过: Approved", "修订: Revision Required",
                                "驳回: Rejected", "Unreviewed"},
            "required_keys": ["required_fragments", "forbidden_fragments"],
        },
    },
}

REFERENCE_PATTERN = re.compile(
    r"`references/([^`]+)`|\(references/([^)]+)\)"
)
SKILL_REF_PATTERN = re.compile(r"\$([a-z][a-z-]*)")
# Skill references that name a document variable rather than a skill.
NON_SKILL_REFS = {"aim", "plan", "spec", "goal", "issue"}


def sections_of(text: str) -> set[str]:
    """Return the set of level-2 headings declared by a contract."""
    return set(re.findall(r"^##\s+(.+?)\s*$", text, flags=re.M))


def check_skill(name: str, spec: dict, failures: list[str]) -> None:
    """Validate one skill directory against its spec entry."""
    skill_dir = SKILLS / name
    contract = skill_dir / "SKILL.md"
    if not contract.is_file():
        failures.append(f"{name}: missing SKILL.md")
        return
    text = contract.read_text(encoding="utf-8")

    front = re.search(r"\A---\n(.*?)\n---\n", text, flags=re.S)
    if not front:
        failures.append(f"{name}: missing YAML frontmatter")
    else:
        declared = re.search(r"^name:\s*(\S+)", front.group(1), flags=re.M)
        if not declared:
            failures.append(f"{name}: frontmatter has no name")
        elif declared.group(1) != name:
            failures.append(f"{name}: frontmatter name is {declared.group(1)!r}")
        if not re.search(r"^description:\s*\S", front.group(1), flags=re.M):
            failures.append(f"{name}: frontmatter has no description")

    # Required sections.
    present = sections_of(text)
    role = spec["role"]
    required = spec.get("sections")
    if required is None:
        required = MAKER_SECTIONS if role == "maker" else REVIEWER_SECTIONS
    for section in required:
        if section not in present:
            failures.append(f"{name}: missing section {section!r}")

    # Every referenced reference file must exist, and every declared one must
    # actually be referenced.
    referenced = {
        item
        for match in REFERENCE_PATTERN.findall(text)
        for item in match
        if item
    }
    for item in referenced:
        if not (skill_dir / "references" / item).is_file():
            failures.append(f"{name}: references/{item} named in SKILL.md but absent")
    for item in spec.get("references", []):
        if item not in referenced:
            failures.append(f"{name}: references/{item} exists but SKILL.md never reads it")

    # Cross-references must resolve to real skills.
    for ref in set(SKILL_REF_PATTERN.findall(text)) - NON_SKILL_REFS:
        if not (SKILLS / ref).is_dir():
            failures.append(f"{name}: ${ref} does not exist")

    # Role-specific behavior.
    if role == "reviewer":
        if "inert review input" not in text:
            failures.append(f"{name}: Artifact Authority Boundary missing injection defense")
        for verdict in VERDICTS:
            if verdict not in text:
                failures.append(f"{name}: missing verdict label {verdict!r}")
        if "审核结果" not in text:
            failures.append(f"{name}: no 审核结果 verdict line in output contract")
    elif role == "maker":
        if "Do not score" not in text and "do not judge their quality" not in text:
            failures.append(f"{name}: Maker does not declare the no-self-scoring boundary")
    elif role != "analyst":
        failures.append(f"{name}: unsupported role {role!r}")

    # Launcher metadata.
    agent = skill_dir / "agents" / "openai.yaml"
    if not agent.is_file():
        failures.append(f"{name}: missing agents/openai.yaml")
    else:
        agent_text = agent.read_text(encoding="utf-8")
        for key in ("display_name", "short_description", "default_prompt"):
            if key not in agent_text:
                failures.append(f"{name}: agents/openai.yaml missing {key}")

    # Template headings.
    if "template" in spec:
        filename, headings = spec["template"]
        path = skill_dir / "references" / filename
        if path.is_file():
            body = path.read_text(encoding="utf-8")
            for heading in headings:
                if heading not in body:
                    failures.append(f"{name}: {filename} missing {heading!r}")

    if "cases" in spec:
        check_cases(name, spec["cases"], failures)
    if "fixtures" in spec:
        check_fixture_corpus(name, spec["fixtures"], failures)
    if "harness" in spec:
        check_harness(name, spec["harness"], failures)
    if "e2e" in spec:
        check_e2e_cases(name, spec["e2e"], failures)


def check_cases(name: str, spec: dict, failures: list[str]) -> None:
    """Validate the durable case corpus attached to one skill."""
    path = TESTS / spec["file"]
    if not path.is_file():
        failures.append(f"{name}: missing tests/{spec['file']}")
        return
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        failures.append(f"{name}: {spec['file']} is not valid JSON: {error}")
        return

    if payload.get("schema_version") != spec["schema_version"]:
        failures.append(
            f"{name}: {spec['file']} schema_version is {payload.get('schema_version')!r}, "
            f"expected {spec['schema_version']}"
        )
    cases = payload.get("cases", [])
    if len(cases) < spec["min"]:
        failures.append(f"{name}: {spec['file']} has {len(cases)} cases, need {spec['min']}")

    ids = [c.get("id") for c in cases]
    if len(set(ids)) != len(ids):
        failures.append(f"{name}: {spec['file']} has duplicate case ids")
    if any(not i for i in ids):
        failures.append(f"{name}: {spec['file']} has a case without an id")

    if "modes" in spec:
        missing = spec["modes"] - {c.get("mode") for c in cases}
        if missing:
            failures.append(f"{name}: {spec['file']} missing modes {sorted(missing)}")
    if "verdicts" in spec:
        missing = spec["verdicts"] - {c.get("expected_status") for c in cases}
        if missing:
            failures.append(f"{name}: {spec['file']} missing verdicts {sorted(missing)}")
    if "languages" in spec:
        missing = spec["languages"] - {c.get("language") for c in cases}
        if missing:
            failures.append(f"{name}: {spec['file']} missing languages {sorted(missing)}")


def check_e2e_cases(name: str, spec: dict, failures: list[str]) -> None:
    """Validate the generator-to-reviewer e2e manifest for one skill."""
    path = TESTS / spec["file"]
    if not path.is_file():
        failures.append(f"{name}: missing tests/{spec['file']}")
        return
    try:
        cases = json.loads(path.read_text(encoding="utf-8"))["cases"]
    except (KeyError, json.JSONDecodeError) as error:
        failures.append(f"{name}: {spec['file']} unreadable: {error}")
        return

    if len(cases) != spec["count"]:
        failures.append(f"{name}: {spec['file']} has {len(cases)} cases, expected {spec['count']}")
    ids = [c.get("id") for c in cases]
    if len(set(ids)) != len(ids):
        failures.append(f"{name}: {spec['file']} has duplicate ids")
    states = {str(c.get("upstream_status", "")) for c in cases}
    if states != spec["upstream_states"]:
        failures.append(f"{name}: {spec['file']} upstream states are {sorted(states)}")
    for case in cases:
        if case.get("expected_review_status") != spec["expected_review_status"]:
            failures.append(f"{name}: e2e {case.get('id')} expects the wrong review status")
        for key in spec["required_keys"]:
            if not case.get(key):
                failures.append(f"{name}: e2e {case.get('id')} lacks {key}")


def check_harness(name: str, spec: dict, failures: list[str]) -> None:
    """Check the live-eval harness exposes its validator API and CLI flags.

    Imports the module and inspects it rather than grepping its source, so a
    refactor that keeps the API intact does not fail the check.
    """
    path = Path(__file__).with_name(spec["module"])
    if not path.is_file():
        failures.append(f"{name}: missing harness {spec['module']}")
        return

    import importlib.util

    module_spec = importlib.util.spec_from_file_location(path.stem, path)
    if module_spec is None or module_spec.loader is None:
        failures.append(f"{name}: cannot import {spec['module']}")
        return
    module = importlib.util.module_from_spec(module_spec)
    try:
        module_spec.loader.exec_module(module)
    except Exception as error:  # noqa: BLE001 - report any import failure
        failures.append(f"{name}: harness import failed: {error}")
        return

    for symbol in spec.get("callables", []):
        if not callable(getattr(module, symbol, None)):
            failures.append(f"{name}: harness does not expose {symbol}()")

    if spec.get("cli_flags"):
        import subprocess
        import sys

        result = subprocess.run(
            [sys.executable, str(path), "--help"],
            capture_output=True, text=True, check=False, cwd=ROOT,
        )
        for flag in spec["cli_flags"]:
            if flag not in result.stdout:
                failures.append(f"{name}: harness --help does not offer {flag}")


def check_fixture_corpus(name: str, spec: dict, failures: list[str]) -> None:
    """Validate a multi-format fixture corpus through its real loader.

    The loader is the thing under test: it must cover the directory exactly,
    keep every format represented, and hand the Reviewer a normalized payload
    with no test metadata leaked into it.
    """
    loader_path = Path(__file__).with_name(spec["loader"])
    if not loader_path.is_file():
        failures.append(f"{name}: missing fixture loader {spec['loader']}")
        return

    import importlib.util

    module_spec = importlib.util.spec_from_file_location(loader_path.stem, loader_path)
    if module_spec is None or module_spec.loader is None:
        failures.append(f"{name}: cannot import {spec['loader']}")
        return
    module = importlib.util.module_from_spec(module_spec)
    try:
        module_spec.loader.exec_module(module)
        cases = module.load_fixture_cases()
    except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
        failures.append(f"{name}: fixture loader failed: {error}")
        return

    directory = TESTS / spec["directory"]
    on_disk = set(directory.iterdir()) if directory.is_dir() else set()
    loaded_paths = {Path(str(c["fixture_path"])) for c in cases}
    if loaded_paths != on_disk:
        failures.append(f"{name}: manifest does not exactly cover {spec['directory']}/")

    ids = [str(c.get("id", "")) for c in cases]
    if len(set(ids)) != len(ids):
        failures.append(f"{name}: fixture ids must be unique")

    suffixes = {p.suffix for p in loaded_paths}
    if suffixes != {".json", ".md", ".txt", ".yaml"}:
        failures.append(f"{name}: fixture format coverage is {sorted(suffixes)}")

    actual = Counter(str(c.get("expected_status", "")) for c in cases)
    if actual != Counter(spec["distribution"]):
        failures.append(f"{name}: fixture verdict distribution is {dict(actual)}")

    if "upstream_states" in spec:
        states = {str(c.get("upstream_status", "")) for c in cases}
        if not set(spec["upstream_states"]).issubset(states):
            failures.append(f"{name}: fixture upstream coverage is {sorted(states)}")

    for case in cases:
        for field, minimum in spec["payload_fields"].items():
            value = str(case.get(field, ""))
            if len(value) < minimum:
                failures.append(f"{name}: {case.get('id')} {field} payload too short")
            if "测试元数据" in value or "expected_status" in value:
                failures.append(f"{name}: {case.get('id')} leaks test metadata into {field}")


def check_manifests(failures: list[str]) -> None:
    """Both plugin manifests must be valid and agree on identity."""
    for rel in (".codex-plugin/plugin.json", ".claude-plugin/plugin.json"):
        path = ROOT / rel
        if not path.is_file():
            failures.append(f"manifest: missing {rel}")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            failures.append(f"manifest: {rel} invalid JSON: {error}")
            continue
        if data.get("name") != "snaptask":
            failures.append(f"manifest: {rel} name is {data.get('name')!r}")

    codex = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    if codex.get("skills") != "./skills/":
        failures.append(f"manifest: codex skills path is {codex.get('skills')!r}")


def check_no_orphan_skills(failures: list[str]) -> None:
    """Every skill directory on disk must appear in SPEC, and vice versa."""
    on_disk = {p.name for p in SKILLS.iterdir() if (p / "SKILL.md").is_file()}
    if on_disk != set(SPEC):
        for extra in sorted(on_disk - set(SPEC)):
            failures.append(f"spec: skills/{extra} exists but is not covered")
        for missing in sorted(set(SPEC) - on_disk):
            failures.append(f"spec: {missing} is specified but has no skill directory")


def main() -> int:
    """Run every structural check and report all failures at once."""
    failures: list[str] = []
    check_no_orphan_skills(failures)
    for name, spec in SPEC.items():
        check_skill(name, spec, failures)
    check_manifests(failures)

    if failures:
        print("SKILL CONTRACT FAILURES:")
        for item in failures:
            print(f"  - {item}")
        return 1
    print(f"OK: {len(SPEC)} skill contracts valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
