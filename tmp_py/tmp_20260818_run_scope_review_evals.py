"""Run isolated three-run consensus evaluations for snap-scope-review."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "tests" / "scope-review-cases.json"
OUTPUT_DIR = Path("/private/tmp/snap-scope-review-evals")
REQUIRED_SECTIONS = (
    (
        "score",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(?:综合评分|overall score)\s*:"),
    ),
    (
        "judgment",
        re.compile(
            r"(?im)^(?:#{1,3}\s*)?\**\s*"
            r"(?:总体判断|overall judgment|overall assessment)\s*:"
        ),
    ),
    (
        "strengths",
        re.compile(
            r"(?im)^(?:#{1,3}\s*)?\**\s*"
            r"(?:做得好的地方|strengths|what (?:was|is) done well|what works well)\s*:"
        ),
    ),
    (
        "checks",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(?:关键检查|key checks)\s*:"),
    ),
    (
        "findings",
        re.compile(
            r"(?im)^(?:#{1,3}\s*)?\**\s*"
            r"(?:需要改进的地方|needs improvement|needed improvements|"
            r"required improvements|"
            r"improvements required|areas needing improvement)\s*:"
        ),
    ),
    (
        "next action",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(?:下一步|next step|next action)\s*:"),
    ),
)
STATUS_PREFIX = re.compile(r"(?i)^(?:审核结果|review result|verdict)\s*:")
GATE_PATTERNS = (
    ("background", re.compile(r"(?i)(?:背景与问题|background)")),
    (
        "users and core value",
        re.compile(r"(?i)(?:目标用户与核心价值|users? and core value)"),
    ),
    ("boundaries", re.compile(r"(?i)(?:边界明确性|boundaries)")),
    (
        "success criteria",
        re.compile(r"(?i)(?:成功标准可观察|success criteria)"),
    ),
    (
        "features and priorities",
        re.compile(r"(?i)(?:功能与优先级|features? and priorit(?:y|ies))"),
    ),
    (
        "non-functional requirements",
        re.compile(r"(?i)(?:非功能需求|non-functional requirements?)"),
    ),
    (
        "journeys and phases",
        re.compile(r"(?i)(?:用户旅程与阶段|journeys? and phases?)"),
    ),
    (
        "risks and internal consistency",
        re.compile(r"(?i)(?:风险与内部一致性|risks? and internal consistency)"),
    ),
)
# The part-attribution column is what lets a later re-review re-run only the
# gates whose part changed. A Reviewer that drops it fails the case.
PART_COLUMN = re.compile(r"(?i)(?:适用部分|applicable part)")


def parse_args() -> argparse.Namespace:
    """Parse case selection, repeat count, and list-only mode."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", help="Comma-separated case ids; default is all cases")
    parser.add_argument("--repeat", type=int)
    parser.add_argument("--list", action="store_true", help="List cases without invoking a model")
    return parser.parse_args()


def resolve_repeat(requested: int | None) -> int:
    """Return the explicit count or the stable three-run default."""
    repeat = requested if requested is not None else 3
    if repeat < 1:
        raise ValueError("--repeat must be at least 1")
    return repeat


def load_cases() -> list[dict[str, object]]:
    """Load durable Scope Reviewer behavior cases."""
    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError(f"{CASES_PATH}: unsupported schema_version")
    return payload["cases"]


def summarize_consensus(
    results: list[dict[str, object]],
) -> dict[str, dict[str, int | bool]]:
    """Aggregate isolated runs with a strict-majority threshold."""
    summary: dict[str, dict[str, int | bool]] = {}
    for result in results:
        case_id = str(result["id"])
        item = summary.setdefault(
            case_id,
            {"passed_runs": 0, "total_runs": 0, "required_passes": 0, "passed": False},
        )
        item["total_runs"] = int(item["total_runs"]) + 1
        if bool(result["passed"]):
            item["passed_runs"] = int(item["passed_runs"]) + 1
    for item in summary.values():
        required = int(item["total_runs"]) // 2 + 1
        item["required_passes"] = required
        item["passed"] = int(item["passed_runs"]) >= required
    return summary


def build_codex_command(codex: str, output_path: Path, prompt: str) -> list[str]:
    """Build an isolated read-only Codex command."""
    return [
        codex,
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--sandbox",
        "read-only",
        "--color",
        "never",
        "--cd",
        str(ROOT),
        "--output-last-message",
        str(output_path),
        prompt,
    ]


