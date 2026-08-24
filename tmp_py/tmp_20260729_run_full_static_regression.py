"""Run the complete SnapTask static contract and Skill validation suite."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

# quick_validate.py ships with the external skill-creator tool, not with this repo.
# Resolution order: SNAPTASK_QUICK_VALIDATE env var, then the default install path.
# A missing validator is reported as SKIP, never as PASS or as a product failure.
QUICK_VALIDATE_CANDIDATES = [
    Path(p) for p in [
        os.environ.get("SNAPTASK_QUICK_VALIDATE", ""),
        Path.home() / ".codex/skills/.system/skill-creator/scripts/quick_validate.py",
        Path.home() / ".claude/skills/.system/skill-creator/scripts/quick_validate.py",
    ] if p
]


def find_quick_validate() -> Path | None:
    """Return the first available quick_validate.py, or None when absent."""
    return next((p for p in QUICK_VALIDATE_CANDIDATES if p.is_file()), None)

CONTRACTS = [
    # One data-driven structural check covers all current Skills, their references,
    # templates, case corpora, fixture loaders, and harness APIs.
    "tmp_py/tmp_20260818_skill_contract_check.py",
    "tmp_py/tmp_20260821_snaptask_state_contract.py",
    # These unit-test harness Python (consensus arithmetic, prompt building),
    # not skill prose, so they stay separate.
    "tmp_py/tmp_20260721_goal_review_consensus_contract.py",
    "tmp_py/tmp_20260722_task_decompose_review_consensus_contract.py",
    "tmp_py/tmp_20260722_task_decompose_e2e_contract.py",
    "tmp_py/tmp_20260728_spec_make_consensus_contract.py",
    "tmp_py/tmp_20260728_spec_review_consensus_contract.py",
    "tmp_py/tmp_20260728_spec_e2e_contract.py",
    "tmp_py/tmp_20260810_feature_map_contract.py",
    "tmp_py/tmp_20260810_feature_map_tool_contract.py",
]

HARNESS_LISTS = [
    "tmp_py/tmp_20260821_run_scope_evals.py",
    "tmp_py/tmp_20260824_run_plan_evals.py",
    "tmp_py/tmp_20260728_run_spec_make_evals.py",
    "tmp_py/tmp_20260728_run_spec_review_evals.py",
    "tmp_py/tmp_20260728_run_spec_e2e_evals.py",
    "tmp_py/tmp_20260810_run_feature_map_evals.py",
]

HARNESS_SELF_TESTS = [
    "tmp_py/tmp_20260810_run_feature_map_evals.py",
]

SKILLS = [
    "snap-scope-make",
    "snap-scope-review",
    "snap-plan-make",
    "snap-plan-review",
    "snap-goal-make",
    "snap-goal-review",
    "snap-spec-make",
    "snap-spec-review",
    "snap-task-decompose",
    "snap-task-decompose-review",
    "snap-feature-map",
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
        if harness.endswith(("tmp_20260821_run_scope_evals.py", "tmp_20260824_run_plan_evals.py")):
            for role in ("make", "review"):
                results.append(run(f"{harness} --role {role} --list", [sys.executable, harness, "--role", role, "--list"]))
        else:
            results.append(run(f"{harness} --list", [sys.executable, harness, "--list"]))
    for harness in HARNESS_SELF_TESTS:
        results.append(
            run(f"{harness} --self-test", [sys.executable, harness, "--self-test"])
        )

    quick_validate = find_quick_validate()
    if quick_validate is None:
        print(
            "SKIP: quick_validate unavailable; set SNAPTASK_QUICK_VALIDATE to the "
            "skill-creator quick_validate.py path to enable Skill validation."
        )
    else:
        for skill in SKILLS:
            results.append(
                run(
                    f"quick_validate skills/{skill}",
                    [sys.executable, str(quick_validate), str(ROOT / "skills" / skill)],
                )
            )

    passed = sum(results)
    print(f"STATIC REGRESSION SUMMARY: {passed}/{len(results)} passed")
    if passed != len(results):
        print("Static regression failed; inspect the diagnostics above.")
        return 1
    if quick_validate is None:
        print("All static regression checks passed (Skill validation skipped).")
    else:
        print("All static regression checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
