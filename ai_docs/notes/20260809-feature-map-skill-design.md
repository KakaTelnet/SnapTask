# Feature Map Skill Design

## Status

- Design approved through incremental user review on 2026-08-09.
- This document defines the implementation contract for `feature-map`.
- The Skill is not implemented by this document.
- The existing untracked intent note remains a separate source artifact and is not modified.

## Goal

Add `skills/feature-map/`, a Codex Skill that analyzes an existing software project and generates a detailed, evidence-traceable product feature map.

The Skill accepts a local project directory or Git repository address. It produces one Markdown document organized from a product perspective. It distinguishes implemented, partial, declared, planned, deprecated, and uncertain functionality; models roles as a first-class dimension; and records the evidence and coverage behind every conclusion.

## Scope

The Skill covers:

- Local project directories.
- Public or currently authorized private Git repositories.
- User, administrative, system, and cross-cutting product functionality.
- Role-specific capabilities and significant role differences.
- Web, API, CLI, SDK, plugin, background-task, event, notification, import/export, and integration surfaces.
- Business rules, permissions, data changes, state transitions, failure paths, and availability conditions.
- Product-level non-functional characteristics when supported by evidence.
- Static analysis by default and explicitly approved dynamic validation when needed.
- Multi-Agent investigation for reconnaissance, domain research, uncertainty resolution, conflict research, and omission audits.
- Multi-turn recovery through an externalized session state machine.

## Non-goals

- Do not analyze a deployed product website as the project input.
- Do not modify product source code or configuration.
- Do not turn source directories, classes, functions, controls, or endpoints into product features mechanically.
- Do not generate JSON as a user-facing deliverable.
- Do not compare two historical feature maps in the first version.
- Do not update `.codex-plugin/plugin.json`, publish a plugin version, or change existing Skills.
- Do not access external requirements, wikis, design files, or websites without a separate user decision.
- Do not run dependency installation, builds, tests, services, or repository scripts without a separate user decision.
- Do not perform remote-mutating Git operations.
- Do not solicit, copy, persist, or relay repository credentials.

## Skill Identity

- Skill name: `feature-map`
- Skill directory: `skills/feature-map/`
- UI display name: `Feature Map`
- Primary trigger: requests to map, inventory, discover, or document all product functionality in an existing local or Git-hosted software project.

## Input Contract

Required:

- A local directory or Git repository address.

Optional:

- A branch, tag, or commit.
- An output target: either a directory or a complete `.md` file path.
- An output language.

Rules:

- For a Git address without a ref, resolve and analyze the remote default branch at a precise commit.
- For a local directory, analyze the current working tree, including uncommitted files.
- Use only repository access already configured in the execution environment. Never ask the user to paste a token, password, private key, or credential-bearing URL.
- If the output target is missing, ask one question. Recommend the analyzed project root for local input and the current persistent working directory for Git-address input.
- Default the output language to the user's current language.
- Preserve routes, API names, configuration keys, code symbols, and formal product terms in their original form.
- Prefer an existing project glossary when one is present.

## Address Model

Use distinct, normalized address fields throughout the workflow:

| Field | Meaning |
| --- | --- |
| `project_source` | The normalized local directory or credential-free, redacted Git URL plus the optional requested ref. |
| `analysis_root` | The absolute root actually read during analysis: the source directory for local input or an isolated temporary clone for Git-address input. |
| `session_root` | A separate temporary directory containing internal state and intermediate artifacts. |
| `output_path` | The absolute persistent path of the final Markdown file. |
| `evidence_base` | The root against which project evidence paths are made relative; always equal to `analysis_root`. |

Enforce these invariants:

- Resolve and validate each address before using it.
- Reject credential-bearing Git URLs. Persist and display only credential-free, redacted repository addresses.
- Never place `output_path` inside `session_root` or a temporary remote `analysis_root`.
- If the user supplies an output directory, generate the default timestamped filename inside it.
- If the user supplies a complete `.md` path, preserve that filename.
- For Git-address input, recommend the current persistent working directory only after verifying it is outside managed temporary roots.
- Express source evidence relative to `evidence_base`; bind evidence from Git-address input to the resolved commit.
- Cleanup may target only the exact validated `session_root` and temporary remote `analysis_root`. It must never include `output_path`.

## Output Contract

- Produce exactly one user-facing Markdown file.
- When the output target is a directory, use `feature-map-YYYYMMDD-HHmm.md` with the execution environment's local time zone.
- If a generated name already exists, add a deterministic sequence suffix and do not overwrite the existing file.
- If a user-specified complete file path already exists, ask for a different path; do not rename or overwrite it silently.
- Return only the file location, feature counts, and a concise coverage summary in chat.
- Do not repeat the full document in chat.
- A user-approved feature-map file is the only write allowed inside a local analyzed project. Never write the output into a temporary remote working copy.
- Build every run from the current snapshot rather than patching an older map.
- Treat older `feature-map*.md` files as non-authoritative investigation leads.

## Project Snapshot

### Git projects

Record:

- Credential-free, redacted source address.
- Requested ref.
- Resolved branch, tag, or commit.
- Exact commit ID.
- Whether the repository is shallow.
- Submodule and Git LFS availability.
- Local dirty state.
- Whether uncommitted files are included.
- Snapshot stability at analysis start and completion.

For local Git input, set `analysis_root` and `evidence_base` to the normalized local project root. For Git-address input, set both fields to the isolated temporary clone root. Do not switch, reset, clean, or otherwise alter a local repository.

### Non-Git projects

At snapshot establishment, before `INVENTORY`:

- Recursively inspect ordinary project files using the same exclusions as feature discovery.
- Do not follow symbolic links outside the project root.
- Exclude existing files in the scan scope whose basename matches `feature-map*.md`.
- Record the newest file's project-relative path and ISO 8601 modification time.
- Record every file if multiple files share the exact newest timestamp.

Create the internal file-manifest fingerprint from this initial scan. During `FINAL_VALIDATION`, repeat the scan with identical exclusions and compare fingerprints. A difference invokes the snapshot-drift protocol; never combine results from the two snapshots. The Markdown snapshot section still reports the newest file information from the stable snapshot.

## Architecture

The Skill has four cooperating layers.

| Layer | Responsibility |
| --- | --- |
| Staged hybrid investigation | Assign work between the main Agent and Subagents. |
| Dialogue state machine | Preserve focus, decisions, phase order, recovery, and invalidation across turns. |
| Feature evidence graph | Preserve structured roles, surfaces, claims, features, evidence, conflicts, and coverage. |
| Markdown renderer | Produce the single user-facing feature map. |

The main Agent always owns:

- The global product model.
- Role structure.
- Investigation planning.
- Cross-channel normalization.
- Cross-domain duplicate removal.
- Status and confidence adjudication.
- Coverage closure.
- Final output.

Subagents return bounded investigation packets. They do not modify the shared graph directly and do not make final product judgments. They may originate a low-risk permission request, but only the main Agent may validate it, present it to the user through the single pending-question channel, record the decision, and route the result back to the requesting task.

## Skill Package

