"""Focused live evaluations for the two Scope Skills.

Runs one selected durable case in a fresh Codex context. It is intentionally
small: static contracts enforce structure; this harness proves model routing,
Maker no-self-verdict behavior, and Reviewer output shape.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(role: str) -> list[dict]:
    """Load the durable Scope corpus selected for one role."""
    name = "scope-make-cases.json" if role == "make" else "scope-review-cases.json"
    return json.loads((ROOT / "tests" / name).read_text(encoding="utf-8"))["cases"]


def prompt(role: str, case: dict) -> str:
    """Build an isolated prompt without leaking a desired result to Maker."""
    skill = "snap-scope-make" if role == "make" else "snap-scope-review"
    boundary = "Create or revise only; do not score your own work." if role == "make" else "Review only; do not rewrite the Scope."
    return (
        f"First read and follow skills/{skill}/SKILL.md and its direct references. "
        f"{boundary} Respond in Chinese.\n\nUser request:\n{case['input']}"
    )


def validate(role: str, case: dict, output: str) -> list[str]:
    """Check the load-bearing behavior, not prose style."""
    failures: list[str] = []
    if role == "make":
        for value in case.get("must_include", []):
            if value not in output:
                failures.append(f"missing {value!r}")
        for value in case.get("must_exclude", []):
            if value in output:
                failures.append(f"forbidden {value!r}")
        if case.get("mode") != "approved_handoff" and "综合评分:" in output:
            failures.append("Maker emitted a score")
    else:
        expected = str(case["expected_status"])
        if not output.startswith("审核结果:") or expected not in output.splitlines()[0]:
            failures.append("Reviewer verdict line is invalid")
        for value in ("综合评分:", "关键检查:", "适用部分", "下一步:"):
            if value not in output:
                failures.append(f"Reviewer missing {value}")
    return failures


def main() -> int:
    """Run or list selected Scope live cases."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--role", choices=("make", "review"), required=True)
    parser.add_argument("--ids", help="Comma-separated case IDs")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    cases = load(args.role)
    if args.ids:
        selected = set(args.ids.split(","))
        cases = [case for case in cases if case["id"] in selected]
        if selected != {case["id"] for case in cases}:
            raise SystemExit("unknown case ID")
    if args.list:
        for case in cases:
            print(f"{case['id']}: {case.get('mode', case.get('expected_status'))}")
        return 0
    codex = shutil.which("codex")
    if not codex:
        raise SystemExit("codex executable not found")
    failures: list[str] = []
    for case in cases:
        output = Path("/private/tmp") / f"snap-scope-{args.role}-{case['id']}.txt"
        output.unlink(missing_ok=True)
        result = subprocess.run(
            [codex, "exec", "--ephemeral", "--ignore-user-config", "--sandbox", "read-only",
             "--cd", str(ROOT), "--output-last-message", str(output), prompt(args.role, case)],
            cwd=ROOT, capture_output=True, text=True, timeout=240, check=False,
        )
        text = output.read_text(encoding="utf-8") if output.exists() else ""
        item = ([f"codex exit {result.returncode}"] if result.returncode else []) + validate(args.role, case, text)
        print(("PASS" if not item else "FAIL") + f" {case['id']}")
        failures.extend(f"{case['id']}: {value}" for value in item)
    if failures:
        print("\n".join(failures)); return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
