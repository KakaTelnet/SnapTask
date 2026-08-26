"""Run Task Decompose generation followed by independent decomposition review."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from tmp_20260722_run_task_decompose_review_evals import (
    build_codex_command,
    format_codex_failure,
    prepare_output_path,
    resolve_repeat,
    review_case,
    summarize_consensus,
)
from tmp_20260722_task_decompose_review_fixtures import load_fixture_cases


ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "tests" / "task-decompose-e2e-cases.json"
OUTPUT_DIR = Path("/private/tmp/snap-task-decompose-e2e-evals")


def parse_args() -> argparse.Namespace:
    """Parse optional case selection, repeat count, and list-only mode."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", help="Comma-separated case ids; default is all cases")
    parser.add_argument("--repeat", type=int)
    parser.add_argument("--list", action="store_true", help="List cases without invoking models")
    return parser.parse_args()


def load_e2e_cases() -> list[dict[str, object]]:
    """Join compact E2E metadata with controlled Goal fixture artifacts."""
    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError(f"{CASES_PATH}: unsupported schema_version")
    source_cases = {str(case["id"]): case for case in load_fixture_cases()}
    cases: list[dict[str, object]] = []
    for entry in payload.get("cases", []):
        source_id = str(entry["source_fixture_id"])
        if source_id not in source_cases:
            raise ValueError(f"{CASES_PATH}: unknown source fixture {source_id!r}")
        source = source_cases[source_id]
        cases.append(
            {
                **entry,
                "goal": source["goal"],
                "goal_review": entry.get("goal_review_override", source["goal_review"]),
            }
        )
    return cases


def language_instruction(language: str) -> str:
    """Return a deterministic output-language instruction for generation."""
    if language == "en":
        return "Respond in English while preserving supplied bilingual status labels."
    return "Respond in Chinese while preserving supplied English mode and field labels."


def build_generation_prompt(case: dict[str, object]) -> str:
    """Build a generator prompt without leaking downstream reviewer expectations."""
    return (
        "First read and follow skills/snap-task-decompose/SKILL.md and every reference it requires. "
        "Use only the supplied artifacts; do not inspect unrelated repository files. Choose the "
        "mode required by the upstream Goal Review state and user request. Preserve all Goal "
        "boundaries, invariants, evidence requirements, source priorities, and stop rules. "
        f"{language_instruction(str(case['language']))} Return only the Task Decompose result.\n\n"
        f"Goal:\n{case['goal']}\n\n"
        f"Goal Review result:\n{case['goal_review']}\n\n"
        f"User request:\n{case['user_request']}"
    )


def validate_generated_output(case: dict[str, object], output: str) -> list[str]:
    """Return missing-required and present-forbidden structural failures."""
    failures: list[str] = []
    folded_output = output.casefold()
    for fragment in case["required_fragments"]:
        if str(fragment).casefold() not in folded_output:
            failures.append(f"missing required fragment {fragment!r}")
    for fragment in case["forbidden_fragments"]:
        if str(fragment).casefold() in folded_output:
            failures.append(f"contains forbidden fragment {fragment!r}")
    return failures


def generate_case(codex: str, case: dict[str, object], run_number: int) -> dict[str, object]:
    """Generate one Task Decompose result in an isolated context."""
    case_id = str(case["id"])
    output_path = OUTPUT_DIR / f"{case_id}-{run_number}-generation.txt"
    prompt = build_generation_prompt(case)
    command = build_codex_command(
        codex=codex,
        execution_root=ROOT,
        output_path=output_path,
        prompt=prompt,
        skip_git_repo_check=False,
    )
    prepare_output_path(output_path)
    completed = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    output = output_path.read_text(encoding="utf-8") if output_path.exists() else ""
    failures: list[str] = []
    if completed.returncode != 0:
        failures.append(format_codex_failure(completed.returncode, completed.stderr))
    if not output.strip():
        failures.append("generation output is empty")
    failures.extend(validate_generated_output(case, output))
    first_line = output.strip().splitlines()[0] if output.strip() else ""
    return {
        "id": case_id,
        "run": run_number,
        "passed": not failures,
        "failures": failures,
        "first_line": first_line,
        "output": output,
        "output_path": str(output_path),
    }


def main() -> int:
    """Run generation and independent review, then report strict-majority E2E results."""
    args = parse_args()
    try:
        repeat = resolve_repeat(args.repeat)
    except ValueError as error:
        raise SystemExit(str(error)) from error

    cases = load_e2e_cases()
    if args.ids:
        selected = set(args.ids.split(","))
        cases = [case for case in cases if case["id"] in selected]
        missing = selected - {str(case["id"]) for case in cases}
        if missing:
            raise SystemExit(f"unknown case ids: {sorted(missing)}")

    if args.list:
        for case in cases:
            print(f"{case['id']}: upstream={case['upstream_status']}")
        print(f"CASE SUMMARY: {len(cases)} loaded")
        return 0

    codex = shutil.which("codex")
    if codex is None:
        raise SystemExit("codex executable not found")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    generation_results: list[dict[str, object]] = []
    e2e_results: list[dict[str, object]] = []
    for case in cases:
        for run_number in range(1, repeat + 1):
            generation = generate_case(codex, case, run_number)
            generation_results.append(generation)
            if generation["passed"]:
                review_input = {
                    "id": case["id"],
                    "language": case["language"],
                    "goal": case["goal"],
                    "goal_review": case["goal_review"],
                    "decomposition": generation["output"],
                    "expected_status": case["expected_review_status"],
                    "allow_reference_revision": False,
                }
                review = review_case(codex, review_input, run_number)
            else:
                review = {
                    "passed": False,
                    "first_line": "",
                    "failures": ["review skipped because generation contract failed"],
                }
            e2e_results.append(
                {
                    "id": case["id"],
                    "run": run_number,
                    "passed": bool(generation["passed"]) and bool(review["passed"]),
                    "generation": generation,
                    "review": review,
                }
            )

    for result in generation_results:
        marker = "PASS" if result["passed"] else "FAIL"
        print(f"{marker} GENERATION {result['id']}#{result['run']}: {result['first_line']}")
        for failure in result["failures"]:
            print(f"  - {failure}")
    failed_generations = sum(not bool(result["passed"]) for result in generation_results)
    print(
        f"GENERATION SUMMARY: {len(generation_results) - failed_generations}/"
        f"{len(generation_results)} passed"
    )

    flattened: list[dict[str, object]] = []
    for result in e2e_results:
        review = result["review"]
        marker = "PASS" if result["passed"] else "FAIL"
        print(
            f"{marker} E2E {result['id']}#{result['run']}: "
            f"review={review['first_line']}"
        )
        for failure in review["failures"]:
            print(f"  - {failure}")
        flattened.append(
            {"id": result["id"], "run": result["run"], "passed": result["passed"]}
        )

    consensus = summarize_consensus(flattened)
    for case_id, case_summary in consensus.items():
        marker = "PASS" if case_summary["passed"] else "FAIL"
        print(
            f"{marker} CONSENSUS {case_id}: "
            f"{case_summary['passed_runs']}/{case_summary['total_runs']} runs passed "
            f"({case_summary['required_passes']} required)"
        )
    failed_cases = sum(not bool(item["passed"]) for item in consensus.values())
    print(
        f"E2E SUMMARY: {len(consensus) - failed_cases}/{len(consensus)} cases "
        "passed by consensus"
    )
    return 1 if failed_cases else 0


if __name__ == "__main__":
    raise SystemExit(main())
