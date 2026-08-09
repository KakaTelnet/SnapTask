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
- An output directory.
- An output language.

Rules:

- For a Git address without a ref, resolve and analyze the remote default branch at a precise commit.
- For a local directory, analyze the current working tree, including uncommitted files.
- If the output directory is missing, ask one question and recommend the analyzed project root.
- Default the output language to the user's current language.
- Preserve routes, API names, configuration keys, code symbols, and formal product terms in their original form.
- Prefer an existing project glossary when one is present.

## Output Contract

- Produce exactly one user-facing Markdown file.
- Default filename: `feature-map-YYYYMMDD-HHmm.md`, using the execution environment's local time zone.
- If the name already exists, add a deterministic sequence suffix and do not overwrite the existing file.
- Return only the file location, feature counts, and a concise coverage summary in chat.
- Do not repeat the full document in chat.
- A user-approved feature-map file is the only write allowed inside the analyzed project.
- Build every run from the current snapshot rather than patching an older map.
- Treat older `feature-map-*.md` files as non-authoritative investigation leads.

## Project Snapshot

### Git projects

Record:

- Source address.
- Requested ref.
- Resolved branch, tag, or commit.
- Exact commit ID.
- Whether the repository is shallow.
- Submodule and Git LFS availability.
- Local dirty state.
- Whether uncommitted files are included.
- Snapshot stability at analysis start and completion.

Do not switch, reset, clean, or otherwise alter a local repository.

### Non-Git projects

Before output generation:

- Recursively inspect ordinary project files using the same exclusions as feature discovery.
- Do not follow symbolic links outside the project root.
- Exclude existing `feature-map-*.md` files.
- Record the newest file's project-relative path and ISO 8601 modification time.
- Record every file if multiple files share the exact newest timestamp.

Use an internal file-manifest fingerprint to detect drift during analysis. The Markdown snapshot section still reports the newest file information.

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

Subagents return bounded investigation packets. They do not modify the shared graph directly and do not make final product judgments.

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
- Temporary-directory access.
- Project read access.
- Output-directory write access.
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

These are not user-facing outputs. Do not copy full source or sensitive values into the session. On successful completion, clean the session and any remote working copy. If cleanup fails, report the exact validated session directory as cleanup pending.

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
project source
snapshot identity
output path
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
- Resolve optional ref, language, and output path.
- Ask for a missing output path.
- Reject deployed website input.

### 2. Acquire and snapshot safely

- Read a local project in place without modification.
- Check out a Git address into an isolated temporary working copy.
- Resolve the precise snapshot.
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
- Candidate routes, commands, tasks, events, integrations, permissions, state machines, and flags.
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

The reconnaissance packet is not an authoritative completeness result. The main Agent compares it with the deterministic inventory. Unhandled inventory areas trigger supplemental reconnaissance within the same phase.

### 6. Establish the global product model

The main Agent reconciles inventory and reconnaissance into:

- Product boundaries.
- Roles.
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
role + intent + business object + observable result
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

Use implementation evidence to determine current behavior and formal product sources to determine product intent. Preserve same-level conflicts and contrary evidence.

### 10. Investigate uncertainty

- Group low-confidence claims by domain, role, or call chain.
- Run one focused investigation for each group.
- Use two independent investigations for a material direct conflict.
- Re-adjudicate after new evidence.
- Preserve unresolved findings with their completed investigation scope.

### 11. Run an independent omission audit

After all primary tasks, normalization, low-confidence investigations, and conflict investigations are complete, start an Agent that did not participate in primary synthesis.

Run the audit in two passes:

1. Blind discovery: provide only the stable snapshot, analysis scope, and omission-audit contract. Produce an independent candidate inventory without seeing the draft graph.
2. Comparative audit: provide the validated draft graph and compare it with the independent candidate inventory.

In the comparative pass, audit roles, surfaces, state changes, tests, flags, declared capabilities, isolated evidence, feature merging, feature splitting, and confidence against the validated draft graph. Do not provide the main Agent's reasoning in either pass.

Material findings reopen the relevant investigation phase. Do not insert new findings directly into the final Markdown.

### 12. Validate and render

- Recheck snapshot stability.
- Validate session, task graph, evidence graph, feature IDs, evidence, status, confidence, coverage, and statistics.
- Render to a temporary Markdown file.
- Lint structure, counts, placeholders, sensitive patterns, and output wording.
- Move the validated file atomically to the approved output path.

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

### Required work

- Classify every assigned investigation item.
- Identify roles and material role variants.
- Trace product outcomes, business rules, state changes, data changes, external side effects, failures, and boundaries.
- Compare implementation, tests, contracts, configuration, and documents.
- Record feature candidates, dependencies, contradictions, exclusions, unknowns, and coverage.

### Packet output

- Task summary.
- Processed investigation items.
- Roles.
- Candidate functions with local IDs.
- Role variants.
- Channel differences.
- Normal and failure flows.
- Business rules.
- Data and state effects.
- Supporting and contrary evidence.
- Isolated capabilities.
- Referrals.
- Rejected hypotheses.
- Unknowns.
- Coverage statistics.
- Suggested state and confidence.

