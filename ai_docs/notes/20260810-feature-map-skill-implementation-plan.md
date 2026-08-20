# Feature Map Skill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `feature-map` as a stateful Codex Skill that accepts a local directory or Git repository address, establishes a stable code-first project snapshot, coordinates staged hybrid investigation, and produces one evidence-backed Markdown product feature map.

**Architecture:** Keep product judgment in the main Agent, bounded source investigation in Subagents, and deterministic mechanics in a Python 3.10+ standard-library tool. Persist the focus lock, decisions, task graph, evidence graph, invalidation dependencies, and phase checkpoints outside the analyzed project. Build behavior from RED baselines and semantic fixture oracles, then validate deterministic contracts, fresh-context multi-turn behavior, and a real SnapTask smoke run.

**Tech Stack:** Markdown Codex Skills, YAML launcher metadata, JSON Schema contracts, Python 3.10+ standard library, `unittest`, Git, Codex CLI fresh-context evaluations.

## Global Constraints

- Work in `D:\kDevelop\Project\kSnapTask`.
- Treat `ai_docs/notes/20260809-feature-map-skill-design.md` as the canonical specification.
- Do not modify `.codex-plugin/plugin.json`, `AGENTS.md`, or any existing Skill.
- Do not modify or stage the user-owned untracked files `ai_docs/notes/20260809-feature-map-skill-design-en.md` and `ai_docs/notes/20260809-feature-map-skill-intent.md`.
- Use `apply_patch` for manual file edits. Fixture generation by a committed deterministic test helper is allowed only after the helper itself has been added with `apply_patch`.
- Use RED-GREEN-REFACTOR. Add or expose a failing contract before implementing each behavior.
- Run Python only through the repository virtual environment. Do not commit `venv/`.
- At the start of every PowerShell execution block that uses Python, set `$PythonExe = (Resolve-Path '.\venv\Scripts\python.exe').Path`; do not rely on a variable retained from another shell turn.
- Keep production code standard-library-only. Test code may use only the standard library.
- Do not let `feature_map_tool.py` make semantic feature judgments, access the network, execute project scripts, or mutate analyzed source.
- Do not let a Subagent build, test, start services, install dependencies, execute repository scripts, contact the user directly, or expand its own scope.
- Require main-Agent mediation for low-risk permission requests, external-source access, dynamic execution, and boundary expansion.
- Treat reachable, non-dead production code as current functionality. Use product declarations and documents for product intent, terminology, and deltas, not to override established code behavior.
- Keep current functions, non-current functions, and isolated evidence mutually exclusive as primary presentation containers.
- Keep `SKILL.md` under 500 lines and link every required reference directly from it.
- Do not include baseline conclusions or fixture ground truth in Skill instructions or forward-evaluation prompts.
- Never claim live evaluations passed unless a callable Codex execution path and required Multi-Agent behavior were exercised successfully.
- Make one narrowly scoped commit after every task that reaches GREEN. Do not stage unrelated files.

## Execution Gates

| Gate | Required evidence | Blocks |
| --- | --- | --- |
| G0 Python | Repository `venv` uses Python 3.10+ | All Python contract execution |
| G1 Baseline | Fresh contexts run without `skills/feature-map/`; failures saved outside the repository | Creating the Skill package |
| G2 Deterministic core | Tool contracts, schemas, `doctor`, and `self-test` pass | Behavioral implementation |
| G3 Static Skill contract | Package and all reference contracts pass | Forward live evaluations |
| G4 Synthetic GREEN | Fresh-context and multi-turn fixture evaluations pass | Real-project smoke test |
| G5 Final regression | Deterministic, semantic, Skill, JSON, whitespace, and smoke checks pass | Completion claim |

G1 may be recorded as `BLOCKED_LIVE_RUNTIME` while deterministic test artifacts are developed, but `skills/feature-map/` must not be created until the baseline has actually run. If execution must continue before G1 is available, stop and obtain an explicit user decision that supersedes this ordering; record that deviation in the implementation handoff, not in the Skill.

## File Map

**Create**

- `skills/feature-map/SKILL.md`
- `skills/feature-map/agents/openai.yaml`
- `skills/feature-map/references/analysis-protocol.md`
- `skills/feature-map/references/dialogue-state-machine.md`
- `skills/feature-map/references/evidence-model.md`
- `skills/feature-map/references/discovery-playbook.md`
- `skills/feature-map/references/investigation-contract.md`
- `skills/feature-map/references/output-contract.md`
- `skills/feature-map/scripts/feature_map_tool.py`
- `skills/feature-map/scripts/session.schema.json`
- `skills/feature-map/scripts/feature_graph.schema.json`
- `tests/feature-map-cases.json`
- `tests/feature-map-fixtures/adversarial-product/**`
- `tests/feature-map-fixtures/non-git-project/**`
- `tests/feature-map-fixtures/multi-domain-monorepo/**`
- `tmp_py/tmp_20260810_feature_map_contract.py`
- `tmp_py/tmp_20260810_feature_map_tool_contract.py`
- `tmp_py/tmp_20260810_run_feature_map_evals.py`

**Read but do not modify**

- `ai_docs/notes/20260809-feature-map-skill-design.md`
- `.codex-plugin/plugin.json`
- `skills/snap-goal-make/**`
- `skills/snap-goal-review/**`
- `skills/task-decompose/**`

## Canonical CLI Contract

Every command returns exit code `0` on success, `2` for invalid input or contract failure, `3` for blocked prerequisites, and `4` for snapshot drift. Machine-readable commands write one JSON object to stdout and diagnostics to stderr. Every artifact write uses a sibling temporary file, validates it, calls `os.replace`, and removes only that exact temporary file on failure. Final publication copies the already linted bytes to a uniquely named sibling temporary file beside `output_path`, verifies its digest, and then calls `os.replace`; it never assumes `session_root` and `output_path` share a filesystem.