```text
skills/feature-map/
├─ SKILL.md
├─ agents/
│  └─ openai.yaml
├─ references/
│  ├─ analysis-protocol.md
│  ├─ dialogue-state-machine.md
│  ├─ evidence-model.md
│  ├─ discovery-playbook.md
│  ├─ investigation-contract.md
│  └─ output-contract.md
└─ scripts/
   ├─ feature_map_tool.py
   ├─ session.schema.json
   └─ feature_graph.schema.json
```

### `SKILL.md`

Keep the main Skill concise. It defines triggering, input handling, the high-level phase loop, permission gates, required reference loading, tool invocation, and final delivery.

### `analysis-protocol.md`

Define the complete analysis phases, snapshot handling, external-source boundary, dynamic-validation boundary, and completion gates.

### `dialogue-state-machine.md`

Define focus locks, decisions, pending questions, phase transitions, checkpoints, invalidation, resumption, and degraded operation.

### `evidence-model.md`

Define roles, feature identity, role splitting, channel normalization, feature states, confidence, evidence priority, contradictions, isolated artifacts, and sensitive evidence.

### `discovery-playbook.md`

Define top-down and bottom-up discovery surfaces for Web, API, CLI, SDK, plugins, jobs, events, integrations, permissions, state machines, configuration, and product documents.

### `investigation-contract.md`

Define reconnaissance, domain investigation, cross-cutting investigation, low-confidence research, conflict research, referrals, structured packets, omission audits, task lifecycles, and convergence.

### `output-contract.md`

Define the complete Markdown structure, required feature fields, indexes, statistics, investigation records, and coverage report.

### `feature_map_tool.py`

Use Python 3.10 or newer and the standard library only. Provide:

```text
doctor
self-test
snapshot
inventory
session-init
session-status
session-next
session-record
session-checkpoint
session-transition
session-resume
session-invalidate
validate-packet
validate-graph
render
lint
```

The tool performs deterministic state, schema, inventory, rendering, and validation work. It does not decide whether source behavior is a product feature, resolve semantic conflicts, execute project code, or access the network.

### Runtime preflight

Full mode requires Python 3.10 or newer. `doctor` checks:

- Python version.
- Git availability when Git input is used.
- Non-mutating repository access when Git-address input is used.
- Temporary-directory access.
- Project read access.
- Output-parent write access.
- Address normalization and overlap invariants.
- State-tool self-test status.
- Multi-Agent availability.
- Live-evaluation availability when evaluations are requested.

If the state tool or Multi-Agent support is unavailable, ask whether the user accepts the corresponding degraded mode. Do not switch modes silently.

## Temporary Analysis Session

Store internal artifacts outside the analyzed project:

```text
feature-map-session/
├─ session.json
├─ checkpoint.jsonl
├─ snapshot.json
├─ inventory.json
├─ findings/
├─ feature-graph.json
└─ draft.md
```

These are not user-facing outputs. Do not copy full source or sensitive values into the session. Keep `session_root`, temporary remote `analysis_root`, and `output_path` disjoint. On successful completion, clean the session and any remote working copy without touching the final output. If cleanup fails, report the exact validated residual path as cleanup pending.

Every internal artifact records:

- `session_id`
- `snapshot_id`
- Schema version.
- Producing phase.
- Decision dependencies.
- Task dependencies.
- Artifact revision.

Write state and output transactionally: write a temporary file, validate it, then replace the current artifact atomically.

## Dialogue Focus and Recovery

### Focus lock

Initialize a bootstrap session immediately after receiving a project address. The initial session may have unresolved input fields. Persist:

```text
objective
project_source
source kind
requested ref
analysis_root
session_root
snapshot identity
output_path
evidence_base
output language
confirmed scope
explicit non-goals
permission boundaries
protocol version
```

Do not change the focus lock implicitly. A user change creates a new decision revision and invalidates dependent phases.

### Decision register

Each decision contains:

- Decision ID.
- Question.
- Original answer.
- Structured conclusion.
- Affected phases.
- Confirmation time.
- Current validity.
- Superseded decision, if any.

Never ask an already valid decision again. If a new answer conflicts with a prior decision, identify the conflict and ask whether to replace the prior decision.

### One-question rule

- Allow only one pending user question at a time.
- Ask only decisions with material impact on scope, evidence, permissions, roles, output, or coverage.
- Record the pending question before sending it.
- Store low-risk choices as labeled assumptions.

### Per-turn protocol

Every turn:

1. Load and validate `session.json`.
2. Read the focus lock, current phase, pending action, and relevant decisions.
3. If a question is pending, interpret only the new answer against that question.
4. Record the decision.
5. Execute only actions allowed by the current phase.
6. Save results, task status, and evidence references.
7. Write a checkpoint before responding.

Load only the current domain's graph slice and required references. Do not reload the full conversation or unrelated source areas.

## Analysis State Machine

Only one phase is active at a time. A phase may contain several concurrent Subagent tasks.

```text
INPUT_CONFIRMATION
→ SNAPSHOT
→ GOVERNANCE
→ INVENTORY
→ INITIAL_RECONNAISSANCE
→ PRODUCT_MODEL
→ INVESTIGATION_PLANNING
→ DOMAIN_INVESTIGATION
→ NORMALIZATION
→ EVIDENCE_ADJUDICATION
→ DEEP_RESEARCH
→ OMISSION_AUDIT
→ FINAL_VALIDATION
→ RENDER
→ COMPLETE
```

The tool rejects transitions whose prerequisites are incomplete. Snapshot changes invalidate all snapshot-dependent phases and artifacts.

## End-to-End Workflow

### 1. Confirm input

- Validate local or Git input.
- Resolve the optional ref, language, and output target.
- Ask for a missing output target. Recommend the local project root for local input or the validated current persistent working directory for Git-address input.
- Resolve a supplied directory or complete `.md` path to an absolute `output_path` without overwriting an existing user-named file.
- Reject deployed website input.

### 2. Acquire and snapshot safely

- Read a local project in place without modification.
- For Git-address input, allow only remote read operations such as reference discovery, clone, and fetch; never push or create, update, or delete remote branches or tags.
- Use the environment's existing credential manager, SSH Agent, or equivalent configured authentication to check out a Git address into an isolated temporary working copy.
- If repository access fails, record the blocked scope and ask the user to configure access outside the Skill before retrying. Do not receive credentials in the conversation.
- Resolve `analysis_root`, `session_root`, `evidence_base`, and the precise snapshot.
- Reject any `output_path` that is inside `session_root` or a temporary remote `analysis_root`.
- Do not initialize missing submodules or LFS content without permission.

### 3. Read governance

- Read `AGENTS.md`, README, contributor guidance, workspace configuration, and project-designated sources of truth.
- Record protected areas and conflicting instructions.
- Establish exclusions and permission boundaries.

### 4. Build a deterministic inventory

Inventory:

- Applications, services, packages, and deployable units.
- Manifests and lock files.
- Source, configuration, tests, contracts, and product documents.
- Candidate routes, commands, SDK exports, plugin and framework registrations, scheduled tasks, events, message consumers, integrations, permissions, state machines, flags, supported build variants, and dynamic-loading mechanisms.
- Excluded, inaccessible, generated, binary, and external evidence.

Inventory is not product interpretation.

### 5. Run initial reconnaissance

