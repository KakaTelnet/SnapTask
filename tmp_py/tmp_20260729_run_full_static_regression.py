"""Run the complete SnapTask static contract and Skill validation suite."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
QUICK_VALIDATE = Path(
    "/Users/kaka/.codex/skills/.system/skill-creator/scripts/quick_validate.py"
)

CONTRACTS = [
    "tmp_py/tmp_20260715_goal_make_contract.py",
    "tmp_py/tmp_20260715_goal_review_contract.py",
    "tmp_py/tmp_20260721_goal_review_consensus_contract.py",
    "tmp_py/tmp_20260722_task_decompose_review_contract.py",
    "tmp_py/tmp_20260722_task_decompose_review_consensus_contract.py",
    "tmp_py/tmp_20260722_task_decompose_e2e_contract.py",
    "tmp_py/tmp_20260724_aim_make_contract.py",
    "tmp_py/tmp_20260724_aim_review_contract.py",
    "tmp_py/tmp_20260727_plan_make_contract.py",
    "tmp_py/tmp_20260728_plan_make_consensus_contract.py",
    "tmp_py/tmp_20260727_plan_review_contract.py",
    "tmp_py/tmp_20260727_plan_review_consensus_contract.py",
    "tmp_py/tmp_20260727_plan_e2e_contract.py",
    "tmp_py/tmp_20260728_spec_make_contract.py",
    "tmp_py/tmp_20260728_spec_make_consensus_contract.py",
    "tmp_py/tmp_20260728_spec_review_contract.py",
    "tmp_py/tmp_20260728_spec_review_consensus_contract.py",
    "tmp_py/tmp_20260728_spec_e2e_contract.py",
]

HARNESS_LISTS = [
    "tmp_py/tmp_20260728_run_spec_make_evals.py",
    "tmp_py/tmp_20260728_run_spec_review_evals.py",
    "tmp_py/tmp_20260728_run_spec_e2e_evals.py",
]

SKILLS = [
    "aim-make",
    "aim-review",
    "plan-make",
    "plan-review",
    "snap-goal-make",
    "snap-goal-review",
    "spec-make",
    "spec-review",
    "task-decompose",
    "task-decompose-review",
]


def run(label: str, command: list[str]) -> bool:
    """Run one check and print a compact result with captured diagnostics."""
    completed = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    status = "PASS" if completed.returncode == 0 else "FAIL"
    print(f"{status}: {label}")
    if completed.stdout.strip():
        print(completed.stdout.rstrip())
    if completed.stderr.strip():
        print(completed.stderr.rstrip())
    return completed.returncode == 0


def main() -> int:
    """Execute all checks and return nonzero when any check fails."""
    results: list[bool] = []
    for script in CONTRACTS:
        results.append(run(script, [sys.executable, script]))
    for harness in HARNESS_LISTS:
        results.append(run(f"{harness} --list", [sys.executable, harness, "--list"]))
    for skill in SKILLS:
        results.append(
            run(
                f"quick_validate skills/{skill}",
                [sys.executable, str(QUICK_VALIDATE), str(ROOT / "skills" / skill)],
            )
        )
    passed = sum(results)
    print(f"STATIC REGRESSION SUMMARY: {passed}/{len(results)} passed")
    if passed != len(results):
        print("Static regression failed; inspect the diagnostics above.")
        return 1
    print("All static regression checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