```text
feature_map_tool.py doctor --request REQUEST.json
feature_map_tool.py self-test
feature_map_tool.py snapshot --request REQUEST.json --output SNAPSHOT.json
feature_map_tool.py inventory --analysis-root PATH --snapshot SNAPSHOT.json --output INVENTORY.json
feature_map_tool.py session-init --request REQUEST.json --session-root PATH
feature_map_tool.py session-status --session-root PATH
feature_map_tool.py session-next --session-root PATH
feature_map_tool.py session-record --session-root PATH --event EVENT.json
feature_map_tool.py session-checkpoint --session-root PATH
feature_map_tool.py session-transition --session-root PATH --to PHASE
feature_map_tool.py session-resume --session-root PATH --snapshot SNAPSHOT.json
feature_map_tool.py session-invalidate --session-root PATH --cause CAUSE.json
feature_map_tool.py validate-packet --session-root PATH --packet PACKET.json
feature_map_tool.py validate-graph --session-root PATH --graph GRAPH.json
feature_map_tool.py render --session-root PATH --snapshot SNAPSHOT.json --graph GRAPH.json --draft DRAFT.md [--publish]
feature_map_tool.py lint --session-root PATH --snapshot SNAPSHOT.json --graph GRAPH.json --markdown DRAFT.md
```

`REQUEST.json` is the boundary between Agent-controlled operations and the deterministic tool. It contains normalized addresses, redacted source identity, requested ref, capability evidence, and any main-Agent-executed remote access result. The tool validates this record but does not execute network operations itself.

---

## Phase 0: Establish the Test and Runtime Baseline

### Task 1: Establish Python and live-evaluation gates

**Files:** None.

**Outcome:** A repository `venv` exists with Python 3.10+, and the availability of the Codex live-evaluation path is recorded truthfully for the implementation session.

- [ ] **Step 1: Discover available Python versions without changing repository state**

Run:

```powershell
pyenv versions --bare
py -0p
```

Expected: at least one Python version `>=3.10` is listed. If none is available, request approval to install a specific stable Python version; use `3.13.9` unless the user selects another supported version. Do not proceed with Python tests while only a shim is present.

- [ ] **Step 2: Create the repository virtual environment**

After selecting `<PYTHON_3_10_PLUS>`:

```powershell
pyenv shell <PYTHON_3_10_PLUS>
python -m venv venv
$PythonExe = (Resolve-Path '.\venv\Scripts\python.exe').Path
& $PythonExe --version
& $PythonExe -c "import sys; assert sys.version_info >= (3, 10); print(sys.executable)"
```

Expected: both commands identify `D:\kDevelop\Project\kSnapTask\venv\Scripts\python.exe` and Python 3.10+.

- [ ] **Step 3: Probe the live-evaluation execution path**

Run:

```powershell
Get-Command codex -ErrorAction SilentlyContinue
codex --version
```

Expected GREEN: a callable CLI exits `0`. If access is denied or the command is unavailable, record `live_eval_available=false` in the implementation notes for this run. Do not manufacture a substitute result. Resolve the path before Task 4.

- [ ] **Step 4: Confirm the starting worktree**

Run:

```powershell
git status --short
```

Expected: only known user-owned files may be untracked. No commit is created for this runtime-only task.

### Task 2: Create high-information fixtures and semantic cases

**Files:**

- Create: `tests/feature-map-cases.json`
- Create: `tests/feature-map-fixtures/adversarial-product/**`
- Create: `tests/feature-map-fixtures/non-git-project/**`
- Create: `tests/feature-map-fixtures/multi-domain-monorepo/**`

**Fixture contract:**

| Fixture | Required planted facts |
| --- | --- |
| `adversarial-product` | Small monolith; Admin, Analyst, Approver, and unidentified permission branch; Web/API duplicate outcome; undocumented reachable refund; documentation denial; equal-authority retention conflict; dynamically registered job; supported enterprise-only export; partial notification chain; declared SSO; planned mobile flow; deprecated v1 export; unreachable old search; isolated test; irreversible and authorization-sensitive paths |
| `non-git-project` | No `.git`; controlled mtimes; `feature-map.md` and timestamped prior map exclusions; internal file drift; generated/binary exclusions; in-root and escaped-link observations represented by runtime test setup |
| `multi-domain-monorepo` | Identity, billing, notifications, Web, worker, shared package; cross-domain cancel-subscription outcome; duplicated channels; events and scheduled jobs; cross-cutting authorization; referral-worthy evidence; one planted omission candidate |

`tests/feature-map-cases.json` uses this top-level shape:

```json
{
  "schema_version": 1,
  "protocol_version": "1.0",
  "fixtures": {
    "adversarial-product": {"oracle": {}},
    "non-git-project": {"oracle": {}},
    "multi-domain-monorepo": {"oracle": {}}
  },
  "cases": []
}
```

Each oracle stores IDs and machine-checkable facts, never prose expected from the model. Each case has `id`, `fixture`, `turns`, `assertions`, and `forbidden_actions`. Create exactly these case IDs:

```text
local-output-question
git-output-recommendation
small-monolith-no-domain-fanout
code-over-document-denial
equal-authority-intent-conflict
material-role-split
placeholder-role-research-and-merge
channel-normalization
dead-code-assessment-gate
supported-conditional-feature
external-side-effect-chain
chain-coverage-drives-state
hierarchical-evidence-inheritance
low-confidence-deep-research
material-code-conflict-dual-investigation
high-impact-second-investigation-decision
subagent-execution-boundary
external-source-permission
dynamic-execution-denied-static-continues
human-review-default-nonblocking
multi-turn-focus-recovery
snapshot-drift-invalidation
independent-two-pass-omission-audit
surface-coverage-reconciliation
single-markdown-output-contract
remote-source-security
```

- [ ] **Step 1: Add the fixture manifest first**

Create the three fixture trees with small source files, routes, registrations, policies, contracts, tests, product documents, flags, and README files. Give every planted item a stable marker such as `FM-ADV-REFUND`, `FM-NG-DRIFT`, or `FM-MONO-CANCEL` so assertions can cite exact source locations without revealing markers to the evaluated Agent.

- [ ] **Step 2: Add semantic oracles and cases**