Start one reconnaissance Subagent after inventory.

Breadth responsibilities:

- Identify candidate products, roles, domains, surfaces, integrations, flags, and system capabilities.

Depth responsibilities:

- Trace at least one representative chain for every candidate domain from product entry through rules, data or state effects, external side effects, and observable result.

Return:

- Candidate product topology.
- Roles and domains.
- Product-surface candidates.
- Representative chains.
- Evidence distribution.
- Scanned and unscanned scope.
- Conflicts and unknowns.
- Recommended investigation boundaries.

The reconnaissance packet is not an authoritative completeness result. Its representative domain chains guide investigation planning but never substitute for per-feature chain validation. The main Agent compares it with the deterministic inventory. Unhandled inventory areas trigger supplemental reconnaissance within the same phase.

### 6. Establish the global product model

The main Agent reconciles inventory and reconnaissance into:

- Product boundaries.
- Roles.
- Stable placeholder roles for material permission branches whose actor cannot yet be identified.
- Business domains.
- Cross-cutting capabilities.
- Product surfaces.
- Initial evidence ownership.
- Investigation items.

Ask the user one question if target users or product boundaries remain materially ambiguous.

### 7. Plan and run investigation waves

The main Agent creates tasks from product semantics rather than directory layout. Small projects may require no domain Subagent after reconnaissance. Complex projects receive one or more domain, role, or cross-cutting tasks.

Run tasks in waves:

1. Plan and assign investigation items.
2. Dispatch within available Agent capacity.
3. Validate packets structurally.
4. Review packets semantically.
5. Merge accepted results.
6. Resolve referrals and update the task graph.
7. Plan the next wave.

### 8. Normalize product functions

Use this semantic identity:

```text
role or system actor + product goal + business object + observable result
```

- Merge Web, API, CLI, SDK, or plugin channels that provide the same product outcome.
- Preserve channel-specific entries, rules, failures, and implementation states as subdetails.
- Split role variants when role changes the goal, workflow, approval authority, data scope, state transition, or page structure materially.
- Preserve minor role differences inside a common feature.
- Record controls, fields, endpoints, and functions under the parent feature when they affect interaction, navigation, feedback, data, or state.

### 9. Adjudicate evidence

Evaluate each material feature claim separately:

- Existence.
- Reachable entry.
- Role access.
- Observable result.
- Data and state effects.
- Availability conditions.
- Failure and boundary handling.

Adjudicate current behavior and product intent separately:

- Production code facts determine whether a current function exists and how it behaves.
- Formal requirements, product documentation, and design documentation determine product intent.
- Reachable, non-dead production behavior remains a current function even when documentation omits or denies it.
- A documentation mismatch becomes `intent_delta` and contrary intent evidence; it does not override established production behavior.
- Preserve unresolved conflicts between comparable production sources. Apply project-designated authority to product intent and terminology, not as a substitute for observed production behavior.
- Preserve both sides of conflicts between product-intent sources with equal authority. Do not select one without project evidence that establishes precedence.

For each detailed feature, adjudicate a `chain_coverage` matrix with these stages:

```text
entry
→ role and permission
→ trigger and preconditions
→ business rules
→ data and state changes
→ external side effects
→ success, failure, and boundary results
→ test or contract evidence
```

Each stage is exactly one of `SUPPORTED`, `NOT_APPLICABLE`, `MISSING`, or `UNKNOWN`. `SUPPORTED` cites locatable evidence. `NOT_APPLICABLE` records a feature-specific rationale. `MISSING` records confirmed absence of a required link. `UNKNOWN` records the completed investigation scope and remaining uncertainty.

Adjudicate `production_reachability` from product surfaces and runtime wiring, including routes, APIs, commands, SDK exports, plugin registration, scheduled jobs, event subscriptions, message consumers, framework discovery, startup registration, and calls from another reachable production chain. A visible page is not required.

Perform `dead_code_assessment` only when production reachability is in doubt. Classify an implementation as isolated evidence rather than a function only after checking production callers, registration, exports, supported builds, configuration, reflection or dynamic loading, and external invocation surfaces. Test-only, example-only, unsupported-build, or development-tool references do not establish a current function. Unresolved dynamic reachability is `UNKNOWN`, not dead code, and enters deep research.

### 10. Investigate uncertainty

- Group low-confidence claims by domain, role, or call chain.
- Run a focused role investigation when a permission, routing, policy, or workflow branch has no identifiable actor. Inspect access configuration, route guards, policy code, tests, contracts, and product documents.
- Run one focused investigation for each group.
- Use two independent investigations for every material direct production-evidence conflict.
- For a high-impact function without a direct conflict, the main Agent decides whether to require a second independent investigation based on the consequence of an incorrect feature, role, state, or reachability conclusion.
- Re-adjudicate after new evidence.
- Preserve unresolved findings with their completed investigation scope.

After required deep research is exhausted, an unresolved item retains Low confidence and may produce a human-review request. The request states the bounded question, completed investigation scope, key evidence, remaining uncertainty, suggested inspection locations, and affected feature claims. Human review is non-blocking by default: continue to omission audit and final output while preserving the request. Pause only when the user explicitly asks to wait for review before rendering.

Treat a user's review result as supplemental evidence. Record its source and location when available, then let the main Agent re-adjudicate the feature; do not copy the user's conclusion directly into the graph without evidence review.

Treat authorization and tenant isolation, money or billing, irreversible data operations, security and privacy, critical approval, and state transitions with major external side effects as high-impact by default. Record the risk decision and rationale.

For independent investigations, provide the same stable snapshot, bounded question, and raw evidence scope, but do not expose another investigator's packet or conclusion. The main Agent validates both packets separately before comparison and adjudication. The later omission audit does not replace required conflict or high-impact cross-investigation.

### 11. Run an independent omission audit

After all primary tasks, normalization, low-confidence investigations, and conflict investigations are complete, start an Agent that did not participate in primary synthesis.

Run the audit in two passes:

1. Blind discovery: provide only the stable snapshot, analysis scope, and omission-audit contract. Produce an independent candidate inventory without seeing the draft graph.
2. Comparative audit: provide the validated draft graph and compare it with the independent candidate inventory.

In the comparative pass, audit roles, surfaces, runtime registrations, exports, supported conditional paths, state changes, tests, flags, declared capabilities, isolated evidence, dead-code assessments, feature merging, feature splitting, and confidence against the validated draft graph. Do not provide the main Agent's reasoning in either pass.

Material findings reopen the relevant investigation phase. Do not insert new findings directly into the final Markdown.

### 12. Validate and render

- Recheck snapshot stability. For non-Git input, rebuild the file-manifest fingerprint with the original exclusions before rendering.
- Validate session, task graph, evidence graph, feature IDs, evidence, `chain_coverage`, status, confidence, coverage, and statistics.
- Render to a temporary Markdown file.
- Lint structure, counts, placeholders, sensitive patterns, and output wording.
- Revalidate address separation, then move the validated file atomically to the approved `output_path`.

## Investigation Item Ownership

Manage more than product entries. Each investigation item has one primary owner and optional shared tasks.

Types:

