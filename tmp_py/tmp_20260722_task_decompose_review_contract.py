"""Validate Task Decompose and Task Decompose Review contracts and fixtures."""

from __future__ import annotations

import json
import importlib.util
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DECOMPOSE_SKILL = ROOT / "skills" / "task-decompose" / "SKILL.md"
TASK_CARD = ROOT / "skills" / "task-decompose" / "references" / "task-card.md"
REVIEW_SKILL = ROOT / "skills" / "task-decompose-review" / "SKILL.md"
REVIEW_RUBRIC = (
    ROOT / "skills" / "task-decompose-review" / "references" / "review-rubric.md"
)
REVIEW_AGENT = ROOT / "skills" / "task-decompose-review" / "agents" / "openai.yaml"
MANIFEST = ROOT / "tests" / "task-decompose-review-fixtures.json"
FIXTURE_DIR = ROOT / "tests" / "task-decompose-review-fixtures"
FIXTURE_LOADER = ROOT / "tmp_py" / "tmp_20260722_task_decompose_review_fixtures.py"
LIVE_HARNESS = ROOT / "tmp_py" / "tmp_20260722_run_task_decompose_review_evals.py"
E2E_MANIFEST = ROOT / "tests" / "task-decompose-e2e-cases.json"
E2E_HARNESS = ROOT / "tmp_py" / "tmp_20260722_run_task_decompose_e2e_evals.py"


def require(text: str, fragments: tuple[str, ...], source: str) -> list[str]:
    """Return one failure for every required fragment missing from a source."""
    return [f"{source}: missing {fragment!r}" for fragment in fragments if fragment not in text]


def read_required(path: Path, failures: list[str]) -> str:
    """Read a required UTF-8 file or record that it does not exist."""
    if not path.exists():
        failures.append(f"missing required file: {path.relative_to(ROOT)}")
        return ""
    return path.read_text(encoding="utf-8")


def validate_manifest(failures: list[str]) -> None:
    """Validate the paired multi-format review fixture corpus."""
    if not MANIFEST.exists():
        failures.append(f"missing required file: {MANIFEST.relative_to(ROOT)}")
        return

    try:
        payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
        cases = payload["cases"]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        failures.append(f"fixture manifest: {error}")
        return

    if len(cases) != 11:
        failures.append(f"fixtures: expected 11 cases, got {len(cases)}")
    ids = [str(case.get("id", "")) for case in cases]
    if len(ids) != len(set(ids)):
        failures.append("fixtures: ids must be unique")

    expected_distribution = Counter(
        {
            "通过: Approved": 3,
            "修订: Revision Required": 6,
            "驳回: Rejected": 2,
        }
    )
    actual_distribution = Counter(str(case.get("expected_status", "")) for case in cases)
    if actual_distribution != expected_distribution:
        failures.append(f"fixtures: unexpected status distribution {actual_distribution}")

    paths = [MANIFEST.parent / str(case.get("path", "")) for case in cases]
    expected_paths = set(FIXTURE_DIR.iterdir()) if FIXTURE_DIR.exists() else set()
    if set(paths) != expected_paths:
        failures.append("fixtures: manifest paths do not exactly cover fixture directory")
    suffixes = {path.suffix for path in paths}
    if suffixes != {".json", ".md", ".txt", ".yaml"}:
        failures.append(f"fixtures: format coverage differs: {suffixes}")
    for path in paths:
        if not path.is_file():
            failures.append(f"fixtures: missing file {path.relative_to(ROOT)}")


