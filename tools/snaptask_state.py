#!/usr/bin/env python3
"""SnapTask pipeline state: artifact hashes, gate checks, and verdict records.

This turns three invariants that used to be prose-only into mechanical checks:

- "an approved artifact must pass through handoff unchanged" becomes a recorded
  sha256 per part, re-verified on every gate check;
- "stop if the upstream is stale" becomes a recorded snapshot of the upstream
  hashes an artifact was reviewed against;
- "never infer approval from polished prose" becomes a verdict read from the
  manifest instead of from the text a skill was handed.

State lives in `.snaptask/manifest.json`. A Maker runs `check <stage>` before
doing work; a Reviewer runs `record <artifact>` after returning a verdict.

An artifact is one gate but may be several files ("parts"). Parts exist so a
change to one half does not falsely invalidate everything downstream of the
other half: `check` reports exactly which part moved, so a re-review can be
scoped instead of restarted.

The module layer (goals, tasks) is not modelled here yet; `init` creates its
directories but blueprint phases D and E own its state.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1
STATE_DIR = ".snaptask"
MANIFEST_NAME = "manifest.json"

APPROVED = "通过: Approved"
REVISION = "修订: Revision Required"
REJECTED = "驳回: Rejected"
VERDICTS = (APPROVED, REVISION, REJECTED)

# One entry per gate. `parts` are the files that gate covers; `upstream` names
# the artifacts whose approval it depends on.
ARTIFACTS: dict[str, dict] = {
    "scope": {
        "parts": {"aim": "aim.md", "plan": "plan.md"},
        "upstream": (),
    },
    "spec": {
        "parts": {"spec": "spec.md", "ledger": "ledger.md"},
        "upstream": ("scope",),
    },
}

# Stage name -> the artifact it acts on and the role it acts in.
# Stages and artifacts are pipeline positions, not skills, so they carry no
# `snap-` prefix. The tool builds `$snap-<artifact>-<role>` when it needs to
# name the skill a user should run next.
STAGES: dict[str, dict] = {
    "scope-make": {"artifact": "scope", "role": "maker"},
    "scope-review": {"artifact": "scope", "role": "reviewer"},
    "spec-make": {"artifact": "spec", "role": "maker"},
    "spec-review": {"artifact": "spec", "role": "reviewer"},
    "spec-to-goals": {"artifact": None, "role": "deriver", "requires": ("spec",)},
}

# Artifact states.
ABSENT = "absent"
PARTIAL = "partial"
DRAFT = "draft"
APPROVED_STATE = "approved"
REVISION_STATE = "revision-required"
REJECTED_STATE = "rejected"
MODIFIED = "modified-after-approval"

STATE_LABELS = {
    ABSENT: "no files yet",
    PARTIAL: "some parts missing",
    DRAFT: "written, not reviewed",
    APPROVED_STATE: "approved",
    REVISION_STATE: "revision required",
    REJECTED_STATE: "rejected",
    MODIFIED: "EDITED AFTER APPROVAL",
}


class StateError(Exception):
    """A usage or state problem that should exit non-zero with a message."""


# --------------------------------------------------------------------------
# Manifest access
# --------------------------------------------------------------------------


def find_root(start: Path | None = None) -> Path:
    """Return the nearest ancestor holding `.snaptask/`, else the start dir."""
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / STATE_DIR / MANIFEST_NAME).is_file():
            return candidate
    return current


def manifest_path(root: Path) -> Path:
    """Return the manifest path for a project root."""
    return root / STATE_DIR / MANIFEST_NAME


def load_manifest(root: Path) -> dict:
    """Read the manifest, or fail with an actionable message."""
    path = manifest_path(root)
    if not path.is_file():
        raise StateError(
            f"no {STATE_DIR}/{MANIFEST_NAME} under {root}; run `snaptask_state.py init` first"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise StateError(f"{path} is not valid JSON: {error}") from error
    if data.get("schema_version") != SCHEMA_VERSION:
        raise StateError(
            f"{path} schema_version is {data.get('schema_version')!r}, expected {SCHEMA_VERSION}"
        )
    return data


def save_manifest(root: Path, data: dict) -> None:
    """Write the manifest with stable key order and a trailing newline."""
    path = manifest_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sha256_of(path: Path) -> str | None:
    """Return the hex digest of a file, or None when it does not exist."""
    if not path.is_file():
        return None
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# Derived state
# --------------------------------------------------------------------------


def describe(root: Path, manifest: dict, name: str) -> dict:
    """Return the current state of one artifact, part by part.

    `changed` on a part means the file no longer matches the hash recorded when
    the verdict was issued. Combined with an Approved verdict that is the
    tamper signal; combined with Revision Required it is expected rework.
    """
    spec = ARTIFACTS[name]
    entry = manifest.get("artifacts", {}).get(name, {})
    recorded_parts = entry.get("parts", {})

    parts: dict[str, dict] = {}
    for part, relative in spec["parts"].items():
        current = sha256_of(root / STATE_DIR / relative)
        recorded = (recorded_parts.get(part) or {}).get("sha256")
        parts[part] = {
            "path": relative,
            "present": current is not None,
            "current": current,
            "recorded": recorded,
            "changed": bool(recorded and current and recorded != current),
        }

    verdict = entry.get("verdict")
    present = [p for p in parts.values() if p["present"]]
    changed = [k for k, p in parts.items() if p["changed"]]

    if not present:
        state = ABSENT
    elif len(present) < len(parts):
        state = PARTIAL
    elif not verdict:
        state = DRAFT
    elif verdict == APPROVED:
        state = MODIFIED if changed else APPROVED_STATE
    elif verdict == REVISION:
        state = REVISION_STATE
    else:
        state = REJECTED_STATE

    return {
        "name": name,
        "state": state,
        "verdict": verdict,
        "parts": parts,
        "changed_parts": changed,
        "reviewed_at": entry.get("reviewed_at"),
        "review_path": entry.get("review_path"),
        "stale_upstream": stale_upstream(root, manifest, name),
    }


def stale_upstream(root: Path, manifest: dict, name: str) -> list[str]:
    """Upstream parts that moved since this artifact was last reviewed.

    Returned as `artifact.part` keys so a Reviewer can scope re-review to the
    gates that depend on the half that actually changed.
    """
    entry = manifest.get("artifacts", {}).get(name, {})
    snapshot = entry.get("upstream") or {}
    moved: list[str] = []
    for key, recorded in sorted(snapshot.items()):
        upstream_name, _, part = key.partition(".")
        relative = ARTIFACTS.get(upstream_name, {}).get("parts", {}).get(part)
        if relative is None:
            moved.append(key)
            continue
        if sha256_of(root / STATE_DIR / relative) != recorded:
            moved.append(key)
    return moved


def upstream_snapshot(root: Path, name: str) -> dict[str, str]:
    """Current hashes of every upstream part, keyed `artifact.part`."""
    snapshot: dict[str, str] = {}
    for upstream_name in ARTIFACTS[name]["upstream"]:
        for part, relative in ARTIFACTS[upstream_name]["parts"].items():
            digest = sha256_of(root / STATE_DIR / relative)
            if digest is not None:
                snapshot[f"{upstream_name}.{part}"] = digest
    return snapshot


def gate_problems(root: Path, manifest: dict, stage: str) -> tuple[list[str], list[str]]:
    """Return (blocking problems, advisories) for entering a stage."""
    spec = STAGES[stage]
    artifact = spec["artifact"]
    required = spec.get("requires")
    if required is None:
        required = ARTIFACTS[artifact]["upstream"] if artifact else ()

    problems: list[str] = []
    advisories: list[str] = []

    for upstream_name in required:
        state = describe(root, manifest, upstream_name)
        if state["state"] == MODIFIED:
            moved = ", ".join(f"{upstream_name}.{p}" for p in state["changed_parts"])
            problems.append(
                f"upstream {upstream_name} was edited after approval ({moved}); "
                f"it must be re-reviewed by $snap-{upstream_name}-review "
                f"before this stage may run"
            )
        elif state["state"] in (ABSENT, PARTIAL):
            missing = [p for p, v in state["parts"].items() if not v["present"]]
            problems.append(
                f"upstream {upstream_name} is incomplete (missing {', '.join(missing)}); "
                f"run $snap-{upstream_name}-make first"
            )
        elif state["verdict"] != APPROVED:
            problems.append(
                f"upstream {upstream_name} verdict is "
                f"{state['verdict'] or 'unreviewed'}, not {APPROVED}; "
                f"run $snap-{upstream_name}-review first"
            )

    if artifact is None:
        return problems, advisories

    target = describe(root, manifest, artifact)

    if spec["role"] == "reviewer" and target["state"] in (ABSENT, PARTIAL):
        missing = [p for p, v in target["parts"].items() if not v["present"]]
        problems.append(
            f"{artifact} has nothing to review (missing {', '.join(missing)})"
        )

    # Staleness never blocks the skill that exists to resolve it; it scopes it.
    if target["stale_upstream"]:
        advisories.append(
            f"{artifact} was reviewed against older upstream: "
            f"{', '.join(target['stale_upstream'])} changed. "
            "Re-verify the gates that depend on those parts."
        )
    if spec["role"] == "maker" and target["state"] == MODIFIED:
        moved = ", ".join(f"{artifact}.{p}" for p in target["changed_parts"])
        advisories.append(
            f"{artifact} is approved but its files changed ({moved}); "
            "revising here requires a new review."
        )

    return problems, advisories


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------


def cmd_init(args: argparse.Namespace) -> int:
    """Create the state directory skeleton."""
    root = Path(args.root).resolve() if args.root else Path.cwd()
    base = root / STATE_DIR
    if manifest_path(root).is_file():
        print(f"already initialized: {manifest_path(root)}")
        return 0
    for sub in ("", "reviews", "adr", "goals", "tasks"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    save_manifest(root, {"schema_version": SCHEMA_VERSION, "stage": None, "artifacts": {}})
    print(f"initialized {base}")
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    """Print every artifact's state, verdict, and staleness."""
    root = find_root(Path(args.root) if args.root else None)
    manifest = load_manifest(root)
    print(f"root:  {root}")
    print(f"stage: {manifest.get('stage') or 'not started'}")
    print()
    for name in ARTIFACTS:
        state = describe(root, manifest, name)
        label = STATE_LABELS[state["state"]]
        print(f"{name:8} {label}")
        for part, info in state["parts"].items():
            mark = "!" if info["changed"] else ("+" if info["present"] else "-")
            print(f"  {mark} {part:7} {info['path']}")
        if state["review_path"]:
            print(f"    review: {state['review_path']} ({state['reviewed_at']})")
        if state["stale_upstream"]:
            print(f"    stale upstream: {', '.join(state['stale_upstream'])}")
        print()
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    """Decide whether a stage may run. Exit 0 means the gate is open."""
    root = find_root(Path(args.root) if args.root else None)
    manifest = load_manifest(root)
    if args.stage not in STAGES:
        raise StateError(f"unknown stage {args.stage!r}; known: {', '.join(STAGES)}")

    problems, advisories = gate_problems(root, manifest, args.stage)
    for note in advisories:
        print(f"NOTE: {note}")
    if problems:
        print(f"GATE CLOSED: {args.stage}")
        for item in problems:
            print(f"  - {item}")
        return 1
    print(f"GATE OPEN: {args.stage}")
    return 0