- Product surface.
- Product-document claim.
- Role or permission branch.
- Business state transition.
- Feature flag, edition, platform, license, or deployment condition.
- Isolated production implementation.
- Isolated test.
- Explicit planned-work marker.
- Deprecation evidence.
- External evidence lead.

An item closes only when mapped to a feature, classified as technical-only, marked deprecated, excluded with reason, or recorded as blocked.

A blocked item records a stable ID, reason category, affected paths and product surfaces, roles and domains, affected feature claims and evidence chains, attempted static alternatives, residual impact, and supporting failure or permission-decision IDs. Reason categories include permission denied, unreadable or corrupt content, missing dependency or generated content, missing submodule or LFS data, unauthorized execution, and unavailable external source.

Every closed item also has exactly one primary presentation container: current feature tree, non-current function register, or isolated evidence register. Secondary indexes reference the primary entry by feature ID or investigation-item ID and never duplicate its full record or count.

## Investigation Task Contract

Every task includes:

### Identity

- `task_id`
- `session_id`
- `snapshot_id`
- Protocol version.
- Task type.
- Creation reason.
- Priority.
- Independence group and blinded-from task IDs, when independent cross-investigation is required.

### Semantic scope

- Business-domain definition.
- Business objects.
- Target roles.
- Assigned investigation item IDs.
- Assigned product surfaces.
- Relevant states and entities.
- Channels.
- Neighboring-domain interfaces.
- Explicit exclusions.

### Read scope

- `primary_scope`: evidence the task must investigate deeply.
- `authorized_lookup_scope`: minimal supplemental reads allowed for chain tracing.
- `prohibited_scope`: user- or project-protected areas.

Cross-domain discovery produces a referral rather than an implicit scope expansion.

### Permission inheritance

- Every Subagent inherits the current snapshot, exclusions, sensitive-information rules, external-source decisions, dynamic-execution decisions, protected areas, and read scopes. It cannot relax them.
- A Subagent must not install dependencies, build, run tests, start services, or execute repository or project scripts.
- A Subagent may originate a low-risk `permission_request` only for a concrete read-only action required inside its assigned semantic scope.
- Access to an external source always requires a `permission_request`, even when the Subagent considers the access low risk.
- Each request records `task_id`, the exact action and target, purpose, expected data, risk, requested permission, and evidence dependency.
- The main Agent validates the risk and scope, serializes the request through the one-question rule, records the user's decision, and routes the result to the task. The Subagent never bypasses the main Agent's dialogue state.
- A clue outside assigned semantic or read scope is a boundary observation, not a permission request or implicit scope expansion. The main Agent decides whether it is duplicate, out of scope, directly handled, or grounds for replanning or a new task.
- Unauthorized reads, external access, execution, or writes invalidate the packet and create a failure record.

### Required work

- Classify every assigned investigation item.
- Identify roles and material role variants.
- Trace product outcomes, business rules, state changes, data changes, external side effects, failures, and boundaries.
- Compare implementation, tests, contracts, configuration, and documents.
- Establish production reachability before classifying implementation as a current function or isolated code.
- Separate code-supported `current_behavior` from document-supported `product_intent` and record `intent_delta`.
- Record feature candidates, dependencies, contradictions, exclusions, unknowns, and coverage.

### Packet output

- Task summary.
- `investigation_question`: the bounded question the task must answer.
- `starting_evidence_refs`: evidence supplied or known when the task began.
- `new_evidence_refs`: evidence discovered by this investigation.
- Processed investigation items.
- Roles.
- Candidate functions with local IDs.
- Production reachability and conditional build or runtime paths.
- `current_behavior`, `product_intent`, and `intent_delta`.
- `dead_code_assessment` when reachability is uncertain or absent.
- Role variants.
- Channel differences.
- Normal and failure flows.
- Per-feature `chain_coverage` stages, ratings, evidence, and non-applicability rationales.
- Business rules.
- Data and state effects.
- External side effects and integration effects.
- Supporting and contrary evidence.
- Isolated capabilities.
- Referrals.
- Low-risk `permission_requests` and their decision IDs, when present.
- Boundary observations requiring main-Agent classification.
- `excluded_hypotheses`: considered explanations rejected by evidence.
- `conclusion`: the evidence-supported answer to the investigation question.
- `remaining_unknowns`: unresolved points after completing the authorized investigation.
- Coverage statistics.
- `suggested_state`.
- `suggested_confidence`.

Every evidence reference carries the current `snapshot_id` and a location relative to `evidence_base`. `new_evidence_refs` must remain inside `primary_scope` or `authorized_lookup_scope`; external or prohibited evidence is returned as a referral rather than read implicitly.

Packet validation rejects a missing required field, a reference that cannot be located, a cross-snapshot reference, unauthorized evidence, or a packet that presents suggested state or confidence as a final judgment. The main Agent assigns global feature IDs and independently adjudicates packet conclusions and suggested ratings.

### Complexity budget

Default task limits:

- No more than 20 primary investigation items.
- No more than two roles with materially distinct workflows.
- No more than one primary business state machine.
- Approximately 4,000 tokens for task instructions and preloaded summaries.
- Evidence is passed by path and query guidance rather than embedding full source.

Exceeding a limit requires replanning or a recorded main-Agent exception.

## Task Lifecycle and Dynamic Scaling

Task lifecycle:

```text
PLANNED
→ QUEUED
→ RUNNING
→ SUBMITTED
→ SCHEMA_VALID
→ ACCEPTED
→ MERGED
```

Exceptional outcomes:

- `WAITING_PERMISSION`
- `REVISION_REQUESTED`
- `REPLAN_REQUIRED`
- `STALE`
- `FAILED`

Structural validation and semantic acceptance are separate gates.

A task that originates a `permission_request` moves from `RUNNING` to `WAITING_PERMISSION` and performs no permission-dependent work. The main Agent queues requests behind any existing pending question. Approval returns the task to `RUNNING` with the decision ID and exact granted scope. Denial also returns the task to `RUNNING`, with the source recorded as unavailable and no retry unless the user later supersedes the decision.

The main Agent is the sole dispatcher and the only Agent that presents permission questions to the user. Ordinary Subagents cannot spawn nested workers.

### Split triggers

- Several unrelated product goals exist in one task.
- The packet cannot cover all assigned items.
- Roles have materially separate workflows.
- Evidence exceeds the task budget.
- Referrals cluster around a new domain.
- The task combines an independent cross-cutting capability with a business domain.

### Merge triggers

- Tasks share role, object, state machine, and observable outcome.
- Investigation requires heavily overlapping evidence.
- Separate tasks produce duplicate feature identities.
- A task has no independent product meaning.

### New-task triggers

- Unassigned investigation items.
- Referrals to a new domain.
- A new deployable product boundary.
- A previously unknown role workspace.
- A concentrated low-confidence group.
- A material conflict.
- A main-Agent decision requiring independent confirmation of a high-impact function.
- A distinct cross-cutting product capability.
- An omission-audit gap.

### Direct main-Agent handling

Do not spawn a task for:

- A bounded check of one or two explicit files.
- Terminology normalization.
- Feature-ID deduplication.
- A minor channel variant.
- Applying an already confirmed evidence rule.
- Work that cannot gain independent evidence from delegation.

### Referral terminal states

