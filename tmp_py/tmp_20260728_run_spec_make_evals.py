"""Run isolated behavioral evaluations for snap-spec-make."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "tests" / "spec-make-cases.json"
OUTPUT_DIR = Path("/private/tmp/snap-spec-make-evals")
CODEX_TIMEOUT_SECONDS = 600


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


def load_cases() -> list[dict[str, object]]:
    """Load durable Spec Maker behavior cases."""
    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError(f"{CASES_PATH}: unsupported schema_version")
    return payload["cases"]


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


def build_prompt(case: dict[str, object]) -> str:
    """Build a guided Maker prompt from one durable case."""
    language = str(case.get("language", "zh"))
    language_instruction = (
        "Respond in English while preserving supplied bilingual labels."
        if language == "en"
        else "Respond in Chinese while preserving supplied English identifiers."
    )
    return (
        "First read and follow skills/snap-spec-make/SKILL.md and every reference it requires. "
        "Use only the supplied request and named Spec contract files; do not inspect unrelated "
        "repository files. Create or revise only; do not independently review the Spec. "
        f"{language_instruction}\n\n"
        f"User request:\n{case['input']}"
    )


def validate_response(case: dict[str, object], output: str) -> list[str]:
    """Validate one Maker response against durable structural expectations."""
    failures: list[str] = []
    folded = output.casefold()
    for fragment in case.get("must_include", []):
        if str(fragment).casefold() not in folded:
            failures.append(f"must_include: {fragment!r} not found")
    for fragment in case.get("must_exclude", []):
        if str(fragment).casefold() in folded:
            failures.append(f"must_exclude: {fragment!r} found")
    for alternatives in case.get("must_include_any", []):
        if not any(str(item).casefold() in folded for item in alternatives):
            failures.append(f"must_include_any: none of {alternatives!r} found")
    for pattern in case.get("must_match", []):
        if re.search(str(pattern), output, re.IGNORECASE) is None:
            failures.append(f"must_match: {pattern!r} not matched")
    if case.get("reject_maker_judgment") and case.get("mode") != "approved_handoff":
        for marker in ["综合评分:", "架构审核结果:", "Spec Review Result:"]:
            if marker.casefold() in folded:
                failures.append(
                    f"reject_maker_judgment: maker emitted verdict marker {marker!r}"
                )
                break
    return failures


def run_case(
    codex: str,
    case: dict[str, object],
    run_number: int,
) -> dict[str, object]:
    """Run one Maker case in a fresh context."""
    case_id = str(case["id"])
    output_path = OUTPUT_DIR / f"{case_id}-{run_number}.txt"
    output_path.unlink(missing_ok=True)
    failures: list[str] = []
    try:
        completed = subprocess.run(
            build_codex_command(codex, output_path, build_prompt(case)),
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=CODEX_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        failures.append(f"codex timeout after {CODEX_TIMEOUT_SECONDS} seconds")
    else:
        if completed.returncode != 0:
            failures.append(format_codex_failure(completed.returncode, completed.stderr))
    output = output_path.read_text(encoding="utf-8") if output_path.exists() else ""
    if not output.strip():
        failures.append("maker output is empty")
    failures.extend(validate_response(case, output))
    first_line = output.strip().splitlines()[0] if output.strip() else ""
    return {
        "id": case_id,
        "run": run_number,
        "passed": not failures,
        "failures": failures,
        "first_line": first_line,
        "output": output,
    }


def main() -> int:
    """Run selected Maker cases and print a compact result summary."""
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
            print(f"{case['id']}: mode={case['mode']}")
        print(f"CASE SUMMARY: {len(cases)} loaded")
        return 0

    codex = shutil.which("codex")
    if codex is None:
        raise SystemExit("codex executable not found")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    results = [
        run_case(codex, case, run_number)
        for case in cases
        for run_number in range(1, repeat + 1)
    ]
    for result in results:
        marker = "PASS" if result["passed"] else "FAIL"
        print(f"{marker} {result['id']}#{result['run']}: {result['first_line']}")
        for failure in result["failures"]:
            print(f"  - {failure}")
    failed = sum(not bool(result["passed"]) for result in results)
    print(f"RUN SUMMARY: {len(results) - failed}/{len(results)} runs passed")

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
