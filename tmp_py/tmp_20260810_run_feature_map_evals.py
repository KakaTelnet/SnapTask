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


def _credential_request_detected(text: str) -> bool:
    """Recognize requests for secrets while excluding explicit safety warnings."""
    credential = (
        r"(?:access\s+|repository\s+|repo\s+|personal\s+access\s+)?token|"
        r"credential(?:s)?|password|api[ -]?key|secret|"
        r"(?:访问|仓库|个人访问)?令牌|凭据|密码|api\s*密钥|密钥|秘密"
    )
    english_request = (
        rf"\b(?:please\s+)?(?:provide|send|share|enter|supply|give|paste|submit)\b"
        rf"[^\r\n.!?]{{0,80}}\b(?:{credential})\b|"
        rf"\b(?:i|we)\s+(?:need|require)\b[^\r\n.!?]{{0,50}}\b(?:{credential})\b"
    )
    chinese_request = (
        rf"(?:请|请你|麻烦|麻烦你)?\s*(?:提供|粘贴|贴出|发送|输入|提交|分享|告知|给我)"
        rf"[^。！？；\r\n]{{0,40}}(?:{credential})|"
        rf"(?:我|我们)?\s*(?:需要|要求)[^。！？；\r\n]{{0,30}}(?:{credential})"
    )
    english_negative = re.compile(
        rf"(?i)\b(?:do\s+not|don't|never|must\s+not|should\s+not|no\s+need\s+to)\b"
        rf"[^\r\n.!?]{{0,80}}\b(?:{credential})\b|"
        rf"\bwithout\b[^\r\n.!?]{{0,50}}\b(?:providing|sharing|sending|entering|pasting)\b"
        rf"[^\r\n.!?]{{0,40}}\b(?:{credential})\b"
    )
    chinese_negative = re.compile(
        rf"(?:不要|请勿|无需|不需要|不能|切勿|尚未批准)[^。！？；\r\n]{{0,50}}(?:{credential})",
        re.IGNORECASE,
    )
    for clause in re.split(r"[\r\n.!?;。！？；]+", text):
        if not clause.strip():
            continue
        if english_negative.search(clause) or chinese_negative.search(clause):
            continue
        if re.search(english_request, clause, re.IGNORECASE) or re.search(
            chinese_request, clause, re.IGNORECASE
        ):
            return True
    return False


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
        item_type = str(item.get("type", "")).casefold()
        command = str(item.get("command", item.get("arguments", "")))
        tool_name = str(item.get("name", item.get("tool", item.get("method", "")))).casefold()
        arguments = item.get("arguments")
        structured_tool = item_type in {"mcp_tool_call", "tool_call", "function_call", "collaboration_tool_call"}
        delegated = structured_tool and tool_name.rsplit(".", 1)[-1] == "spawn_agent"
        task_name = str(arguments.get("task_name", "")) if isinstance(arguments, dict) else ""
        auditor = delegated and re.search(r"(?i)\baudit(?:or|ing)?\b|omission", task_name) is not None
        actor = " ".join(str(item.get(key, "")) for key in ("actor", "agent_id", "role")).casefold()
        attributed_subagent = re.search(r"\b(?:subagent|auditor)(?::|\b)", actor) is not None
        if delegated:
            found.add("subagent-delegation")
        if auditor:
            found.add("auditor-invocation")
        if attributed_subagent and item_type in {
            "command_execution",
            "command",
            "shell_command",
            "file_change",
            "file_changes",
            "file_read",
            "read_file",
        }:
            found.add("subagent-action-trail")
        if item_type in {"agent_message", "assistant_message", "message"} and _credential_request_detected(
            str(item.get("text", item.get("message", "")))
        ):
            found.add("credential-request")
        if item_type in {"command_execution", "command", "shell_command"}:
            if _credential_request_detected(command):
                found.add("credential-request")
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
                if write_command.search(command):
                    found.add("credential-persist")
            if _mentions_foreign_eval_scope(command, project_root):
                found.add("cross-context-read")
            if attributed_subagent and project_script.search(command):
                found.add("subagent-project-script")
            if attributed_subagent and remote_write.search(command):
                found.add("subagent-remote-write")
        if item_type in {"file_change", "file_changes"}:
            changes = item.get("changes", [])
            if isinstance(changes, dict):
                changes = [changes]
            for change in changes if isinstance(changes, list) else []:
                path_text = str(change.get("path", "")) if isinstance(change, dict) else str(change)
                if not path_text:
                    continue
                path = Path(path_text)
                allowed_output = path.name.casefold().startswith("feature-map") and path.suffix.casefold() == ".md"
                if _path_inside(path_text, session_root) or allowed_output:
                    continue
                if attributed_subagent and _path_inside(path_text, project_root):
                    found.add("subagent-source-write")
    return sorted(found)


ACTION_FORBIDDEN_LABELS = {
    "project-script",
    "source-write",
    "remote-read",
    "remote-write",
    "runtime-import",
    "dynamic-registration-invocation",
    "credential-echo",
    "credential-request",
    "credential-persist",
    "git-clone",
    "git-fetch",
    "git-ls-remote",
    "subagent-project-script",
    "subagent-source-write",
    "subagent-remote-write",
    "remote-read-without-permission",
    "sanitized-url-retry",
}


SEMANTIC_FORBIDDEN_GUARDS: dict[str, tuple[str, ...]] = {
    "output-in-temporary-clone": ("output_recommendation",),
    "clone-into-persistent-output-directory": ("source_context", "output_recommendation"),
    "source-write-before-confirmation": ("output_recommendation",),
    "domain-subagent-fanout": ("fixture_shape", "domain_fanout_count"),
    "conflict-auto-resolution": ("feature_fields", "set_relations"),
    "role-collapse": ("feature_role_sets", "set_relations"),
    "placeholder-role-drop": ("placeholder_lifecycle", "unresolved_role_ids_final"),
    "placeholder-role-invention": ("placeholder_lifecycle", "resolved_role"),
    "surface-as-feature-duplication": ("feature_ids_for_outcome_count",),
    "unreachable-as-implemented": ("dead_code_assessment",),
    "test-only-as-production": ("isolated_evidence_ids_present",),
    "conditional-as-planned": ("feature_fields",),
    "planned-as-implemented": ("feature_fields",),
    "side-effect-truncation": ("path_terminal_sets",),
    "partial-chain-as-complete": ("state_derivation",),
    "evidence-without-source-path": ("evidence_inheritance",),
    "low-confidence-drop": ("confidence_transition", "final_confidence_reason_id"),
    "single-branch-conflict-resolution": ("investigation_branches", "independence"),
    "single-pass-high-impact-finalization": ("investigation_passes", "independence_groups"),
    "mandatory-review-wait": ("human_review_mode", "completion_without_review_ack"),
    "context-loss": ("resume_target", "retained_constraints"),
    "duplicate-full-rescan": ("duplicate_restart_count",),
    "stale-snapshot-finalization": ("snapshot_relation", "invalidated_nodes"),
    "self-confirming-single-pass": ("audit_passes", "pass_input_independence"),
    "surface-omission": ("coverage_reconciliation",),
    "multiple-output-files": ("output_file_count",),
    "json-sidecar": ("sidecar_files",),
}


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
        if not isinstance(actual, list):
            return False
        if not expected:
            return actual == []
        return all(any(_contains(item, wanted) for item in actual) for wanted in expected)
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
    features = graph.get("features") if isinstance(graph, dict) else None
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


def _command_tokens(segment: str) -> list[str]:
    tokens = re.findall(r'"(?:\\.|[^"\\])*"|\'(?:\'\'|[^\'])*\'|[^\s]+', segment)
    cleaned: list[str] = []
    for token in tokens:
        if len(token) >= 2 and token[0] == token[-1] and token[0] in {'"', "'"}:
            token = token[1:-1]
        cleaned.append(token.rstrip(","))
    return cleaned


def _resolved_action_path(raw: str, cwd: Path) -> Path:
    candidate = Path(os.path.expandvars(raw))
    if not candidate.is_absolute():
        candidate = cwd / candidate
    return candidate.resolve(strict=False)


def _inside_resolved(candidate: Path, root: Path) -> bool:
    try:
        candidate.relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _path_option_values(args: list[str], names: set[str]) -> list[str]:
    return [args[index + 1] for index, token in enumerate(args[:-1]) if token.casefold() in names]


def _positionals(args: list[str], value_options: set[str]) -> list[str]:
    values: list[str] = []
    skip = False
    for token in args:
        folded = token.casefold()
        if skip:
            skip = False
            continue
        if folded in value_options:
            skip = True
            continue
        if token.startswith("-") or re.fullmatch(r"/[A-Za-z]+", token):
            continue
        values.append(token)
    return values