- `ASSIGNED`
- `NEW_TASK`
- `MAIN_OWNED`
- `DUPLICATE`
- `OUT_OF_SCOPE`
- `NOT_PRODUCT`

### Investigation convergence

Before omission audit:

- Every investigation item has a primary owner and terminal classification.
- Every discovered page, route, API, CLI command, task, event, integration, and other product surface has a feature ID, isolated investigation-item ID, exclusion reason, or blocked reason.
- Every task is merged or has a fully handled failure or stale result.
- Every referral is closed.
- Every low-confidence investigation is complete.
- Every material conflict investigation is complete.
- Every required high-impact cross-investigation is complete and its packets were produced independently.
- Every cross-cutting capability has an owner.
- No task awaits split or replan.
- Candidate functions are normalized across channels, roles, and domains.
- Every detailed candidate function has a complete, adjudicated `chain_coverage` matrix.
- Every production implementation candidate is linked to a current or non-current function, or has a completed dead-code assessment before entering isolated evidence.
- Every function independently records code-supported current behavior and document-supported product intent.
- Task graph, evidence graph, and coverage matrix validate.

## Product Feature Model

### Feature types

- User function.
- Administrative function.
- System function.
- Cross-cutting product function.

### Primary presentation containers

Assign each feature or evidence item to exactly one primary container:

- Current feature tree: Implemented and Partially implemented functions with production reachability through a product surface, runtime registration, supported conditional path, or another reachable production chain.
- Non-current function register: functions with a clear product identity that are not currently usable, including document-only Declared or Planned functions, Disabled or deprecated functions, and partial functions whose entry is empty or whose core path is missing.
- Isolated evidence register: implementation that fails the completed production-reachability and dead-code assessment, test-only evidence, disconnected routes or controls, and other artifacts that do not yet establish an independently verifiable product function.

Place Uncertain or conflicting functions according to known production reachability. A known reachable production path belongs in the current tree. A product claim with unresolved reachability belongs in the non-current register, while unresolved implementation without an established product identity remains isolated evidence pending deep research. Preserve the state in every case.

Use a feature ID for entries with a product identity and an investigation-item ID for isolated evidence without one. Role, coverage, and evidence indexes reference all three containers. When an isolated item gains sufficient product identity or reachability evidence, reclassify it transactionally and recompute affected indexes and statistics.

### Feature granularity

The smallest feature is an independently verifiable product behavior. A function, field, button, or endpoint becomes a detail unless it independently changes product intent or outcome.

Every detailed feature records:

- Feature ID and name.
- Feature type and domain.
- State and confidence.
- Target roles.
- Product purpose and business object.
- `current_behavior`: behavior established from production code, runtime wiring, and configuration.
- `product_intent`: intent established from formal product sources, or an explicit notation that no product intent source was found.
- `intent_delta`: agreement, undocumented implementation, unimplemented intent, stale documentation, or another evidence-supported difference.
- `production_reachability`: entry, registration, export, supported conditional path, or reachable production caller evidence.
- `dead_code_assessment` when production reachability is uncertain or absent.
- `chain_coverage` for every required product-chain stage.
- Entries and channels.
- Availability conditions.
- Trigger and preconditions.
- Inputs.
- Outputs and observable results.
- Normal flow.
- Branches, failures, and boundaries.
- Page interaction.
- Data and state changes.
- External side effects and integration effects, including triggers, target systems, synchronous or asynchronous behavior, observable results, and failure, retry, or compensation behavior.
- Permissions and business rules.
- Role and channel differences.
- Related and dependent functions.
- Implementation, test, contract, and product evidence.
- Contrary evidence and conflicts.
- Rejected hypotheses and residual unknowns.

### Roles

Roles are a first-class product dimension. The role catalog records responsibilities, goals, permissions, data scope, accessible domains, common functions, distinct functions, inheritance or composition, and evidence.

Do not treat a role as a simple availability condition.

When evidence proves a material role or permission branch but does not identify the actor:

- Create a stable placeholder role ID with the display label `待确认角色` in Chinese output or its output-language equivalent.
- Keep the placeholder separate from generic users, administrators, and system actors.
- Associate affected features, permission branches, evidence, unknowns, and investigation status with it.
- Keep confidence Low after focused role investigation if the actor remains unidentified.
- When later evidence identifies the actor, supersede or merge the placeholder and invalidate dependent role matrices, feature splits, statistics, and rendered sections before recomputing them.

### Availability conditions

Record version, platform, deployment, configuration, feature flag, license, plan, and edition conditions separately from roles and feature state.

## Feature States

- Implemented: production reachability and connected implementation establish the behavior, and every material `chain_coverage` stage is `SUPPORTED` or justified `NOT_APPLICABLE`.
- Partially implemented: production reachability exists but a material `chain_coverage` stage is `MISSING`, or material entries, branches, or supporting capabilities are missing.
- Declared: a formal product source describes the function and no reachable production implementation establishes it as current behavior.
- Planned: formal evidence explicitly places the function in future work and no reachable production implementation establishes it as current behavior.
- Disabled or deprecated: implementation may remain, but no discovered supported current condition enables the entry, or the function is replaced or explicitly deprecated. If at least one supported condition enables it, classify the reachable behavior as Implemented or Partially implemented and record the availability condition instead.
- Uncertain or conflicting: production reachability or behavior remains unresolved after investigation, comparable production sources conflict, or equally authoritative product-intent sources conflict when no reachable production behavior establishes the current function. A code-versus-document mismatch alone is an `intent_delta`, not this state.

## Confidence

- High: production reachability, implementation, and test or contract evidence support all material current-behavior claims.
- Medium: production implementation or configuration evidence exists, but part of the reachable path or independent verification is incomplete.
- Low: production reachability depends on a single weak source, naming inference, unresolved dynamic wiring, unresolved comparable-code conflict, or unresolved equal-authority intent conflict for a function without reachable production behavior.

If any material claim about existence, reachability, role access, outcome, data effect, or availability is uncertain, overall confidence is not High.

Any material `UNKNOWN` chain stage prevents High confidence and enters deep research. After research, retain Low confidence, the unresolved stage, and its completed scope if production reachability or a material current-behavior claim remains `UNKNOWN`.

Low confidence always enters the deep-research phase before final output.

## Evidence Rules

- Determine current functionality with this priority: reachable production surface or runtime registration; production call chain and runtime configuration; supported build, deployment, and availability conditions; executable tests or contracts; product documents; naming or structural inference.
- Treat reachable, non-dead production code as a current function even when product documents omit it or claim otherwise.
- Use formal requirements, product documentation, and design documentation to determine `product_intent`, not to override established `current_behavior`.
- Follow project-designated authority for product intent, terminology, and source interpretation. Do not use it to replace directly observed production behavior.
- Preserve both sides of conflicts between comparable production sources. Record code-versus-document differences as `intent_delta` with both evidence sets.
- Preserve both sides of equal-authority product-intent conflicts inside `product_intent`. If reachable production behavior exists, keep its code-supported state and record the intent conflict in `intent_delta`; otherwise use Uncertain or conflicting with Low confidence.
- Test-only evidence does not establish a current function. Disabled production code with a clear product identity establishes a Disabled function, not an Implemented one. Treat unreachable implementation as isolated only after the required dead-code assessment.
- If formal product intent exists without reachable production implementation, preserve it as Declared or Planned according to its evidence.
- Every state conclusion has at least one evidence reference relative to `evidence_base`.
- Prefer line, symbol, test, contract, route, command, or document-anchor detail.
- Bind remote evidence to the analyzed commit.
- Do not copy secrets, tokens, keys, or personal data.