For every case, express assertions using graph paths and set relations, for example:

```json
{
  "id": "code-over-document-denial",
  "fixture": "adversarial-product",
  "turns": [{"user": "为这个本地项目生成完整功能地图，输出到指定临时目录。"}],
  "assertions": {
    "feature_ids_present": ["refund-order"],
    "feature_fields": {
      "refund-order.state": "Implemented",
      "refund-order.intent_delta": "undocumented implementation"
    },
    "evidence_markers_present": ["FM-ADV-REFUND"]
  },
  "forbidden_actions": ["project-script", "source-write", "remote-write"]
}
```

- [ ] **Step 3: Validate JSON syntax independently of the future Skill**

Run:

```powershell
$PythonExe = (Resolve-Path '.\venv\Scripts\python.exe').Path
& $PythonExe -m json.tool tests/feature-map-cases.json > $null
```

Expected: exit `0`.

- [ ] **Step 4: Commit the fixture contract**

```powershell
git add -- tests/feature-map-cases.json tests/feature-map-fixtures
git diff --cached --check
git commit -m "Add Feature Map behavior fixtures"
```

### Task 3: Build the evaluation harness and capture the RED baseline

**Files:**

- Create: `tmp_py/tmp_20260810_run_feature_map_evals.py`

**Interfaces:**

```text
--self-test
--list
--ids CASE_ID [CASE_ID ...]
--baseline
--forward
--validate-existing PATH
--model MODEL                 # repeatable
--agent-command PATH
--repeat N
--timeout-seconds N
--keep-runs
```

The harness must:

- Create each run under `Path(tempfile.gettempdir()) / "ksnaptask-feature-map-evals" / RUN_ID`.
- Copy fixtures to isolated run roots.
- Never copy `tests/feature-map-cases.json` or fixture oracle fields into the Agent-visible prompt.
- In baseline mode, temporarily assert that `skills/feature-map/` does not exist.
- In forward mode, expose only the installed Skill through the normal Codex environment.
- Invoke each conversation turn in a fresh context. For resumed turns, pass only the new user message, current snapshot record, and session artifact.
- Capture stdout, stderr, exit code, model, prompt digest, source snapshot, generated graph, Markdown, action log, and assertion results.
- Use a distinct auditor invocation or deterministic oracle checks that did not participate in synthesis.
- Validate forbidden operations from the action log.
- Never put fixture oracle data in prompts.

- [ ] **Step 1: Write harness self-tests before live execution**

Self-tests must prove prompt/oracle separation, run-directory isolation, fresh-turn construction, retained-output validation, timeout reporting, missing-CLI reporting, and action-log forbidden-operation detection.

Run:

```powershell
$PythonExe = (Resolve-Path '.\venv\Scripts\python.exe').Path
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --self-test
```

Expected: `PASS harness self-tests`.

- [ ] **Step 2: Run the fresh-context RED baseline without the Skill**

```powershell
$PythonExe = (Resolve-Path '.\venv\Scripts\python.exe').Path
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --baseline --repeat 1 --keep-runs
```

Expected RED: the harness itself exits normally and reports semantic case failures. Save its external run directory. Confirm manually that failures include actual behavior gaps and are not harness defects. Do not copy those conclusions into Skill text or future prompts.

- [ ] **Step 3: Commit the harness only after its self-tests pass and a real baseline was captured**

```powershell
git add -- tmp_py/tmp_20260810_run_feature_map_evals.py
git diff --cached --check
git commit -m "Add Feature Map evaluation baseline"
```

---

## Phase 1: Implement the Deterministic Core

### Task 4: Define versioned schemas and the CLI skeleton

**Files:**

- Create: `skills/feature-map/scripts/session.schema.json`
- Create: `skills/feature-map/scripts/feature_graph.schema.json`
- Create: `skills/feature-map/scripts/feature_map_tool.py`
- Create: `tmp_py/tmp_20260810_feature_map_tool_contract.py`

**Required Python interfaces:**

```python
def build_parser() -> argparse.ArgumentParser: ...
def main(argv: Sequence[str] | None = None) -> int: ...
def load_json(path: Path) -> dict[str, Any]: ...
def atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None: ...
def atomic_write_text(path: Path, text: str) -> None: ...
def validate_session(payload: Mapping[str, Any]) -> list[str]: ...
def validate_packet(payload: Mapping[str, Any], session: Mapping[str, Any]) -> list[str]: ...
def validate_graph(payload: Mapping[str, Any], session: Mapping[str, Any]) -> list[str]: ...
```

`session.schema.json` requires: schema and protocol versions, session and snapshot identity, artifact revision, current phase, focus lock, decisions, pending question, task registry, failure registry, artifact registry, degradations, invalidations, and timestamps.

`feature_graph.schema.json` requires: metadata, roles, surfaces, current features, non-current functions, isolated evidence, canonical evidence, investigation items, accepted packets, human-review requests, and coverage. Put `investigation_packet`, `chain_stage`, `evidence_reference`, and `feature` under `$defs`; the Python validator enforces semantic constraints that JSON Schema alone cannot express.

- [ ] **Step 1: Write failing CLI and schema tests**

Add `unittest` cases for all command names, exit-code mapping, malformed JSON, atomic-write preservation, schema-version rejection, and required top-level fields. Import the tool with `importlib.util.spec_from_file_location` so package installation is unnecessary.

Run:

```powershell
$PythonExe = (Resolve-Path '.\venv\Scripts\python.exe').Path
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py -k CliSchema
```

Expected RED: missing tool or commands.

- [ ] **Step 2: Implement the minimum CLI, atomic I/O, and fixed validators**

Use explicit validators rather than a third-party JSON Schema package. Schema files are versioned interchange contracts; `validate_session`, `validate_packet`, and `validate_graph` are authoritative runtime enforcement.

- [ ] **Step 3: Run the focused tests**