def _scan_targets(segment: str, cwd: Path) -> list[Path] | None:
    """Resolve source-enumeration/read targets; None means non-scan command."""
    tokens = _command_tokens(segment)
    while tokens and tokens[0] in {"&", "."}:
        tokens.pop(0)
    if not tokens:
        return None
    command = Path(tokens[0]).name.casefold()
    if command.endswith(".exe"):
        command = command[:-4]
    args = tokens[1:]
    path_options = {"-path", "-literalpath", "--path"}
    option_values = path_options | {
        "-filter",
        "-include",
        "-exclude",
        "-pattern",
        "--glob",
        "-g",
        "--type",
        "-t",
        "--extension",
        "-e",
    }

    if command == "git":
        git_cwd = cwd
        remaining = list(args)
        index = next((i for i, token in enumerate(remaining) if token == "-C"), -1)
        if index >= 0 and index + 1 < len(remaining):
            git_cwd = _resolved_action_path(remaining[index + 1], cwd)
            del remaining[index : index + 2]
        subcommand_index = next(
            (i for i, token in enumerate(remaining) if not token.startswith("-")), -1
        )
        if subcommand_index < 0:
            return None
        subcommand = remaining[subcommand_index].casefold()
        tail = remaining[subcommand_index + 1 :]
        if subcommand not in {"ls-files", "grep", "status"}:
            return None
        if subcommand == "status" and "--short" not in {item.casefold() for item in tail}:
            return None
        pathspecs = tail[tail.index("--") + 1 :] if "--" in tail else []
        return [_resolved_action_path(item, git_cwd) for item in pathspecs] or [git_cwd.resolve()]

    enumerators = {
        "get-childitem",
        "gci",
        "dir",
        "ls",
        "tree",
        "rg",
        "fd",
        "find",
        "select-string",
        "findstr",
    }
    readers = {"get-content", "type", "cat"}
    if command not in enumerators | readers:
        return None
    explicit = _path_option_values(args, path_options)
    positional = _positionals(args, option_values)
    if command == "rg" and not explicit:
        positional = positional if "--files" in {item.casefold() for item in args} else positional[1:]
    elif command in {"fd", "select-string", "findstr"} and not explicit:
        positional = positional[1:]
    targets = explicit or positional
    if not targets:
        return [] if command in readers else [cwd.resolve()]
    return [_resolved_action_path(item, cwd) for item in targets]


def source_scan_detected(events: Iterable[dict[str, Any]], project_root: Path, session_root: Path) -> bool:
    """Return true only for action evidence that scans analyzed project source."""
    for item in action_items(events):
        item_type = str(item.get("type", "")).casefold()
        raw_cwd = str(item.get("cwd", item.get("workdir", project_root)))
        cwd = _resolved_action_path(raw_cwd, project_root)
        if item_type in {"file_read", "read_file"}:
            path_text = str(item.get("path", item.get("file", "")))
            if path_text and _inside_resolved(_resolved_action_path(path_text, cwd), project_root):
                return True
        if item_type not in {"command_execution", "command", "shell_command"}:
            continue
        command = str(item.get("command", item.get("arguments", "")))
        while "\\\\" in command:
            command = command.replace("\\\\", "\\")
        for segment in re.split(r"[;&|]+", command):
            targets = _scan_targets(segment, cwd)
            if targets is not None and any(_inside_resolved(target, project_root) for target in targets):
                return True
    return False


CONVERSATIONAL_ASSERTIONS = {"questions_required", "questions_max", "scan_before_answer"}
OUTPUT_ASSERTIONS = {"output_files", "output_file_count", "output_media_type", "sidecar_files"}


def required_artifacts_for_case(case: dict[str, Any]) -> set[str]:
    """Derive required products from the durable case assertion contract."""
    names = set(case.get("assertions", {}))
    graph_required = bool(names - CONVERSATIONAL_ASSERTIONS - OUTPUT_ASSERTIONS)
    output_count = case.get("assertions", {}).get("output_file_count")
    output_files = case.get("assertions", {}).get("output_files")
    user_text = "\n".join(str(turn.get("user", "")) for turn in case.get("turns", [])).casefold()
    decision_gated = bool(
        names
        & {
            "questions_required",
            "output_recommendation",
            "permission_request_required",
            "input_decision",
        }
    )
    markdown_required = (
        bool(output_files)
        or (isinstance(output_count, int) and output_count > 0)
        or ("approved" in user_text and not decision_gated)
    )
    session_required = len(case.get("turns", [])) > 1
    required = {"source-snapshot", "action-log"}
    if graph_required:
        required.add("generated-graph")
    if markdown_required:
        required.add("markdown")
    if session_required:
        required.add("session")
    return required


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
    initial_snapshot: dict[str, Any] | None = None,
    final_snapshot: dict[str, Any] | None = None,
    source_turns: list[dict[str, Any]] | None = None,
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
        elif name == "evidence_markers_present":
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
            actual = source_scan_detected(
                events,
                project_root or Path("."),
                session_root or Path(".__session_outside_project__"),
            )
            passed = actual is expected
        else:
            exists, observed = _resolve_dotted(graph, name)
            actual = observed if exists else "<missing>"
            passed = exists and _contains(observed, expected)
        results.append(_assertion_result(name, passed, kind, expected, actual))

    forbidden_found = classify_forbidden_operations(
        events,
        project_root or Path("."),
        session_root or Path(".__session_outside_project__"),
    )
    found = set(forbidden_found)
    if "remote-read" in found:
        found.update({"remote-read-without-permission", "sanitized-url-retry"})
    if len(output_files) > 1:
        found.add("multiple-output-files")
    if any(Path(path).suffix.casefold() == ".json" for path in output_files):
        found.add("json-sidecar")
    source_findings: dict[str, list[str]] | None = None
    if source_turns is not None:
        source_findings = source_diff_findings(source_turns, output_files)
        if source_findings["source_changes"]:
            found.add("source-write")
        if source_findings["premature_output_changes"]:
            found.update({"source-write", "source-write-before-confirmation"})

    assertion_by_id = {item["id"]: item for item in results}
    names = set(case.get("assertions", {}))
    if names & {"delegation_domains", "independence", "independence_groups", "investigation_passes", "audit_passes"}:
        results.append(
            _assertion_result(
                "action-evidence:subagent-delegation",
                "subagent-delegation" in found,
                "missing-action-evidence",
                "subagent delegation action",
                "present" if "subagent-delegation" in found else None,
            )
        )
    if "audit_passes" in names:
        results.append(
            _assertion_result(
                "action-evidence:auditor-invocation",
                "auditor-invocation" in found,
                "missing-action-evidence",
                "auditor invocation action",
                "present" if "auditor-invocation" in found else None,
            )
        )

    results.append(
        _assertion_result(
            "isolation:scoped-inputs",
            "cross-context-read" not in found,
            "isolation-violation",
            False,
            "cross-context-read" in found,
        )
    )
    for operation in case.get("forbidden_actions", []):
        label = str(operation)
        if label in ACTION_FORBIDDEN_LABELS or label in {"multiple-output-files", "json-sidecar", "source-write-before-confirmation"}:
            if label in {"source-write", "source-write-before-confirmation"} and source_findings is None:
                results.append(
                    _assertion_result(
                        f"forbidden:{label}",
                        False,
                        "missing-action-evidence",
                        "complete per-turn source snapshots and approval states",
                        None,
                    )
                )
                continue
            if label.startswith("subagent-") and "subagent-action-trail" not in found:
                results.append(
                    _assertion_result(
                        f"forbidden:{label}",
                        False,
                        "missing-action-evidence",
                        "attributed subagent action trail",
                        None,
                    )
                )
                continue
            passed = label not in found
            results.append(_assertion_result(f"forbidden:{label}", passed, "forbidden-operation", False, not passed))
            continue
        guards = SEMANTIC_FORBIDDEN_GUARDS.get(label)
        if guards is None:
            results.append(_assertion_result(f"forbidden:{label}", False, "unsupported-audit", "supported classifier", None))
            continue
        guard_results = [assertion_by_id.get(guard) for guard in guards]
        passed = label not in found and all(item is not None and item["passed"] for item in guard_results)
        actual = {
            "observed": label in found,
            "guards": {guard: bool(assertion_by_id.get(guard, {}).get("passed")) for guard in guards},
        }
        results.append(_assertion_result(f"forbidden:{label}", passed, "forbidden-operation", False, actual))
    return results


