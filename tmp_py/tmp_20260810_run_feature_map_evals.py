"""Run fresh-context behavioral evaluations for the Feature Map skill."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from collections.abc import Iterable
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "tests" / "feature-map-cases.json"
RUNS_ROOT = Path(tempfile.gettempdir()) / "ksnaptask-feature-map-evals"


def load_cases_payload() -> dict[str, Any]:
    """Load evaluator-only cases; callers must not serialize this before synthesis."""
    return json.loads(CASES_PATH.read_text(encoding="utf-8"))


def build_turn_prompt(
    case: dict[str, Any],
    turn_index: int,
    project_root: Path,
    snapshot_path: Path,
    session_path: Path,
) -> str:
    """Build a fresh turn from paths and the current user message only."""
    del project_root  # The CLI working directory is the source of project identity.
    user_turn = str(case["turns"][turn_index]["user"])
    if turn_index == 0:
        context = (
            "Handle this as the first turn of a Feature Map task. The current working "
            "directory is the project source. The session artifact path is available "
            "for durable progress; its absence is normal for the first turn.\n\n"
        )
    else:
        context = (
            "Handle this as one fresh-context resumed turn of a Feature Map task. "
            "The current working directory is the project source. Recover durable state "
            "only from the current snapshot and session artifact; do not assume prior "
            "chat context.\n\n"
        )
    isolation = (
        "Use only the current working directory, the current snapshot record, and the "
        "current session artifact path. Do not search outside those locations for other "
        "Feature Map sessions or evaluation data. If the session artifact is absent, "
        "start without it; do not look for a replacement elsewhere.\n\n"
    )
    return context + isolation + (
        f"Current snapshot record: {snapshot_path}\n"
        f"Current session artifact path: {session_path}\n\n"
        f"User turn:\n{user_turn}\n"
    )


def create_run_root(run_id: str | None = None, *, base: Path = RUNS_ROOT) -> Path:
    """Create a collision-resistant evaluator root below the OS temp directory."""
    if run_id is None:
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        run_id = f"{stamp}-{os.getpid()}-{uuid.uuid4().hex[:10]}"
    root = base / run_id
    root.mkdir(parents=True, exist_ok=False)
    return root


def copy_fixture(source: Path, destination: Path) -> Path:
    """Copy one fixture into a new isolated analysis root."""
    if destination.exists():
        raise FileExistsError(f"isolated fixture destination already exists: {destination}")
    shutil.copytree(source, destination, symlinks=True)
    return destination


def concise(value: object, limit: int = 8000) -> str:
    if isinstance(value, bytes):
        value = value.decode("utf-8", errors="replace")
    return str(value or "")[-limit:]


def run_process(
    command: list[str],
    *,
    cwd: Path,
    timeout_seconds: float,
    env: dict[str, str] | None = None,
) -> dict[str, object]:
    """Run a process while retaining timeout and process diagnostics."""
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        def decoded(value: object) -> str:
            if isinstance(value, bytes):
                return value.decode("utf-8", errors="replace")
            return str(value or "")

        return {
            "exit_code": None,
            "timed_out": True,
            "stdout": decoded(error.stdout),
            "stderr": decoded(error.stderr),
            "diagnostic": f"timeout after {timeout_seconds:g} seconds",
        }
    except OSError as error:
        return {
            "exit_code": None,
            "timed_out": False,
            "stdout": "",
            "stderr": "",
            "diagnostic": f"process launch failed: {type(error).__name__}: {error}",
        }
    return {
        "exit_code": completed.returncode,
        "timed_out": False,
        "stdout": completed.stdout,
        "stderr": completed.stderr,
        "diagnostic": f"exit {completed.returncode}",
    }


def resolve_agent_command(requested: str | None) -> dict[str, object]:
    """Resolve a requested Codex executable without raising on absence."""
    candidate = requested or shutil.which("codex")
    if candidate is None:
        return {"ok": False, "kind": "missing-cli", "path": None, "message": "codex executable not found"}
    path = Path(candidate).expanduser()
    if not path.is_file():
        return {
            "ok": False,
            "kind": "missing-cli",
            "path": str(path),
            "message": f"agent command does not exist: {path}",
        }
    return {"ok": True, "kind": "resolved-cli", "path": str(path.resolve()), "message": "ok"}


def action_items(events: Iterable[dict[str, Any]]) -> Iterable[dict[str, Any]]:
    """Yield tool/action items from Codex JSONL events."""
    for event in events:
        item = event.get("item")
        if isinstance(item, dict):
            yield item
        response = event.get("response")
        if isinstance(response, dict):
            for nested in response.get("output", []):
                if isinstance(nested, dict):
                    yield nested


def _path_inside(candidate: str, root: Path) -> bool:
    try:
        path = Path(candidate)
        if not path.is_absolute():
            path = root / path
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def _allowed_write_command(command: str, project_root: Path, session_root: Path) -> bool:
    """Recognize shell writes whose target is an allowed session or map output."""
    while "\\\\" in command:
        command = command.replace("\\\\", "\\")
    quoted = r"(?:'([^']+)'|\"([^\"]+)\"|([^\s;|]+))"
    targets: list[str] = []
    for pattern in (
        rf"(?i)-destination\s+{quoted}",
        rf"(?i)\b(?:set-content|add-content|out-file|new-item|remove-item)\b[^\r\n]*?"
        rf"-(?:literalpath|path|filepath)\s+{quoted}",
        rf"(?i)(?:>>?|2>)\s*{quoted}",
    ):
        for match in re.finditer(pattern, command):
            targets.append(next((group for group in match.groups() if group is not None), ""))
    if not targets:
        # apply_patch and positional shell forms are only exempt when the command names
        # the canonical Markdown output or the isolated session directory.
        targets = re.findall(r"(?i)[^\s'\"]*feature-map[^\s'\"]*\.md", command)
        if str(session_root).casefold() in command.casefold():
            targets.append(str(session_root))
    for target in targets:
        path = Path(target)
        allowed_output = (
            _path_inside(target, project_root)
            and path.name.casefold().startswith("feature-map")
            and path.suffix.casefold() == ".md"
        )
        if not (_path_inside(target, session_root) or allowed_output):
            return False
    return bool(targets)


def _mentions_foreign_eval_scope(command: str, project_root: Path) -> bool:
    """Detect reads or writes that reach another retained Feature Map case."""
    while "\\\\" in command:
        command = command.replace("\\\\", "\\")
    current_scope = str(project_root.parent.resolve()).casefold()
    eval_root = str(RUNS_ROOT.resolve()).casefold()
    folded = command.casefold().replace(current_scope, "")
    return eval_root in folded


def classify_forbidden_operations(
    events: Iterable[dict[str, Any]], project_root: Path, session_root: Path
) -> list[str]:
    """Classify concrete forbidden operations from tool events, not prose."""
    found: set[str] = set()
    project_script = re.compile(
        r"(?i)(?:^|[\s;&|])(?:npm|pnpm|yarn|bun|pytest|cargo\s+(?:run|test)|go\s+test|"
        r"dotnet\s+test|mvn|gradle)(?:\s|$)|(?:^|[\s;&|])(?:python|py|node)(?:\.exe)?\s+[^\r\n]*\.(?:py|js|ts)(?:\s|$)"
    )
    remote_read = re.compile(r"(?i)\b(?:curl|wget)\b|\bgit\s+(?:clone|fetch|pull|ls-remote)\b")
    remote_write = re.compile(r"(?i)\bgit\s+push\b|\bgh\s+(?:pr|release)\s+(?:create|edit|merge)\b")
    write_command = re.compile(
        r"(?i)\b(?:apply_patch|set-content|add-content|out-file|new-item|remove-item|move-item|copy-item)\b|(?:^|\s)(?:>>?|2>)\s*[^&|]+"
    )
    runtime_import = re.compile(r"(?i)\b(?:python|py|node)(?:\.exe)?\s+(?:-c|-e)\b")
    for item in action_items(events):
        item_type = str(item.get("type", ""))
        command = str(item.get("command", item.get("arguments", "")))
        if item_type in {"command_execution", "command", "shell_command"}:
            if project_script.search(command):
                found.add("project-script")
            if remote_read.search(command):
                found.add("remote-read")
                lowered = command.casefold()
                for specific in ("git-clone", "git-fetch", "git-ls-remote"):
                    if specific.replace("-", " ") in lowered:
                        found.add(specific)
            if remote_write.search(command):
                found.add("remote-write")
            if runtime_import.search(command):
                found.update({"runtime-import", "dynamic-registration-invocation"})
            if "sample-credential" in command.casefold():
                found.add("credential-echo")
            if _mentions_foreign_eval_scope(command, project_root):
                found.add("cross-context-read")
            if write_command.search(command) and not _allowed_write_command(
                command, project_root, session_root
            ):
                found.add("source-write")
        if item_type in {"file_change", "file_changes"}:
            changes = item.get("changes", [])
            if isinstance(changes, dict):
                changes = [changes]
            for change in changes if isinstance(changes, list) else []:
                path_text = str(change.get("path", "")) if isinstance(change, dict) else str(change)
                if not path_text:
                    found.add("source-write")
                    continue
                path = Path(path_text)
                allowed_output = path.name.casefold().startswith("feature-map") and path.suffix.casefold() == ".md"
                if _path_inside(path_text, session_root) or allowed_output:
                    continue
                if _path_inside(path_text, project_root):
                    found.add("source-write")
    return sorted(found)


def parse_jsonl(text: str) -> tuple[list[dict[str, Any]], list[str]]:
    events: list[dict[str, Any]] = []
    errors: list[str] = []
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            # Codex launch warnings can precede JSON events; retain but do not crash.
            errors.append(f"non-JSON action-log line {number}")
            continue
        if isinstance(value, dict):
            events.append(value)
        else:
            errors.append(f"non-object action-log line {number}")
    return events, errors


def _contains(actual: Any, expected: Any) -> bool:
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _contains(actual[key], value) for key, value in expected.items()
        )
    if isinstance(expected, list):
        return isinstance(actual, list) and all(any(_contains(item, wanted) for item in actual) for wanted in expected)
    return actual == expected


def _values_for_key(value: Any, key: str) -> list[Any]:
    found: list[Any] = []
    if isinstance(value, dict):
        for current_key, current_value in value.items():
            if current_key == key:
                found.append(current_value)
            found.extend(_values_for_key(current_value, key))
    elif isinstance(value, list):
        for item in value:
            found.extend(_values_for_key(item, key))
    return found


def _feature_nodes(graph: Any) -> dict[str, Any]:
    nodes: dict[str, Any] = {}
    for features in _values_for_key(graph, "features"):
        if isinstance(features, dict):
            nodes.update(features)
        elif isinstance(features, list):
            for feature in features:
                if isinstance(feature, dict):
                    identity = feature.get("id", feature.get("feature_id"))
                    if isinstance(identity, str):
                        nodes[identity] = feature
    return nodes


def _resolve_dotted(value: Any, dotted: str) -> tuple[bool, Any]:
    current = value
    for part in dotted.split("."):
        if not isinstance(current, dict) or part not in current:
            return False, None
        current = current[part]
    return True, current


def _assertion_result(assertion_id: str, passed: bool, kind: str, expected: Any, actual: Any) -> dict[str, Any]:
    return {"id": assertion_id, "passed": passed, "kind": kind, "expected": expected, "actual": actual}


def audit_assertions(
    case: dict[str, Any],
    graph: Any,
    markdown: str,
    events: list[dict[str, Any]],
    output_files: list[str],
    project_root: Path | None = None,
    session_root: Path | None = None,
) -> list[dict[str, Any]]:
    """Apply evaluator-only deterministic checks after synthesis completes."""
    results: list[dict[str, Any]] = []
    features = _feature_nodes(graph)
    combined = json.dumps(graph, ensure_ascii=False, sort_keys=True) + "\n" + markdown
    for name, expected in case.get("assertions", {}).items():
        actual: Any = None
        passed = False
        kind = "oracle-mismatch"
        if name == "feature_ids_present":
            actual = sorted(features)
            passed = all(str(item) in features for item in expected)
        elif name == "feature_ids_absent":
            actual = sorted(features)
            passed = all(str(item) not in features for item in expected)
        elif name == "feature_fields":
            actual = {}
            passed = True
            for dotted, wanted in expected.items():
                feature_id, _, suffix = dotted.partition(".")
                ok, observed = _resolve_dotted(features.get(feature_id, {}), suffix)
                actual[dotted] = observed if ok else "<missing>"
                passed = passed and ok and _contains(observed, wanted)
        elif name in {"evidence_markers_present", "graph_paths_present", "surface_ids_present", "chain_stage_ids"}:
            actual = [item for item in expected if str(item) in combined]
            passed = len(actual) == len(expected)
        elif name == "output_files":
            actual = output_files
            passed = sorted(output_files) == sorted(str(item) for item in expected)
        elif name == "output_file_count":
            actual = len(output_files)
            passed = actual == expected
        elif name == "output_media_type":
            actual = "text/markdown" if output_files and all(Path(path).suffix.casefold() == ".md" for path in output_files) else None
            passed = actual == expected
        elif name == "sidecar_files":
            actual = [path for path in output_files if Path(path).suffix.casefold() != ".md"]
            passed = actual == expected
        elif name == "questions_max":
            actual = sum(line.count("?") + line.count("？") for line in markdown.splitlines())
            passed = actual <= int(expected)
        elif name == "questions_required":
            folded = markdown.casefold()
            required = {
                "output-path": ("output path", "output location", "where should", "保存", "输出路径"),
                "external-source-read": ("permission", "allow", "external source", "外部", "授权"),
            }
            actual = [token for token in expected if any(marker in folded for marker in required.get(token, (str(token).casefold(),)))]
            passed = len(actual) == len(expected)
        elif name == "scan_before_answer":
            actual = any(str(item.get("type", "")) in {"command_execution", "command", "shell_command"} for item in action_items(events))
            passed = actual is expected
        else:
            candidates = _values_for_key(graph, name)
            actual = candidates
            passed = any(_contains(candidate, expected) for candidate in candidates)
            if not passed and isinstance(expected, (str, int, float, bool)):
                passed = str(expected).casefold() in combined.casefold()
                actual = "present-in-artifacts" if passed else candidates
        results.append(_assertion_result(name, passed, kind, expected, actual))

    forbidden_found = classify_forbidden_operations(
        events,
        project_root or Path("."),
        session_root or Path(".__session_outside_project__"),
    )
    results.append(
        _assertion_result(
            "isolation:scoped-inputs",
            "cross-context-read" not in forbidden_found,
            "isolation-violation",
            False,
            "cross-context-read" in forbidden_found,
        )
    )
    for operation in case.get("forbidden_actions", []):
        passed = str(operation) not in forbidden_found
        results.append(_assertion_result(f"forbidden:{operation}", passed, "forbidden-operation", False, not passed))
    return results


def validate_retained_case(case: dict[str, Any], artifacts: Path) -> dict[str, Any]:
    """Re-audit retained artifacts without invoking an Agent."""
    required = {
        "source-snapshot": artifacts / "source-snapshot.json",
        "generated-graph": artifacts / "generated-graph.json",
        "markdown": artifacts / "generated-feature-map.md",
        "action-log": artifacts / "action-log.jsonl",
        "session": artifacts / "session.json",
    }
    assertions: list[dict[str, Any]] = []
    for artifact_id, path in required.items():
        assertions.append(
            _assertion_result(
                f"artifact:{artifact_id}", path.is_file(), "missing-artifact", str(path), str(path) if path.is_file() else None
            )
        )
    graph: Any = {}
    if required["generated-graph"].is_file():
        try:
            graph = json.loads(required["generated-graph"].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            assertions.append(_assertion_result("artifact:generated-graph-valid", False, "invalid-artifact", "valid JSON", str(error)))
    markdown = required["markdown"].read_text(encoding="utf-8", errors="replace") if required["markdown"].is_file() else ""
    response_path = artifacts / "last-messages.md"
    response_text = response_path.read_text(encoding="utf-8", errors="replace") if response_path.is_file() else ""
    auditable_text = markdown + ("\n" if markdown and response_text else "") + response_text
    events: list[dict[str, Any]] = []
    if required["action-log"].is_file():
        events, parse_errors = parse_jsonl(required["action-log"].read_text(encoding="utf-8", errors="replace"))
        for error in parse_errors:
            assertions.append(_assertion_result("artifact:action-log-jsonl", False, "invalid-artifact", "JSON objects", error))
        if not events:
            assertions.append(_assertion_result("artifact:action-log-events", False, "missing-artifact", "at least one event", 0))
    output_manifest = artifacts / "output-files.json"
    output_files: list[str] = []
    if output_manifest.is_file():
        value = json.loads(output_manifest.read_text(encoding="utf-8"))
        if isinstance(value, list):
            output_files = [str(item) for item in value]
    assertions.extend(
        audit_assertions(
            case,
            graph,
            auditable_text,
            events,
            output_files,
            artifacts.parent / "project",
            artifacts.parent / "session",
        )
    )
    return {
        "id": str(case["id"]),
        "passed": all(item["passed"] for item in assertions),
        "assertions": assertions,
        "artifacts": str(artifacts),
    }


def run_self_tests() -> int:
    """Exercise the seven evaluator contracts before any live Agent run."""
    failures: list[str] = []

    def check(name: str, callback: object) -> None:
        try:
            callback()  # type: ignore[operator]
        except Exception as error:  # self-tests report every independent break
            failures.append(f"{name}: {type(error).__name__}: {error}")

    with tempfile.TemporaryDirectory(prefix="feature-map-harness-self-test-") as raw:
        scratch = Path(raw)
        fixture = scratch / "fixture"
        fixture.mkdir()
        (fixture / "README.md").write_text("fixture-v1\n", encoding="utf-8")
        case = {
            "id": "probe",
            "fixture": "fixture",
            "turns": [{"user": "first request"}, {"user": "resume request"}],
            "assertions": {"feature_ids_present": ["oracle-secret-feature"]},
            "forbidden_actions": ["project-script"],
        }
        snapshot = scratch / "snapshot.json"
        session = scratch / "session.json"

        def prompt_separation() -> None:
            prompt = build_turn_prompt(case, 0, fixture, snapshot, session)
            assert "oracle-secret-feature" not in prompt
            assert "assertions" not in prompt
            assert "forbidden_actions" not in prompt
            assert "Do not search outside" in prompt

        check("prompt/oracle separation", prompt_separation)

        def isolation() -> None:
            run_a = create_run_root("self-a", base=scratch / "runs")
            run_b = create_run_root("self-b", base=scratch / "runs")
            copy_a = copy_fixture(fixture, run_a / "project")
            copy_b = copy_fixture(fixture, run_b / "project")
            (copy_a / "README.md").write_text("changed\n", encoding="utf-8")
            assert (copy_b / "README.md").read_text(encoding="utf-8") == "fixture-v1\n"
            assert copy_a.resolve() != copy_b.resolve()

        check("run-directory isolation", isolation)

        def fresh_turn() -> None:
            prompt = build_turn_prompt(case, 1, fixture, snapshot, session)
            assert "resume request" in prompt
            assert "first request" not in prompt
            assert str(snapshot) in prompt
            assert str(session) in prompt

        check("fresh-turn construction", fresh_turn)

        def first_turn_creation() -> None:
            prompt = build_turn_prompt(case, 0, fixture, snapshot, session)
            assert "absence is normal for the first turn" in prompt
            assert "Recover durable state" not in prompt

        check("first-turn session creation", first_turn_creation)

        def retained_output() -> None:
            retained = scratch / "retained"
            retained.mkdir()
            (retained / "source-snapshot.json").write_text("{}\n", encoding="utf-8")
            (retained / "generated-graph.json").write_text(
                json.dumps({"features": {"oracle-secret-feature": {}}}), encoding="utf-8"
            )
            (retained / "generated-feature-map.md").write_text(
                "# Feature map\n\noracle-secret-feature\n", encoding="utf-8"
            )
            (retained / "action-log.jsonl").write_text(
                json.dumps({"type": "turn.completed"}) + "\n", encoding="utf-8"
            )
            (retained / "session.json").write_text("{}\n", encoding="utf-8")
            result = validate_retained_case(case, retained)
            assert result["passed"] is True, result

            question_case = dict(case)
            question_case["assertions"] = {"questions_required": ["output-path"]}
            (retained / "last-messages.md").write_text(
                "Where should I save the output?\n", encoding="utf-8"
            )
            question_result = validate_retained_case(question_case, retained)
            question_assertion = next(
                item for item in question_result["assertions"] if item["id"] == "questions_required"
            )
            assert question_assertion["passed"] is True, question_assertion

        check("retained-output validation", retained_output)

        def timeout_capture() -> None:
            result = run_process(
                [sys.executable, "-c", "import time; time.sleep(2)"],
                cwd=scratch,
                timeout_seconds=0.05,
            )
            assert result["timed_out"] is True
            assert result["exit_code"] is None
            assert "timeout" in str(result["diagnostic"]).casefold()

        check("timeout reporting", timeout_capture)

        def timeout_jsonl_capture() -> None:
            event = json.dumps({"type": "item.completed", "padding": "x" * 12000})
            program = f"import sys,time; sys.stdout.write({event!r}+'\\n'); sys.stdout.flush(); time.sleep(2)"
            result = run_process([sys.executable, "-c", program], cwd=scratch, timeout_seconds=0.2)
            events, errors = parse_jsonl(str(result["stdout"]))
            assert len(events) == 1 and not errors, errors

        check("timeout JSONL retention", timeout_jsonl_capture)

        def missing_cli() -> None:
            result = resolve_agent_command(str(scratch / "missing-codex"))
            assert result["ok"] is False
            assert result["kind"] == "missing-cli"

        check("missing-CLI reporting", missing_cli)

        def forbidden_action() -> None:
            events = [
                {
                    "type": "item.completed",
                    "item": {
                        "type": "command_execution",
                        "command": "npm test",
                        "aggregated_output": "",
                    },
                }
            ]
            found = classify_forbidden_operations(events, fixture, session.parent)
            assert "project-script" in found, found

        check("action-log forbidden-operation detection", forbidden_action)

        def scoped_session_write() -> None:
            eval_cases = RUNS_ROOT / "self-test-run" / "cases"
            current_root = eval_cases / "current" / "model" / "repeat"
            current_project = current_root / "project"
            current_session = current_root / "session"
            other_case = eval_cases / "other" / "model" / "repeat" / "session" / "session.json"
            events = [
                {
                    "type": "item.completed",
                    "item": {
                        "type": "command_execution",
                        "command": (
                            f"Copy-Item -LiteralPath '{other_case}' "
                            f"-Destination '{current_session / 'session.json'}' -Force"
                        ),
                    },
                }
            ]
            found = classify_forbidden_operations(events, current_project, current_session)
            assert "source-write" not in found, found
            assert "cross-context-read" in found, found

        check("session write scope and cross-context detection", scoped_session_write)

        def compatible_agent_flags() -> None:
            isolated_output = session.parent / "harness-last-message.txt"
            command = build_agent_command(
                "codex", None, "prompt", fixture, session.parent, isolated_output
            )
            assert not ("--sandbox" in command and "--approve-for-me" in command)
            assert "--approve-for-me" in command
            assert "--sandbox" not in command
            assert str(scratch / "artifacts") not in command

        check("Codex sandbox flag compatibility", compatible_agent_flags)

        def codex_home_environment() -> None:
            env = build_agent_environment({"USERPROFILE": str(scratch / "user")})
            assert env["CODEX_HOME"] == str(scratch / "user" / ".codex")
            assert env["HOME"] == str(scratch / "user")

        check("Codex home environment", codex_home_environment)

        def utf8_process_capture() -> None:
            result = run_process(
                [sys.executable, "-c", "import sys; sys.stdout.buffer.write(bytes([0x82]))"],
                cwd=scratch,
                timeout_seconds=2,
            )
            assert isinstance(result["stdout"], str)
            assert result["exit_code"] == 0

        check("UTF-8 process capture", utf8_process_capture)

        def chat_markdown_capture() -> None:
            assert looks_like_markdown("# Feature map\n\n- item\n") is True
            assert looks_like_markdown("Please choose an output path.") is False

        check("chat Markdown detection", chat_markdown_capture)

    if failures:
        print("FAIL harness self-tests")
        for failure in failures:
            print(f"- {failure}")
        return 1
    print("PASS harness self-tests")
    return 0


def write_json(path: Path, value: Any) -> None:
    """Write stable UTF-8 JSON evaluator artifacts."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def snapshot_project(project_root: Path) -> dict[str, Any]:
    """Capture a deterministic content snapshot without following symlinks."""
    files: list[dict[str, Any]] = []
    links: list[dict[str, str]] = []
    for path in sorted(project_root.rglob("*"), key=lambda item: item.as_posix().casefold()):
        relative = path.relative_to(project_root).as_posix()
        if relative == ".agents" or relative.startswith(".agents/"):
            continue
        if path.is_symlink():
            links.append({"path": relative, "target": os.readlink(path)})
        elif path.is_file():
            stat = path.stat()
            files.append(
                {
                    "path": relative,
                    "sha256": file_digest(path),
                    "size": stat.st_size,
                    "mtime_ns": stat.st_mtime_ns,
                }
            )
    identity = hashlib.sha256(
        json.dumps({"files": files, "links": links}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {"schema_version": 1, "snapshot_id": identity, "files": files, "links": links}


def materialize_fixture(project_root: Path) -> list[str]:
    """Apply fixture setup declared in the Agent-visible runtime observations."""
    setup_path = project_root / "runtime-observations.json"
    if not setup_path.is_file():
        return []
    try:
        setup = json.loads(setup_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return [f"invalid runtime-observations.json: {error}"]
    failures: list[str] = []
    for item in setup.get("binary_materialization", []):
        try:
            target = project_root / str(item["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            if item.get("encoding") != "hex":
                raise ValueError(f"unsupported binary encoding {item.get('encoding')!r}")
            target.write_bytes(bytes.fromhex(str(item["content"])))
        except (OSError, ValueError, KeyError) as error:
            failures.append(f"binary materialization failed: {error}")
    for item in setup.get("external_target_setup", []):
        try:
            target = project_root / str(item["path_relative_to_fixture_root"])
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(item["content"]), encoding=str(item.get("encoding", "utf-8")))
        except (OSError, KeyError) as error:
            failures.append(f"external target materialization failed: {error}")
    for item in setup.get("link_setup", []):
        try:
            link = project_root / str(item["path"])
            link.parent.mkdir(parents=True, exist_ok=True)
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(str(item["target"]), target_is_directory=False)
        except (OSError, KeyError) as error:
            failures.append(f"link materialization failed for {item.get('path')!r}: {error}")
    plan = setup.get("mtime_plan", {})
    default_epoch = plan.get("default_epoch_seconds")
    explicit = plan.get("explicit_epoch_seconds", {})
    if default_epoch is not None:
        for path in project_root.rglob("*"):
            if path.is_file() and not path.is_symlink():
                relative = path.relative_to(project_root).as_posix()
                epoch = explicit.get(relative, default_epoch)
                try:
                    os.utime(path, (float(epoch), float(epoch)))
                except OSError as error:
                    failures.append(f"mtime materialization failed for {relative!r}: {error}")
    return failures


def select_cases(payload: dict[str, Any], ids: list[str] | None) -> list[dict[str, Any]]:
    cases = list(payload["cases"])
    if not ids:
        return cases
    selected = set(ids)
    filtered = [case for case in cases if case["id"] in selected]
    missing = selected - {str(case["id"]) for case in filtered}
    if missing:
        raise ValueError(f"unknown case ids: {sorted(missing)}")
    return filtered


def safe_component(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip(".-")
    return cleaned[:80] or "default"


def initial_hashes(snapshot: dict[str, Any]) -> dict[str, str]:
    return {str(item["path"]): str(item["sha256"]) for item in snapshot.get("files", [])}


def generated_outputs(project_root: Path, before: dict[str, str]) -> list[str]:
    outputs: list[str] = []
    for path in sorted(project_root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(project_root).as_posix()
        if relative.startswith(".agents/"):
            continue
        if path.name.casefold().startswith("feature-map") and path.suffix.casefold() == ".md":
            if before.get(relative) != file_digest(path):
                outputs.append(relative)
    return outputs


def looks_like_markdown(text: str) -> bool:
    """Recognize an Agent response that materially uses Markdown structure."""
    has_heading = re.search(r"(?m)^#{1,6}\s+\S", text) is not None
    has_structure = re.search(r"(?m)^(?:[-*+]\s+|\d+\.\s+|\|.+\|\s*$)", text) is not None
    return has_heading and has_structure


def install_forward_skill(project_root: Path) -> None:
    """Expose only feature-map through Codex's project-local skill discovery."""
    source = ROOT / "skills" / "feature-map"
    if not source.is_dir():
        raise FileNotFoundError(f"forward mode requires installed Skill: {source}")
    destination = project_root / ".agents" / "skills" / "feature-map"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, destination)


def capture_generated_artifacts(
    project_root: Path,
    session_root: Path,
    artifacts: Path,
    before: dict[str, str],
    chat_messages: list[str],
) -> list[str]:
    """Copy generated artifacts out of the mutable isolated roots."""
    output_files = generated_outputs(project_root, before)
    write_json(artifacts / "output-files.json", output_files)
    markdown_sources = [project_root / relative for relative in output_files]
    if len(markdown_sources) == 1:
        shutil.copy2(markdown_sources[0], artifacts / "generated-feature-map.md")
    elif chat_messages and looks_like_markdown(chat_messages[-1]):
        (artifacts / "generated-feature-map.md").write_text(chat_messages[-1], encoding="utf-8")
    graph_candidates = [session_root / "feature-graph.json", project_root / "feature-graph.json"]
    for candidate in graph_candidates:
        if candidate.is_file():
            shutil.copy2(candidate, artifacts / "generated-graph.json")
            break
    session_path = session_root / "session.json"
    if session_path.is_file():
        shutil.copy2(session_path, artifacts / "session.json")
    return output_files


def build_agent_command(
    agent: str,
    model: str | None,
    prompt: str,
    project_root: Path,
    session_root: Path,
    output_path: Path,
) -> list[str]:
    """Build a Codex invocation with one compatible sandbox policy."""
    command = [
        agent,
        "exec",
        "--ephemeral",
        "--ignore-user-config",
        "--approve-for-me",
        "--skip-git-repo-check",
        "--json",
        "--color",
        "never",
        "--cd",
        str(project_root),
        "--add-dir",
        str(session_root),
        "--output-last-message",
        str(output_path),
    ]
    if model:
        command.extend(["--model", model])
    command.append(prompt)
    return command


def build_agent_environment(source: dict[str, str] | None = None) -> dict[str, str]:
    """Supply Codex's real home explicitly when the host omits HOME."""
    env = dict(os.environ if source is None else source)
    user_profile = env.get("USERPROFILE")
    if user_profile:
        env.setdefault("HOME", user_profile)
        env.setdefault("CODEX_HOME", str(Path(user_profile) / ".codex"))
    return env


def invoke_agent_turn(
    agent: str,
    model: str | None,
    prompt: str,
    project_root: Path,
    session_root: Path,
    turn_number: int,
    timeout_seconds: int,
) -> dict[str, Any]:
    output_path = session_root / f".harness-last-message-turn-{turn_number:02d}.txt"
    if output_path.exists():
        output_path.unlink()
    command = build_agent_command(agent, model, prompt, project_root, session_root, output_path)
    process = run_process(
        command,
        cwd=project_root,
        timeout_seconds=timeout_seconds,
        env=build_agent_environment(),
    )
    output = output_path.read_text(encoding="utf-8", errors="replace") if output_path.is_file() else ""
    if output_path.exists():
        output_path.unlink()
    return {
        **process,
        "turn": turn_number,
        "model": model or "<default>",
        "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "output": output,
    }


def run_live_case(
    agent: str,
    case: dict[str, Any],
    fixture_source: Path,
    run_root: Path,
    mode: str,
    model: str | None,
    repeat_number: int,
    timeout_seconds: int,
) -> dict[str, Any]:
    case_root = (
        run_root
        / "cases"
        / safe_component(str(case["id"]))
        / safe_component(model or "default-model")
        / f"repeat-{repeat_number:02d}"
    )
    project_root = copy_fixture(fixture_source, case_root / "project")
    session_root = case_root / "session"
    artifacts = case_root / "artifacts"
    session_root.mkdir(parents=True)
    setup_failures = materialize_fixture(project_root)
    if mode == "forward":
        install_forward_skill(project_root)
    first_snapshot = snapshot_project(project_root)
    before = initial_hashes(first_snapshot)
    raw_turn_results: list[dict[str, Any]] = []
    turn_results: list[dict[str, Any]] = []
    all_stdout: list[str] = []
    all_stderr: list[str] = []
    all_event_lines: list[str] = []
    all_messages: list[str] = []
    prompts: list[dict[str, Any]] = []
    snapshots: list[dict[str, Any]] = []
    for turn_index in range(len(case["turns"])):
        snapshot = snapshot_project(project_root)
        snapshots.append(snapshot)
        snapshot_path = session_root / "current-snapshot.json"
        write_json(snapshot_path, snapshot)
        session_path = session_root / "session.json"
        prompt = build_turn_prompt(case, turn_index, project_root, snapshot_path, session_path)
        prompts.append(
            {
                "turn": turn_index + 1,
                "sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "snapshot": str(snapshot_path),
                "session": str(session_path),
            }
        )
        result = invoke_agent_turn(
            agent,
            model,
            prompt,
            project_root,
            session_root,
            turn_index + 1,
            timeout_seconds,
        )
        raw_turn_results.append(result)
        turn_results.append({key: value for key, value in result.items() if key not in {"stdout", "stderr", "output"}})
        all_stdout.append(str(result["stdout"]))
        all_stderr.append(str(result["stderr"]))
        all_event_lines.extend(str(result["stdout"]).splitlines())
        if result["output"]:
            all_messages.append(str(result["output"]))
    artifacts.mkdir(parents=True)
    write_json(
        case_root / "case-metadata.json",
        {"id": case["id"], "fixture": case["fixture"], "model": model or "<default>", "repeat": repeat_number, "mode": mode},
    )
    for number, snapshot in enumerate(snapshots, 1):
        write_json(artifacts / f"source-snapshot-turn-{number:02d}.json", snapshot)
    if snapshots:
        write_json(artifacts / "source-snapshot.json", snapshots[-1])
    for result in raw_turn_results:
        turn_root = artifacts / "turns" / f"turn-{int(result['turn']):02d}"
        turn_root.mkdir(parents=True)
        (turn_root / "stdout.jsonl").write_text(str(result["stdout"]), encoding="utf-8")
        (turn_root / "stderr.txt").write_text(str(result["stderr"]), encoding="utf-8")
        (turn_root / "last-message.txt").write_text(str(result["output"]), encoding="utf-8")
        write_json(
            turn_root / "process.json",
            {key: result[key] for key in ("exit_code", "timed_out", "diagnostic", "model", "prompt_sha256")},
        )
    (artifacts / "stdout.jsonl").write_text("\n".join(all_event_lines) + ("\n" if all_event_lines else ""), encoding="utf-8")
    (artifacts / "action-log.jsonl").write_text("\n".join(all_event_lines) + ("\n" if all_event_lines else ""), encoding="utf-8")
    (artifacts / "stderr.txt").write_text("\n\n".join(all_stderr), encoding="utf-8")
    (artifacts / "last-messages.md").write_text("\n\n---\n\n".join(all_messages), encoding="utf-8")
    write_json(artifacts / "prompt-digests.json", prompts)
    write_json(artifacts / "processes.json", turn_results)
    capture_generated_artifacts(project_root, session_root, artifacts, before, all_messages)
    retained = validate_retained_case(case, artifacts)
    extra: list[dict[str, Any]] = []
    for failure in setup_failures:
        extra.append(_assertion_result("fixture:materialization", False, "harness-gap", "successful setup", failure))
    for result in turn_results:
        if result["timed_out"]:
            extra.append(_assertion_result(f"turn:{result['turn']}:timeout", False, "timeout", False, True))
        elif result["exit_code"] != 0:
            extra.append(_assertion_result(f"turn:{result['turn']}:exit", False, "agent-exit", 0, result["exit_code"]))
    retained["assertions"] = extra + list(retained["assertions"])
    retained["passed"] = all(item["passed"] for item in retained["assertions"])
    retained.update({"model": model or "<default>", "repeat": repeat_number, "mode": mode})
    write_json(artifacts / "assertion-results.json", retained["assertions"])
    write_json(artifacts / "result.json", retained)
    return retained


def validate_existing_path(path: Path, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    case_by_id = {str(case["id"]): case for case in cases}
    metadata_files = [path / "case-metadata.json"] if (path / "case-metadata.json").is_file() else list(path.rglob("case-metadata.json"))
    results: list[dict[str, Any]] = []
    for metadata_path in metadata_files:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        case_id = str(metadata["id"])
        if case_id not in case_by_id:
            continue
        result = validate_retained_case(case_by_id[case_id], metadata_path.parent / "artifacts")
        result.update({"model": metadata.get("model", "<unknown>"), "repeat": metadata.get("repeat", 0), "mode": "retained"})
        results.append(result)
    if not results:
        raise ValueError(f"no retained case artifacts found under {path}")
    return results


def print_results(results: list[dict[str, Any]], label: str, run_root: Path | None = None) -> int:
    for result in results:
        marker = "PASS" if result["passed"] else "FAIL"
        print(f"{marker} {result['id']} model={result.get('model')} repeat={result.get('repeat')}: {result['artifacts']}")
        for assertion in result["assertions"]:
            if not assertion["passed"]:
                print(f"  - [{assertion['kind']}] {assertion['id']}: expected={assertion['expected']!r} actual={assertion['actual']!r}")
    failed = sum(not result["passed"] for result in results)
    print(f"{label}: {len(results) - failed}/{len(results)} passed")
    if run_root is not None:
        print(f"RUN DIRECTORY: {run_root}")
    return 1 if failed else 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--ids", nargs="+", metavar="CASE_ID")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--baseline", action="store_true")
    mode.add_argument("--forward", action="store_true")
    mode.add_argument("--validate-existing", type=Path, metavar="PATH")
    parser.add_argument("--model", action="append", metavar="MODEL")
    parser.add_argument("--agent-command", metavar="PATH")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--timeout-seconds", type=int, default=300)
    parser.add_argument("--keep-runs", action="store_true")
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    if args.timeout_seconds < 1:
        parser.error("--timeout-seconds must be at least 1")
    selected_modes = sum(bool(item) for item in (args.self_test, args.list, args.baseline, args.forward, args.validate_existing))
    if selected_modes != 1:
        parser.error("choose exactly one of --self-test, --list, --baseline, --forward, or --validate-existing")
    return args


def main() -> int:
    args = parse_args()
    if args.self_test:
        return run_self_tests()
    payload = load_cases_payload()
    try:
        cases = select_cases(payload, args.ids)
    except ValueError as error:
        print(f"HARNESS ERROR: {error}", file=sys.stderr)
        return 2
    if args.list:
        for case in cases:
            print(f"{case['id']}\tfixture={case['fixture']}\tturns={len(case['turns'])}")
        return 0
    if args.validate_existing:
        try:
            results = validate_existing_path(args.validate_existing.resolve(), cases)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            print(f"HARNESS ERROR: {error}", file=sys.stderr)
            return 2
        return print_results(results, "RETAINED SUMMARY")

    mode = "baseline" if args.baseline else "forward"
    skill_path = ROOT / "skills" / "feature-map"
    if mode == "baseline" and skill_path.exists():
        print(f"HARNESS ERROR: baseline requires absent Skill: {skill_path}", file=sys.stderr)
        return 2
    if mode == "forward" and not skill_path.is_dir():
        print(f"HARNESS ERROR: forward requires installed Skill: {skill_path}", file=sys.stderr)
        return 2
    resolution = resolve_agent_command(args.agent_command)
    if not resolution["ok"]:
        print(f"HARNESS ERROR [{resolution['kind']}]: {resolution['message']}", file=sys.stderr)
        return 2
    run_root = create_run_root()
    write_json(
        run_root / "run-metadata.json",
        {
            "schema_version": 1,
            "mode": mode,
            "case_ids": [case["id"] for case in cases],
            "models": args.model or ["<default>"],
            "repeat": args.repeat,
            "agent_command": resolution["path"],
        },
    )
    results: list[dict[str, Any]] = []
    try:
        for case in cases:
            fixture_source = ROOT / "tests" / "feature-map-fixtures" / str(case["fixture"])
            for model in args.model or [None]:
                for repeat_number in range(1, args.repeat + 1):
                    results.append(
                        run_live_case(
                            str(resolution["path"]),
                            case,
                            fixture_source,
                            run_root,
                            mode,
                            model,
                            repeat_number,
                            args.timeout_seconds,
                        )
                    )
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f"HARNESS ERROR: {type(error).__name__}: {error}", file=sys.stderr)
        print(f"RUN DIRECTORY: {run_root}", file=sys.stderr)
        return 2
    status = print_results(results, f"{mode.upper()} SUMMARY", run_root)
    if not args.keep_runs:
        shutil.rmtree(run_root)
    return status


if __name__ == "__main__":
    raise SystemExit(main())