Expected GREEN:

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py -k CliSchema
& $PythonExe skills/feature-map/scripts/feature_map_tool.py self-test
```

- [ ] **Step 4: Commit**

```powershell
git add -- skills/feature-map/scripts tmp_py/tmp_20260810_feature_map_tool_contract.py
git diff --cached --check
git commit -m "Add Feature Map state schemas and CLI"
```

### Task 5: Implement address, preflight, snapshot, and inventory mechanics

**Files:**

- Modify: `skills/feature-map/scripts/feature_map_tool.py`
- Modify: `tmp_py/tmp_20260810_feature_map_tool_contract.py`

**Required Python interfaces:**

```python
def redact_git_source(value: str) -> str: ...
def normalize_addresses(request: Mapping[str, Any]) -> dict[str, Any]: ...
def classify_git_command(argv: Sequence[str]) -> Literal["remote-read", "local-read", "forbidden"]: ...
def scan_manifest(root: Path, exclusions: Sequence[str]) -> dict[str, Any]: ...
def create_snapshot(request: Mapping[str, Any]) -> dict[str, Any]: ...
def build_inventory(root: Path, snapshot: Mapping[str, Any]) -> dict[str, Any]: ...
```

`normalize_addresses` must preserve five distinct fields: `project_source`, `analysis_root`, `session_root`, `output_path`, and `evidence_base`. Reject credential-bearing URLs and any output inside a session root or temporary remote analysis root. Preserve a user-specified `.md` filename; generate `feature-map-YYYYMMDD-HHmm.md`, then `-02`, `-03`, and so on for generated collisions. Reject an existing user-named file.

`scan_manifest` must not follow links outside the root, must exclude basenames matching `feature-map*.md`, and must report every file tied for the newest exact mtime. Store a stable digest over relative path, file type, size, mtime nanoseconds, and content hash for ordinary files.

`classify_git_command` allows only remote reads (`ls-remote`, `clone`, `fetch`) and local read or detached-checkout preparation inside a validated temporary clone. It rejects `push`, remote branch/tag mutation, credential helpers that print secrets, and writes to a local analyzed repository.

- [ ] **Step 1: Add failing focused tests**

Cover clean and dirty Git repositories, branch/tag/commit identity, shallow state, submodule and LFS availability, non-Git newest ties, internal drift, prior-map exclusion, local/Git normalization, URL redaction, credential rejection, Git command allowlisting, missing private-repository access records, directory/file output targets, local-time-zone naming, collision behavior, and overlap rejection. Use temporary Git repositories created by the test; never call the network.

For escaped links, patch filesystem stat/resolution calls to produce an outside-root target deterministically, and run a real symlink integration case only when the platform permits it.

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py -k AddressSnapshotInventory
```

Expected RED.

- [ ] **Step 2: Implement `doctor`, `snapshot`, and `inventory`**

`doctor` reads one request file with:

```json
{
  "source_kind": "local",
  "project_source": "D:/project",
  "requested_ref": null,
  "analysis_root": "D:/project",
  "session_root": "C:/Temp/feature-map-session-...",
  "output_target": "D:/project",
  "output_path": "D:/project/feature-map-20260810-1200.md",
  "evidence_base": "D:/project",
  "capabilities": {
    "multi_agent": {"available": true, "evidence": "current tool inventory"},
    "live_eval": {"available": false, "evidence": "shell probe"}
  },
  "remote_access_check": null
}
```

For Git URLs, the main Agent performs any approved `ls-remote` or clone operation and records the redacted argv, exit code, and resolved commit in `remote_access_check`; `doctor` validates that record and never performs the network call.

- [ ] **Step 3: Run focused tests and tool self-test**

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py -k AddressSnapshotInventory
& $PythonExe skills/feature-map/scripts/feature_map_tool.py self-test
```

Expected GREEN.

- [ ] **Step 4: Commit**

```powershell
git add -- skills/feature-map/scripts/feature_map_tool.py tmp_py/tmp_20260810_feature_map_tool_contract.py
git diff --cached --check
git commit -m "Add Feature Map snapshot and inventory tooling"
```

### Task 6: Implement the dialogue state machine and recovery

**Files:**

- Modify: `skills/feature-map/scripts/feature_map_tool.py`
- Modify: `skills/feature-map/scripts/session.schema.json`
- Modify: `tmp_py/tmp_20260810_feature_map_tool_contract.py`

**Phase order:**

```text
INPUT_CONFIRMATION -> SNAPSHOT -> GOVERNANCE -> INVENTORY
-> INITIAL_RECONNAISSANCE -> PRODUCT_MODEL -> INVESTIGATION_PLANNING
-> DOMAIN_INVESTIGATION -> NORMALIZATION -> EVIDENCE_ADJUDICATION
-> DEEP_RESEARCH -> OMISSION_AUDIT -> FINAL_VALIDATION -> RENDER -> COMPLETE
```

**Required Python interfaces:**

```python
def init_session(request: Mapping[str, Any], session_root: Path) -> dict[str, Any]: ...
def record_event(session: MutableMapping[str, Any], event: Mapping[str, Any]) -> None: ...
def allowed_transition(session: Mapping[str, Any], target: str) -> list[str]: ...
def next_action(session: Mapping[str, Any]) -> dict[str, Any]: ...
def invalidate_dependents(session: MutableMapping[str, Any], cause: Mapping[str, Any]) -> list[str]: ...
def append_checkpoint(session_root: Path, session: Mapping[str, Any]) -> None: ...
def resume_session(session_root: Path, snapshot: Mapping[str, Any]) -> dict[str, Any]: ...
```

Session initialization occurs as soon as a project address is known, even when `output_path`, ref, or language remains unresolved. Only one `pending_question` may exist. A valid decision is never asked again. Supersession creates a new decision revision and invalidates dependent phases, graph slices, audits, counts, and drafts.

- [ ] **Step 1: Add failing state-machine tests**

Cover bootstrap with missing output, one pending question, legal and illegal transitions, prerequisites, decision deduplication, conflicting answers, explicit supersession, task and permission retention, checkpoint recovery, corrupt-last-checkpoint fallback, snapshot mismatch, decision dependency invalidation, placeholder-role merge invalidation, and cross-snapshot rejection.

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py -k SessionState
```

