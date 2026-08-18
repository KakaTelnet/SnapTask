"""Contract check for tools/snaptask_state.py.

Covers the two failure paths that justify the state layer existing at all:

- tamper: an approved artifact edited afterwards must close the downstream gate
  and name the exact part that moved, without implicating the part that did not;
- staleness: an artifact reviewed against an older upstream must be reported as
  stale per part, so a re-review can be scoped rather than restarted.

Runs entirely in a temporary directory; no model calls, no repo mutation.
"""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import snaptask_state as st  # noqa: E402


def run(*argv: str, root: Path) -> tuple[int, str]:
    """Invoke the CLI in-process and capture exit code plus stdout."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        code = st.main(["--root", str(root), *argv])
    return code, buffer.getvalue()


def write(root: Path, relative: str, text: str) -> None:
    """Write one artifact part."""
    path = root / st.STATE_DIR / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def check_init_and_empty_state(root: Path) -> None:
    """init creates the skeleton; an empty project blocks every downstream gate."""
    code, out = run("init", root=root)
    assert code == 0, out
    assert st.manifest_path(root).is_file()
    for sub in ("reviews", "adr", "goals", "tasks"):
        assert (root / st.STATE_DIR / sub).is_dir(), f"init did not create {sub}/"

    # init is idempotent and must not clobber an existing manifest.
    write(root, "aim.md", "probe")
    code, _ = run("init", root=root)
    assert code == 0
    assert (root / st.STATE_DIR / "aim.md").read_text(encoding="utf-8") == "probe"
    (root / st.STATE_DIR / "aim.md").unlink()

    code, out = run("check", "scope-make", root=root)
    assert code == 0, f"scope-make has no upstream and must be open: {out}"

    code, out = run("check", "spec-make", root=root)
    assert code == 1, out
    assert "scope is incomplete" in out
    assert "snap-scope-make" in out

    code, out = run("check", "scope-review", root=root)
    assert code == 1, out
    assert "nothing to review" in out

    code, out = run("status", root=root)
    assert code == 0 and "no files yet" in out


def check_draft_is_not_approval(root: Path) -> None:
    """Files on disk are not approval; the gate must read the manifest."""
    write(root, "aim.md", "# Aim\n通过: Approved\n")
    write(root, "plan.md", "# Plan\n审核结果: 通过: Approved\n")

    code, out = run("check", "spec-make", root=root)
    assert code == 1, "polished prose claiming approval must not open the gate"
    assert "unreviewed" in out

    code, out = run("check", "scope-review", root=root)
    assert code == 0, f"scope-review must open once both parts exist: {out}"


def check_partial_artifact(root: Path) -> None:
    """A half-written artifact reports which part is missing."""
    (root / st.STATE_DIR / "plan.md").unlink()
    code, out = run("check", "spec-make", root=root)
    assert code == 1
    assert "missing plan" in out, out
    write(root, "plan.md", "# Plan\nv1\n")


def check_record_validation(root: Path) -> None:
    """record refuses invalid verdicts, unknown artifacts, and missing files."""
    code, out = run("record", "scope", "--verdict", "Approved", root=root)
    assert code == 2 and "verdict must be one of" in out

    code, out = run("record", "nonsense", "--verdict", st.APPROVED, root=root)
    assert code == 2 and "unknown artifact" in out

    code, out = run("check", "nonsense-stage", root=root)
    assert code == 2 and "unknown stage" in out

    code, out = run("record", "spec", "--verdict", st.APPROVED, root=root)
    assert code == 2 and "does not exist" in out, out


def check_approval_opens_gate(root: Path) -> None:
    """A recorded Approved verdict is what opens the downstream gate."""
    code, out = run(
        "record", "scope", "--verdict", st.APPROVED,
        "--review", "reviews/scope-review-001.md", root=root,
    )
    assert code == 0, out

    code, out = run("check", "spec-make", root=root)
    assert code == 0, f"approved scope must open spec-make: {out}"

    manifest = st.load_manifest(root)
    entry = manifest["artifacts"]["scope"]
    assert set(entry["parts"]) == {"aim", "plan"}
    assert entry["verdict"] == st.APPROVED
    assert entry["upstream"] is None, "scope has no upstream"


def check_non_approved_verdicts_block(root: Path) -> None:
    """Revision Required and Rejected must both keep the downstream gate shut."""
    for verdict in (st.REVISION, st.REJECTED):
        run("record", "scope", "--verdict", verdict, root=root)
        code, out = run("check", "spec-make", root=root)
        assert code == 1, f"{verdict} must block spec-make"
        assert verdict in out, out
    run("record", "scope", "--verdict", st.APPROVED, root=root)


def check_tamper_names_the_moved_part(root: Path) -> None:
    """Editing one approved part closes the gate and names only that part."""
    original = (root / st.STATE_DIR / "plan.md").read_text(encoding="utf-8")

    write(root, "plan.md", original + "\n偷偷加一句范围\n")
    code, out = run("check", "spec-make", root=root)
    assert code == 1, "an approved artifact edited afterwards must close the gate"
    assert "scope.plan" in out, out
    assert "scope.aim" not in out, f"the untouched part must not be implicated: {out}"
    assert "edited after approval" in out

    state = st.describe(root, st.load_manifest(root), "scope")
    assert state["state"] == st.MODIFIED
    assert state["changed_parts"] == ["plan"]

    # Reverse direction: only aim moves, only aim is named.
    write(root, "plan.md", original)
    aim_original = (root / st.STATE_DIR / "aim.md").read_text(encoding="utf-8")
    write(root, "aim.md", aim_original + "\n偷偷加一个用户群\n")
    code, out = run("check", "spec-make", root=root)
    assert code == 1
    assert "scope.aim" in out, out
    assert "scope.plan" not in out, f"the untouched part must not be implicated: {out}"

    state = st.describe(root, st.load_manifest(root), "scope")
    assert state["changed_parts"] == ["aim"]

    # Restoring the exact bytes restores the gate: the check is content-based.
    write(root, "aim.md", aim_original)
    code, out = run("check", "spec-make", root=root)
    assert code == 0, f"restoring the approved bytes must reopen the gate: {out}"


def check_revision_edits_are_not_tamper(root: Path) -> None:
    """Editing after Revision Required is expected rework, not tampering."""
    run("record", "scope", "--verdict", st.REVISION, root=root)
    write(root, "plan.md", "# Plan\nv2 after revision\n")
    state = st.describe(root, st.load_manifest(root), "scope")
    assert state["state"] == st.REVISION_STATE, state["state"]
    run("record", "scope", "--verdict", st.APPROVED, root=root)


def check_staleness_is_scoped(root: Path) -> None:
    """A Spec reviewed against an older Scope reports the exact part that moved."""
    write(root, "spec.md", "# Spec\nv1\n")
    write(root, "ledger.md", "# Ledger\nND-001\n")
    code, out = run(
        "record", "spec", "--verdict", st.APPROVED,
        "--review", "reviews/spec-review-001.md", root=root,
    )
    assert code == 0, out

    entry = st.load_manifest(root)["artifacts"]["spec"]
    assert set(entry["upstream"]) == {"scope.aim", "scope.plan"}, entry["upstream"]

    code, out = run("check", "spec-review", root=root)
    assert code == 0 and "stale" not in out, f"fresh spec must not report staleness: {out}"

    # Scope legitimately changes and is re-approved. Spec is now stale on one part.
    write(root, "plan.md", "# Plan\nv3 with a new delivery phase\n")
    run("record", "scope", "--verdict", st.APPROVED, root=root)

    stale = st.stale_upstream(root, st.load_manifest(root), "spec")
    assert stale == ["scope.plan"], f"staleness must be per part, got {stale}"

    code, out = run("check", "spec-review", root=root)
    assert code == 0, "staleness scopes a re-review; it does not block the reviewer"
    assert "scope.plan changed" in out, out
    assert "scope.aim changed" not in out

    code, out = run("check", "spec-make", root=root)
    assert code == 0, "spec-make is the skill that resolves staleness; it must stay open"
    assert "scope.plan" in out, "spec-make must still be told what moved"

    code, out = run("status", root=root)
    assert "stale upstream: scope.plan" in out, out


def check_root_is_found_upward(root: Path) -> None:
    """State is found from a subdirectory, git-style, and absent outside the tree."""
    nested = root / "src" / "deep"
    nested.mkdir(parents=True)
    assert st.find_root(nested) == root.resolve(), "must locate .snaptask in an ancestor"

    with tempfile.TemporaryDirectory() as outside:
        code, out = run("status", root=Path(outside))
        assert code == 2 and "init" in out, out


def main() -> int:
    """Run every state-layer contract in one temporary project."""
    checks = (
        check_init_and_empty_state,
        check_draft_is_not_approval,
        check_partial_artifact,
        check_record_validation,
        check_approval_opens_gate,
        check_non_approved_verdicts_block,
        check_tamper_names_the_moved_part,
        check_revision_edits_are_not_tamper,
        check_staleness_is_scoped,
        check_root_is_found_upward,
    )
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "project"
        root.mkdir()
        for check in checks:
            check(root)
    print(f"OK: {len(checks)} snaptask_state contracts valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