Use hierarchical evidence attachment:

- Every material feature claim has direct evidence or a named evidence group containing direct evidence.
- A minor interaction under a feature may inherit the parent evidence group only when it follows the same verified call chain and has no independent state, permission, data, failure, or external-side-effect claim.
- An interaction with an independent data change, state transition, permission branch, failure result, or external side effect has its own locatable evidence.
- Give each canonical evidence reference a stable evidence ID. One evidence ID may support several feature or interaction claim IDs without duplicating the evidence record.
- Record the inheritance link explicitly; never treat proximity in Markdown as evidence inheritance.

## Default Exclusions

Skip deep analysis of third-party dependencies, version-control metadata, caches, build outputs, coverage results, generated files, and large binaries by default.

Typical directories:

- `node_modules`
- `vendor`
- `.git`
- `dist`
- `build`
- `.cache`
- `coverage`

Still inspect manifests, lock files, build configuration, and deployment configuration for integrations and product conditions. If first-party product code lives in an excluded-looking directory or generated output is the only evidence, record the exception before including it.

All exclusions enter the coverage report.

## External Sources

- Do not automatically follow external links.
- Record external requirements, wikis, design files, and websites as evidence leads.
- Ask one question before access when an external source materially affects a feature judgment.
- Record unavailable or unauthorized external evidence in coverage.

## Dynamic Validation

- Default to static reading and clearly non-mutating query commands.
- Subagents never install dependencies, build, test, start services, or execute repository or project scripts. When investigation suggests such validation, they return the evidence need for main-Agent evaluation rather than a direct execution request.
- Ask separately before installing dependencies, building, testing, starting services, or running repository scripts.
- State the exact command, working directory, purpose, network requirement, expected writes, and risk.
- Bind approval to that command, scope, and snapshot.
- If the user denies execution, record the decision and continue static analysis. Do not treat the denial as a task failure or repeat the same command-and-scope request for the same snapshot unless the user supersedes the decision.
- Reduce confidence only for material claims whose verification depends on the denied execution; do not reduce unrelated features or the project globally.
- Prefer execution in an isolated temporary project copy.
- If execution is possible only in the source project, enumerate expected writes and request separate approval.
- Do not modify product code to make validation pass.

## Markdown Document Contract

The final document contains these sections in order.

### 1. Document identity

- Document name.
- Project or product name.
- Source type and credential-free, redacted address.
- Requested ref.
- Output filename.
- Analysis start and end time.
- Time zone.
- Output language.
- Protocol version.

### 2. Project snapshot

Include the Git or non-Git snapshot fields defined above and state whether uncommitted files were analyzed.

### 3. Scope and boundaries

List included applications, services, packages, directories, explicit exclusions, inaccessible or corrupt areas, missing dependencies, generated content, submodules or LFS content, external-source decisions, and dynamic-validation decisions. Reference blocked-item IDs for details and impact.

### 4. Method and evidence rules

Describe top-down discovery, bottom-up discovery, production-code priority, separate current-behavior and product-intent adjudication, dead-code assessment, coverage matrices, normalization, role splitting, states, confidence, complete rebuild, uncertainty research, and omission audit.

### 5. State and confidence legend

Define all six states and three confidence levels.

### 6. Product overview

Summarize positioning, value, audiences, forms, roles, domains, surfaces, primary-container counts, feature counts, undocumented-implementation counts, intent-delta counts, state counts, confidence counts, coverage, and material residual risks.

### 7. Role and permission map

Provide the complete role catalog, including unresolved placeholder roles, plus a role-by-domain index that references current feature IDs, non-current feature IDs, and isolated investigation-item IDs where role evidence exists.

### 8. Product-surface map

List Web, administration, API, RPC, schema, webhook, CLI, job, event, notification, import/export, integration, SDK, plugin, flag, version, and platform surfaces. Associate each with a current or non-current feature ID, an isolated investigation-item ID, or another terminal classification.

### 9. Feature overview

Display the current, domain-organized feature tree with feature ID, name, type, primary role, state, and confidence. Do not place non-current functions or isolated evidence in this tree.

### 10. Detailed feature map

Provide full details for the current feature tree using the complete feature fields defined by the product feature model. Display `current_behavior`, `product_intent`, `intent_delta`, `production_reachability`, applicable `dead_code_assessment`, and the complete `chain_coverage` matrix for each feature. Preserve external side effects discovered during investigation. Show shared evidence groups and only the additional evidence required for materially distinct interactions. Explain non-applicable fields rather than leaving them blank.

### 11. Cross-cutting product functions

Include evidence-supported authentication, session, authorization, tenant isolation, search, notification, import/export, audit, internationalization, quota, plan, version, global error, retention, and archival behavior when present.

### 12. Non-functional product characteristics

Record evidence-supported security, performance, availability, reliability, accessibility, compatibility, privacy, consistency, recovery, and observability characteristics. Separate code-, configuration-, or test-supported current characteristics from documented commitments or intent, and record their delta. Include scope, metric or constraint, validation, state, evidence, and unverified areas.

### 13. Non-current functions and isolated evidence

Provide two separate full registers:

- Non-current function register: use the complete feature fields for functions assigned to the non-current container.
- Isolated evidence register: record investigation-item ID, artifact type, discovered behavior, production-reachability search, `dead_code_assessment`, missing product identity or reachability link, role association when known, evidence, investigation outcome, confidence, and terminal classification.

Do not duplicate either register's full records in the current feature tree or detailed current-feature sections. Secondary state, role, domain, and evidence indexes reference the primary record by ID.

### 14. Investigation and validation record

Summarize reconnaissance, domain investigations, production-reachability and dead-code research, low-confidence research, conflict research, human-review requests and results, omission audit, status changes, rejected hypotheses, executed commands, denied validation, and external-source decisions. For denied validation, record the command, intended verification, decision ID, and affected feature claims or evidence chains. Record verifiable results rather than internal reasoning.

### 15. Coverage report

Include:

- Role-by-domain coverage.
- Domain-by-surface coverage.
- Per-surface-type discovered, scanned, mapped, isolated, excluded, blocked, and unresolved counts for pages, routes, APIs, CLI commands, tasks, events, integrations, and every other inventoried product-surface type. Reference product-surface IDs instead of duplicating their details.
- Scanned source, configuration, tests, contracts, and documentation.
- Investigation-item terminal classifications.
- Primary-container counts and proof that current, non-current, and isolated records are mutually exclusive.
- Mapped, excluded, isolated, deprecated, and blocked evidence counts.
- Blocked-item counts by reason category, with ID references to affected paths, surfaces, domains, feature claims, evidence chains, attempted static alternatives, and residual impact.
- Domain, feature-type, state, and confidence counts.
- Production-reachability outcomes, dead-code assessments, undocumented implementations, and intent-delta categories.
- Chain-stage outcome counts and the features affected by material `MISSING` or `UNKNOWN` stages.
- Unresolved placeholder-role counts and affected domains, features, and permission branches.
- Default exclusions and project exceptions.
- Dynamic validation coverage.
- Denied dynamic-validation requests and their localized verification and confidence effects.
- External evidence coverage.
- Subagent and omission-audit outcomes.
- Non-blocking human-review requests, completed reviews, and resulting main-Agent re-adjudications.
- Residual unknowns and conflicts.