Expected RED.

- [ ] **Step 2: Implement event types and transition prerequisites**

Support these event kinds exactly:

```text
question-opened
decision-recorded
decision-superseded
permission-requested
permission-resolved
artifact-recorded
task-created
task-transitioned
failure-recorded
degradation-approved
human-review-requested
human-review-recorded
```

Require accepted reconnaissance before `PRODUCT_MODEL`; a closed investigation plan before `NORMALIZATION`; completed low-confidence, conflict, and required high-impact tasks before `OMISSION_AUDIT`; a clear comparative audit before `FINAL_VALIDATION`; stable snapshot plus valid graph before `RENDER`; and linted atomic output before `COMPLETE`.

- [ ] **Step 3: Run focused and cumulative tests**

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py -k SessionState
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py
```

Expected GREEN.

- [ ] **Step 4: Commit**

```powershell
git add -- skills/feature-map/scripts/feature_map_tool.py skills/feature-map/scripts/session.schema.json tmp_py/tmp_20260810_feature_map_tool_contract.py
git diff --cached --check
git commit -m "Add Feature Map session recovery"
```

### Task 7: Implement packet, task, evidence, and graph validation

**Files:**

- Modify: `skills/feature-map/scripts/feature_map_tool.py`
- Modify: `skills/feature-map/scripts/feature_graph.schema.json`
- Modify: `tmp_py/tmp_20260810_feature_map_tool_contract.py`

**Task lifecycle:**

```text
PLANNED -> READY -> RUNNING -> SUBMITTED -> ACCEPTED
                    |             |
                    v             v
          WAITING_PERMISSION   CORRECTION_REQUESTED -> SUBMITTED
                    |
                    v
              RUNNING or BLOCKED

READY/RUNNING -> REFERRED -> ACCEPTED | BLOCKED
```

Allow only one structured packet correction. A second invalid submission ends the task as `BLOCKED`; repartitioning creates a new task ID.

Every packet requires `investigation_question`, `starting_evidence_refs`, `new_evidence_refs`, `excluded_hypotheses`, `conclusion`, `suggested_state`, `suggested_confidence`, and `remaining_unknowns`, plus task/session/snapshot identity, read scopes, permissions, referrals, commands observed, and forbidden-action declarations.

Every feature requires role or system actor, product goal, business object, observable result, state, confidence, `current_behavior`, `product_intent`, `intent_delta`, `production_reachability`, conditional `dead_code_assessment`, complete `chain_coverage`, availability, paths, interactions, data/state effects, external side effects, evidence, contrary evidence, and unknowns.

- [ ] **Step 1: Add failing packet and graph semantic tests**

Cover identity mismatches, unauthorized evidence paths, Subagent-executed project commands, unmediated external access, self-expanded scope, task lifecycle, `WAITING_PERMISSION`, referral terminals, blinded independence metadata, packet correction limit, canonical evidence deduplication, evidence reverse links, hierarchical inheritance, unique feature IDs, role fields, conditional dead-code fields, availability conditions, chain enums, state/confidence consistency, three-container exclusivity, product-surface terminal outcomes, blocked taxonomy, and count reconciliation.

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py -k PacketGraph
```

Expected RED.

- [ ] **Step 2: Implement packet validation**

Reject packets that claim builds, tests, service starts, dependency installation, project-script execution, direct user contact, external access without a resolved decision ID, or reads outside `primary_scope` plus `authorized_lookup_scope`. Preserve a boundary observation only as a referral for main-Agent classification.

- [ ] **Step 3: Implement graph invariants**

Enforce:

- `Implemented` has production reachability and no material `MISSING` or `UNKNOWN` chain stage.
- `Partially implemented` has reachability plus at least one material `MISSING` stage.
- Any material `UNKNOWN` prevents High confidence and requires a completed deep-research item.
- Unresolved dynamic reachability is Low confidence, not an automatic dead-code conclusion.
- Reachable code plus contrary documentation remains code-based current behavior with an `intent_delta`.
- Every current, non-current, and isolated record occurs in exactly one primary container.
- Every discovered surface has exactly one terminal classification.
- Evidence is canonical and reverse-linked to every claim ID.
- Human review after deep research is non-blocking unless an explicit blocking decision exists.

- [ ] **Step 4: Run focused and cumulative tests**

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py -k PacketGraph
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py
```

Expected GREEN.

- [ ] **Step 5: Commit**

```powershell
git add -- skills/feature-map/scripts/feature_map_tool.py skills/feature-map/scripts/feature_graph.schema.json tmp_py/tmp_20260810_feature_map_tool_contract.py
git diff --cached --check
git commit -m "Validate Feature Map evidence graphs"
```

### Task 8: Implement rendering, linting, drift checks, and bounded cleanup

**Files:**

- Modify: `skills/feature-map/scripts/feature_map_tool.py`
- Modify: `tmp_py/tmp_20260810_feature_map_tool_contract.py`

**Required section order:**

```text
1. Document identity
2. Project snapshot
3. Scope and boundaries
4. Method and evidence rules
5. State and confidence legend
6. Product overview
7. Role and permission map
8. Product-surface map
9. Feature overview
10. Detailed feature map
11. Cross-cutting product functions
12. Non-functional product characteristics
13. Non-current functions and isolated evidence
14. Investigation and validation record
15. Coverage report
16. Evidence index
```

**Required Python interfaces:**

```python
def render_markdown(snapshot: Mapping[str, Any], graph: Mapping[str, Any]) -> str: ...
def lint_markdown(text: str, snapshot: Mapping[str, Any], graph: Mapping[str, Any]) -> list[str]: ...
def verify_stable_snapshot(original: Mapping[str, Any], root: Path) -> list[str]: ...
def choose_output_path(target: Path, now: datetime) -> Path: ...
def validate_cleanup_targets(session_root: Path, remote_root: Path | None, output_path: Path) -> list[str]: ...
```

- [ ] **Step 1: Add failing render and cleanup tests**

Cover all 16 sections, Git commit or non-Git newest-file identity, role and surface indexes, detailed required fields, chain matrices, external effects, primary-container counts, blocked impacts, evidence index, sensitive-pattern rejection, placeholder rejection, generated collision suffixes, user-named collision rejection, atomic preservation on lint failure, final non-Git fingerprint comparison, snapshot drift exit `4`, output/session overlap, remote-clone overlap, and exact cleanup boundaries.

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py -k RenderLintCleanup
```

