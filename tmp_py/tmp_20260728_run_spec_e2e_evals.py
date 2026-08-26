"""Run Spec generation followed by independent Spec review."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from tmp_20260728_run_spec_review_evals import (
    OUTPUT_DIR as REVIEW_OUTPUT_DIR,
    build_codex_command,
    format_codex_failure,
    resolve_repeat,
    review_case,
    summarize_consensus,
)


ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "tests" / "spec-e2e-cases.json"
OUTPUT_DIR = Path("/private/tmp/snap-spec-e2e-evals")
GENERATION_TIMEOUT_SECONDS = 1800


def parse_args() -> argparse.Namespace:
    """Parse case selection, repeat count, and list-only mode."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--ids", help="Comma-separated case ids; default is all cases")
    parser.add_argument("--repeat", type=int)
    parser.add_argument("--list", action="store_true", help="List cases without invoking models")
    return parser.parse_args()


def load_cases() -> list[dict[str, object]]:
    """Load compact Spec E2E cases."""
    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError(f"{CASES_PATH}: unsupported schema_version")
    return payload["cases"]


def combined_architecture_decisions(case: dict[str, object]) -> str:
    """Join the ordered normative decision blocks into one ledger payload.

    Blocks are an ordered array: append a new one at the end. They were once
    separate `architecture_decisions_*` keys joined in sorted() order, which
    forced each new supplement to carry another leading `z` to sort last.
    """
    blocks = case["architecture_decision_blocks"]
    if not isinstance(blocks, list):
        raise TypeError(f"{case.get('id')}: architecture_decision_blocks must be a list")
    return "\n\n".join(str(block).strip() for block in blocks if str(block).strip())


def build_generation_prompt(case: dict[str, object]) -> str:
    """Build a complete-input Maker prompt without leaking review expectations."""
    decisions = combined_architecture_decisions(case)
    return (
        "First read and follow skills/snap-spec-make/SKILL.md and every reference it requires. "
        "Use only the supplied artifacts; do not inspect unrelated repository files. Aim and "
        "Plan are approved and every architecture decision below is confirmed. Treat the decision "
        "blocks as an immutable Normative Contract Ledger that remains attached verbatim to the "
        "complete Spec bundle. Generate the "
        "complete Spec Draft and required ADRs now without asking another discovery question. "
        "Include a Normative Contract Ledger coverage index in the main Spec; map modules, "
        "interfaces, risks, and ADRs to ledger blocks instead of duplicating every ledger field. "
        "Do not review or score it. Respond in Chinese while preserving supplied English "
        "labels.\n\n"
        f"Aim status:\n{case['aim_status']}\n\n"
        f"Approved $aim:\n{case['aim']}\n\n"
        f"Plan status:\n{case['plan_status']}\n\n"
        f"Approved $plan:\n{case['plan']}\n\n"
        f"Normative Contract Ledger -- confirmed architecture decisions:\n{decisions}"
    )


def build_review_input(
    case: dict[str, object],
    generated_output: str,
) -> dict[str, object]:
    """Build the complete generated Spec bundle for isolated review."""
    return {
        "id": case["id"],
        "language": case["language"],
        "aim_status": case["aim_status"],
        "aim": case["aim"],
        "plan_status": case["plan_status"],
        "plan": case["plan"],
        "spec": generated_output,
        "adrs": "Included inline in the generated Spec output.",
        "normative_decision_ledger": combined_architecture_decisions(case),
        "expected_status": case["expected_review_status"],
    }


def validate_generated_output(
    case: dict[str, object],
    output: str,
) -> list[str]:
    """Validate Maker structure while allowing cited upstream verdict labels."""
    failures: list[str] = []
    folded = output.casefold()
    for fragment in case["required_generation_fragments"]:
        if str(fragment).casefold() not in folded:
            failures.append(f"missing required generation fragment {fragment!r}")
    for marker in [
        "审核结果:",
        "架构审核结果:",
        "综合评分:",
        "review result:",
        "overall score:",
    ]:
        if marker.casefold() in folded:
            failures.append(f"Maker emitted forbidden review marker {marker!r}")
            break
    return failures


def generate_case(
    codex: str,
    case: dict[str, object],
    run_number: int,
) -> dict[str, object]:
    """Generate one complete Spec in an isolated context."""
    case_id = str(case["id"])
    output_path = OUTPUT_DIR / f"{case_id}-{run_number}-generation.txt"
    output_path.unlink(missing_ok=True)
    failures: list[str] = []
    try:
        completed = subprocess.run(
            build_codex_command(codex, output_path, build_generation_prompt(case)),
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=GENERATION_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        failures.append(
            f"codex timeout after {GENERATION_TIMEOUT_SECONDS} seconds"
        )
    else:
        if completed.returncode != 0:
            failures.append(format_codex_failure(completed.returncode, completed.stderr))
    output = output_path.read_text(encoding="utf-8") if output_path.exists() else ""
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
    }


def main() -> int:
    """Run generation and fresh-context review with strict-majority consensus."""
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
            print(f"{case['id']}: {case['expected_review_status']}")
        print(f"CASE SUMMARY: {len(cases)} loaded")
        return 0

    codex = shutil.which("codex")
    if codex is None:
        raise SystemExit("codex executable not found")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    REVIEW_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    generation_results: list[dict[str, object]] = []
    e2e_results: list[dict[str, object]] = []
    for case in cases:
        for run_number in range(1, repeat + 1):
            generation = generate_case(codex, case, run_number)
            generation_results.append(generation)
            if generation["passed"]:
                review_input = build_review_input(case, str(generation["output"]))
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
        print(f"{marker} E2E {result['id']}#{result['run']}: review={review['first_line']}")
        for failure in review["failures"]:
            print(f"  - {failure}")
        flattened.append(
            {"id": result["id"], "run": result["run"], "passed": result["passed"]}
        )
    consensus = summarize_consensus(flattened)
    for case_id, item in consensus.items():
        marker = "PASS" if item["passed"] else "FAIL"
        print(
            f"{marker} CONSENSUS {case_id}: "
            f"{item['passed_runs']}/{item['total_runs']} runs passed "
            f"({item['required_passes']} required)"
        )
    failed_cases = sum(not bool(item["passed"]) for item in consensus.values())
    print(
        f"E2E SUMMARY: {len(consensus) - failed_cases}/{len(consensus)} cases "
        "passed by consensus"
    )
    return 1 if failed_cases else 0


if __name__ == "__main__":
    raise SystemExit(main())