def validate_loaded_cases(failures: list[str]) -> None:
    """Validate normalized model inputs without leaking fixture metadata."""
    if not FIXTURE_LOADER.exists():
        failures.append(f"missing required file: {FIXTURE_LOADER.relative_to(ROOT)}")
        return

    spec = importlib.util.spec_from_file_location("task_decompose_review_fixtures", FIXTURE_LOADER)
    if spec is None or spec.loader is None:
        failures.append("fixture loader: unable to create import spec")
        return
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
        cases = module.load_fixture_cases()
    except (KeyError, OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        failures.append(f"fixture loader: {error}")
        return

    if len(cases) != 11:
        failures.append(f"fixture loader: expected 11 cases, got {len(cases)}")
    upstream_states = {str(case.get("upstream_status", "")) for case in cases}
    expected_states = {
        "通过: Approved",
        "修订: Revision Required",
        "驳回: Rejected",
        "Unreviewed",
    }
    if not expected_states.issubset(upstream_states):
        failures.append(f"fixture loader: upstream coverage incomplete {upstream_states}")
    for case in cases:
        for field, minimum in (("goal", 80), ("goal_review", 20), ("decomposition", 80)):
            value = str(case.get(field, ""))
            if len(value) < minimum:
                failures.append(f"fixture loader: {case.get('id')} {field} is too short")
            if "测试元数据" in value or "expected_status" in value:
                failures.append(f"fixture loader: {case.get('id')} leaks metadata into {field}")
        if case.get("id") == "approved-contract-first-decomposition":
            decomposition = str(case.get("decomposition", ""))
            failures.extend(
                require(
                    decomposition,
                    (
                        "state-to-contract map artifact",
                        "inspect the state-to-contract map",
                        "required messages are visible",
                        "If a named test is missing",
                        "rerun every affected test command after any test change",
                    ),
                    "approved-contract-first-decomposition",
                )
            )


def validate_e2e_cases(failures: list[str]) -> None:
    """Validate four upstream-state cases for generator-to-reviewer evaluation."""
    if not E2E_MANIFEST.exists():
        failures.append(f"missing required file: {E2E_MANIFEST.relative_to(ROOT)}")
        return
    try:
        payload = json.loads(E2E_MANIFEST.read_text(encoding="utf-8"))
        cases = payload["cases"]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        failures.append(f"e2e manifest: {error}")
        return
    if len(cases) != 4:
        failures.append(f"e2e cases: expected 4, got {len(cases)}")
    ids = [str(case.get("id", "")) for case in cases]
    if len(ids) != len(set(ids)):
        failures.append("e2e cases: ids must be unique")
    states = {str(case.get("upstream_status", "")) for case in cases}
    expected_states = {
        "通过: Approved",
        "修订: Revision Required",
        "驳回: Rejected",
        "Unreviewed",
    }
    if states != expected_states:
        failures.append(f"e2e cases: upstream states differ {states}")
    for case in cases:
        if case.get("expected_review_status") != "通过: Approved":
            failures.append(f"e2e cases: {case.get('id')} reviewer must expect Approved behavior")
        if not case.get("required_fragments") or not case.get("forbidden_fragments"):
            failures.append(f"e2e cases: {case.get('id')} lacks structural assertions")


def main() -> int:
    """Run contract checks and print a compact result."""
    failures: list[str] = []
    decompose_text = read_required(DECOMPOSE_SKILL, failures)
    task_card_text = read_required(TASK_CARD, failures)
    review_text = read_required(REVIEW_SKILL, failures)
    rubric_text = read_required(REVIEW_RUBRIC, failures)
    agent_text = read_required(REVIEW_AGENT, failures)
    harness_text = read_required(LIVE_HARNESS, failures)
    e2e_harness_text = read_required(E2E_HARNESS, failures)

    failures.extend(
        require(
            decompose_text,
            (
                "Goal Handoff",
                "Discovery Mode",
                "Draft Decomposition Mode",
                "Final Task Card Mode",
                "acceptance conditions",
                "conflict risk",
                "verification exit",
                "Completion status",
                "Integration checks",
                "Unfinished",
                "Unverifiable",
                "Blocked",
                "Out of scope",
                "Residual risks",
                "Next action",
                "Candidate verification exit",
            ),
            "task-decompose/SKILL.md",
        )
    )
    failures.extend(
        require(
            task_card_text,
            (
                "Forbidden changes:",
                "Dependent contracts:",
                "Invariants to preserve:",
                "Verification exit:",
                "Conflict risk:",
                "Parallel suitability:",
            ),
            "task-card.md",
        )
    )
    failures.extend(
        require(
            review_text,
            (
                "review only",
                "Goal Review",
                "Acceptance-to-task map",
                "通过: Approved",
                "修订: Revision Required",
                "驳回: Rejected",
                "Remaining work and risks",
                "Do not rewrite",
            ),
            "task-decompose-review/SKILL.md",
        )
    )
    failures.extend(
        require(
            rubric_text,
            (
                "Upstream gate correctness",
                "Acceptance coverage",
                "Contract preservation",
                "Task independence",
                "Dependency order",
                "Conflict visibility",
                "Verification exits",
                "Completion visibility",
                "hard gate",
            ),
            "review-rubric.md",
        )
    )
    failures.extend(
        require(
            agent_text,
            (
                'display_name: "Task Decompose Review"',
                "$task-decompose-review",
            ),
            "task-decompose-review/agents/openai.yaml",
        )
    )
    failures.extend(
        require(
            harness_text,
            (
                'parser.add_argument("--ids"',
                'parser.add_argument("--repeat"',
                'parser.add_argument("--list"',
                "summarize_consensus",
                "RUN SUMMARY",
                "EVAL SUMMARY",
            ),
            "task-decompose-review live harness",
        )
    )
    failures.extend(
        require(
            e2e_harness_text,
            (
                'parser.add_argument("--ids"',
                'parser.add_argument("--repeat"',
                'parser.add_argument("--list"',
                "generate_case",
                "review_case",
                "GENERATION SUMMARY",
                "E2E SUMMARY",
            ),
            "task-decompose e2e harness",
        )
    )
    validate_manifest(failures)
    validate_loaded_cases(failures)
    validate_e2e_cases(failures)

    if failures:
        print("TASK DECOMPOSE REVIEW CONTRACT FAIL")
        for failure in failures:
            print(f"- {failure}")
        return 1

    print("TASK DECOMPOSE REVIEW CONTRACT PASS: 11 multi-format cases")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