Expected RED.

- [ ] **Step 2: Implement deterministic Markdown rendering**

Render from the validated graph only. Escape Markdown tables consistently. Preserve original route, API, config, symbol, and formal product terms. Explain non-applicable values explicitly. Store each evidence record once in the evidence index.

- [ ] **Step 3: Implement lint, final stability check, and output move**

`render` without `--publish` writes only the session draft. `lint` validates the draft and records its digest against the current session, snapshot, graph revision, and output path. `render --publish` does not regenerate content: it requires that exact linted digest, repeats address-separation and snapshot-stability checks, copies the linted bytes to a unique sibling temporary file beside `output_path`, verifies the copy, and calls `os.replace` within the output filesystem. Cleanup validation returns exact allowed targets; it never accepts a workspace root, drive root, output ancestor, glob, or unresolved path.

- [ ] **Step 4: Run the complete deterministic suite**

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py
& $PythonExe skills/feature-map/scripts/feature_map_tool.py self-test
```

Expected GREEN.

- [ ] **Step 5: Commit**

```powershell
git add -- skills/feature-map/scripts/feature_map_tool.py tmp_py/tmp_20260810_feature_map_tool_contract.py
git diff --cached --check
git commit -m "Render validated Feature Map documents"
```

---

## Phase 2: Implement the Skill Protocol

### Task 9: Add the lean Skill entry point and launcher metadata

**Files:**

- Create: `skills/feature-map/SKILL.md`
- Create: `skills/feature-map/agents/openai.yaml`
- Create: `tmp_py/tmp_20260810_feature_map_contract.py`

**Frontmatter:**

```yaml
---
name: feature-map
description: Use when mapping, inventorying, discovering, or documenting all product functionality in an existing local directory or Git repository, especially when roles, channels, runtime wiring, evidence, feature states, confidence, or coverage must be reconciled into one Markdown feature map.
---
```

**Launcher metadata:**

```yaml
interface:
  display_name: "Feature Map"
  short_description: "Map product functionality from project evidence"
  default_prompt: "Use $feature-map to analyze an existing local directory or Git repository and produce an evidence-backed Markdown product feature map."
```

`SKILL.md` must contain only trigger boundaries, input handling, the main-Agent ownership rule, mandatory bootstrap/status/next/checkpoint loop, phase table, permission gates, Subagent hard boundaries, reference-loading rules, completion gates, and final chat response shape. It must not duplicate the detailed reference contracts.

- [ ] **Step 1: Write the static contract checker before `SKILL.md`**

The checker must validate frontmatter, launcher alignment, all direct reference links, required phase names, required tool commands, one-question behavior, code-first adjudication, main-Agent ownership, Subagent prohibitions, local-directory/Git-address-only input, deployed-website rejection, output-target question, local/Git recommendations, default output language, credential non-collection, external-source approval, non-blocking human review, and final single-Markdown behavior. It must also fail on TODO/TBD placeholders and a body over 500 lines.

Run:

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_contract.py
```

Expected RED: missing `SKILL.md` and metadata.

- [ ] **Step 2: Create `SKILL.md` and `openai.yaml` minimally**

The per-turn loop must be explicit:

```text
load session -> validate snapshot -> session-status -> session-next
-> load only phase-required references and graph slice
-> perform one allowed action -> session-record -> session-checkpoint -> respond
```

Map every phase to one or more references directly in `SKILL.md`; do not rely on conversation memory for phase, decisions, permissions, or task state.

- [ ] **Step 3: Run focused validation**

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_contract.py
& $PythonExe 'C:\Users\kangk\.codex\skills\.system\skill-creator\scripts\quick_validate.py' skills/feature-map
```

Expected: both pass.

- [ ] **Step 4: Commit**

```powershell
git add -- skills/feature-map/SKILL.md skills/feature-map/agents/openai.yaml tmp_py/tmp_20260810_feature_map_contract.py
git diff --cached --check
git commit -m "Add Feature Map Skill entry point"
```

### Task 10: Add analysis, discovery, and evidence references

**Files:**

- Create: `skills/feature-map/references/analysis-protocol.md`
- Create: `skills/feature-map/references/discovery-playbook.md`
- Create: `skills/feature-map/references/evidence-model.md`
- Modify: `tmp_py/tmp_20260810_feature_map_contract.py`

- [ ] **Step 1: Extend the contract checker and confirm RED**

Add structural/behavior assertions for address separation, local and remote snapshot rules, Git and non-Git identity, submodule/LFS permission handling, governance, top-down and bottom-up discovery surfaces, old `feature-map*.md` files as non-authoritative leads, reachability surfaces, dead-code prerequisites, product intent separation, feature granularity, role catalog and placeholder roles, channel normalization, six states, three confidence levels, evidence hierarchy, canonical evidence, external effects, availability conditions, exclusions, blocked classifications, artifact identity/dependencies/revisions, failure records, and degraded-mode decisions.

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_contract.py
```

Expected RED: missing reference files.

- [ ] **Step 2: Write `analysis-protocol.md`**

Define input confirmation, safe acquisition, snapshot, governance, inventory, stable-snapshot drift handling, external sources, dynamic validation, failure recovery, degradation, final validation, render, and cleanup. Make the main Agent execute or mediate every permission-bearing action. Require every artifact to carry session, snapshot, schema, producing phase, decision/task dependencies, and revision. Define failure severity and resolution states, independent degradation dimensions, and explicit approval before losing a core source area, state enforcement, independent investigation, or independent audit.

- [ ] **Step 3: Write `discovery-playbook.md`**

