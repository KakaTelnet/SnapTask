# Dialogue State Machine

## Contents

- [Session authority and bootstrap](#session-authority-and-bootstrap)
- [Focus lock and decision register](#focus-lock-and-decision-register)
- [One pending question](#one-pending-question)
- [Per-turn protocol](#per-turn-protocol)
- [Phase transitions](#phase-transitions)
- [Supersession and targeted invalidation](#supersession-and-targeted-invalidation)
- [Artifact lineage and recovery](#artifact-lineage-and-recovery)

## Session authority and bootstrap

Across turns, session.json and checkpoint.jsonl, not conversation memory, are authoritative.
The session artifact owns dialogue focus, confirmed choices, permission history, the active phase,
task state, artifact lineage, degradation, and invalidation state.

Create the bootstrap session with session-init as soon as project_source is available; unresolved
optional input remains represented by pending_question. The bootstrap may therefore exist before
`requested_ref`, `output_path`, or `output_language` is resolved. `input_resolution` records which
input decisions are trusted. Do not delay state creation until all optional fields are known.

A fresh Agent runs session-resume, validates the snapshot, then runs session-status and
session-next before interpreting or acting. Restore focus_lock, current_phase, decisions,
pending_question, task_registry, artifact_registry, degradations, and invalidations from the
session. Retain valid permission and external-access decisions and resolved task permissions;
never ask the same valid decision again.

Reject a session whose `schema_version`, `protocol_version`, session identity, snapshot binding,
nested task state, artifact lineage, or checkpoint envelope does not validate. A recovered
checkpoint must match its embedded `session_id`, `snapshot_id`, `artifact_revision`, and protocol
version. Recovery appends the validated checkpoint before normal work resumes.

## Focus lock and decision register

The `focus_lock` contains only the runtime focus fields below. It separates source, analysis,
session, evidence, and output addresses and keeps the stable objective available to a fresh Agent.

| Focus field | Purpose |
| --- | --- |
| `objective` | Product-analysis objective. |
| `project_source` | Credential-free local or Git source supplied by the user. |
| `source_kind` | `local` or `git`. |
| `requested_ref` | Requested Git ref or explicit absence. |
| `analysis_root` | Validated read-only analysis root. |
| `session_root` | Temporary state root outside the analyzed project. |
| `snapshot_identity` | Current stable snapshot binding. |
| `snapshot_stable` | Latest validated stability result. |
| `output_path` | Approved persistent Markdown path. |
| `evidence_base` | Base for repository-relative evidence paths. |
| `output_language` | Confirmed or defaulted output language. |
| `confirmed_scope` | Included product-analysis scope. |
| `explicit_non_goals` | Confirmed exclusions from the objective. |
| `permission_boundaries` | Current execution, external-access, and protected-area boundaries. |
| `protocol_version` | Runtime protocol version, exactly `1.0`. |
| `input_resolution` | Resolution flags for optional input decisions. |

Each record in `decisions` uses the current session contract. Runtime-managed revision, validity,
confirmation time, and supersession fields are not fabricated by the Agent.

| Decision field | Rule |
| --- | --- |
| `decision_id` | Stable unique decision identifier. |
| `decision_key` | Semantic key used by pending-question matching. |
| `question` | Exact question answered. |
| `original_answer` | User answer without invented expansion. |
| `conclusion` | Structured conclusion applied by the runtime. |
| `affected_phases` | Canonical phases that depend on the conclusion. |
| `decision_dependencies` | Earlier decisions required by this decision. |
| `revision` | Runtime-managed revision beginning at one. |
| `valid` | Runtime-managed current-validity flag. |
| `confirmed_at` | Runtime-managed ISO 8601 confirmation time. |
| `supersedes_decision_id` | Prior valid decision ID or null. |

Permission-bearing decisions additionally bind `decision_type`, `task_id`, `action`, `target`,
`scope`, and `outcome`. The decision and task permission record must match exactly before a
permission-dependent task can resume.

## One pending question

Allow at most one pending_question and record question-opened before asking the user. A pending
question contains `question_id`, `decision_key`, and `prompt`; it may also bind `focus_field`.
When pending_question exists, interpret the next user answer only against its decision_key and
prompt. Do not infer answers to older questions or unrelated choices from the same message.

Use questions only for material scope, evidence, permission, role, output, coverage, external
access, degraded-mode, or blocking-review decisions. Record a low-risk assumption as an artifact
or decision instead of opening a second question. Permission requests wait behind the existing
pending question and remain in the owning task's `permissions` registry.

An answer to the active question becomes `decision-recorded` only when it does not conflict with
an existing valid decision. An exact replay may close the pending question without adding a new
revision. A mismatched decision key is rejected.

## Per-turn protocol

Every Agent turn follows this sequence:

1. Load `session.json`; if normal loading fails, use `session-resume` and validate the recovered checkpoint.
2. Revalidate snapshot identity and `snapshot_stable` before snapshot-dependent work.
3. Run `session-status` and `session-next`.
4. Restore focus, decisions, task permissions, active phase, pending question, failures, artifacts, and invalidations.
5. If a question is pending, process only its answer; otherwise follow the one returned legal action.
6. Load only the active phase references and a bounded graph slice for the active domain or task.
7. Perform exactly one action returned or permitted by session-next, persist it with session-record, then run session-checkpoint before every response.
8. Respond only after the validated session state is durable.

A response never precedes its checkpoint. An action includes one question open, one decision,
one permission event, one task event, one artifact record, one failure, one approved degradation,
one human-review event, one invalidation, or one legal phase transition. Do not batch independent
state changes into an unrecorded conversational summary.

## Phase transitions

Only one phase is active. session-transition permits only the exact next phase in canonical order.
A pending_question blocks every phase transition.

| Phase | Next phase |
| --- | --- |
| `INPUT_CONFIRMATION` | `SNAPSHOT` |
| `SNAPSHOT` | `GOVERNANCE` |
| `GOVERNANCE` | `INVENTORY` |
| `INVENTORY` | `INITIAL_RECONNAISSANCE` |
| `INITIAL_RECONNAISSANCE` | `PRODUCT_MODEL` |
| `PRODUCT_MODEL` | `INVESTIGATION_PLANNING` |
| `INVESTIGATION_PLANNING` | `DOMAIN_INVESTIGATION` |
| `DOMAIN_INVESTIGATION` | `NORMALIZATION` |
| `NORMALIZATION` | `EVIDENCE_ADJUDICATION` |
| `EVIDENCE_ADJUDICATION` | `DEEP_RESEARCH` |
| `DEEP_RESEARCH` | `OMISSION_AUDIT` |
| `OMISSION_AUDIT` | `FINAL_VALIDATION` |
| `FINAL_VALIDATION` | `RENDER` |
| `RENDER` | `COMPLETE` |
| `COMPLETE` | None; session is complete. |

Input confirmation must resolve `requested_ref`, `output_path`, and `output_language` before
`SNAPSHOT`. `GOVERNANCE` requires an established snapshot. PRODUCT_MODEL requires an ACCEPTED
reconnaissance artifact. NORMALIZATION requires a CLOSED investigation_plan artifact.
OMISSION_AUDIT requires every low-confidence, conflict, and required high-impact task to be
ACCEPTED. FINAL_VALIDATION requires a comparative omission_audit with outcome CLEAR. RENDER
requires snapshot_stable true and a VALID feature_graph. COMPLETE requires linted_output with
status PUBLISHED_ATOMIC.

A blocked transition remains in the current phase. Record the blocking prerequisite or failure;
do not skip forward, synthesize the missing artifact from conversation, or mark the phase complete
by assertion.

## Supersession and targeted invalidation

A conflicting answer does not silently replace a valid decision; ask whether to supersede it.
After confirmation, record decision-superseded with the current valid decision ID, create a new
revision, and invalidate only artifacts and tasks whose declared dependencies match the superseded
decision. Preserve decisions, tasks, and artifacts that do not depend on that decision.

Snapshot drift invalidates snapshot-dependent artifacts and tasks; never combine snapshots. A
placeholder-role merge invalidates artifacts and tasks that declare the placeholder in
`role_dependencies`. A task change invalidates artifacts that declare its `task_id` in
`task_dependencies`. If an affected phase precedes `current_phase`, return to the earliest affected
phase and recompute only its downstream dependency closure.

Do not restart from conversation recall or discard unrelated valid decisions. An invalidated task
cannot transition and must be repartitioned under a new `task_id`. The invalidation record names
`invalidation_id`, structured `cause`, affected `artifact_ids`, affected `task_ids`, and
`recorded_at`.

## Artifact lineage and recovery

Every `artifact_registry` entry carries the executable lineage fields below. Do not create an
alternate artifact envelope.

| Artifact field | Rule |
| --- | --- |
| `artifact_id` | Stable unique artifact identifier. |
| `artifact_type` | Runtime-recognized artifact kind. |
| `status` | Current artifact status. |
| `session_id` | Current session identity. |
| `snapshot_id` | Current snapshot, or null only where bootstrap permits it. |
| `schema_version` | Exactly `1`. |
| `producing_phase` | Current canonical phase at recording time. |
| `decision_dependencies` | Valid decision IDs used to produce the artifact. |
| `task_dependencies` | Task IDs used to produce the artifact. |
| `role_dependencies` | Role IDs used to produce the artifact. |
| `artifact_revision` | Next session artifact revision. |
| `revision` | Positive record revision. |

schema_version is exactly 1, producing_phase is the current canonical phase, and revision and
artifact_revision are explicit. Human-review and linted-output artifacts use the same lineage
factory as directly recorded artifacts. Transactionally write and validate an artifact before
replacing its current durable representation.

Invalidated artifacts and tasks are never consumed by later phases. Retry only idempotent,
plausibly transient operations. Record stable failures, schema incompatibilities, explicit
permission denials, and repeated invalid packets instead of replaying them. Resume from the latest
valid checkpoint while preserving valid decisions and bounded work already proven independent of
the failure.
