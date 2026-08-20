# Analysis Protocol

## Contents

- [Input and address confirmation](#input-and-address-confirmation)
- [Safe acquisition and snapshot](#safe-acquisition-and-snapshot)
- [Governance and deterministic inventory](#governance-and-deterministic-inventory)
- [Permission-bearing actions](#permission-bearing-actions)
- [Artifact lineage and transactional writes](#artifact-lineage-and-transactional-writes)
- [Failure, retry, and invalidation](#failure-retry-and-invalidation)
- [Degraded modes and completion](#degraded-modes-and-completion)
- [Final validation, render, and cleanup](#final-validation-render-and-cleanup)

## Input and address confirmation

Confirm an existing local directory or a credential-free Git repository address. Reject a
deployed product website as project input. Resolve the optional ref, output language, and
output target before acquisition. Default the language to the user's current language while
preserving routes, API names, configuration keys, code symbols, and formal product terms.

Keep project_source, analysis_root, session_root, output_path, and evidence_base as distinct
normalized addresses.

| Address | Required meaning |
| --- | --- |
| `project_source` | Normalized local directory or redacted Git address plus requested ref. |
| `analysis_root` | Absolute local root or isolated remote clone actually read. |
| `session_root` | Separate temporary root for internal state and intermediate artifacts. |
| `output_path` | Absolute persistent destination for the one Markdown output. |
| `evidence_base` | Root for relative project evidence paths; equal to `analysis_root`. |

Resolve and validate every address before use. Reject credential-bearing Git URLs. Keep
`output_path` outside `session_root` and any temporary remote `analysis_root`. For remote input,
recommend the current persistent working directory only after proving it is outside managed
temporary roots. Never place user-facing output in a remote working copy.

If the output target is absent, ask one question through the pending-question channel. Recommend
the project root for local input and the validated current persistent working directory for remote
input. Convert a supplied directory into the default timestamped name. Preserve a supplied `.md`
filename. Do not overwrite an existing file silently.

## Safe acquisition and snapshot

For local input, read the working tree in place, include stable uncommitted content, and never
switch, reset, clean, or otherwise alter the repository.

For Git-address input, resolve the requested ref or remote default branch to one exact commit in
an isolated temporary clone. Permit only remote read operations such as reference discovery,
clone, and fetch. Use repository access already configured in the environment. If access fails,
record the blocked scope and ask the user to configure access outside the Skill; never receive a
credential in conversation.

Record the credential-free source address, requested ref, resolved branch, tag, or commit, exact
commit ID, shallow status, submodule availability, Git LFS availability, dirty state,
uncommitted-content inclusion, and start and completion stability. Bind remote evidence to the
resolved commit.

Do not initialize missing submodules or Git LFS content without explicit user approval. Record
unavailable content under `MISSING_SUBMODULE_OR_LFS_DATA` and continue with unaffected sources.

For non-Git input, identify the snapshot with a deterministic ordinary-file manifest fingerprint
plus every newest project-relative path and its ISO 8601 modification time. Exclude external
symbolic-link targets and basenames matching `feature-map*.md`. Use identical exclusions for the
initial and final non-Git scans. Rebuild the fingerprint during `FINAL_VALIDATION`.

If drift occurs, choose one recorded resolution: restart affected phases on the new snapshot,
freeze a new temporary copy and restart affected phases, or end the analysis. Never combine
results from different snapshots. Invalidate all artifacts derived from the superseded snapshot.

## Governance and deterministic inventory

Read AGENTS.md, README files, contributor guidance, workspace configuration, and
project-designated sources of truth before interpretation. Record protected areas, instruction
conflicts, source authority, exclusions, and permission boundaries. Project governance controls
terminology and product-intent authority; it does not replace observed production behavior.

Build the inventory deterministically before product interpretation. Record applications,
services, packages, deployable units, manifests, lockfiles, first-party source, configuration,
tests, contracts, product documents, registrations, supported conditions, excluded content, and
inaccessible content. Inventory describes coverage candidates; it does not declare features.

Apply default exclusions consistently: third-party dependencies, version-control metadata,
caches, build outputs, coverage, generated files, and large binaries. Still inspect manifests,
lockfiles, build configuration, and deployment configuration. Record first-party exceptions and
all exclusions in coverage.

After inventory, run reconnaissance and compare its product topology and representative chains
against every inventoried source area. Route unhandled areas to supplemental reconnaissance before
establishing the global product model.

## Permission-bearing actions

The main Agent executes or mediates every permission-bearing action. The main Agent is the only
actor that validates a request, presents one pending question to the user, records the typed
decision, executes an approved action, and routes its result to dependent work.

Subagents never install dependencies, build, run tests, start services, execute repository or
project scripts, expand assigned scope, directly address the user, or access external sources
without approval. They return a bounded evidence need or permission request to the main Agent and
continue only after receiving a decision binding.

Ask separately before installing dependencies, building, running tests, starting services, or
running repository scripts. State the exact command, working directory, purpose, network need,
expected writes, and risk. Bind approval to the command, scope, task, and snapshot. A denial is a
localized validation decision, not a task failure; do not repeat the same request for the same
snapshot unless the user supersedes it.

External source access always requires an explicit user decision. Treat external links, wikis,
design files, websites, and remote requirements as leads until approved. Record the action, target,
scope, expected data, task, and resulting `EXTERNAL_ACCESS` decision. Keep unavailable or denied
external sources in coverage.

Prefer static reading and clearly non-mutating queries. Prefer approved execution in an isolated
copy. If execution can occur only in the source project, enumerate expected writes and request a
separate approval. Never modify product code to make validation pass.

Human review is non-blocking by default and occurs only after required deep research. Preserve the
bounded question, completed scope, evidence, residual uncertainty, and affected claims. Pause for
review only when the user explicitly approves a blocking review decision.

## Artifact lineage and transactional writes

Every internal artifact records session_id, snapshot_id, schema_version, producing_phase,
decision_dependencies, task_dependencies, and artifact_revision. Use the existing session and
graph field names; do not introduce alternate identity, dependency, or revision fields.

Register artifacts in `artifact_registry`. Ensure every task and accepted packet belongs to the
same `session_id`, `snapshot_id`, and `protocol_version`. Link graph coverage to the exact inventory
and accepted-packet artifact revisions and digests that produced it.

Write every state or output artifact transactionally: write a temporary sibling, validate it, then
replace the current artifact atomically. Increment `artifact_revision` through the state tool.
Invalid artifacts and artifacts with stale dependencies cannot be read by later phases.

Keep internal artifacts under `session_root`: session state, checkpoints, snapshot, inventory,
findings, graph, and draft. Do not copy full source files or sensitive values into the session.
Keep internal artifacts out of the analyzed project.

## Failure, retry, and invalidation

Every failure records failure_id, phase and time, operation and scope, redacted error summary,
severity, retry eligibility, affected roles, domains, surfaces, evidence, and artifacts,
user-decision requirement, resolution state, and invalidated downstream artifacts.

Classify severity as exactly one of:

- `CRITICAL`: analysis identity, state integrity, snapshot, or safe output cannot be preserved.
- `MAJOR`: a core source area or independent required check is lost.
- `MINOR`: bounded work is incomplete without invalidating unaffected conclusions.
- `NOTICE`: recoverable operational information with no material coverage loss.

Classify resolution as exactly one of:

- `RESOLVED`
- `WAITING_USER`
- `DEGRADED_APPROVED`
- `INVALIDATED`
- `TERMINAL`
- `CLEANUP_PENDING`

Retry only idempotent, plausibly transient operations. Do not retry a missing ref, explicit denial,
instruction conflict, incompatible schema, stable command failure, or identical invalid packet.
Permit one structured packet correction; a second invalid packet blocks that task. Repartitioning
creates a new task instead of replaying the old prompt.

An upstream change invalidates every dependent graph section, audit, statistic, and draft.
Propagate invalidation through declared decision, task, role, evidence, artifact, and snapshot
dependencies. Preserve contrary evidence and failure records while preventing invalid artifacts
from entering later phases.

## Degraded modes and completion

Record source coverage, investigation mode, omission audit, validation, external evidence, and
snapshot status as independent degradation dimensions.

| Dimension | Values |
| --- | --- |
| Source coverage | complete / partial |
| Investigation mode | hybrid / single-Agent |
| Omission audit | independent / main-Agent self-audit |
| Validation | static / static plus dynamic |
| External evidence | accessed / partially accessed / not accessed |
| Snapshot status | stable |

Ask for explicit approval before losing a core source area, state enforcement, independent
investigation, or independent omission audit. Do not collapse one degraded dimension into another.
Record the approving decision and localize its coverage and confidence effects.

Complete only with a stable snapshot, readable project body, supportable feature identities,
states and evidence, terminal classification for every investigation item, valid graph and
Markdown, no sensitive information, and every approved degradation recorded. Denied dynamic
validation may still complete when static evidence meets the minimum evidence contract. Pending
non-blocking human review does not prevent completion.

## Final validation, render, and cleanup

Treat the structured actions as the only legal executable path:

- `CAPTURE_INITIAL_SNAPSHOT`: write the returned `request_template` to the returned request path, run the returned `snapshot` command template, then run the returned `session-resume` template. Never substitute an evaluator or host source fingerprint for this canonical snapshot.
- `BIND_INITIAL_SNAPSHOT`: bind only the canonical `snapshot.json` named by the action.
- `RECORD_INITIAL_SNAPSHOT`: record the returned artifact event unchanged; only then transition to `GOVERNANCE`.
- `BUILD_INVENTORY`: run the returned deterministic `inventory` command arguments and do not synthesize inventory fields manually.
- `RECORD_INVENTORY`: record the returned artifact event unchanged; only then transition to `INITIAL_RECONNAISSANCE`.
- `RECORD_FINAL_VALID_FEATURE_GRAPH`: record the returned current-snapshot graph artifact unchanged. `SNAPSHOT_DRIFT` requires a new snapshot-bound analysis and forbids publishing stale findings.
- `RENDER_DRAFT`, `LINT_DRAFT`, and `PUBLISH_MARKDOWN`: execute the returned command arguments in that exact order. Publication is legal only after the current draft digest is registered as linted.

Validate the session, task graph, evidence graph, feature IDs, evidence, chain_coverage, state,
confidence, coverage, and statistics. Recheck snapshot stability, address separation, artifact
lineage, terminal classifications, container exclusivity, canonical evidence, sensitive patterns,
placeholder text, indexes, and counts.

Render and lint a temporary Markdown file before atomically moving it to output_path. Publish only
the validated bytes. Produce one user-facing Markdown file and return only its location, feature
counts, and concise coverage summary in chat.

Delete only the exact validated session_root and temporary remote analysis_root. Before deletion,
prove that each target is managed, disjoint from the final output, and does not contain it. Never
delete, overwrite, or include output_path in cleanup.

If cleanup fails, retain the final Markdown and record CLEANUP_PENDING with the exact validated
residual path. Report the residual content type and leave the successful output untouched.
