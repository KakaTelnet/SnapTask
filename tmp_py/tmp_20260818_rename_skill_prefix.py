"""Extend the `snap-` prefix to the skills that keep their identity.

aim-* and plan-* are deliberately excluded: they are merged into snap-scope-*
in the next commit, so renaming them here would be work done twice.

The match rule requires the name to be bounded by a non-word, non-hyphen
character on both sides. That keeps `spec-make` in `skills/spec-make/` and
`"spec-make":` in scope while leaving `spec-make-cases.json` and the
underscored harness filenames untouched.

Run: ./venv/bin/python3 tmp_py/tmp_20260818_rename_skill_prefix.py [--apply]
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Longest first so a prefix name never consumes a longer one.
RENAMES = [
    "task-decompose-review",
    "task-decompose",
    "spec-review",
    "spec-make",
]

SEARCH_DIRS = ["skills", "tests", "tmp_py"]
SEARCH_FILES = ["README.md", "AGENTS.md", "CLAUDE.md"]
SUFFIXES = {".md", ".json", ".py", ".yaml", ".yml"}

# tools/ and its contract are excluded on purpose: their `spec-make` strings are
# stage names — pipeline positions in the manifest — not skill invocations. The
# state tool builds a skill name as `$snap-<artifact>-<role>` when it needs one.
EXCLUDE = {
    "tmp_py/tmp_20260818_rename_skill_prefix.py",
    "tmp_py/tmp_20260818_snaptask_state_contract.py",
}


def targets() -> list[Path]:
    """Every file whose text may name a skill."""
    found: list[Path] = []
    for name in SEARCH_DIRS:
        for path in sorted((ROOT / name).rglob("*")):
            if path.is_file() and path.suffix in SUFFIXES and "__pycache__" not in path.parts:
                found.append(path)
    for name in SEARCH_FILES:
        if (ROOT / name).is_file():
            found.append(ROOT / name)
    return [p for p in found if str(p.relative_to(ROOT)) not in EXCLUDE]


def rewrite(text: str) -> tuple[str, int]:
    """Apply every rename to one file's text; return the text and hit count."""
    total = 0
    for old in RENAMES:
        pattern = re.compile(rf"(?<![\w-]){re.escape(old)}(?![\w-])")
        text, count = pattern.subn(f"snap-{old}", text)
        total += count
    return text, total


def main() -> int:
    """Report or apply the rename across the repository."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write changes and git mv dirs")
    args = parser.parse_args()

    edits: list[tuple[Path, str, int]] = []
    for path in targets():
        original = path.read_text(encoding="utf-8")
        updated, count = rewrite(original)
        if count:
            edits.append((path, updated, count))

    for path, _, count in edits:
        print(f"{count:4}  {path.relative_to(ROOT)}")
    print(f"\n{sum(c for _, _, c in edits)} references in {len(edits)} files")

    if not args.apply:
        print("\ndry run; pass --apply to write")
        return 0

    for path, updated, _ in edits:
        path.write_text(updated, encoding="utf-8")

    for old in RENAMES:
        source = ROOT / "skills" / old
        if source.is_dir():
            result = subprocess.run(
                ["git", "mv", f"skills/{old}", f"skills/snap-{old}"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )
            if result.returncode:
                print(f"git mv failed for {old}: {result.stderr.strip()}", file=sys.stderr)
                return 1
            print(f"moved skills/{old} -> skills/snap-{old}")

    print("applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