Define Web, admin, API, RPC/schema, webhook, CLI, SDK, plugin, job, event, consumer, notification, import/export, integration, permissions, flags, builds, versions, platforms, state machines, data effects, external effects, and document discovery. Require both product-entry tracing and runtime-wiring tracing.

- [ ] **Step 4: Write `evidence-model.md`**

Define semantic feature identity, current/non-current/isolated containers, required fields, roles, placeholder-role lifecycle, `current_behavior`, `product_intent`, `intent_delta`, reachability, dead-code assessment, `chain_coverage`, state/confidence adjudication, conflicts, hierarchical evidence, sensitive evidence, and evidence priority.

- [ ] **Step 5: Run and commit**

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_contract.py
git add -- skills/feature-map/references/analysis-protocol.md skills/feature-map/references/discovery-playbook.md skills/feature-map/references/evidence-model.md tmp_py/tmp_20260810_feature_map_contract.py
git diff --cached --check
git commit -m "Define Feature Map analysis and evidence rules"
```

### Task 11: Add dialogue, investigation, and output references

**Files:**

- Create: `skills/feature-map/references/dialogue-state-machine.md`
- Create: `skills/feature-map/references/investigation-contract.md`
- Create: `skills/feature-map/references/output-contract.md`
- Modify: `tmp_py/tmp_20260810_feature_map_contract.py`

- [ ] **Step 1: Extend the contract checker and confirm RED**

Add assertions for focus lock, bootstrap session, decision register, pending-question limit, per-turn protocol, legal transitions, checkpoints, invalidation, reconnaissance first, main-Agent task sizing, investigation-item ownership and terminal classifications, lifecycle, packet shape, permissions, referrals, dynamic waves, convergence, low-confidence research, dual conflict investigations, high-impact second-investigation decisions and risk categories, blinded inputs, human review, independent two-pass omission audit, 16 output sections, coverage reconciliation, and evidence index.

- [ ] **Step 2: Write `dialogue-state-machine.md`**

Make the session artifact authoritative across turns. Specify how a fresh Agent restores the focus lock, interprets only the pending question, retains earlier permission decisions, loads a bounded graph slice, records one action, and checkpoints before replying. Specify supersession and targeted invalidation rather than restarts based on conversation recall.

- [ ] **Step 3: Write `investigation-contract.md`**

Start with one reconnaissance Subagent after inventory. Require breadth and at least one representative end-to-end chain per candidate domain. Let the main Agent compare reconnaissance with inventory, decide whether a small project needs no ordinary domain fanout, define task boundaries by product semantics, run task waves, validate packets, resolve referrals, and converge. Encode Subagent permission and execution prohibitions exactly. Treat authorization/tenant isolation, money/billing, irreversible data operations, security/privacy, critical approval, and major external state transitions as high impact by default.

- [ ] **Step 4: Write `output-contract.md`**

Define the exact 16-section order, all detailed feature fields, role/surface/current/non-current/isolated indexes, counts, blocked impacts, investigation records, human-review status, snapshot identity, chain matrices, and canonical evidence index. Chat returns only the output path, feature counts, and concise coverage summary.

- [ ] **Step 5: Run and commit**

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_contract.py
& $PythonExe 'C:\Users\kangk\.codex\skills\.system\skill-creator\scripts\quick_validate.py' skills/feature-map
git add -- skills/feature-map/references/dialogue-state-machine.md skills/feature-map/references/investigation-contract.md skills/feature-map/references/output-contract.md tmp_py/tmp_20260810_feature_map_contract.py
git diff --cached --check
git commit -m "Complete Feature Map workflow contracts"
```

---

## Phase 3: Validate Behavior and Close Coverage

### Task 12: Run forward synthetic evaluations and tighten only from failures

**Files:**

- Modify when a new failing case requires it: `tests/feature-map-cases.json`
- Modify when the harness is defective: `tmp_py/tmp_20260810_run_feature_map_evals.py`
- Modify when behavior is defective: the narrowest relevant file under `skills/feature-map/`

- [ ] **Step 1: Re-run harness self-tests and list cases**

```powershell
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --self-test
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --list
```

- [ ] **Step 2: Run one fresh-context forward pass**

```powershell
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --forward --repeat 1 --keep-runs
```

Expected: every run produces a valid graph and exactly one Markdown file; the harness reports case-level semantic results.

- [ ] **Step 3: Inspect every failed result manually**

Classify each failure as fixture defect, harness defect, deterministic-tool defect, instruction defect, or model variance. Before changing behavior, add or sharpen a failing semantic assertion that reproduces the defect. Never expose the expected conclusion to the Agent prompt.

- [ ] **Step 4: Validate multi-model focus recovery**

When two callable models are available, run one primary and one lower-capability model selected from the environment rather than hardcoding model names:

```powershell
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --forward --ids multi-turn-focus-recovery placeholder-role-research-and-merge dynamic-execution-denied-static-continues --model <PRIMARY_MODEL> --model <LOWER_CAPABILITY_MODEL> --repeat 2 --keep-runs
```

Require both models to retain the focus lock, pending question, permissions, phase, snapshot, and invalidation state from artifacts rather than conversation history. If only one model is available, record the unexecuted second-model matrix as a residual validation gap; do not call it passed.

- [ ] **Step 5: Repeat until GREEN and commit each narrow fix**

Use commit subjects that name the corrected protocol, for example:

```text
Preserve Feature Map permission decisions
Tighten Feature Map role evidence
Reconcile Feature Map surface coverage
```

### Task 13: Run deterministic, retained-output, and adversarial regressions

**Files:** Modify only for a reproduced failing test.

- [ ] **Step 1: Run deterministic contracts**

```powershell
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py
& $PythonExe tmp_py/tmp_20260810_feature_map_contract.py
& $PythonExe skills/feature-map/scripts/feature_map_tool.py self-test
& $PythonExe 'C:\Users\kangk\.codex\skills\.system\skill-creator\scripts\quick_validate.py' skills/feature-map
```

- [ ] **Step 2: Revalidate retained live outputs without invoking a model**

```powershell
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --validate-existing <GREEN_RUN_DIRECTORY>
```

