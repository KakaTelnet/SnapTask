# Output Contract

## Contents

- [Exact section order](#exact-section-order)
- [Document identity, snapshot, and scope](#document-identity-snapshot-and-scope)
- [Product model and primary containers](#product-model-and-primary-containers)
- [Detailed feature records](#detailed-feature-records)
- [Roles, surfaces, and cross-cutting views](#roles-surfaces-and-cross-cutting-views)
- [Investigation, review, and snapshot records](#investigation-review-and-snapshot-records)
- [Coverage reconciliation and blocked impacts](#coverage-reconciliation-and-blocked-impacts)
- [Canonical evidence index](#canonical-evidence-index)
- [Rendering and chat response](#rendering-and-chat-response)

## Exact section order

Render these sixteen second-level sections exactly once and in this order. Section headings match
the deterministic renderer; do not add, omit, rename, or reorder a second-level section.

| Section | Required purpose |
| --- | --- |
| `Document identity` | Document, project, source, timing, language, and protocol identity. |
| `Project snapshot` | Stable Git or non-Git snapshot identity. |
| `Scope and boundaries` | Included scope, exclusions, inaccessible areas, and decisions. |
| `Method and evidence rules` | Discovery, normalization, evidence, research, and audit method. |
| `State and confidence legend` | Six states and three confidence levels. |
| `Product overview` | Audiences, domains, surfaces, counts, coverage, and material risks. |
| `Role and permission map` | Complete role catalog and role-by-domain index. |
| `Product-surface map` | Every inventoried surface and its terminal reference. |
| `Feature overview` | Domain-organized current feature tree. |
| `Detailed feature map` | Complete current-feature records and chain matrices. |
| `Cross-cutting product functions` | Evidence-supported cross-domain product behavior. |
| `Non-functional product characteristics` | Current characteristics, commitments, deltas, and validation. |
| `Non-current functions and isolated evidence` | Two separate full non-current and isolated registers. |
| `Investigation and validation record` | Accepted packets, decisions, commands, research, audit, and review. |
| `Coverage report` | Reconciled coverage, counts, blocked impacts, and residual unknowns. |
| `Evidence index` | One canonical record per evidence ID. |

The current feature tree, non-current function register, and isolated evidence register are mutually
exclusive. Every feature or investigation item has one primary record; indexes point to IDs.

## Document identity, snapshot, and scope

`Document identity` records document name, project or product name, source type, credential-free
redacted source address, requested ref, output filename, analysis start and end time, ISO 8601 time
zone offsets, output language, and `protocol_version`.

`Project snapshot` records `snapshot_id`, kind, manifest digest, `analysis_root`, `evidence_base`,
stability at analysis start, and the final stability result. A Git snapshot also records commit ID,
resolved ref, dirty state, inclusion of uncommitted files, shallow status, submodule availability,
and Git LFS availability. A non-Git snapshot records the deterministic manifest identity, newest
relative paths, newest modification time, and identical initial and final exclusions.

`Scope and boundaries` records included applications, services, packages, and directories;
confirmed non-goals; default and project exclusions; inaccessible or corrupt areas; missing
dependencies or generated content; unavailable submodules or LFS objects; protected areas;
external-source decisions; dynamic-validation decisions; and blocked item IDs with localized
impact. Never expose credentials or copy sensitive source values.

`Method and evidence rules` states top-down and bottom-up discovery, production-code priority for
current behavior, separate product-intent adjudication, reachability and dead-code assessment,
role splitting, channel normalization, chain coverage, states, confidence, deep research,
independent investigations, and two-pass omission audit.

## Product model and primary containers

Render `current_features` as the current feature tree and detailed feature map. It contains only
reachable Implemented or Partially implemented functions, plus a reachable Uncertain or conflicting
function when its current production entry is established.

Render `non_current_functions` as its own full register. It contains functions with product
identity but no established usable current entry, including Declared, Planned, Disabled or
deprecated, missing-core-path partial functions, and unresolved product claims without proven
reachability.

Render `isolated_evidence` as a separate full register keyed by investigation item ID. Each record
shows artifact type, discovered behavior, production-reachability search, dead-code assessment,
missing product identity or reachability link, role IDs, evidence IDs, investigation outcome,
confidence, and terminal classification.

Primary container counts equal the lengths of `current_features`, `non_current_functions`, and
`isolated_evidence`. Feature count equals current plus non-current feature records. An item moved
between containers is reclassified transactionally before indexes, statistics, or Markdown are
regenerated.

## Detailed feature records

Every current and non-current feature stores the graph fields below. Preserve field names so the
validated graph remains the sole rendering input.

| Feature field | Rendered meaning |
| --- | --- |
| `feature_id` | Stable global feature identifier. |
| `name` | Product-facing feature name. |
| `feature_type` | User, administrative, system, or cross-cutting product function. |
| `domain` | Owning business domain. |
| `roles` | Target role IDs. |
| `system_actor` | System actor or null. |
| `product_goal` | Goal achieved for the actor. |
| `business_object` | Product object affected. |
| `observable_result` | Verifiable product result. |
| `surfaces` | Referenced product-surface IDs. |
| `state` | One of the six adjudicated feature states. |
| `confidence` | High, Medium, or Low. |
| `current_behavior` | Production-supported behavior. |
| `product_intent` | Formal product intent or explicit absence of an intent source. |
| `intent_delta` | Evidence-supported relationship between behavior and intent. |
| `production_reachability` | Entry, registration, export, condition, or caller evidence. |
| `dead_code_assessment` | Completed assessment when reachability is absent or uncertain, otherwise null. |
| `chain_coverage` | Eight ordered product-chain stages. |
| `availability_conditions` | Version, platform, deployment, flag, license, plan, or edition conditions. |
| `paths` | Evidence-base-relative implementation or product-source paths. |
| `interactions` | Material controls, actions, navigation, feedback, or results. |
| `data_state_effects` | Data changes and business state transitions. |
| `external_side_effects` | External targets, timing, results, failure, retry, and compensation. |
| `evidence_groups` | Explicit evidence-inheritance groups. |
| `evidence_refs` | Supporting canonical evidence IDs. |
| `contrary_evidence_refs` | Contrary canonical evidence IDs. |
| `coverage_refs` | Investigation-item IDs covered by the feature. |
| `unknowns` | Residual bounded unknowns after required research. |
| `material_conflicts` | Material comparable-production conflicts and their evidence. |
| `high_impact_assessment` | Main-Agent risk categories, second-investigation decision, and rationale. |

Every current and non-current feature renders all stored feature fields plus entries and channels,
trigger and preconditions, inputs, outputs and observable results, normal flow, branches, failures,
and boundaries, page interaction, permissions and business rules, role and channel differences,
related and dependent functions, rejected hypotheses, and residual unknowns.

Render all eight chain_coverage stages with stage, rating, material, evidence_refs, and rationale.
The stage order is entry; role-and-permission; trigger-and-preconditions; business-rules;
data-and-state-changes; external-side-effects; success-failure-and-boundary-results; and
test-or-contract-evidence. Explain a non-applicable detail explicitly instead of leaving a required
field blank.

Minor interactions may reference a verified parent evidence group only when they share the same
chain and add no independent state, permission, data, failure, or external-effect claim. A material
interaction receives its own claim and evidence link.

## Roles, surfaces, and cross-cutting views

The role catalog includes responsibilities, goals, permissions, data_scope, accessible_domains,
common_features, distinct_features, evidence_refs, placeholder, and investigation_status. Include
human and system actors and every unresolved placeholder role. The role-by-domain index lists
current feature IDs, non-current feature IDs, and isolated item IDs.

The product-surface map assigns every surface_id exactly one terminal_classification and one
terminal reference. Cover Web, administration, API, RPC, schema, webhook, CLI, SDK, plugin, job,
event, consumer, notification, import/export, integration, permission, flag, build, version,
platform, state-machine, data-effect, external-effect, and document surfaces found by inventory.

The role-by-domain and domain-by-surface indexes reference current feature IDs, non-current feature
IDs, or isolated investigation-item IDs without duplicating primary records. Feature overview
contains only current_features; non_current_functions and isolated_evidence appear only in their
separate full registers.

Cross-cutting product functions render evidence-supported authentication, session, authorization,
tenant isolation, search, notification, import/export, audit, internationalization, quota, plan,
version, global error, retention, and archival behavior when present.

Non-functional characteristics separate code-, configuration-, or test-supported current
characteristics from documented commitments or intent. Each record includes characteristic ID,
category, scope, current characteristic, product intent, delta, metric or constraint, validation,
state, evidence, and unverified areas.

## Investigation, review, and snapshot records

Record reconnaissance, accepted investigation packets, reachability and dead-code research, deep
research, conflict research, omission audit, rejected hypotheses, permissions, commands_observed,
external-source decisions, and human_review_requests with status and blocking state. Report
verifiable task summaries, conclusions, evidence, coverage, referrals, boundary observations, and
remaining unknowns; omit hidden chain-of-thought.

For dynamic validation, show the exact command, task and decision binding, intended verification,
observed result, denial or unresolved status, and localized feature or evidence-chain effect.
Subagent command records contain only allowed read-only observations. Main-Agent executions remain
separately permission-bound.

Human-review rows show `review_id`, `status`, `blocking`, bounded question, affected claim IDs, and
the resulting main-Agent re-adjudication when completed. Pending non-blocking reviews remain
visible and do not suppress the final output.

Record snapshot_id, snapshot kind, manifest digest, Git or non-Git identity fields,
stable-at-start status, and the final stability check. The final check uses the original snapshot
rules and exclusions immediately before publication.

## Coverage reconciliation and blocked impacts

Coverage reconciles primary_container_counts, feature_count, evidence_count, surface_counts,
blocked_counts, discovered_surface_ids, and discovery_source_refs with the rendered body and
indexes. Each `discovery_source_ref` binds source type, source ID, session ID, snapshot ID, artifact
revision, digest, and evidence IDs to the accepted inventory or packet.

Report role-by-domain, domain-by-surface, terminal, feature-type, state, confidence, reachability,
intent-delta, chain-stage, placeholder-role, dynamic-validation, external-evidence, subagent,
omission-audit, and review outcomes. Include:

- Discovered, scanned, mapped, isolated, excluded, blocked, and unresolved counts by surface type.
- Investigation-item terminal counts with item IDs.
- Mutually exclusive primary-container counts and feature IDs.
- Domain, feature-type, state, and confidence counts.
- Reachability outcomes, dead-code assessments, undocumented implementations, and intent deltas.
- Chain-stage rating counts and feature IDs affected by material `MISSING` or `UNKNOWN` stages.
- Placeholder-role counts and affected domains, features, and permission branches.
- Default exclusions, project exceptions, and manifest coverage.
- Denied or unresolved dynamic validation and its localized confidence effects.
- External evidence accessed, denied, unavailable, or retained only as a lead.
- Accepted Subagent packets, omission-audit outcome, human-review state, and residual conflicts.
- Snapshot stability at start and immediately before atomic publication.

Every blocked impact lists item ID, reason_category, affected_paths, affected_surfaces, roles,
domains, affected_claim_ids, evidence_chain_ids, attempted_static_alternatives, residual_impact,
and supporting_ids. Reconcile blocked counts by reason category with the detailed blocked item IDs.
Do not convert a blocked item into a project-wide confidence reduction when its impact is localized.

## Canonical evidence index

Store each canonical evidence reference exactly once in canonical_evidence. The index renders these
fields from the validated record:

| Evidence field | Rule |
| --- | --- |
| `evidence_id` | Stable unique canonical evidence identifier. |
| `snapshot_id` | Current graph snapshot identifier. |
| `path` | Evidence-base-relative path or approved external location. |
| `symbol` | Symbol, route, command, anchor, or null. |
| `line_start` | First locatable line or null. |
| `line_end` | Last locatable line or null. |
| `evidence_type` | Production, configuration, test, contract, product intent, contrary, or lead type. |
| `claim_ids` | One or more associated feature or interaction claim IDs. |

Evidence paths are relative to evidence_base and every claim link uses claim_ids rather than
duplicating evidence rows. Include supporting, contrary, deprecated, technical-only, excluded, and
external-lead evidence. External records also retain the approved decision, task, action, and
target binding required by the graph contract.

The evidence index sorts by `evidence_id`. Each evidence ID appears in exactly one index row even
when several features, interactions, roles, surfaces, packets, or coverage records reference it.

## Rendering and chat response

Render only from the validated snapshot and feature graph. Write a temporary draft, validate exact
section order, deterministic contents, graph reconciliation, snapshot stability, address
separation, placeholders, and sensitive patterns, then publish atomically to the approved
`output_path`.

Lint rejects a missing or duplicate evidence-index row, count mismatch, placeholder, sensitive
pattern, section-order change, or draft that differs from deterministic rendering. Re-run graph
validation and snapshot stability checks before publication. Preserve the published Markdown when
session cleanup later fails.

Final chat returns only output_path, feature counts, and a concise coverage summary. Do not repeat
the Markdown document in chat. Keep internal task packets, checkpoint state, failure details, and
reasoning out of the chat response unless a separate user request asks for diagnostic information.
