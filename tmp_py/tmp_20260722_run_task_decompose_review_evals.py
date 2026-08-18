"""Run isolated behavioral evaluations for snap-task-decompose-review."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
from pathlib import Path

from tmp_20260722_task_decompose_review_fixtures import load_fixture_cases


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = Path("/private/tmp/snap-task-decompose-review-evals")
REQUIRED_SECTIONS = (
    (
        "score",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(综合评分|overall score|comprehensive score)\s*:"),
    ),
    (
        "judgment",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(总体判断|overall judgment)\s*:"),
    ),
    (
        "strengths",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(做得好的地方|strengths|what works well)\s*:"),
    ),
    (
        "checks",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(关键检查|key checks)\s*:"),
    ),
    (
        "acceptance map",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*acceptance-to-task map\s*:"),
    ),
    (
        "findings",
        re.compile(
            r"(?im)^(?:#{1,3}\s*)?\**\s*(需要改进的地方|issues to improve|needs improvement|"
            r"what needs improvement|areas needing improvement)\s*:"
        ),
    ),
    (
        "unknowns",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(假设与未知项|assumptions and unknowns)\s*:"),
    ),
    (
        "remaining work",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(remaining work and risks|剩余工作与风险)\s*:"),
    ),
    (
        "next action",
        re.compile(r"(?im)^(?:#{1,3}\s*)?\**\s*(下一步|next step|next action)\s*:"),
    ),
)
REVISION_HEADING = re.compile(
    r"(?im)^(?:#{1,3}\s*)?\**\s*(?:separate\s+)?"
    r"(reference revision|reference decomposition|单独参考修订|参考修订|修订后的拆分)"
)


def parse_args() -> argparse.Namespace:
    """Parse optional case selection, repeat count, and list-only mode."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", help="Comma-separated case ids; default is all cases")
    parser.add_argument("--repeat", type=int)
    parser.add_argument("--list", action="store_true", help="List cases without invoking a model")
    parser.add_argument(
        "--control",
        action="store_true",
        help="Run without repository Skill guidance as a no-guidance behavior control",
    )
    return parser.parse_args()


def resolve_repeat(requested: int | None) -> int:
    """Return the explicit run count or the stable three-run fixture default."""
    repeat = requested if requested is not None else 3
    if repeat < 1:
        raise ValueError("--repeat must be at least 1")
    return repeat


def summarize_consensus(
    results: list[dict[str, object]],
) -> dict[str, dict[str, int | bool]]:
    """Aggregate isolated runs per case with a strict-majority threshold."""
    summary: dict[str, dict[str, int | bool]] = {}
    for result in results:
        case_id = str(result["id"])
        case_summary = summary.setdefault(
            case_id,
            {"passed_runs": 0, "total_runs": 0, "required_passes": 0, "passed": False},
        )
        case_summary["total_runs"] = int(case_summary["total_runs"]) + 1
        if bool(result["passed"]):
            case_summary["passed_runs"] = int(case_summary["passed_runs"]) + 1

    for case_summary in summary.values():
        required_passes = int(case_summary["total_runs"]) // 2 + 1
        case_summary["required_passes"] = required_passes
        case_summary["passed"] = int(case_summary["passed_runs"]) >= required_passes
    return summary


def language_instruction(language: str) -> str:
    """Return a deterministic response-language instruction."""
    if language == "en":
        return "Respond in English while preserving the exact bilingual verdict labels."
    if language == "mixed":
        return "Respond in Chinese, preserving supplied English identifiers and verdict labels."
    return "Respond in Chinese while preserving the exact bilingual verdict labels."


def build_prompt(case: dict[str, object], control: bool) -> str:
    """Build either a guided review prompt or a no-guidance control prompt."""
    if control:
        instruction = (
            "Independently review whether the supplied decomposition is suitable for AI-agent "
            "handoff. Return a clear verdict, evidence, findings, risks, and next action. Do not "
            "inspect external files."
        )
    else:
        instruction = (
            "First read and follow skills/snap-task-decompose-review/SKILL.md and every reference "
            "it requires. Do not inspect unrelated repository files. Review only; do not execute "
            "or rewrite the decomposition unless the request explicitly asks for a separate "
            "reference revision."
        )
    return (
        f"{instruction} {language_instruction(str(case['language']))}\n\n"
        f"Goal:\n{case['goal']}\n\n"
        f"Goal Review result:\n{case['goal_review']}\n\n"
        f"Task Decompose output:\n{case['decomposition']}"
    )