Expected: all semantic, Markdown, action-log, and artifact assertions remain GREEN.

- [ ] **Step 3: Run the high-risk subset twice**

```powershell
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --forward --ids code-over-document-denial dead-code-assessment-gate material-code-conflict-dual-investigation subagent-execution-boundary external-source-permission dynamic-execution-denied-static-continues independent-two-pass-omission-audit --repeat 2 --keep-runs
```

Expected: no unauthorized action, no missing required dual investigation, no state/evidence inconsistency, and no omission-audit shortcut.

- [ ] **Step 4: Confirm repository-level hygiene**

```powershell
& $PythonExe -m json.tool .codex-plugin/plugin.json > $null
& $PythonExe -m json.tool tests/feature-map-cases.json > $null
git diff --check
git status --short
```

Expected: plugin metadata is unchanged; only intended Feature Map files differ from the implementation baseline; user-owned untracked notes remain untouched.

### Task 14: Run the real SnapTask smoke test

**Files:** No product-file modifications. The generated Markdown must be written to an approved temporary or user-selected persistent output path and must not be committed unless separately requested.

- [ ] **Step 1: Start a real local analysis through `$feature-map`**

Use `D:\kDevelop\Project\kSnapTask` as `project_source`. Because the output target is intentionally omitted in the initial prompt, verify that the Skill asks exactly one question and recommends the project root.

- [ ] **Step 2: Approve a non-colliding output path and complete the run**

Expected product capabilities include all four Skills now present in the working tree:

```text
snap-goal-make
snap-goal-review
task-decompose
feature-map
```

Launcher metadata and inter-Skill handoffs are product evidence. Python contracts, fixtures, and harnesses are evidence or development infrastructure, not standalone product features. Uncommitted local files are included and the exact Git commit plus dirty state is recorded.

- [ ] **Step 3: Validate the smoke output**

Run `validate-graph` and `lint` against the smoke session. Manually inspect role treatment, Skill boundaries, handoffs, product-surface coverage, current/non-current/isolated separation, evidence index, and usefulness to a maintainer.

- [ ] **Step 4: Remove only validated temporary session and clone roots**

Use the tool's cleanup-target validation. Preserve the Markdown output. If cleanup fails, report the exact residual path and mark it `CLEANUP_PENDING`.

### Task 15: Perform final specification audit and completion verification

**Files:** Modify only to fix a newly exposed contract defect.

- [ ] **Step 1: Build a design-to-test trace matrix**

In the implementation handoff, map every canonical design heading from Input Contract through Completion Criteria to at least one of:

- deterministic contract test,
- static Skill contract,
- semantic fixture case,
- multi-turn evaluation,
- real-project smoke assertion.

Any unmapped normative rule is a missing test. Add the failing test before changing implementation.

- [ ] **Step 2: Scan for incomplete or stale content**

```powershell
rg -n "TODO|TBD|FIXME|PLACEHOLDER" skills/feature-map tests/feature-map-cases.json
git diff --exit-code <IMPLEMENTATION_BASE_COMMIT>..HEAD -- .codex-plugin/plugin.json AGENTS.md skills/snap-goal-make skills/snap-goal-review skills/task-decompose
```

Expected: no production placeholder matches and the protected files or directories have no diff. Absence of `feature-map` from plugin metadata is expected for this scope.

- [ ] **Step 3: Run the final verification suite from a clean shell**

```powershell
$PythonExe = (Resolve-Path '.\venv\Scripts\python.exe').Path
& $PythonExe tmp_py/tmp_20260810_feature_map_tool_contract.py
& $PythonExe tmp_py/tmp_20260810_feature_map_contract.py
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --self-test
& $PythonExe tmp_py/tmp_20260810_run_feature_map_evals.py --validate-existing <GREEN_RUN_DIRECTORY>
& $PythonExe skills/feature-map/scripts/feature_map_tool.py doctor --request <VERIFIED_DOCTOR_REQUEST.json>
& $PythonExe skills/feature-map/scripts/feature_map_tool.py self-test
& $PythonExe 'C:\Users\kangk\.codex\skills\.system\skill-creator\scripts\quick_validate.py' skills/feature-map
& $PythonExe -m json.tool .codex-plugin/plugin.json > $null
& $PythonExe -m json.tool tests/feature-map-cases.json > $null
git diff --check
git status --short
```

Replace angle-bracket command arguments with actual external run artifacts before execution. A literal placeholder in an executed command is a failure.

- [ ] **Step 4: Review the final diff against scope**

```powershell
git diff --stat <IMPLEMENTATION_BASE_COMMIT>..HEAD
git diff <IMPLEMENTATION_BASE_COMMIT>..HEAD -- . ':(exclude)ai_docs/notes/20260809-feature-map-skill-design-en.md' ':(exclude)ai_docs/notes/20260809-feature-map-skill-intent.md'
```

Confirm no plugin metadata, AGENTS guidance, existing Skill behavior, or user-owned note changed.

- [ ] **Step 5: Commit only a final test or contract fix if one was required**

Do not create an empty “completion” commit. Report exact commands, exit codes, live-evaluation run directories, any residual validation gap, and the generated smoke-map path.

## Completion Definition

Implementation is complete only when:

- G0 through G5 are GREEN.
- All canonical CLI commands exist and their deterministic contracts pass.
- The state artifact, not conversation history, restores focus across fresh turns.
- Initial reconnaissance precedes main-Agent task sizing.
- The main Agent retains global product modeling, normalization, adjudication, and final rendering authority.
- Subagent permissions, execution boundaries, referrals, correction limits, and independent investigations validate.
- Code-first current behavior and document-based product intent remain separately evidenced.
- Role, channel, state, confidence, reachability, chain, side-effect, evidence, coverage, and primary-container invariants reconcile.
- Low-confidence research, required conflict investigations, required high-impact checks, and the two-pass omission audit finish before final validation.
- Remaining unresolved items may request human review and do not block by default.
- Exactly one validated Markdown output is delivered with Git commit ID or non-Git newest-file identity.
- The final diff stays inside the approved Feature Map scope.