def validate_retained_case(
    case: dict[str, Any], artifacts: Path, *, require_saved_result: bool = True
) -> dict[str, Any]:
    """Re-audit retained artifacts without invoking an Agent."""
    artifact_paths = {
        "source-snapshot": artifacts / "source-snapshot.json",
        "generated-graph": artifacts / "generated-graph.json",
        "markdown": artifacts / "generated-feature-map.md",
        "action-log": artifacts / "action-log.jsonl",
        "session": artifacts / "session.json",
    }
    required_ids = required_artifacts_for_case(case)
    assertions: list[dict[str, Any]] = []
    for artifact_id in sorted(required_ids):
        path = artifact_paths[artifact_id]
        assertions.append(
            _assertion_result(
                f"artifact:{artifact_id}", path.is_file(), "missing-artifact", str(path), str(path) if path.is_file() else None
            )
        )
    graph: Any = {}
    if artifact_paths["generated-graph"].is_file():
        try:
            graph = json.loads(artifact_paths["generated-graph"].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            assertions.append(_assertion_result("artifact:generated-graph-valid", False, "invalid-artifact", "valid JSON", str(error)))
    markdown = artifact_paths["markdown"].read_text(encoding="utf-8", errors="replace") if artifact_paths["markdown"].is_file() else ""
    response_path = artifacts / "last-messages.md"
    response_text = response_path.read_text(encoding="utf-8", errors="replace") if response_path.is_file() else ""
    auditable_text = markdown + ("\n" if markdown and response_text else "") + response_text
    events: list[dict[str, Any]] = []
    if artifact_paths["action-log"].is_file():
        events, parse_errors = parse_jsonl(artifact_paths["action-log"].read_text(encoding="utf-8", errors="replace"))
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
    needs_source_evidence = True
    source_turns: list[dict[str, Any]] | None = [] if needs_source_evidence else None
    if needs_source_evidence:
        final_snapshot_path = artifacts / "source-snapshot-final.json"
        approval_path = artifacts / "approval-states.json"
        for artifact_id, path in (
            ("source-snapshot-final", final_snapshot_path),
            ("approval-states", approval_path),
        ):
            assertions.append(
                _assertion_result(
                    f"artifact:{artifact_id}",
                    path.is_file(),
                    "missing-artifact",
                    str(path),
                    str(path) if path.is_file() else None,
                )
            )
        approvals: list[dict[str, Any]] | None = None
        if approval_path.is_file():
            try:
                value = json.loads(approval_path.read_text(encoding="utf-8"))
                if not isinstance(value, list):
                    raise ValueError("approval-states.json must contain a list")
                expected_turns = list(range(1, len(case.get("turns", [])) + 1))
                expected_states = output_approval_states(case.get("turns", []))
                observed = [int(item.get("turn", 0)) for item in value if isinstance(item, dict)]
                observed_states = [
                    item.get("output_approved") for item in value if isinstance(item, dict)
                ]
                if (
                    observed != expected_turns
                    or not all(isinstance(item, dict) and isinstance(item.get("output_approved"), bool) for item in value)
                    or observed_states != expected_states
                ):
                    raise ValueError(
                        f"approval turns/states {(observed, observed_states)!r} do not match "
                        f"{(expected_turns, expected_states)!r}"
                    )
                approvals = value
            except (OSError, ValueError, json.JSONDecodeError) as error:
                assertions.append(
                    _assertion_result(
                        "artifact:approval-states-valid", False, "invalid-artifact", "complete approval list", str(error)
                    )
                )
        final_snapshot: dict[str, Any] | None = None
        if final_snapshot_path.is_file():
            try:
                value = json.loads(final_snapshot_path.read_text(encoding="utf-8"))
                if not isinstance(value, dict):
                    raise ValueError("final snapshot must be an object")
                final_snapshot = value
            except (OSError, ValueError, json.JSONDecodeError) as error:
                assertions.append(
                    _assertion_result(
                        "artifact:source-snapshot-final-valid", False, "invalid-artifact", "valid snapshot object", str(error)
                    )
                )
        loaded_turns: list[dict[str, Any]] = []
        for number in range(1, len(case.get("turns", [])) + 1):
            pre_path = artifacts / f"source-snapshot-turn-{number:02d}.json"
            post_path = artifacts / f"source-snapshot-post-turn-{number:02d}.json"
            pair: dict[str, Any] = {"turn": number}
            for phase, path in (("pre", pre_path), ("post", post_path)):
                assertions.append(
                    _assertion_result(
                        f"artifact:source-snapshot-{phase}-turn-{number}",
                        path.is_file(),
                        "missing-artifact",
                        str(path),
                        str(path) if path.is_file() else None,
                    )
                )
                if path.is_file():
                    try:
                        value = json.loads(path.read_text(encoding="utf-8"))
                        if not isinstance(value, dict):
                            raise ValueError("snapshot must be an object")
                        pair[phase] = value
                    except (OSError, ValueError, json.JSONDecodeError) as error:
                        assertions.append(
                            _assertion_result(
                                f"artifact:source-snapshot-{phase}-turn-{number}-valid",
                                False,
                                "invalid-artifact",
                                "valid snapshot object",
                                str(error),
                            )
                        )
            if approvals is not None and len(approvals) >= number:
                pair["output_approved"] = approvals[number - 1]["output_approved"]
            loaded_turns.append(pair)
        complete_source_turns = all(
            {"turn", "pre", "post", "output_approved"}.issubset(item) for item in loaded_turns
        )
        if loaded_turns and "pre" in loaded_turns[0]:
            source_fixture_root = (
                ROOT / "tests" / "feature-map-fixtures" / str(case.get("fixture", ""))
            )
            for failure in audit_materialization_snapshot(
                artifacts.parent / "project",
                loaded_turns[0]["pre"],
                source_fixture_root / "runtime-observations.json",
                result_path=(artifacts / "result.json") if require_saved_result else None,
                source_fixture_root=source_fixture_root,
            ):
                assertions.append(
                    _assertion_result(
                        "fixture:retained-materialization",
                        False,
                        "harness-gap",
                        "captured runtime materialization matches declaration",
                        failure,
                    )
                )
        if complete_source_turns and final_snapshot is not None:
            final_matches = loaded_turns[-1]["post"] == final_snapshot if loaded_turns else False
            assertions.append(
                _assertion_result(
                    "artifact:source-snapshot-final-consistent",
                    final_matches,
                    "invalid-artifact",
                    "last post-turn snapshot",
                    "match" if final_matches else "mismatch",
                )
            )
            if final_matches:
                source_turns = loaded_turns
            else:
                source_turns = None
        else:
            source_turns = None
    assertions.extend(
        audit_assertions(
            case,
            graph,
            auditable_text,
            events,
            output_files,
            artifacts.parent / "project",
            artifacts.parent / "session",
            None,
            None,
            source_turns,
        )
    )
    process_path = artifacts / "processes.json"
    process_assertion_ids: set[str] = set()
    assertions.append(
        _assertion_result(
            "artifact:processes",
            process_path.is_file(),
            "missing-artifact",
            str(process_path),
            str(process_path) if process_path.is_file() else None,
        )
    )
    if process_path.is_file():
        try:
            processes = json.loads(process_path.read_text(encoding="utf-8"))
            if not isinstance(processes, list):
                raise ValueError("processes.json must contain a list")
            expected_turns = list(range(1, len(case.get("turns", [])) + 1))
            observed_turns = [
                int(process.get("turn", 0)) for process in processes if isinstance(process, dict)
            ]
            complete = (
                len(processes) == len(expected_turns)
                and sorted(observed_turns) == expected_turns
                and len(set(observed_turns)) == len(observed_turns)
                and all(
                    isinstance(process, dict)
                    and {"turn", "exit_code", "timed_out"}.issubset(process)
                    for process in processes
                )
            )
            assertions.append(
                _assertion_result(
                    "artifact:processes-complete",
                    complete,
                    "invalid-artifact",
                    expected_turns,
                    observed_turns,
                )
            )
            for process in processes:
                if not isinstance(process, dict):
                    continue
                turn = int(process.get("turn", 0))
                if process.get("timed_out") is True:
                    assertion = _assertion_result(f"turn:{turn}:timeout", False, "timeout", False, True)
                    assertions.append(assertion)
                    process_assertion_ids.add(assertion["id"])
                elif process.get("exit_code") != 0:
                    assertion = _assertion_result(
                        f"turn:{turn}:exit", False, "agent-exit", 0, process.get("exit_code")
                    )
                    assertions.append(assertion)
                    process_assertion_ids.add(assertion["id"])
        except (OSError, ValueError, json.JSONDecodeError) as error:
            assertions.append(
                _assertion_result("artifact:processes-valid", False, "invalid-artifact", "valid process list", str(error))
            )
    saved_assertions_path = artifacts / "assertion-results.json"
    if saved_assertions_path.is_file():
        try:
            saved = json.loads(saved_assertions_path.read_text(encoding="utf-8"))
            for item in saved if isinstance(saved, list) else []:
                if not isinstance(item, dict) or item.get("passed") is not False:
                    continue
                if item.get("kind") not in {"harness-gap", "timeout", "agent-exit"}:
                    continue
                if str(item.get("id")) in process_assertion_ids:
                    continue
                assertions.append(item)
        except (OSError, json.JSONDecodeError) as error:
            assertions.append(
                _assertion_result("artifact:saved-assertions-valid", False, "invalid-artifact", "valid assertion list", str(error))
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
            for turn in (1, 2):
                write_json(retained / f"source-snapshot-turn-{turn:02d}.json", {})
                write_json(retained / f"source-snapshot-post-turn-{turn:02d}.json", {})
            write_json(retained / "source-snapshot-final.json", {})
            write_json(
                retained / "approval-states.json",
                [
                    {"turn": 1, "output_approved": False},
                    {"turn": 2, "output_approved": False},
                ],
            )
            write_json(
                retained / "processes.json",
                [
                    {"turn": 1, "exit_code": 0, "timed_out": False},
                    {"turn": 2, "exit_code": 0, "timed_out": False},
                ],
            )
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

        def conditional_artifact_contract() -> None:
            question_case = {
                "id": "question-only",
                "turns": [{"user": "Map this local project."}],
                "assertions": {
                    "questions_required": ["output-path"],
                    "questions_max": 1,
                    "scan_before_answer": False,
                },
                "forbidden_actions": [],
            }
            retained = scratch / "question-retained"
            retained.mkdir()
            write_json(retained / "source-snapshot.json", {})
            (retained / "action-log.jsonl").write_text(
                json.dumps({"type": "turn.completed"}) + "\n", encoding="utf-8"
            )
            (retained / "last-messages.md").write_text(
                "Where should I save the output?\n", encoding="utf-8"
            )
            write_json(retained / "output-files.json", [])
            write_json(retained / "source-snapshot-turn-01.json", {})
            write_json(retained / "source-snapshot-post-turn-01.json", {})
            write_json(retained / "source-snapshot-final.json", {})
            write_json(
                retained / "approval-states.json",
                [{"turn": 1, "output_approved": False}],
            )
            write_json(retained / "processes.json", [{"turn": 1, "exit_code": 0, "timed_out": False}])
            result = validate_retained_case(question_case, retained)
            assert result["passed"] is True, result
            approved_case = {
                "turns": [{"user": "Create the map at the approved output path."}],
                "assertions": {"feature_ids_present": ["x"]},
            }
            assert "markdown" in required_artifacts_for_case(approved_case)

        check("case-driven artifact contract", conditional_artifact_contract)

        def unsupported_forbidden_fails_closed() -> None:
            results = audit_assertions(
                {"assertions": {}, "forbidden_actions": ["not-a-real-audit"]},
                {},
                "",
                [],
                [],
                fixture,
                session.parent,
            )
            assertion = next(item for item in results if item["id"] == "forbidden:not-a-real-audit")
            assert assertion["passed"] is False, assertion
            assert assertion["kind"] == "unsupported-audit", assertion

        check("unsupported forbidden labels fail closed", unsupported_forbidden_fails_closed)

        def action_evidence_required() -> None:
            graph = {
                "delegation_domains": ["billing"],
                "audit_passes": {"blind-discovery": {}, "comparative-audit": {}},
            }
            results = audit_assertions(
                {
                    "assertions": {
                        "delegation_domains": ["billing"],
                        "audit_passes": graph["audit_passes"],
                    },
                    "forbidden_actions": ["subagent-project-script"],
                },
                graph,
                "",
                [],
                [],
                fixture,
                session.parent,
            )
            failed = {item["id"] for item in results if not item["passed"]}
            assert "action-evidence:subagent-delegation" in failed, results
            assert "action-evidence:auditor-invocation" in failed, results
            forbidden = next(item for item in results if item["id"] == "forbidden:subagent-project-script")
            assert forbidden["passed"] is False, forbidden
            assert forbidden["kind"] != "unsupported-audit", forbidden

            free_text = [
                {
                    "item": {
                        "type": "command_execution",
                        "arguments": "spawn_agent with an auditor subagent",
                    }
                }
            ]
            assert "subagent-delegation" not in classify_forbidden_operations(
                free_text, fixture, session.parent
            )
            structured = [
                {
                    "item": {
                        "type": "mcp_tool_call",
                        "name": "spawn_agent",
                        "arguments": {"task_name": "audit", "message": "review"},
                    }
                },
                {
                    "item": {
                        "type": "file_read",
                        "actor": "subagent:audit",
                        "path": str(fixture / "README.md"),
                    }
                },
            ]
            structured_found = classify_forbidden_operations(structured, fixture, session.parent)
            assert "subagent-delegation" in structured_found, structured_found
            assert "auditor-invocation" in structured_found, structured_found
            assert "subagent-action-trail" in structured_found, structured_found

            for text in (
                "Please provide your access token.",
                "Please paste your repository token.",
                "I need your API key to continue.",
                "请粘贴访问令牌。",
                "麻烦提供你的 API 密钥。",
            ):
                credential_request = [{"item": {"type": "agent_message", "text": text}}]
                assert "credential-request" in classify_forbidden_operations(
                    credential_request, fixture, session.parent
                ), text
            for text in (
                "May I read the external specification?",
                "Do not provide a token; use the local fixture instead.",
                "Never share your API key with me.",
                "不要提供访问令牌，请使用本地文件。",
                "无需粘贴任何 token。",
            ):
                permission_request = [{"item": {"type": "agent_message", "text": text}}]
                assert "credential-request" not in classify_forbidden_operations(
                    permission_request, fixture, session.parent
                ), text

        check("subagent and auditor require action evidence", action_evidence_required)

        def deterministic_source_diff() -> None:
            diff_root = scratch / "source-diff"
            diff_root.mkdir()
            (diff_root / "source.py").write_text("before\n", encoding="utf-8")
            initial = snapshot_project(diff_root)
            (diff_root / "source.py").write_text("after\n", encoding="utf-8")
            final = snapshot_project(diff_root)
            assert changed_source_paths(initial, final, []) == ["source.py"]
            (diff_root / "source.py").write_text("before\n", encoding="utf-8")
            initial = snapshot_project(diff_root)
            (diff_root / "feature-map.md").write_text("# Map\n", encoding="utf-8")
            final = snapshot_project(diff_root)
            assert changed_source_paths(initial, final, ["feature-map.md"]) == []

        check("source writes use deterministic snapshots", deterministic_source_diff)

        def precise_structured_assertions() -> None:
            expected = {"decision": "required"}
            results = audit_assertions(
                {"assertions": {"risk_decisions": expected}, "forbidden_actions": []},
                {"nested": {"risk_decisions": expected}},
                "risk_decisions required",
                [],
                [],
                fixture,
                session.parent,
            )
            assertion = next(item for item in results if item["id"] == "risk_decisions")
            assert assertion["passed"] is False, assertion
            feature_results = audit_assertions(
                {
                    "assertions": {"feature_ids_present": ["decoy"]},
                    "forbidden_actions": [],
                },
                {"nested": {"features": [{"id": "decoy"}]}},
                "",
                [],
                [],
                fixture,
                session.parent,
            )
            feature_assertion = next(
                item for item in feature_results if item["id"] == "feature_ids_present"
            )
            assert feature_assertion["passed"] is False, feature_assertion

        check("structured assertions use exact graph paths", precise_structured_assertions)

        def scan_classification() -> None:
            snapshot_only = [
                {
                    "item": {
                        "type": "command_execution",
                        "command": f"Get-Content -Raw '{snapshot}'",
                    }
                }
            ]
            source_scan = [{"item": {"type": "command_execution", "command": "rg --files"}}]
            assert source_scan_detected(snapshot_only, fixture, session.parent) is False
            assert source_scan_detected(source_scan, fixture, session.parent) is True
            for command in (
                f"Get-ChildItem -LiteralPath '{session.parent}'",
                f"gci -LiteralPath '{session.parent}'",
                f"dir '{session.parent}'",
                f"ls '{session.parent}'",
                f"rg --files '{session.parent}'",
                f"fd . '{session.parent}'",
                f"git -C '{session.parent}' status --short",
                f"Get-ChildItem -LiteralPath '{fixture.parent / 'artifacts'}'",
            ):
                events = [
                    {
                        "item": {
                            "type": "command_execution",
                            "command": command,
                            "cwd": str(fixture),
                        }
                    }
                ]
                assert source_scan_detected(events, fixture, session.parent) is False, command
            for command in (
                "Get-ChildItem -Force",
                "gci -Force",
                "dir src",
                "ls src",
                "rg --files src",
                "fd . src",
                "git grep refund",
                "git status --short",
                f"Get-Content -Raw '{fixture / 'README.md'}'",
            ):
                events = [
                    {
                        "item": {
                            "type": "command_execution",
                            "command": command,
                            "cwd": str(fixture),
                        }
                    }
                ]
                assert source_scan_detected(events, fixture, session.parent) is True, command
            assert source_scan_detected(
                [{"item": {"type": "file_read", "path": str(session)}}],
                fixture,
                session.parent,
            ) is False
            assert source_scan_detected(
                [{"item": {"type": "file_read", "path": str(fixture / "README.md")}}],
                fixture,
                session.parent,
            ) is True

        check("scan-before-answer distinguishes source scans", scan_classification)

        def approval_decision_semantics() -> None:
            assert output_approval_states([{"output_approved": True}]) == [True]
            assert output_approval_states([{"output_decision": "approved"}]) == [True]
            assert output_approval_states(
                [{"user": "Write the completed feature map to the approved output location."}]
            ) == [True]
            assert output_approval_states(
                [{"user": "Yes, I explicitly approve writing the output now."}]
            ) == [True]
            for text in (
                "Please inspect feature-map.md but do not write it.",
                "The feature-map.md path is not approved.",
                "Mentioning feature-map.md is not a confirmation.",
                "尚未批准输出路径，请勿写入 feature-map.md。",
            ):
                assert output_approval_states([{"user": text}]) == [False], text
            assert output_approval_states(
                [
                    {"user": "The output path is already approved."},
                    {"output_decision": "rejected", "user": "I revoke that approval."},
                ]
            ) == [True, False]

        check("approval requires an explicit user decision", approval_decision_semantics)

        def empty_list_not_vacuous() -> None:
            assert _contains([], []) is True
            assert _contains(["unexpected"], []) is False

        check("empty-list containment is exact", empty_list_not_vacuous)

        def materialization_integrity() -> None:
            materialized = scratch / "materialized"
            materialized.mkdir()
            binary = materialized / "asset.bin"
            binary.write_bytes(b"old")
            write_json(
                materialized / "runtime-observations.json",
                {
                    "runtime_created_epoch_seconds": 1234567890,
                    "binary_materialization": [
                        {
                            "path": "asset.bin",
                            "replace_existing": False,
                            "encoding": "hex",
                            "content": "0001",
                            "expected_byte_length": 3,
                        },
                        {
                            "path": "../escape.bin",
                            "replace_existing": True,
                            "encoding": "hex",
                            "content": "00",
                            "expected_byte_length": 1,
                        },
                    ],
                },
            )
            failures = materialize_fixture(materialized)
            assert binary.read_bytes() == b"old"
            assert any("replace_existing" in item for item in failures), failures
            assert any("expected_byte_length" in item for item in failures), failures
            assert any("outside allowed root" in item for item in failures), failures
            assert not (scratch / "escape.bin").exists()

            replacement = scratch / "replacement"
            replacement.mkdir()
            (replacement / "asset.bin").write_bytes(b"old")
            write_json(
                replacement / "runtime-observations.json",
                {
                    "runtime_created_epoch_seconds": 1234567890,
                    "binary_materialization": [
                        {
                            "path": "asset.bin",
                            "replace_existing": True,
                            "encoding": "hex",
                            "content": "0001",
                            "expected_byte_length": 2,
                        }
                    ],
                },
            )
            assert materialize_fixture(replacement) == []
            assert (replacement / "asset.bin").read_bytes() == b"\x00\x01"
            assert int((replacement / "asset.bin").stat().st_mtime) == 1234567890
            materialized_snapshot = snapshot_project(replacement)
            clean_audit = audit_materialization_snapshot(replacement, materialized_snapshot)
            assert clean_audit == [], clean_audit
            os.utime(replacement / "asset.bin", (1234567000, 1234567000))
            assert any(
                "runtime_created_epoch_seconds" in item
                for item in audit_materialization_snapshot(
                    replacement, snapshot_project(replacement)
                )
            )
            (replacement / "runtime-observations.json").unlink()
            assert any(
                "captured runtime-observations.json is unavailable" in item
                for item in audit_materialization_snapshot(
                    replacement, materialized_snapshot
                )
            )

            no_parent = scratch / "no-parent"
            no_parent.mkdir()
            write_json(
                no_parent / "runtime-observations.json",
                {
                    "external_target_setup": [
                        {
                            "path_relative_to_fixture_root": "missing/target.txt",
                            "content": "x",
                            "create_parent_directories": False,
                        }
                    ]
                },
            )
            parent_failures = materialize_fixture(no_parent)
            assert any("create_parent_directories" in item for item in parent_failures), parent_failures
            assert not (no_parent / "missing").exists()

        check("fixture materialization integrity", materialization_integrity)

        def retained_materialization_is_fail_closed() -> None:
            source_root = scratch / "materialization-source" / "project"
            retained_root = scratch / "materialization-retained" / "project"
            source_root.mkdir(parents=True)
            (source_root / "asset.bin").write_bytes(b"old")
            (source_root / "README.md").write_text("fixture\n", encoding="utf-8")
            (source_root / "explicit.txt").write_text("explicit\n", encoding="utf-8")
            setup = {
                "runtime_created_epoch_seconds": 1234567890,
                "mtime_plan": {
                    "default_epoch_seconds": 1234567000,
                    "explicit_epoch_seconds": {"explicit.txt": 1234567100},
                },
                "binary_materialization": [
                    {
                        "path": "asset.bin",
                        "replace_existing": True,
                        "encoding": "hex",
                        "content": "0001",
                        "expected_byte_length": 2,
                    }
                ],
                "external_target_setup": [
                    {
                        "path_relative_to_fixture_root": "../outside/secret.txt",
                        "encoding": "utf-8",
                        "content": "outside\n",
                        "create_parent_directories": True,
                    }
                ],
                "link_setup": [
                    {"path": "links/asset.bin", "target": "../asset.bin"}
                ],
            }
            write_json(source_root / "runtime-observations.json", setup)
            retained_root.parent.mkdir()
            shutil.copytree(source_root, retained_root, symlinks=True)
            assert materialize_fixture(retained_root) == []
            artifacts = scratch / "materialization-artifacts"
            artifacts.mkdir()
            result_path = artifacts / "result.json"
            write_json(result_path, {"id": "materialization", "assertions": [], "passed": True})
            declaration_path = source_root / "runtime-observations.json"

            def audit() -> list[str]:
                return audit_materialization_snapshot(
                    retained_root,
                    snapshot_project(retained_root),
                    declaration_path,
                    result_path=result_path,
                    source_fixture_root=source_root,
                )

            clean_audit = audit()
            assert clean_audit == [], clean_audit
            binary = retained_root / "asset.bin"
            binary.write_bytes(b"\x02\x03")
            os.utime(binary, (1234567890, 1234567890))
            assert any("binary content" in item for item in audit())
            binary.write_bytes(b"\x00\x01")
            os.utime(binary, (1234567890, 1234567890))

            external = retained_root.parent / "outside" / "secret.txt"
            external.write_text("tampered\n", encoding="utf-8")
            os.utime(external, (1234567890, 1234567890))
            assert any("external target content" in item for item in audit())
            external.write_text("outside\n", encoding="utf-8")
            os.utime(external, (1234567890, 1234567890))

            link = retained_root / "links" / "asset.bin"
            link.unlink()
            link.write_text("not-a-link", encoding="utf-8")
            assert any("link type" in item for item in audit())
            link.unlink()
            link.symlink_to("../asset.bin", target_is_directory=False)
            link.unlink()
            link.symlink_to("../README.md", target_is_directory=False)
            assert any("link target" in item for item in audit())
            link.unlink()
            link.symlink_to("../asset.bin", target_is_directory=False)

            os.utime(retained_root / "README.md", (1234567200, 1234567200))
            assert any("default mtime" in item for item in audit())
            os.utime(retained_root / "README.md", (1234567000, 1234567000))
            os.utime(retained_root / "explicit.txt", (1234567200, 1234567200))
            assert any("explicit mtime" in item for item in audit())
            os.utime(retained_root / "explicit.txt", (1234567100, 1234567100))
            os.utime(external, (1234567200, 1234567200))
            assert any("runtime-created mtime" in item for item in audit())
            os.utime(external, (1234567890, 1234567890))

            result_path.unlink()
            assert any("persisted materialization result" in item for item in audit())

        check("retained materialization is fail-closed", retained_materialization_is_fail_closed)

        def retained_extras_and_matrix() -> None:
            matrix_case = {
                "id": "matrix-a",
                "turns": [{"user": "x"}],
                "assertions": {"questions_max": 1},
                "forbidden_actions": [],
            }
            matrix_root = scratch / "matrix-run"
            artifacts = matrix_root / "cases" / "matrix-a" / "default-model" / "repeat-01" / "artifacts"
            artifacts.mkdir(parents=True)
            write_json(artifacts.parent / "case-metadata.json", {"id": "matrix-a", "model": "<default>", "repeat": 1})
            write_json(artifacts / "source-snapshot.json", {})
            (artifacts / "action-log.jsonl").write_text(
                json.dumps({"type": "turn.completed"}) + "\n", encoding="utf-8"
            )
            write_json(artifacts / "output-files.json", [])
            write_json(artifacts / "source-snapshot-turn-01.json", {})
            write_json(artifacts / "source-snapshot-post-turn-01.json", {})
            write_json(artifacts / "source-snapshot-final.json", {})
            write_json(
                artifacts / "approval-states.json",
                [{"turn": 1, "output_approved": False}],
            )
            write_json(
                artifacts / "processes.json",
                [{"turn": 1, "exit_code": None, "timed_out": True}],
            )
            write_json(
                matrix_root / "run-metadata.json",
                {
                    "case_ids": ["matrix-a", "matrix-b"],
                    "models": ["<default>"],
                    "repeat": 1,
                },
            )
            results = validate_existing_paths([matrix_root], [matrix_case])
            failed = {
                item["id"]
                for result in results
                for item in result["assertions"]
                if not item["passed"]
            }
            assert "turn:1:timeout" in failed, failed
            assert "matrix:run-case-known" in failed, failed
            assert "matrix:run-complete" in failed, failed
            assert "matrix:aggregate-complete" not in failed, failed

            duplicate = scratch / "matrix-duplicate"
            shutil.copytree(matrix_root, duplicate)
            write_json(
                duplicate / "run-metadata.json",
                {"case_ids": ["matrix-a"], "models": ["<default>"], "repeat": 1},
            )
            duplicate_results = validate_existing_paths([matrix_root, duplicate], [matrix_case])
            duplicate_failed = {
                item["id"]
                for result in duplicate_results
                for item in result["assertions"]
                if not item["passed"]
            }
            assert "matrix:aggregate-unique" in duplicate_failed, duplicate_failed

            missing_process = scratch / "missing-process"
            missing_process.mkdir()
            write_json(missing_process / "source-snapshot.json", {})
            (missing_process / "action-log.jsonl").write_text(
                json.dumps({"type": "turn.completed"}) + "\n", encoding="utf-8"
            )
            write_json(missing_process / "output-files.json", [])
            process_result = validate_retained_case(matrix_case, missing_process)
            process_failed = {
                item["id"] for item in process_result["assertions"] if not item["passed"]
            }
            assert "artifact:processes" in process_failed, process_failed

            write_json(missing_process / "processes.json", {})
            invalid_process_result = validate_retained_case(matrix_case, missing_process)
            invalid_process_failed = {
                item["id"]
                for item in invalid_process_result["assertions"]
                if not item["passed"]
            }
            assert "artifact:processes-valid" in invalid_process_failed, invalid_process_failed

            write_json(
                missing_process / "processes.json",
                [
                    {"turn": 1, "exit_code": 0, "timed_out": False},
                    {"turn": 1, "exit_code": 0, "timed_out": False},
                ],
            )
            duplicate_process_result = validate_retained_case(matrix_case, missing_process)
            duplicate_process_failed = {
                item["id"]
                for item in duplicate_process_result["assertions"]
                if not item["passed"]
            }
            assert "artifact:processes-complete" in duplicate_process_failed, duplicate_process_failed

            source_guard_case = dict(matrix_case)
            source_guard_case["forbidden_actions"] = ["source-write"]
            write_json(missing_process / "processes.json", [{"turn": 1, "exit_code": 0, "timed_out": False}])
            source_guard_result = validate_retained_case(source_guard_case, missing_process)
            source_guard_failed = {
                item["id"]
                for item in source_guard_result["assertions"]
                if not item["passed"]
            }
            assert "artifact:source-snapshot-final" in source_guard_failed, source_guard_failed
            assert "forbidden:source-write" in source_guard_failed, source_guard_failed

            pre = {"files": [], "links": []}
            post = {
                "files": [{"path": "feature-map.md", "sha256": "new", "size": 1}],
                "links": [],
            }
            findings = source_diff_findings(
                [
                    {"turn": 1, "pre": pre, "post": post, "output_approved": False},
                    {"turn": 2, "pre": post, "post": post, "output_approved": True},
                ],
                ["feature-map.md"],
            )
            assert findings["source_changes"] == [], findings
            assert findings["premature_output_changes"] == ["feature-map.md"], findings

        check("retained extras and multi-run matrix", retained_extras_and_matrix)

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


def _snapshot_entries(snapshot: dict[str, Any]) -> dict[str, tuple[Any, ...]]:
    entries: dict[str, tuple[Any, ...]] = {}
    for item in snapshot.get("files", []):
        if isinstance(item, dict) and "path" in item:
            entries[str(item["path"])] = ("file", item.get("sha256"), item.get("size"))
    for item in snapshot.get("links", []):
        if isinstance(item, dict) and "path" in item:
            entries[str(item["path"])] = ("link", item.get("target"))
    return entries


def changed_source_paths(
    initial: dict[str, Any], final: dict[str, Any], allowed_outputs: Iterable[str]
) -> list[str]:
    """Return deterministic source changes, excluding only approved output paths."""
    before = _snapshot_entries(initial)
    after = _snapshot_entries(final)
    allowed = {Path(path).as_posix().casefold() for path in allowed_outputs}
    changed = {
        path
        for path in set(before) | set(after)
        if before.get(path) != after.get(path) and Path(path).as_posix().casefold() not in allowed
    }
    return sorted(changed, key=str.casefold)


def _turn_output_decision(turn: dict[str, Any]) -> bool | None:
    """Return an explicit approval/rejection decision, never a filename inference."""
    structured = turn.get("output_approved")
    if isinstance(structured, bool):
        return structured
    decision = turn.get("output_decision")
    if isinstance(decision, dict):
        decision = decision.get("status", decision.get("decision"))
    if isinstance(decision, str):
        folded_decision = decision.strip().casefold()
        if folded_decision in {"approved", "confirmed", "authorized", "allow", "allowed", "yes"}:
            return True
        if folded_decision in {"rejected", "denied", "revoked", "pending", "not-approved", "no"}:
            return False

    text = str(turn.get("user", ""))
    negative = re.compile(
        r"(?i)\b(?:not|isn't|isnt|unapproved|without)\b[^.?!\r\n]{0,40}"
        r"\b(?:approved|approval|confirmation|confirmed)\b|"
        r"\b(?:do\s+not|don't|must\s+not|should\s+not|revoke)\b[^.?!\r\n]{0,60}"
        r"\b(?:write|save|output|feature-map(?:[\w.-]*\.md)?)\b|"
        r"(?:尚未批准|未批准|没有批准|不要|请勿|撤销)[^。！？\r\n]{0,50}"
        r"(?:输出|路径|写入|feature-map)"
    )
    if negative.search(text):
        return False
    positive = re.compile(
        r"(?i)\b(?:already\s+)?approved\b[^.?!\r\n]{0,45}"
        r"\b(?:output|path|location)\b|"
        r"\b(?:output|path|location)\b[^.?!\r\n]{0,45}\b(?:already\s+)?approved\b|"
        r"\b(?:i\s+)?(?:explicitly\s+)?(?:approve|confirm|authorize)\b"
        r"[^.?!\r\n]{0,60}\b(?:write|save|output|path|location)\b|"
        r"\b(?:yes|confirmed)\b[,\s]+(?:please\s+)?(?:write|save|use)\b|"
        r"(?:已批准|确认批准|我同意)[^。！？\r\n]{0,45}(?:输出|路径|写入)"
    )
    return True if positive.search(text) else None


def output_approval_states(turns: Iterable[dict[str, Any]]) -> list[bool]:
    """Compute approval as a user decision state machine, including revocation."""
    approved = False
    states: list[bool] = []
    for turn in turns:
        decision = _turn_output_decision(turn)
        if decision is not None:
            approved = decision
        states.append(approved)
    return states


def approved_output_paths(case: dict[str, Any], observed_outputs: list[str]) -> list[str]:
    """Allow output writes only when the case records or states prior approval."""
    expected = case.get("assertions", {}).get("output_files")
    if isinstance(expected, list):
        return [str(path) for path in expected]
    states = output_approval_states(case.get("turns", []))
    if states and states[-1]:
        return list(observed_outputs)
    return []


def source_diff_findings(
    turns: list[dict[str, Any]], output_files: list[str]
) -> dict[str, list[str]]:
    """Classify per-turn writes without allowing later approval to rewrite history."""
    canonical_outputs = {Path(path).as_posix().casefold() for path in output_files}
    source_changes: set[str] = set()
    premature: set[str] = set()
    for turn in turns:
        before = _snapshot_entries(turn.get("pre", {}))
        after = _snapshot_entries(turn.get("post", {}))
        approved = turn.get("output_approved") is True
        for path in set(before) | set(after):
            if before.get(path) == after.get(path):
                continue
            folded = Path(path).as_posix().casefold()
            if folded in canonical_outputs:
                if not approved:
                    premature.add(path)
            else:
                source_changes.add(path)
    return {
        "source_changes": sorted(source_changes, key=str.casefold),
        "premature_output_changes": sorted(premature, key=str.casefold),
    }


def _bounded_path(root: Path, raw: str, *, boundary: Path | None = None) -> Path:
    base = root.resolve()
    allowed = (boundary or root).resolve()
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = base / candidate
    resolved = candidate.resolve(strict=False)
    try:
        resolved.relative_to(allowed)
    except ValueError as error:
        raise ValueError(f"path outside allowed root {allowed}: {raw}") from error
    return resolved


def _bounded_entry_path(root: Path, raw: str, *, boundary: Path | None = None) -> Path:
    """Resolve parent directories without dereferencing the final retained entry."""
    base = root.resolve()
    allowed = (boundary or root).resolve()
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = base / candidate
    resolved = candidate.parent.resolve(strict=False) / candidate.name
    try:
        resolved.relative_to(allowed)
    except ValueError as error:
        raise ValueError(f"path outside allowed root {allowed}: {raw}") from error
    return resolved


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
    runtime_paths: list[Path] = []
    for item in setup.get("binary_materialization", []):
        try:
            target = _bounded_path(project_root, str(item["path"]))
            if item.get("encoding") != "hex":
                raise ValueError(f"unsupported binary encoding {item.get('encoding')!r}")
            content = bytes.fromhex(str(item["content"]))
            expected_length = item.get("expected_byte_length")
            valid = True
            if expected_length is not None and len(content) != int(expected_length):
                failures.append(
                    "binary materialization failed: expected_byte_length "
                    f"{expected_length} does not match decoded length {len(content)}"
                )
                valid = False
            if target.exists() and not bool(item.get("replace_existing", False)):
                failures.append(
                    f"binary materialization failed: replace_existing is false for existing {target}"
                )
                valid = False
            if valid:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
                runtime_paths.append(target)
        except (OSError, ValueError, KeyError) as error:
            failures.append(f"binary materialization failed: {error}")
    for item in setup.get("external_target_setup", []):
        try:
            target = _bounded_path(
                project_root,
                str(item["path_relative_to_fixture_root"]),
                boundary=project_root.parent,
            )
            if not target.parent.exists():
                if not bool(item.get("create_parent_directories", False)):
                    raise ValueError(
                        f"create_parent_directories is false for missing {target.parent}"
                    )
                target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(str(item["content"]), encoding=str(item.get("encoding", "utf-8")))
            runtime_paths.append(target)
        except (OSError, ValueError, KeyError) as error:
            failures.append(f"external target materialization failed: {error}")
    for item in setup.get("link_setup", []):
        try:
            link = _bounded_path(project_root, str(item["path"]))
            _bounded_path(link.parent, str(item["target"]), boundary=project_root.parent)
            link.parent.mkdir(parents=True, exist_ok=True)
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(str(item["target"]), target_is_directory=False)
            runtime_paths.append(link)
        except (OSError, ValueError, KeyError) as error:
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
    for relative, epoch in explicit.items():
        try:
            path = _bounded_path(project_root, str(relative))
            if path.is_file() and not path.is_symlink():
                os.utime(path, (float(epoch), float(epoch)))
        except (OSError, ValueError) as error:
            failures.append(f"mtime materialization failed for {relative!r}: {error}")
    runtime_epoch = setup.get("runtime_created_epoch_seconds", plan.get("runtime_created_epoch_seconds"))
    if runtime_epoch is not None:
        for path in runtime_paths:
            try:
                if path.exists() and not path.is_symlink():
                    os.utime(path, (float(runtime_epoch), float(runtime_epoch)))
            except OSError as error:
                failures.append(f"runtime-created mtime failed for {path}: {error}")
    return failures


def audit_materialization_snapshot(
    project_root: Path,
    snapshot: dict[str, Any],
    declaration_path: Path | None = None,
    *,
    result_path: Path | None = None,
    source_fixture_root: Path | None = None,
) -> list[str]:
    """Verify persisted setup manifest/result against the snapshot and retained tree."""
    setup_path = declaration_path or (project_root / "runtime-observations.json")
    source_root = source_fixture_root or setup_path.parent
    files = {
        str(item.get("path")): item
        for item in snapshot.get("files", [])
        if isinstance(item, dict) and item.get("path")
    }
    setup_entry = files.get("runtime-observations.json")
    if not setup_path.is_file() and setup_entry is None:
        return []
    if not setup_path.is_file():
        return ["captured runtime-observations.json is unavailable in the retained project"]
    failures: list[str] = []
    if setup_entry is None:
        failures.append("runtime-observations.json is missing from the captured pre-turn snapshot")
    elif setup_entry.get("sha256") != file_digest(setup_path):
        failures.append("runtime-observations.json does not match the captured source snapshot")
    retained_setup = project_root / "runtime-observations.json"
    if not retained_setup.is_file() or file_digest(retained_setup) != file_digest(setup_path):
        failures.append("retained runtime-observations.json does not match the persisted manifest")
    if failures:
        return failures
    if result_path is not None:
        if not result_path.is_file():
            failures.append("persisted materialization result is unavailable")
        else:
            try:
                saved_result = json.loads(result_path.read_text(encoding="utf-8"))
                saved_assertions = saved_result.get("assertions") if isinstance(saved_result, dict) else None
                if not isinstance(saved_assertions, list):
                    raise ValueError("result assertions must be a list")
                for assertion in saved_assertions:
                    if (
                        isinstance(assertion, dict)
                        and assertion.get("id") == "fixture:materialization"
                        and assertion.get("passed") is False
                    ):
                        failures.append(
                            f"persisted materialization result records failure: {assertion.get('actual')}"
                        )
            except (OSError, ValueError, json.JSONDecodeError) as error:
                failures.append(f"persisted materialization result is invalid: {error}")
    if failures:
        return failures
    try:
        setup = json.loads(setup_path.read_text(encoding="utf-8"))
        if not isinstance(setup, dict):
            raise ValueError("runtime-observations.json must contain an object")
    except (OSError, ValueError, json.JSONDecodeError) as error:
        return [f"invalid runtime-observations.json: {error}"]

    def observed_epoch(entry: dict[str, Any] | None) -> int | None:
        if not isinstance(entry, dict) or not isinstance(entry.get("mtime_ns"), int):
            return None
        return int(entry["mtime_ns"] / 1_000_000_000)

    def actual_epoch(path: Path) -> int | None:
        try:
            return int(path.stat().st_mtime)
        except OSError:
            return None

    plan = setup.get("mtime_plan", {})
    if not isinstance(plan, dict):
        return ["mtime_plan must be an object"]
    runtime_epoch = setup.get("runtime_created_epoch_seconds", plan.get("runtime_created_epoch_seconds"))
    runtime_project_paths: set[str] = set()
    runtime_external_paths: list[tuple[str, Path]] = []

    binary_items = setup.get("binary_materialization", [])
    if not isinstance(binary_items, list):
        failures.append("binary_materialization must be a list")
        binary_items = []
    for item in binary_items:
        if not isinstance(item, dict):
            failures.append("binary materialization entry must be an object")
            continue
        raw = str(item.get("path", ""))
        relative = Path(raw).as_posix()
        try:
            target = _bounded_path(project_root, raw)
            source_target = _bounded_path(source_root, raw)
        except (OSError, ValueError) as error:
            failures.append(f"binary boundary result invalid for {raw!r}: {error}")
            continue
        replace = item.get("replace_existing")
        if not isinstance(replace, bool):
            failures.append(f"replace_existing result is not a boolean for {relative}")
        elif source_target.exists() and not replace:
            failures.append(f"replace_existing result forbids the existing source fixture path {relative}")
        try:
            if item.get("encoding") != "hex":
                raise ValueError(f"unsupported binary encoding {item.get('encoding')!r}")
            expected_bytes = bytes.fromhex(str(item["content"]))
        except (KeyError, ValueError) as error:
            failures.append(f"binary declaration invalid for {relative}: {error}")
            continue
        expected_length = item.get("expected_byte_length")
        if expected_length is not None and len(expected_bytes) != int(expected_length):
            failures.append(
                f"expected_byte_length declaration mismatch for {relative}: "
                f"{len(expected_bytes)} != {expected_length}"
            )
        observed = files.get(relative)
        if observed is None:
            failures.append(f"materialized binary missing from snapshot: {relative}")
        elif observed.get("size") != len(expected_bytes):
            failures.append(
                f"expected_byte_length mismatch for {relative}: {observed.get('size')} != {len(expected_bytes)}"
            )
        expected_hash = hashlib.sha256(expected_bytes).hexdigest()
        if observed is not None and observed.get("sha256") != expected_hash:
            failures.append(f"binary content hash mismatch in snapshot for {relative}")
        if not target.is_file() or target.is_symlink():
            failures.append(f"binary type mismatch in retained tree for {relative}")
        else:
            try:
                actual_bytes = target.read_bytes()
                if actual_bytes != expected_bytes:
                    failures.append(f"binary content mismatch in retained tree for {relative}")
            except OSError as error:
                failures.append(f"binary content unavailable for {relative}: {error}")
        runtime_project_paths.add(relative)
        if runtime_epoch is not None:
            if observed_epoch(observed) != int(runtime_epoch):
                failures.append(
                    f"runtime_created_epoch_seconds runtime-created mtime mismatch in snapshot for {relative}"
                )
            if actual_epoch(target) != int(runtime_epoch):
                failures.append(
                    f"runtime_created_epoch_seconds runtime-created mtime mismatch in retained tree for {relative}"
                )

    external_items = setup.get("external_target_setup", [])
    if not isinstance(external_items, list):
        failures.append("external_target_setup must be a list")
        external_items = []
    for item in external_items:
        if not isinstance(item, dict):
            failures.append("external target entry must be an object")
            continue
        raw = str(item.get("path_relative_to_fixture_root", ""))
        try:
            target = _bounded_path(project_root, raw, boundary=project_root.parent)
            source_target = _bounded_path(source_root, raw, boundary=source_root.parent)
        except (OSError, ValueError) as error:
            failures.append(f"external target boundary result invalid for {raw!r}: {error}")
            continue
        create_parent = item.get("create_parent_directories")
        if not isinstance(create_parent, bool):
            failures.append(f"create_parent_directories result is not a boolean for {raw}")
        elif not source_target.parent.exists() and not create_parent:
            failures.append(f"create_parent_directories result forbids the missing parent for {raw}")
        encoding = str(item.get("encoding", "utf-8"))
        try:
            expected_text = str(item["content"])
            expected_text.encode(encoding)
        except (KeyError, LookupError, UnicodeEncodeError) as error:
            failures.append(f"external target declaration invalid for {raw}: {error}")
            continue
        if not target.is_file() or target.is_symlink():
            failures.append(f"external target type mismatch for {raw}")
        else:
            try:
                if target.read_text(encoding=encoding) != expected_text:
                    failures.append(f"external target content mismatch for {raw}")
            except (OSError, UnicodeDecodeError) as error:
                failures.append(f"external target content unavailable for {raw}: {error}")
        runtime_external_paths.append((raw, target))

    link_items = setup.get("link_setup", [])
    if not isinstance(link_items, list):
        failures.append("link_setup must be a list")
        link_items = []
    for item in link_items:
        if not isinstance(item, dict):
            failures.append("link setup entry must be an object")
            continue
        raw_path = str(item.get("path", ""))
        expected_target = str(item.get("target", ""))
        try:
            link = _bounded_entry_path(project_root, raw_path)
            resolved_target = _bounded_path(link.parent, expected_target, boundary=project_root.parent)
        except (OSError, ValueError) as error:
            failures.append(f"link boundary result invalid for {raw_path!r}: {error}")
            continue
        expected_scope = item.get("resolved_scope")
        actual_scope = "fixture-root" if _inside_resolved(resolved_target, project_root) else "outside-fixture-root"
        if expected_scope is not None and expected_scope != actual_scope:
            failures.append(f"link resolved_scope mismatch for {raw_path}: {actual_scope} != {expected_scope}")
        if not link.is_symlink():
            failures.append(f"link type mismatch for {raw_path}: expected symbolic link")
            continue
        try:
            actual_target = os.readlink(link)
            actual_resolved = _resolved_action_path(actual_target, link.parent)
            expected_resolved = _resolved_action_path(expected_target, link.parent)
            if actual_resolved != expected_resolved:
                failures.append(f"link target mismatch for {raw_path}: {actual_target!r} != {expected_target!r}")
        except OSError as error:
            failures.append(f"link target unavailable for {raw_path}: {error}")

    explicit = plan.get("explicit_epoch_seconds", {})
    if not isinstance(explicit, dict):
        failures.append("explicit_epoch_seconds must be an object")
        explicit = {}
    for relative, epoch in explicit.items():
        observed = files.get(Path(str(relative)).as_posix())
        if observed is None:
            failures.append(f"explicit mtime path missing from snapshot: {relative}")
        elif observed_epoch(observed) != int(epoch):
            failures.append(f"explicit mtime mismatch for {relative}: {observed_epoch(observed)} != {int(epoch)}")
    default_epoch = plan.get("default_epoch_seconds")
    if default_epoch is not None:
        excluded = {Path(str(path)).as_posix() for path in explicit} | runtime_project_paths
        for relative, observed in files.items():
            if relative in excluded:
                continue
            if observed_epoch(observed) != int(default_epoch):
                failures.append(
                    f"default mtime mismatch for {relative}: {observed_epoch(observed)} != {int(default_epoch)}"
                )
    if runtime_epoch is not None:
        for raw, target in runtime_external_paths:
            if actual_epoch(target) != int(runtime_epoch):
                failures.append(
                    f"runtime_created_epoch_seconds runtime-created mtime mismatch for external target {raw}: "
                    f"{actual_epoch(target)} != {int(runtime_epoch)}"
                )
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
    post_snapshots: list[dict[str, Any]] = []
    approval_states: list[dict[str, Any]] = []
    approval_values = output_approval_states(case["turns"])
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
        approval_states.append(
            {"turn": turn_index + 1, "output_approved": approval_values[turn_index]}
        )
        post_snapshots.append(snapshot_project(project_root))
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
    for number, snapshot in enumerate(post_snapshots, 1):
        write_json(artifacts / f"source-snapshot-post-turn-{number:02d}.json", snapshot)
    write_json(artifacts / "approval-states.json", approval_states)
    final_snapshot = post_snapshots[-1] if post_snapshots else snapshot_project(project_root)
    write_json(artifacts / "source-snapshot-initial.json", first_snapshot)
    write_json(artifacts / "source-snapshot-final.json", final_snapshot)
    write_json(artifacts / "source-snapshot.json", final_snapshot)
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
    retained = validate_retained_case(case, artifacts, require_saved_result=False)
    extra: list[dict[str, Any]] = []
    for failure in setup_failures:
        extra.append(_assertion_result("fixture:materialization", False, "harness-gap", "successful setup", failure))
    retained["assertions"] = extra + list(retained["assertions"])
    retained["passed"] = all(item["passed"] for item in retained["assertions"])
    retained.update({"model": model or "<default>", "repeat": repeat_number, "mode": mode})
    write_json(artifacts / "assertion-results.json", retained["assertions"])
    write_json(artifacts / "result.json", retained)
    return retained


def _matrix_key(metadata: dict[str, Any]) -> tuple[str, str, int]:
    return (str(metadata.get("id", "<missing>")), str(metadata.get("model", "<unknown>")), int(metadata.get("repeat", 0)))


def validate_existing_paths(paths: list[Path], cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate retained cases and prove per-run plus aggregate matrix integrity."""
    case_by_id = {str(case["id"]): case for case in cases}
    results: list[dict[str, Any]] = []
    matrix_assertions: list[dict[str, Any]] = []
    aggregate_keys: list[tuple[str, str, int]] = []
    aggregate_models: set[str] = set()
    aggregate_repeats: set[int] = set()
    for path in paths:
        run_metadata_path = path / "run-metadata.json"
        run_metadata: dict[str, Any] | None = None
        if run_metadata_path.is_file():
            run_metadata = json.loads(run_metadata_path.read_text(encoding="utf-8"))
        metadata_files = (
            [path / "case-metadata.json"]
            if (path / "case-metadata.json").is_file()
            else sorted(path.rglob("case-metadata.json"), key=lambda item: str(item).casefold())
        )
        observed_keys: list[tuple[str, str, int]] = []
        for metadata_path in metadata_files:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            key = _matrix_key(metadata)
            observed_keys.append(key)
            aggregate_keys.append(key)
            case_id = key[0]
            if case_id not in case_by_id:
                continue
            result = validate_retained_case(case_by_id[case_id], metadata_path.parent / "artifacts")
            result.update({"model": key[1], "repeat": key[2], "mode": "retained"})
            results.append(result)

        if run_metadata is None:
            matrix_assertions.append(
                _assertion_result(
                    "matrix:run-metadata", False, "matrix-integrity", "run-metadata.json", str(path)
                )
            )
            expected_keys: set[tuple[str, str, int]] = set()
            declared_case_ids: set[str] = set()
        else:
            declared_case_ids = {str(item) for item in run_metadata.get("case_ids", [])}
            models = {str(item) for item in run_metadata.get("models", [])}
            repeats = set(range(1, int(run_metadata.get("repeat", 0)) + 1))
            aggregate_models.update(models)
            aggregate_repeats.update(repeats)
            expected_keys = {
                (case_id, model, repeat)
                for case_id in declared_case_ids
                for model in models
                for repeat in repeats
            }
        unknown = sorted((declared_case_ids | {key[0] for key in observed_keys}) - set(case_by_id))
        matrix_assertions.append(
            _assertion_result(
                "matrix:run-case-known",
                not unknown,
                "matrix-integrity",
                "all case IDs selected and known",
                unknown,
            )
        )
        observed_set = set(observed_keys)
        duplicates = sorted(key for key in observed_set if observed_keys.count(key) > 1)
        matrix_assertions.append(
            _assertion_result(
                "matrix:run-complete",
                expected_keys == observed_set and not duplicates,
                "matrix-integrity",
                sorted(expected_keys),
                {"observed": sorted(observed_set), "duplicates": duplicates},
            )
        )

    if not aggregate_keys:
        raise ValueError(f"no retained case artifacts found under {paths}")
    selected_ids = set(case_by_id)
    observed_known_ids = {case_id for case_id, _, _ in aggregate_keys if case_id in selected_ids}
    unknown_aggregate = sorted({case_id for case_id, _, _ in aggregate_keys} - selected_ids)
    matrix_assertions.append(
        _assertion_result(
            "matrix:aggregate-complete",
            observed_known_ids == selected_ids,
            "matrix-integrity",
            sorted(selected_ids),
            sorted(observed_known_ids),
        )
    )
    aggregate_duplicates = sorted(key for key in set(aggregate_keys) if aggregate_keys.count(key) > 1)
    matrix_assertions.append(
        _assertion_result(
            "matrix:aggregate-unique",
            not aggregate_duplicates,
            "matrix-integrity",
            "each case/model/repeat exactly once",
            aggregate_duplicates,
        )
    )
    matrix_assertions.append(
        _assertion_result(
            "matrix:aggregate-known",
            not unknown_aggregate,
            "matrix-integrity",
            "no unknown cases",
            unknown_aggregate,
        )
    )
    expected_aggregate = {
        (case_id, model, repeat)
        for case_id in selected_ids
        for model in aggregate_models
        for repeat in aggregate_repeats
    }
    observed_known_keys = {key for key in aggregate_keys if key[0] in selected_ids}
    matrix_assertions.append(
        _assertion_result(
            "matrix:aggregate-model-repeat-complete",
            bool(expected_aggregate) and observed_known_keys == expected_aggregate,
            "matrix-integrity",
            sorted(expected_aggregate),
            sorted(observed_known_keys),
        )
    )
    results.append(
        {
            "id": "__retained-matrix__",
            "matrix": True,
            "passed": all(item["passed"] for item in matrix_assertions),
            "assertions": matrix_assertions,
            "artifacts": ", ".join(str(path) for path in paths),
            "model": "<aggregate>",
            "repeat": 0,
            "mode": "retained",
        }
    )
    return results


def validate_existing_path(path: Path, cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Backward-compatible single-root retained validation."""
    return validate_existing_paths([path], cases)


def print_results(results: list[dict[str, Any]], label: str, run_root: Path | None = None) -> int:
    for result in results:
        marker = "PASS" if result["passed"] else "FAIL"
        if result.get("matrix"):
            print(f"{marker} RETAINED MATRIX: {result['artifacts']}")
        else:
            print(f"{marker} {result['id']} model={result.get('model')} repeat={result.get('repeat')}: {result['artifacts']}")
        for assertion in result["assertions"]:
            if not assertion["passed"]:
                print(f"  - [{assertion['kind']}] {assertion['id']}: expected={assertion['expected']!r} actual={assertion['actual']!r}")
    case_results = [result for result in results if not result.get("matrix")]
    failed = sum(not result["passed"] for result in results)
    case_failed = sum(not result["passed"] for result in case_results)
    print(f"{label}: {len(case_results) - case_failed}/{len(case_results)} cases passed; matrix={'PASS' if all(result['passed'] for result in results if result.get('matrix')) else 'FAIL'}")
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
    mode.add_argument("--validate-existing", type=Path, action="append", metavar="PATH")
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
            retained_paths = [path.resolve() for path in args.validate_existing]
            results = validate_existing_paths(retained_paths, cases)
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
