#!/usr/bin/env python3
"""Private, deterministic state runtime for SnapTask Skills.

This is deliberately not a user-facing CLI.  Skills call it while handling a
request; its command names are a small internal API that keeps approval,
revision identity, content hashes, and review evidence machine-verifiable.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows runtime fallback
    fcntl = None

SCHEMA_VERSION = 2
STATE_DIR = ".snaptask"
MANIFEST_NAME = "manifest.json"
APPROVED = "通过: Approved"
REVISION = "修订: Revision Required"
REJECTED = "驳回: Rejected"
VERDICTS = (APPROVED, REVISION, REJECTED)

ARTIFACTS: dict[str, dict[str, Any]] = {
    "scope": {"parts": {"scope": "scope.md"}, "upstream": ()},
    "plan": {"parts": {"plan": "plan.md"}, "upstream": ("scope",)},
    "spec": {
        "parts": {"spec": "spec.md", "ledger": "ledger.md", "adr": "adr"},
        "upstream": ("scope",),
    },
}
STAGES = {
    "scope-make": ("scope", "maker"),
    "scope-review": ("scope", "reviewer"),
    "plan-make": ("plan", "maker"),
    "plan-review": ("plan", "reviewer"),
    "spec-make": ("spec", "maker"),
    "spec-review": ("spec", "reviewer"),
    "spec-to-goals": ("spec", "deriver"),
}


class StateError(Exception):
    """An expected state or input error."""


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def root_from(value: str | None) -> Path:
    current = Path(value or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / STATE_DIR / MANIFEST_NAME).is_file():
            return candidate
    return current


def state_path(root: Path) -> Path:
    return root / STATE_DIR


def manifest_path(root: Path) -> Path:
    return state_path(root) / MANIFEST_NAME


def safe_relative(value: str) -> Path:
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or not value or path == Path("."):
        raise StateError(f"unsafe relative path: {value!r}")
    return path


def inside(root: Path, candidate: Path) -> Path:
    resolved = candidate.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as error:
        raise StateError(f"path escapes project root: {candidate}") from error
    return resolved


def digest(path: Path) -> str:
    if path.is_symlink() or not path.is_file():
        raise StateError(f"expected a regular file: {path}")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digest(path: Path) -> str:
    if path.is_symlink() or not path.is_dir():
        raise StateError(f"expected a regular directory: {path}")
    entries: list[tuple[str, str]] = []
    for child in sorted(path.rglob("*")):
        if child.is_symlink():
            raise StateError(f"symlink is not allowed in artifact: {child}")
        if child.is_file():
            entries.append((child.relative_to(path).as_posix(), digest(child)))
    if not entries:
        raise StateError(f"artifact directory is empty: {path}")
    payload = json.dumps(entries, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


def part_digest(path: Path, part: str) -> str:
    return tree_digest(path) if part == "adr" else digest(path)


def atomic_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        tmp.write(text)
        tmp_name = tmp.name
    os.replace(tmp_name, path)


@contextlib.contextmanager
def locked(root: Path):
    """Serialize state mutations without treating the manifest as a lock."""
    directory = state_path(root)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "state.lock"
    with path.open("a+", encoding="utf-8") as handle:
        if fcntl is not None:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise StateError("state lock is busy; retry the Skill operation") from error
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def load(root: Path) -> dict[str, Any]:
    path = manifest_path(root)
    if not path.is_file():
        raise StateError("SnapTask state is not initialized for this project")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise StateError(f"invalid manifest JSON: {error}") from error
    if data.get("schema_version") != SCHEMA_VERSION:
        raise StateError(
            f"manifest schema_version {data.get('schema_version')!r} is unsupported; "
            "explicit migration is required"
        )
    if not isinstance(data.get("artifacts"), dict):
        raise StateError("manifest artifacts must be an object")
    return data


def save(root: Path, manifest: dict[str, Any]) -> None:
    manifest["updated_at"] = now()
    atomic_text(manifest_path(root), json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def revision_dir(root: Path, artifact: str, revision: str) -> Path:
    safe_relative(artifact)
    safe_relative(revision)
    return state_path(root) / "artifacts" / artifact / revision


def current_revision(manifest: dict[str, Any], artifact: str) -> tuple[str, dict[str, Any]] | None:
    entry = manifest["artifacts"].get(artifact, {})
    revision = entry.get("current")
    if not revision:
        return None
    record = entry.get("revisions", {}).get(revision)
    if not isinstance(record, dict):
        raise StateError(f"manifest points to missing {artifact} revision {revision}")
    return revision, record


def next_revision(manifest: dict[str, Any], artifact: str) -> str:
    revisions = manifest["artifacts"].get(artifact, {}).get("revisions", {})
    prefix = f"{artifact}-r"
    numbers = [int(key.removeprefix(prefix)) for key in revisions if key.startswith(prefix) and key.removeprefix(prefix).isdigit()]
    return f"{prefix}{max(numbers, default=0) + 1:04d}"


def actual_parts(root: Path, artifact: str, revision: str) -> dict[str, str]:
    base = revision_dir(root, artifact, revision)
    values: dict[str, str] = {}
    for part, relative in ARTIFACTS[artifact]["parts"].items():
        path = base / relative
        if path.exists():
            values[part] = part_digest(path, part)
    return values


def complete(artifact: str, parts: dict[str, str]) -> bool:
    return set(parts) == set(ARTIFACTS[artifact]["parts"])


def copy_source(source: Path, destination: Path, is_dir: bool) -> None:
    if source.is_symlink() or (not source.is_dir() if is_dir else not source.is_file()):
        expected = "directory" if is_dir else "file"
        raise StateError(f"source must be a regular {expected}: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if is_dir:
        if destination.exists():
            shutil.rmtree(destination)
        shutil.copytree(source, destination, symlinks=False)
        tree_digest(destination)
    else:
        with tempfile.NamedTemporaryFile("wb", dir=destination.parent, delete=False) as tmp:
            tmp.write(source.read_bytes())
            tmp_name = tmp.name
        os.replace(tmp_name, destination)
        digest(destination)


def ensure_draft(root: Path, manifest: dict[str, Any], artifact: str) -> tuple[str, dict[str, Any]]:
    current = current_revision(manifest, artifact)
    if current and current[1].get("state") in {"draft", "partial"}:
        return current
    revision = next_revision(manifest, artifact)
    target = revision_dir(root, artifact, revision)
    target.mkdir(parents=True, exist_ok=False)
    if current:
        old_dir = revision_dir(root, artifact, current[0])
        for part, relative in ARTIFACTS[artifact]["parts"].items():
            old = old_dir / relative
            if old.exists():
                copy_source(old, target / relative, part == "adr")
    entry = manifest["artifacts"].setdefault(artifact, {"revisions": {}})
    entry.setdefault("revisions", {})[revision] = {"state": "draft", "created_at": now(), "parts": {}}
    entry["current"] = revision
    return revision, entry["revisions"][revision]


def refresh_record(root: Path, artifact: str, revision: str, record: dict[str, Any]) -> dict[str, str]:
    parts = actual_parts(root, artifact, revision)
    record["parts"] = parts
    record["state"] = "draft" if complete(artifact, parts) else "partial"
    record.pop("verdict", None)
    record.pop("review", None)
    record.pop("upstream", None)
    return parts


def status_for(root: Path, manifest: dict[str, Any], artifact: str) -> dict[str, Any]:
    current = current_revision(manifest, artifact)
    if not current:
        return {"state": "absent", "revision": None, "stale": []}
    revision, record = current
    actual = actual_parts(root, artifact, revision)
    recorded = record.get("parts", {})
    changed = sorted(key for key, value in actual.items() if recorded.get(key) and recorded[key] != value)
    missing = sorted(set(ARTIFACTS[artifact]["parts"]) - set(actual))
    if missing:
        state = "partial"
    elif record.get("verdict") == APPROVED and changed:
        state = "content_drift"
    elif record.get("verdict") == APPROVED:
        state = "approved"
    elif record.get("verdict") == REVISION:
        state = "revision_required"
    elif record.get("verdict") == REJECTED:
        state = "rejected"
    else:
        state = "draft"
    stale: list[str] = []
    for upstream, hashes in record.get("upstream", {}).items():
        upstream_current = current_revision(manifest, upstream)
        if not upstream_current:
            stale.extend(f"{upstream}.{part}" for part in hashes)
            continue
        current_hashes = actual_parts(root, upstream, upstream_current[0])
        stale.extend(f"{upstream}.{part}" for part, value in hashes.items() if current_hashes.get(part) != value)
    return {"state": state, "revision": revision, "changed": changed, "missing": missing, "stale": sorted(stale), "verdict": record.get("verdict")}


def gate(root: Path, manifest: dict[str, Any], stage: str) -> tuple[bool, list[str]]:
    if stage not in STAGES:
        raise StateError(f"unknown stage: {stage}")
    artifact, role = STAGES[stage]
    state = status_for(root, manifest, artifact)
    notes: list[str] = []
    if role == "reviewer":
        if state["missing"]:
            return False, [f"{artifact} is incomplete: missing {', '.join(state['missing'])}"]
        if state["state"] not in {"draft", "revision_required", "rejected"}:
            return False, [f"{artifact} has nothing ready for independent review ({state['state']})"]
        return True, notes
    for upstream in ARTIFACTS[artifact]["upstream"]:
        upstream_state = status_for(root, manifest, upstream)
        if upstream_state["state"] != "approved":
            return False, [f"upstream {upstream} is not approved ({upstream_state['state']})"]
        if upstream_state["stale"]:
            notes.append(f"NOTE: {upstream} has stale upstream evidence: {', '.join(upstream_state['stale'])}")
    # Plan is deliberately optional.  An absent Plan permits direct Scope-to-Spec
    # work, but once a Plan revision exists, Spec must not bypass it.
    if stage == "spec-make":
        plan_state = status_for(root, manifest, "plan")
        if plan_state["state"] != "absent":
            if plan_state["state"] != "approved":
                return False, [f"optional plan exists but is not approved ({plan_state['state']})"]
            if plan_state["stale"]:
                return False, [f"optional plan is stale against {', '.join(plan_state['stale'])}"]
    if state["state"] == "content_drift":
        return False, [f"{artifact} was edited after approval: {', '.join(state['changed'])}"]
    if state["stale"]:
        notes.append(f"NOTE: {artifact} is stale against {', '.join(state['stale'])}; revise and re-review it")
    return True, notes


def cmd_init(root: Path) -> None:
    path = state_path(root)
    if manifest_path(root).exists():
        load(root)
        print("OK: state already initialized")
        return
    (path / "artifacts").mkdir(parents=True)
    for name in ("reviews", "handoffs", "evidence", ".runtime", "staging"):
        (path / name).mkdir()
    atomic_text(path / ".gitignore", ".runtime/\nstaging/\nstate.lock\n")
    atomic_text(manifest_path(root), json.dumps({"schema_version": SCHEMA_VERSION, "created_at": now(), "updated_at": now(), "artifacts": {}}, ensure_ascii=False, indent=2) + "\n")
    print("OK: state initialized")


def cmd_stage_part(root: Path, manifest: dict[str, Any], artifact: str, part: str, source: str) -> None:
    if artifact not in ARTIFACTS or part not in ARTIFACTS[artifact]["parts"]:
        raise StateError("unknown artifact or part")
    revision, record = ensure_draft(root, manifest, artifact)
    source_path = inside(root, root / safe_relative(source))
    destination = revision_dir(root, artifact, revision) / ARTIFACTS[artifact]["parts"][part]
    copy_source(source_path, destination, part == "adr")
    refresh_record(root, artifact, revision, record)
    save(root, manifest)
    print(f"OK: staged {artifact}.{part} in {revision}")


def cmd_stage_bundle(root: Path, manifest: dict[str, Any], artifact: str, source_dir: str) -> None:
    if artifact not in ARTIFACTS:
        raise StateError(f"unknown artifact: {artifact}")
    source = inside(root, root / safe_relative(source_dir))
    if source.is_symlink() or not source.is_dir():
        raise StateError("bundle source must be a regular project-relative directory")
    revision, record = ensure_draft(root, manifest, artifact)
    for part, relative in ARTIFACTS[artifact]["parts"].items():
        copy_source(source / relative, revision_dir(root, artifact, revision) / relative, part == "adr")
    refresh_record(root, artifact, revision, record)
    save(root, manifest)
    print(f"OK: staged complete {artifact} bundle in {revision}")


def cmd_record_review(root: Path, manifest: dict[str, Any], artifact: str, verdict: str, review: str) -> None:
    if artifact not in ARTIFACTS:
        raise StateError(f"unknown artifact: {artifact}")
    if verdict not in VERDICTS:
        raise StateError("verdict must be one of the exact bilingual labels")
    current = current_revision(manifest, artifact)
    if not current:
        raise StateError(f"no {artifact} revision exists")
    revision, record = current
    parts = actual_parts(root, artifact, revision)
    if not complete(artifact, parts):
        raise StateError(f"cannot review incomplete {artifact}: missing {', '.join(sorted(set(ARTIFACTS[artifact]['parts']) - set(parts)))}")
    source = inside(root, root / safe_relative(review))
    if source.is_symlink() or not source.is_file():
        raise StateError("review must be a regular project-relative file")
    review_text = source.read_text(encoding="utf-8")
    if f"审核结果: {verdict}" not in review_text:
        raise StateError("review content does not contain the recorded exact verdict")
    target = state_path(root) / "reviews" / artifact / revision / "review.md"
    copy_source(source, target, False)
    review_digest = digest(target)
    review_json = target.with_name("review.json")
    atomic_text(
        review_json,
        json.dumps(
            {"artifact": artifact, "revision": revision, "verdict": verdict,
             "reviewed_at": now(), "review_sha256": review_digest},
            ensure_ascii=False, indent=2, sort_keys=True,
        ) + "\n",
    )
    upstream: dict[str, dict[str, str]] = {}
    for name in ARTIFACTS[artifact]["upstream"]:
        item = current_revision(manifest, name)
        if not item or status_for(root, manifest, name)["state"] != "approved":
            raise StateError(f"cannot record {artifact}; upstream {name} is not approved")
        upstream[name] = actual_parts(root, name, item[0])
    if artifact == "spec":
        plan = current_revision(manifest, "plan")
        if plan:
            plan_state = status_for(root, manifest, "plan")
            if plan_state["state"] != "approved" or plan_state["stale"]:
                raise StateError("cannot record spec; optional plan exists but is not approved and current")
            upstream["plan"] = actual_parts(root, "plan", plan[0])
    record.update({"parts": parts, "state": "approved" if verdict == APPROVED else "reviewed", "verdict": verdict, "reviewed_at": now(), "review": target.relative_to(state_path(root)).as_posix(), "review_sha256": review_digest, "upstream": upstream})
    save(root, manifest)
    print(f"OK: recorded {verdict} for {artifact} {revision}")


def cmd_status(root: Path, manifest: dict[str, Any]) -> None:
    for artifact in ARTIFACTS:
        state = status_for(root, manifest, artifact)
        line = f"{artifact}: {state['state']}"
        if state["revision"]:
            line += f" ({state['revision']})"
        if state["stale"]:
            line += f"; stale: {', '.join(state['stale'])}"
        print(line)


def cmd_verify(root: Path, manifest: dict[str, Any]) -> None:
    for artifact in ARTIFACTS:
        state = status_for(root, manifest, artifact)
        if state["state"] == "content_drift":
            raise StateError(f"{artifact} content drift: {', '.join(state['changed'])}")
    print("OK: managed state hashes are consistent")


def parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("initialize")
    commands.add_parser("inspect-state")
    check = commands.add_parser("check-gate")
    check.add_argument("stage", choices=sorted(STAGES))
    part = commands.add_parser("stage-part")
    part.add_argument("artifact", choices=sorted(ARTIFACTS))
    part.add_argument("part")
    part.add_argument("--source", required=True)
    bundle = commands.add_parser("stage-bundle")
    bundle.add_argument("artifact", choices=sorted(ARTIFACTS))
    bundle.add_argument("--source-dir", required=True)
    review = commands.add_parser("record-review")
    review.add_argument("artifact", choices=sorted(ARTIFACTS))
    review.add_argument("--verdict", required=True)
    review.add_argument("--review", required=True)
    commands.add_parser("verify-state")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse(argv or sys.argv[1:])
        root = root_from(args.project_root)
        with locked(root):
            if args.command == "initialize":
                cmd_init(root)
                return 0
            manifest = load(root)
            if args.command == "inspect-state":
                cmd_status(root, manifest)
            elif args.command == "check-gate":
                opened, messages = gate(root, manifest, args.stage)
                for message in messages:
                    print(message)
                if not opened:
                    return 1
                print(f"OK: {args.stage} gate is open")
            elif args.command == "stage-part":
                cmd_stage_part(root, manifest, args.artifact, args.part, args.source)
            elif args.command == "stage-bundle":
                cmd_stage_bundle(root, manifest, args.artifact, args.source_dir)
            elif args.command == "record-review":
                cmd_record_review(root, manifest, args.artifact, args.verdict, args.review)
            else:
                cmd_verify(root, manifest)
        return 0
    except StateError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