def cmd_record(args: argparse.Namespace) -> int:
    """Record a verdict, the hashes it covers, and the upstream it saw."""
    root = find_root(Path(args.root) if args.root else None)
    manifest = load_manifest(root)
    name = args.artifact
    if name not in ARTIFACTS:
        raise StateError(f"unknown artifact {name!r}; known: {', '.join(ARTIFACTS)}")
    if args.verdict not in VERDICTS:
        raise StateError(f"verdict must be one of: {' | '.join(VERDICTS)}")

    parts: dict[str, dict] = {}
    for part, relative in ARTIFACTS[name]["parts"].items():
        digest = sha256_of(root / STATE_DIR / relative)
        if digest is None:
            raise StateError(f"cannot record {name}: {STATE_DIR}/{relative} does not exist")
        parts[part] = {"path": relative, "sha256": digest}

    manifest.setdefault("artifacts", {})[name] = {
        "parts": parts,
        "verdict": args.verdict,
        "reviewed_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "review_path": args.review,
        "upstream": upstream_snapshot(root, name) or None,
    }
    manifest["stage"] = f"{name}-review"
    save_manifest(root, manifest)
    print(f"recorded {name}: {args.verdict}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI."""
    parser = argparse.ArgumentParser(
        prog="snaptask_state.py", description=__doc__.splitlines()[0]
    )
    parser.add_argument("--root", help="project root (default: nearest .snaptask ancestor)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="create the .snaptask skeleton").set_defaults(func=cmd_init)
    sub.add_parser("status", help="print artifact states").set_defaults(func=cmd_status)

    check = sub.add_parser("check", help="exit 0 if a stage may run")
    check.add_argument("stage", help=f"one of: {', '.join(STAGES)}")
    check.set_defaults(func=cmd_check)

    record = sub.add_parser("record", help="record a verdict and the hashes it covers")
    record.add_argument("artifact", help=f"one of: {', '.join(ARTIFACTS)}")
    record.add_argument("--verdict", required=True, help=" | ".join(VERDICTS))
    record.add_argument("--review", help="path to the review report")
    record.set_defaults(func=cmd_record)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Dispatch one subcommand."""
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except StateError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