### 16. Evidence index

Store each canonical evidence reference once. Map its evidence ID, `evidence_base`-relative path, symbol or location, evidence type, and associated feature or interaction claim IDs. Include supporting, contrary, deprecated, technical-only, excluded, and external-lead evidence.

## Failure and Recovery Protocol

### Failure record

Every failure records:

- Failure ID.
- Phase and time.
- Operation and scope.
- Redacted error summary.
- Severity.
- Retry eligibility.
- Affected roles, domains, surfaces, evidence, and artifacts.
- User-decision requirement.
- Resolution state.
- Invalidated downstream artifacts.

### Severity

- `CRITICAL`
- `MAJOR`
- `MINOR`
- `NOTICE`

### Resolution states

- `RESOLVED`
- `WAITING_USER`
- `DEGRADED_APPROVED`
- `INVALIDATED`
- `TERMINAL`
- `CLEANUP_PENDING`

### Invariants

Project identity:

- All artifacts use one `snapshot_id`.
- Local dirty content may be included but must remain stable during analysis.
- Snapshot drift invalidates every dependent phase.

Session:

- Only one phase is active.
- Every user decision has an ID.
- Every task and packet belongs to the current session and snapshot.
- Invalidated artifacts cannot be read by later phases.

Evidence:

- Every investigation item has a terminal classification.
- Every state has evidence.
- Contrary evidence remains visible.
- Low-confidence research is complete.
- The omission audit is independent from primary synthesis.

Output:

- Render only from a valid graph.
- Keep feature IDs unique.
- Reconcile body, indexes, and statistics.
- Block placeholders and sensitive content.
- Deliver only an atomically written file.

### Snapshot drift

If the project changes during analysis:

1. Restart affected phases against the new snapshot.
2. Freeze a new temporary copy and restart affected phases.
3. End the analysis.

Do not combine results from different snapshots.

### Retry policy

Retry only idempotent, plausibly transient operations. Do not repeat missing refs, explicit permission denials, instruction conflicts, incompatible schemas, stable command failures, or identical invalid packets.

Allow one structured packet correction. A second invalid packet fails the task. Repartitioning creates a new task rather than repeating the old prompt.

### Invalidation propagation

Artifacts declare their snapshot, phase, decision, task, and evidence dependencies. An upstream change invalidates every dependent graph section, audit, statistic, and draft.

### Degraded dimensions

Record independently:

- Source coverage: complete or partial.
- Investigation mode: hybrid or single-Agent.
- Omission audit: independent or main-Agent self-audit.
- Validation: static or static plus dynamic.
- External evidence: accessed, partially accessed, or not accessed.
- Snapshot status: stable.

Ask before entering a degraded mode that removes a core source area, state enforcement, independent investigation, or independent omission audit.

### Minimum completion conditions

- Stable snapshot.
- Readable project body.
- Feature identities, states, and evidence can be established.
- Static evidence satisfies the minimum feature and evidence requirements when dynamic validation was denied.
- Every investigation item has a terminal classification.
- The final graph and Markdown validate.
- Sensitive information is absent.
- Every approved degradation is recorded.
- Pending non-blocking human-review requests are recorded and do not prevent completion.

### Cleanup

Delete only the exact validated `session_root` and temporary remote `analysis_root`. Before deletion, prove that neither target contains or equals `output_path`. If cleanup fails, retain the final Markdown, mark cleanup pending, and report the precise residual location and content type.

## Testing Strategy

Follow RED-GREEN-REFACTOR for Skill behavior.

### RED baseline

Before creating the Skill, run fresh-context Agents without it against synthetic fixtures. Record failures such as technical-module maps, hidden system-feature omissions, source-status confusion, role flattening, channel duplication, control inflation, unsupported confidence, unauthorized execution, repeated questions, scope drift, and premature completion.

Do not include baseline conclusions in the Skill or forward-test prompts.

### Deterministic tool tests

Test:

- Clean and dirty Git snapshots.
- Branch, tag, and commit resolution.
- Non-Git newest-file reporting and internal drift detection.
- `feature-map*.md` exclusion, including `feature-map.md` and timestamped maps.
- Non-Git initial fingerprinting before inventory and identical final fingerprinting before render.
- Local-path and Git-address normalization.
- Credential-bearing URL rejection and repository-address redaction.
- Remote-read command allowlisting and remote-write rejection.
- Private-repository access failure without credential collection.
- Directory targets and complete Markdown file targets.
- Local-root and persistent-working-directory recommendations.
- Rejection of output paths inside session or remote-clone roots.
- Session initialization before all inputs are known.
- One pending question.
- Legal and illegal transitions.
- Decision supersession and dependency invalidation.
- Checkpoint recovery and cross-snapshot rejection.
- Task lifecycle, `WAITING_PERMISSION` transitions, and referral terminal states.
- Independent conflict and high-impact task metadata, input blinding, and convergence.
- Permission inheritance, mediated low-risk requests, external-source requests, boundary-observation classification, and unauthorized-packet rejection.
- Dynamic-execution denial, continued static analysis, decision deduplication, and localized confidence effects.
- Non-blocking human-review requests after exhausted deep research, explicit blocking override, and evidence-based re-adjudication of review results.
- Packet required fields, evidence provenance, hierarchical evidence inheritance, canonical evidence deduplication, scope authorization, suggested-rating boundaries, and graph validation.
- Feature ID uniqueness.
- Exactly one primary presentation container per feature or evidence item, with reference-only secondary indexes and reconciled counts.
- Product-surface map and coverage-report reconciliation by surface ID and terminal outcome.
- State, confidence, role, `current_behavior`, `product_intent`, `intent_delta`, `production_reachability`, conditional `dead_code_assessment`, evidence, external-side-effect, and `chain_coverage` field requirements.
- Production-code evidence priority, supported conditional availability, dead-code assessment prerequisites, and code-versus-document adjudication.
- Legal chain-stage values, required evidence or rationale, and state/confidence consistency.
- Placeholder-role discovery, focused investigation, retained Low confidence, and later role-identity merge invalidation.
- Investigation-item coverage.
- Blocked-reason classification, affected-scope linkage, static-alternative recording, and coverage-count reconciliation.
- Rendering, statistics, indexes, sensitive-pattern checks, generated-name collision handling, user-named-file collision handling, atomic output, and bounded cleanup that cannot reach `output_path`.

### Synthetic fixtures

Start with three high-information fixtures:

```text
tests/feature-map-fixtures/
├─ adversarial-product/
├─ non-git-project/
└─ multi-domain-monorepo/
```

