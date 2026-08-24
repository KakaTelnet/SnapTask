"""Model-free contract tests for SnapTask's private state runtime."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import snaptask_state as state  # noqa: E402


def run(root: Path, *argv: str) -> tuple[int, str]:
    """Run one internal operation in-process and capture its result."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
        code = state.main(["--project-root", str(root), *argv])
    return code, output.getvalue()


def write(root: Path, relative: str, text: str) -> None:
    """Create a project-local staged input file."""
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    """Exercise initialization, immutable approval, staleness, and path safety."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary) / "project"
        root.mkdir()
        assert run(root, "initialize")[0] == 0
        assert (root / ".snaptask" / ".gitignore").read_text(encoding="utf-8") == ".runtime/\nstaging/\nstate.lock\n"
        code, output = run(root, "check-gate", "spec-make")
        assert code == 1 and "not approved" in output

        write(root, "draft/scope.md", "# Scope\n")
        write(root, "draft/plan.md", "# Plan\n")
        assert run(root, "stage-part", "scope", "scope", "--source", "draft/scope.md")[0] == 0
        code, output = run(root, "check-gate", "scope-review")
        assert code == 0, output
        write(root, "reviews/scope.md", "审核结果: 通过: Approved\n")
        assert run(root, "record-review", "scope", "--verdict", state.APPROVED, "--review", "reviews/scope.md")[0] == 0
        review_record = root / ".snaptask" / "reviews" / "scope" / "scope-r0001" / "review.json"
        assert json.loads(review_record.read_text(encoding="utf-8"))["verdict"] == state.APPROVED
        # A fresh Python process has no in-memory handoff. It must reconstruct
        # current revision and gate state solely from the managed state root.
        resumed = subprocess.run(
            [sys.executable, str(ROOT / "tools" / "snaptask_state.py"), "--project-root", str(root), "inspect-state"],
            capture_output=True, text=True, check=False,
        )
        assert resumed.returncode == 0 and "scope: approved (scope-r0001)" in resumed.stdout
        code, output = run(root, "check-gate", "spec-make")
        assert code == 0, output
        assert run(root, "verify-state")[0] == 0

        assert run(root, "stage-part", "plan", "plan", "--source", "draft/plan.md")[0] == 0
        assert run(root, "check-gate", "plan-review")[0] == 0
        write(root, "reviews/plan.md", "审核结果: 通过: Approved\n")
        assert run(root, "record-review", "plan", "--verdict", state.APPROVED, "--review", "reviews/plan.md")[0] == 0
        assert run(root, "check-gate", "spec-make")[0] == 0

        write(root, "draft/scope.md", "# Scope edited\n")
        assert run(root, "stage-part", "scope", "scope", "--source", "draft/scope.md")[0] == 0
        # A new Scope must receive its own approval. It cannot inherit one.
        code, output = run(root, "check-gate", "spec-make")
        assert code == 1 and "not approved" in output
        assert run(root, "record-review", "scope", "--verdict", state.APPROVED, "--review", "reviews/scope.md")[0] == 0
        # Once Scope is re-approved, the existing optional Plan is stale and
        # remains a blocking prerequisite until it is revised and re-reviewed.
        code, output = run(root, "check-gate", "spec-make")
        assert code == 1 and "optional plan is stale" in output

        write(root, "draft/plan.md", "# Plan changed\n")
        assert run(root, "stage-part", "plan", "plan", "--source", "draft/plan.md")[0] == 0
        assert run(root, "record-review", "plan", "--verdict", state.APPROVED, "--review", "reviews/plan.md")[0] == 0
        assert run(root, "check-gate", "spec-make")[0] == 0

        write(root, "bundle/spec.md", "# Spec\n")
        write(root, "bundle/ledger.md", "# Ledger\n")
        write(root, "bundle/adr/001.md", "# ADR\n")
        assert run(root, "stage-bundle", "spec", "--source-dir", "bundle")[0] == 0
        assert run(root, "check-gate", "spec-review")[0] == 0
        write(root, "reviews/spec.md", "审核结果: 通过: Approved\n")
        assert run(root, "record-review", "spec", "--verdict", state.APPROVED, "--review", "reviews/spec.md")[0] == 0
        assert run(root, "verify-state")[0] == 0

        code, output = run(root, "stage-part", "scope", "scope", "--source", "../outside.md")
        assert code == 2 and "unsafe relative path" in output
    print("OK: 1 snaptask_state lifecycle contract valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