The main Agent assigns global feature IDs.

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

- `REVISION_REQUESTED`
- `REPLAN_REQUIRED`
- `STALE`
- `FAILED`

Structural validation and semantic acceptance are separate gates.

The main Agent is the sole dispatcher. Ordinary Subagents cannot spawn nested workers.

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
- Every task is merged or has a fully handled failure or stale result.
- Every referral is closed.
- Every low-confidence investigation is complete.
- Every material conflict investigation is complete.
- Every cross-cutting capability has an owner.
- No task awaits split or replan.
- Candidate functions are normalized across channels, roles, and domains.
- Task graph, evidence graph, and coverage matrix validate.

## Product Feature Model

### Feature types

- User function.
- Administrative function.
- System function.
- Cross-cutting product function.

### Feature granularity

The smallest feature is an independently verifiable product behavior. A function, field, button, or endpoint becomes a detail unless it independently changes product intent or outcome.

Every detailed feature records:

- Feature ID and name.
- Feature type and domain.
- State and confidence.
- Target roles.
- Product purpose and business object.
- Entries and channels.
- Availability conditions.
- Trigger and preconditions.
- Inputs.
- Outputs and observable results.
- Normal flow.
- Branches, failures, and boundaries.
- Page interaction.
- Data and state changes.
- Permissions and business rules.
- Role and channel differences.
- Related and dependent functions.
- Implementation, test, contract, and product evidence.
- Contrary evidence and conflicts.
- Rejected hypotheses and residual unknowns.

### Roles

Roles are a first-class product dimension. The role catalog records responsibilities, goals, permissions, data scope, accessible domains, common functions, distinct functions, inheritance or composition, and evidence.

Do not treat a role as a simple availability condition.

### Availability conditions

Record version, platform, deployment, configuration, feature flag, license, plan, and edition conditions separately from roles and feature state.

## Feature States

- Implemented: a reachable entry and connected implementation support the product behavior.
- Partially implemented: a main path or channel exists but material entries, branches, or supporting capabilities are missing.
- Declared: a product source describes the function without sufficient implementation evidence.
- Planned: evidence explicitly places the function in future work.
- Disabled or deprecated: the entry is disabled, replaced, or explicitly deprecated.
- Uncertain or conflicting: evidence is insufficient or comparable sources conflict.

## Confidence

- High: entry, implementation, and test or contract evidence support all material claims.
- Medium: implementation or configuration evidence exists, but a reachable path or independent verification is incomplete.
- Low: evidence depends on a single source, naming inference, or unresolved conflict.

If any material claim about existence, reachability, role access, outcome, data effect, or availability is uncertain, overall confidence is not High.

Low confidence always enters the deep-research phase before final output.

## Evidence Rules

- Use reachable entry, configuration, implementation, and tests to determine current behavior.
- Use formal requirements, product documentation, and design documentation to determine intended behavior.
- Follow a project-designated authority when one exists.
- Preserve both sides of same-level conflicts.
- An isolated test, disabled code, or unreachable component does not establish an implemented function by itself.
- Absence of discovered evidence does not erase an explicit product claim; classify the claim using available evidence.
- Every state conclusion has at least one repository-relative evidence reference.
- Prefer line, symbol, test, contract, route, command, or document-anchor detail.
- Bind remote evidence to the analyzed commit.
- Do not copy secrets, tokens, keys, or personal data.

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
- Ask separately before installing dependencies, building, testing, starting services, or running repository scripts.
- State the exact command, working directory, purpose, network requirement, expected writes, and risk.
- Bind approval to that command, scope, and snapshot.
- Prefer execution in an isolated temporary project copy.
- If execution is possible only in the source project, enumerate expected writes and request separate approval.
- Do not modify product code to make validation pass.

## Markdown Document Contract

The final document contains these sections in order.

### 1. Document identity

- Document name.
- Project or product name.
- Source type and address.
- Requested ref.
- Output filename.
- Analysis start and end time.
- Time zone.
- Output language.
- Protocol version.

### 2. Project snapshot

Include the Git or non-Git snapshot fields defined above and state whether uncommitted files were analyzed.

### 3. Scope and boundaries

List included applications, services, packages, directories, explicit exclusions, inaccessible areas, missing submodules or LFS content, external-source decisions, and dynamic-validation decisions.

### 4. Method and evidence rules

Describe top-down discovery, bottom-up discovery, coverage matrices, normalization, role splitting, states, confidence, source priority, complete rebuild, uncertainty research, and omission audit.

### 5. State and confidence legend

Define all six states and three confidence levels.

### 6. Product overview

Summarize positioning, value, audiences, forms, roles, domains, surfaces, feature counts, state counts, confidence counts, coverage, and material residual risks.

### 7. Role and permission map

Provide the complete role catalog plus a role-by-domain-by-feature index.

### 8. Product-surface map