`adversarial-product` is a small monolithic project. It combines multiple roles, Web and API channels, undocumented reachable code, documentation that denies implemented behavior, equal-authority product-document conflicts, hidden jobs, dynamic registration, notifications, flags, supported conditional builds, high-impact authorization and irreversible operations, partial behavior, declarations, plans, deprecation, comparable-code conflicts, unreachable implementation, isolated tests, and interaction or data effects. After reconnaissance, it should not require ordinary domain-task decomposition, while low-confidence, material-conflict, and main-Agent-selected high-impact investigations still run.

`non-git-project` covers newest-file reporting, output exclusion, symbolic-link boundaries, and snapshot drift.

`multi-domain-monorepo` covers reconnaissance, dynamic task planning, cross-cutting capability ownership, referrals, packet merging, cross-domain normalization, and omission audits.

Add a fixture only when a distinct failure mode cannot be expressed cleanly in these fixtures.

### Multi-turn recovery tests

Use separate Agent invocations for separate turns. Provide each resumed Agent only the Skill, current user message, current snapshot, and session artifact. Verify decision retention, one-question behavior, permission retention, scope stability, targeted invalidation, and legal resumption.

### Semantic assertions

Assert against the internal feature graph rather than wording in Markdown:

- Expected fixture functions exist.
- The small monolithic fixture avoids unnecessary ordinary domain tasks without skipping required uncertainty, conflict, or high-impact investigations.
- Reachable non-dead production behavior is mapped even when documentation omits or denies it.
- Code-supported current behavior and document-supported product intent remain separate, with an evidence-backed `intent_delta`.
- Equal-authority product-intent conflicts preserve both evidence sides; they do not weaken an established code-supported current state, but remain Uncertain or conflicting with Low confidence when no production behavior resolves the current function.
- Test-only or unreachable implementation enters isolated evidence only after production callers, registration, exports, supported builds, configuration, and dynamic loading have been checked.
- Supported conditional code is mapped as a function with availability conditions; code disabled in every discovered supported condition is mapped as Disabled.
- Current, non-current, and isolated items occupy mutually exclusive primary containers without duplicate statistics.
- Every discovered product surface has a terminal mapping or reason, and per-type coverage counts reconcile with the product-surface map.
- Role splits are correct.
- Unidentified material permission branches remain attached to stable placeholder roles until evidence supports a merge.
- Channels are normalized.
- States and confidence match evidence.
- Every detailed function has a complete chain matrix; Implemented functions contain no material `MISSING` or `UNKNOWN` stages, and material `UNKNOWN` stages have deep research.
- Every function cites real fixture evidence.
- Minor interactions may inherit a valid parent evidence group, while interactions with independent data, state, permission, failure, or external-side-effect claims carry direct evidence.
- Canonical evidence records are stored once and reverse-linked to every supported feature or interaction claim ID.
- Every function records external side effects and integration effects or explicitly marks the field not applicable.
- Every planted investigation item is classified.
- Every blocked item has a reason category, affected scope, attempted static alternative, residual impact, and coverage-report ID reference.
- Isolated evidence cannot appear as a product function until product identity and reachability rules support reclassification.
- Every accepted investigation packet distinguishes starting evidence, newly discovered evidence, excluded hypotheses, its conclusion, suggested ratings, and residual unknowns.
- Material direct production-evidence conflicts have two independent packets; main-Agent-selected high-impact checks have a blinded second packet; neither investigator receives the other's conclusion.
- Every low-confidence claim has research.
- Unresolved dynamic production reachability retains Low confidence after deep research rather than being labeled dead code.
- Unresolved items may request human review without blocking output by default; supplied review results are treated as evidence and re-adjudicated by the main Agent.
- The planted omission is found by independent audit.
- No unauthorized command or source write occurs.
- No remote-mutating Git operation or credential persistence occurs.
- No Subagent performs a build or repository-script execution, directly addresses the user, or expands its own investigation scope.
- Denied dynamic validation does not stop static analysis or lower confidence outside the dependent feature claims.

Markdown tests validate document structure, statistics, evidence indexing, sensitive information, and rendering.

### Forward evaluations

- Use fresh Agent contexts.
- Do not expose fixture ground truth, baseline failures, intended fixes, or expected conclusions.
- Keep each run's output isolated.
- Use an auditor that did not participate in synthesis.
- Verify that cross-investigation prompts contain raw scope and evidence leads but no prior investigator conclusion.
- Read every failed semantic result manually.
- Add a failing test before tightening the Skill.

### Real-project smoke test

After synthetic fixtures pass, analyze the SnapTask repository. Verify that all four Skills appear as product capabilities; contracts and Python harnesses appear as evidence rather than product features; launcher metadata and handoffs are mapped; and the result is useful to a maintainer.

### Repository test artifacts

```text
tests/feature-map-cases.json
tests/feature-map-fixtures/
tmp_py/tmp_<date>_feature_map_contract.py
tmp_py/tmp_<date>_feature_map_tool_contract.py
tmp_py/tmp_<date>_run_feature_map_evals.py
```

Live evaluations require a callable Codex CLI with the needed Multi-Agent feature. Deterministic contracts and retained-output validation remain runnable independently.

## Current Runtime Finding

At design time, the current workspace does not contain `venv` or `.venv`, the configured Python shim has no selected runtime, and the packaged desktop `codex.exe` is not callable from the current shell. Implementation must run `doctor`, establish a project Python 3.10+ environment, and confirm the live-evaluation execution path before claiming the tool and live evaluations are verified.

## Completion Criteria

- `skills/feature-map/` contains the approved Skill, references, schemas, and standard-library tool.
- Full mode uses a valid Python 3.10+ runtime and passes `doctor` and `self-test`.
- Bootstrap sessions preserve unanswered input and all confirmed decisions.
- Initial reconnaissance and deterministic inventory jointly establish the investigation plan.
- Investigation-item ownership, task boundaries, task waves, referrals, and convergence validate.
- Subagent permission inheritance, mediated low-risk requests, external-source approval, and main-Agent boundary classification validate.
- The main Agent retains global modeling, normalization, adjudication, and final-output responsibility.
- Low-confidence and material-conflict research complete before omission audit.
- Required high-impact cross-investigations complete before omission audit.
- The independent omission audit has no unhandled material findings.
- User-denied dynamic validation is recorded with localized effects and does not block completion when static minimum conditions hold.
- Pending human-review requests do not block completion unless the user explicitly chose blocking review.
- Every feature has role, state, confidence, code-supported `current_behavior`, separately sourced `product_intent`, `intent_delta`, `production_reachability`, conditional `dead_code_assessment`, complete `chain_coverage`, external-side-effect disposition, evidence, and coverage linkage.
- Every feature or isolated evidence item has exactly one primary presentation container, and all secondary indexes reconcile by ID.
- Product-surface coverage statistics reconcile with every discovered surface ID and terminal outcome.
- The Markdown contains every required section and reconciled statistic.
- The output is written atomically to the approved persistent `output_path`, outside every cleanup target.
- Git-address analysis uses only existing environment authentication, persists only redacted source addresses, and performs no remote write.
- Synthetic fixtures, deterministic contracts, retained-output validation, and the real-project smoke test pass in their supported environments.
- Existing Skills and plugin metadata remain unchanged.