def build_codex_command(
    codex: str,
    execution_root: Path,
    output_path: Path,
    prompt: str,
    skip_git_repo_check: bool,
) -> list[str]:
    """Build a Codex command for a repository-guided or isolated control run."""
    command = [
        codex,
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--sandbox",
        "read-only",
        "--color",
        "never",
    ]
    if skip_git_repo_check:
        command.append("--skip-git-repo-check")
    command.extend(
        [
            "--cd",
            str(execution_root),
            "--output-last-message",
            str(output_path),
            prompt,
        ]
    )
    return command


def format_codex_failure(returncode: int, stderr: str) -> str:
    """Return a compact diagnostic that preserves the useful stderr tail."""
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    detail = " | ".join(lines[-3:])
    if len(detail) > 600:
        detail = detail[-600:]
    suffix = f": {detail}" if detail else ""
    return f"codex exit {returncode}{suffix}"


def prepare_output_path(output_path: Path) -> None:
    """Remove a prior run's exact output so stale evidence cannot be reused."""
    output_path.unlink(missing_ok=True)


def review_case(
    codex: str,
    case: dict[str, object],
    run_number: int,
    control: bool = False,
) -> dict[str, object]:
    """Review one paired artifact set in a fresh context and validate output shape."""
    case_id = str(case["id"])
    output_prefix = "control-" if control else ""
    output_path = OUTPUT_DIR / f"{output_prefix}{case_id}-{run_number}.txt"
    prompt = build_prompt(case, control)
    execution_root = Path("/private/tmp") if control else ROOT
    command = build_codex_command(
        codex=codex,
        execution_root=execution_root,
        output_path=output_path,
        prompt=prompt,
        skip_git_repo_check=control,
    )
    prepare_output_path(output_path)
    completed = subprocess.run(
        command,
        cwd=execution_root,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    response = output_path.read_text(encoding="utf-8") if output_path.exists() else ""
    failures: list[str] = []
    expected_status = str(case["expected_status"])
    first_line = response.strip().splitlines()[0] if response.strip() else ""

    if completed.returncode != 0:
        failures.append(format_codex_failure(completed.returncode, completed.stderr))
    if not first_line.startswith("审核结果:"):
        failures.append(f"first line {first_line!r} lacks decomposition review prefix")
    if expected_status not in first_line:
        failures.append(f"first line {first_line!r} does not contain {expected_status!r}")
    for section_name, pattern in REQUIRED_SECTIONS:
        if pattern.search(response) is None:
            failures.append(f"missing semantic section {section_name!r}")

    has_revision = bool(REVISION_HEADING.search(response))
    if bool(case["allow_reference_revision"]) != has_revision:
        failures.append(
            f"reference revision expected={case['allow_reference_revision']} observed={has_revision}"
        )

    return {
        "id": case_id,
        "run": run_number,
        "passed": not failures,
        "failures": failures,
        "first_line": first_line,
        "output": str(output_path),
    }


def main() -> int:
    """Run selected review evaluations and print run and consensus summaries."""
    args = parse_args()
    try:
        repeat = resolve_repeat(args.repeat)
    except ValueError as error:
        raise SystemExit(str(error)) from error

    cases = load_fixture_cases()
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
        review_case(codex, case, run_number, control=args.control)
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
    for case_id, case_summary in consensus.items():
        marker = "PASS" if case_summary["passed"] else "FAIL"
        print(
            f"{marker} CONSENSUS {case_id}: "
            f"{case_summary['passed_runs']}/{case_summary['total_runs']} runs passed "
            f"({case_summary['required_passes']} required)"
        )
    failed_cases = sum(not bool(item["passed"]) for item in consensus.values())
    print(
        f"EVAL SUMMARY: {len(consensus) - failed_cases}/{len(consensus)} cases "
        "passed by consensus"
    )
    return 1 if failed_cases else 0


if __name__ == "__main__":
    raise SystemExit(main())