def format_codex_failure(returncode: int, stderr: str) -> str:
    """Return a compact diagnostic that preserves the useful stderr tail."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    detail = " | ".join(lines[-3:])
    if len(detail) > 600:
        detail = detail[-600:]
    suffix = f": {detail}" if detail else ""
    return f"codex exit {returncode}{suffix}"


def validate_response(
    case: dict[str, object],
    response: str,
    returncode: int,
    stderr: str,
) -> list[str]:
    """Validate one bilingual Reviewer response without invoking a model."""
    failures: list[str] = []
    first_line = response.strip().splitlines()[0] if response.strip() else ""
    if returncode != 0:
        failures.append(format_codex_failure(returncode, stderr))
    if STATUS_PREFIX.match(first_line) is None:
        failures.append(f"first line {first_line!r} lacks review prefix")
    expected_status = str(case["expected_status"])
    if expected_status not in first_line:
        failures.append(f"first line {first_line!r} lacks {expected_status!r}")
    for section_name, pattern in REQUIRED_SECTIONS:
        if pattern.search(response) is None:
            failures.append(f"missing semantic section {section_name!r}")
    for gate_name, pattern in GATE_PATTERNS:
        if pattern.search(response) is None:
            failures.append(f"missing gate check {gate_name!r}")
    if PART_COLUMN.search(response) is None:
        failures.append("missing part attribution column; revision cannot be scoped")
    return failures


def build_prompt(case: dict[str, object]) -> str:
    """Build a review prompt without leaking the expected verdict."""
    language = str(case.get("language", "zh"))
    language_instruction = (
        "Respond in English except for the exact bilingual verdict labels."
        if language == "en"
        else "Respond in Chinese while preserving the exact bilingual verdict labels."
    )
    return (
        "First read and follow skills/snap-scope-review/SKILL.md and every reference it requires. "
        "Do not inspect unrelated repository files. Review only; do not rewrite either part. "
        f"{language_instruction}\n\n"
        f"{render_scope(case)}"
    )


def render_scope(case: dict[str, object]) -> str:
    """Render the scope under review.

    Unit cases carry the two parts separately. The E2E handoff carries whatever
    the Maker generated as one blob, because splitting a generated document on
    a heading the Maker is not contractually required to emit would test the
    splitter rather than the Reviewer.
    """
    if case.get("scope"):
        return f"Scope (both parts, as generated):\n{case['scope']}"
    return (
        f"Scope part 1 of 2 — Aim:\n{case['aim']}\n\n"
        f"Scope part 2 of 2 — Plan:\n{case['plan']}"
    )


def review_case(
    codex: str,
    case: dict[str, object],
    run_number: int,
) -> dict[str, object]:
    """Review one Plan in a fresh context and validate its output."""
    case_id = str(case["id"])
    output_path = OUTPUT_DIR / f"{case_id}-{run_number}.txt"
    output_path.unlink(missing_ok=True)
    completed = subprocess.run(
        build_codex_command(codex, output_path, build_prompt(case)),
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    response = output_path.read_text(encoding="utf-8") if output_path.exists() else ""
    first_line = response.strip().splitlines()[0] if response.strip() else ""
    failures = validate_response(
        case,
        response,
        returncode=completed.returncode,
        stderr=completed.stderr,
    )
    return {
        "id": case_id,
        "run": run_number,
        "passed": not failures,
        "failures": failures,
        "first_line": first_line,
        "output": response,
    }


def main() -> int:
    """Run selected reviews and report run-level and consensus results."""
    args = parse_args()
    try:
        repeat = resolve_repeat(args.repeat)
    except ValueError as error:
        raise SystemExit(str(error)) from error
    cases = load_cases()
    if args.ids:
        selected = set(args.ids.split(","))
        cases = [case for case in cases if case["id"] in selected]
        missing = selected - {str(case["id"]) for case in cases}
        if missing:
            raise SystemExit(f"unknown case ids: {sorted(missing)}")
    if args.list:
        for case in cases:
            print(f"{case['id']}: {case['expected_status']}")
        print(f"CASE SUMMARY: {len(cases)} loaded")
        return 0

    codex = shutil.which("codex")
    if codex is None:
        raise SystemExit("codex executable not found")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results = [
        review_case(codex, case, run_number)
        for case in cases
        for run_number in range(1, repeat + 1)
    ]
    for result in results:
        marker = "PASS" if result["passed"] else "FAIL"
        print(f"{marker} {result['id']}#{result['run']}: {result['first_line']}")
        for failure in result["failures"]:
            print(f"  - {failure}")
    failed_runs = sum(not bool(result["passed"]) for result in results)
    print(f"RUN SUMMARY: {len(results) - failed_runs}/{len(results)} passed")

    consensus = summarize_consensus(results)
    for case_id, item in consensus.items():
        marker = "PASS" if item["passed"] else "FAIL"
        print(
            f"{marker} CONSENSUS {case_id}: "
            f"{item['passed_runs']}/{item['total_runs']} runs passed "
            f"({item['required_passes']} required)"
        )
    failed_cases = sum(not bool(item["passed"]) for item in consensus.values())
    print(
        f"EVAL SUMMARY: {len(consensus) - failed_cases}/{len(consensus)} cases "
        "passed by consensus"
    )
    return 1 if failed_cases else 0


if __name__ == "__main__":
    raise SystemExit(main())