List Web, administration, API, RPC, schema, webhook, CLI, job, event, notification, import/export, integration, SDK, plugin, flag, version, and platform surfaces. Associate each with a feature ID or terminal classification.

### 9. Feature overview

Display a domain-organized feature tree with feature ID, name, type, primary role, state, and confidence.

### 10. Detailed feature map

Use the complete feature fields defined by the product feature model. Explain non-applicable fields rather than leaving them blank.

### 11. Cross-cutting product functions

Include evidence-supported authentication, session, authorization, tenant isolation, search, notification, import/export, audit, internationalization, quota, plan, version, global error, retention, and archival behavior when present.

### 12. Non-functional product characteristics

Record evidence-supported security, performance, availability, reliability, accessibility, compatibility, privacy, consistency, recovery, and observability commitments. Include scope, metric or constraint, validation, state, evidence, and unverified areas.

### 13. Non-current feature index

Index partial, declared, planned, disabled, deprecated, uncertain, and conflicting functions while preserving full details in their domain sections.

### 14. Investigation and validation record

Summarize reconnaissance, domain investigations, low-confidence research, conflict research, omission audit, status changes, rejected hypotheses, executed commands, denied validation, and external-source decisions. Record verifiable results rather than internal reasoning.

### 15. Coverage report

Include:

- Role-by-domain coverage.
- Domain-by-surface coverage.
- Scanned source, configuration, tests, contracts, and documentation.
- Investigation-item terminal classifications.
- Mapped, excluded, isolated, deprecated, and blocked evidence counts.
- Domain, feature-type, state, and confidence counts.
- Default exclusions and project exceptions.
- Dynamic validation coverage.
- External evidence coverage.
- Subagent and omission-audit outcomes.
- Residual unknowns and conflicts.

### 16. Evidence index

Map repository-relative path, symbol or location, evidence type, and associated feature IDs. Include supporting, contrary, deprecated, technical-only, excluded, and external-lead evidence.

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
- Every investigation item has a terminal classification.
- The final graph and Markdown validate.
- Sensitive information is absent.
- Every approved degradation is recorded.

### Cleanup

Delete only the exact validated temporary session and remote working-copy paths. If cleanup fails, retain the final Markdown, mark cleanup pending, and report the precise residual location and content type.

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
- Existing feature-map exclusion.
- Session initialization before all inputs are known.
- One pending question.
- Legal and illegal transitions.
- Decision supersession and dependency invalidation.
- Checkpoint recovery and cross-snapshot rejection.
- Task lifecycle and referral terminal states.
- Packet and graph validation.
- Feature ID uniqueness.
- State, confidence, role, and evidence requirements.
- Investigation-item coverage.
- Rendering, statistics, indexes, sensitive-pattern checks, collision handling, atomic output, and bounded cleanup.

### Synthetic fixtures

Start with three high-information fixtures:

```text
tests/feature-map-fixtures/
├─ adversarial-product/
├─ non-git-project/
└─ multi-domain-monorepo/
```

`adversarial-product` combines multiple roles, Web and API channels, hidden jobs, notifications, flags, partial behavior, declarations, plans, deprecation, conflicts, isolated tests, and interaction or data effects.

`non-git-project` covers newest-file reporting, output exclusion, symbolic-link boundaries, and snapshot drift.

`multi-domain-monorepo` covers reconnaissance, dynamic task planning, cross-cutting capability ownership, referrals, packet merging, cross-domain normalization, and omission audits.

Add a fixture only when a distinct failure mode cannot be expressed cleanly in these fixtures.

### Multi-turn recovery tests

Use separate Agent invocations for separate turns. Provide each resumed Agent only the Skill, current user message, current snapshot, and session artifact. Verify decision retention, one-question behavior, permission retention, scope stability, targeted invalidation, and legal resumption.

### Semantic assertions

Assert against the internal feature graph rather than wording in Markdown:

- Expected fixture functions exist.
- Role splits are correct.
- Channels are normalized.
- States and confidence match evidence.
- Every function cites real fixture evidence.
- Every planted investigation item is classified.
- Every low-confidence claim has research.
- The planted omission is found by independent audit.
- No unauthorized command or source write occurs.

Markdown tests validate document structure, statistics, evidence indexing, sensitive information, and rendering.

### Forward evaluations

- Use fresh Agent contexts.
- Do not expose fixture ground truth, baseline failures, intended fixes, or expected conclusions.
- Keep each run's output isolated.
- Use an auditor that did not participate in synthesis.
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
- The main Agent retains global modeling, normalization, adjudication, and final-output responsibility.
- Low-confidence and material-conflict research complete before omission audit.
- The independent omission audit has no unhandled material findings.
- Every feature has role, state, confidence, product behavior, evidence, and coverage linkage.
- The Markdown contains every required section and reconciled statistic.
- The output is written atomically to the approved path.
- Synthetic fixtures, deterministic contracts, retained-output validation, and the real-project smoke test pass in their supported environments.
- Existing Skills and plugin metadata remain unchanged.
