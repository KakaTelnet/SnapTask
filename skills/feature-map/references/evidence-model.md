# Evidence Model

## Contents

- [Semantic feature identity and granularity](#semantic-feature-identity-and-granularity)
- [Primary containers](#primary-containers)
- [Feature and role records](#feature-and-role-records)
- [Executable normalization](#executable-normalization)
- [Current behavior and product intent](#current-behavior-and-product-intent)
- [Reachability, dead code, and chain coverage](#reachability-dead-code-and-chain-coverage)
- [State and confidence adjudication](#state-and-confidence-adjudication)
- [Evidence hierarchy, conflicts, and sensitivity](#evidence-hierarchy-conflicts-and-sensitivity)

## Semantic feature identity and granularity

Identify a feature by role or system actor + product goal + business object + observable result.
Use this identity for normalization and duplicate detection; do not use file, class, function,
endpoint, or control names as feature identity by themselves.

The smallest feature is an independently verifiable product behavior. Keep a function, field,
button, endpoint, validation, or message as a detail when it does not independently change product
intent or outcome. Promote an interaction when it owns a distinct goal, observable result, data
change, state transition, permission branch, failure result, or external side effect.

Normalize the same product outcome across Web, API, CLI, SDK, and plugin channels into one feature.
Preserve channel-specific entries, rules, failures, and implementation states as subdetails. Do not
merge similarly named channels when actor, goal, business object, or observable result differs.

Split role variants when role differences materially change the goal, workflow, approval authority,
data scope, state transition, or page structure. Preserve minor role differences within the common
feature and cite their distinct permission or presentation evidence.

Use one stable `feature_id` for product-identified entries. Use an investigation-item ID for
isolated evidence without product identity. Reclassification changes the container transactionally
without changing evidence IDs or inventing parallel identity fields.

## Primary containers

Assign each feature or evidence item to exactly one primary container. Reconcile IDs, indexes,
statistics, surface terminals, role matrices, and coverage after every reclassification.

Current feature tree contains reachable Implemented and Partially implemented functions. Require
production reachability through a surface, runtime registration, supported conditional path, or
another reachable production chain.

Non-current function register contains product-identified functions that are not currently usable.
This includes document-only declared or planned functions, disabled or deprecated functions, and
partial functions with an empty entry or missing core path.

Isolated evidence register contains implementation or artifacts that do not establish an
independently verifiable product function. Use it for test-only evidence, disconnected routes or
controls, unreachable implementation after the required assessment, unregistered assets, and
technical artifacts without a product link.

Place uncertain items by known reachability. Known reachable behavior stays in the current tree.
A product claim with unresolved reachability belongs in the non-current register. Unresolved
implementation without product identity remains isolated evidence. Preserve state and confidence
without using either as a substitute for container selection.

When isolated evidence gains product identity or reachability, reclassify it transactionally and
recompute dependent indexes and statistics. Preserve its evidence, investigation history, rejected
hypotheses, and coverage lineage.

## Feature and role records

Every detailed feature records feature_id, name, feature_type, domain, roles, system_actor,
product_goal, business_object, observable_result, surfaces, state, confidence, current_behavior,
product_intent, intent_delta, production_reachability, dead_code_assessment, chain_coverage,
availability_conditions, paths, interactions, data_state_effects, external_side_effects,
evidence_groups, evidence_refs, contrary_evidence_refs, coverage_refs, and unknowns.

Use the existing graph field names and shapes. Describe each feature's purpose, trigger,
preconditions, inputs, outputs, normal flow, branches, failures, boundaries, interactions,
permissions, business rules, related functions, and evidence inside those fields rather than adding
competing top-level schemas.

For every external side effect, record trigger, target system, synchronous or asynchronous
behavior, observable result, failure behavior, retry behavior, and compensation behavior. Treat
money, authorization, tenant isolation, irreversible operations, privacy, critical approvals, and
major external state transitions as high impact.

The role catalog records role_id, name, actor_type, responsibilities, goals, permissions,
data_scope, accessible_domains, common_features, distinct_features, evidence_refs, placeholder, and
investigation_status. Roles are a first-class product dimension. Availability, license, deployment,
and feature conditions belong elsewhere.

Create a stable placeholder role when a material role or permission branch is proven but the actor
remains unidentified. Use an output-language equivalent of "Role to be confirmed" as its display
label while retaining a stable role ID.

Keep a placeholder separate from generic users, administrators, and system actors. Attach affected
features, permission branches, evidence, unknowns, and focused investigation status. After focused
role investigation, keep confidence Low while the actor remains unidentified.

When evidence identifies the actor, supersede or merge the placeholder and invalidate dependent
role matrices, feature splits, statistics, and rendered sections before recomputing them. Preserve
the supersession evidence and do not silently rewrite prior investigation records.

## Executable normalization

`INITIALIZE_FEATURE_GRAPH_DRAFT` is a deterministic state action. It writes only the bound accepted
packets, canonicalized evidence coordinates, authoritative discovery bindings, metadata, and empty
product-semantic containers. It does not classify a capability, role, or surface and is never a
valid final graph by itself.

After initialization, `NORMALIZE_FEATURE_SURFACE` is the executable semantic unit. Normalize exactly
the named authoritative surface in one work cycle. Create or update its canonical product capability,
roles, structured details, terminal surface record, and any required investigation or isolated record.
Reuse an existing feature when another channel exposes the same product capability. Do not classify a
second surface in the same action. Checkpoint the edited graph, then obtain the next surface action.
Only after every authoritative surface has a terminal record may the workflow enter graph validation.

When a later accepted packet is absent from the current graph, `NORMALIZE_ACCEPTED_PACKET_DELTA`
precedes surface-by-surface work. Merge exactly that immutable packet in one semantic work cycle.
Preserve existing valid features and surfaces, update an existing capability when the packet adds an
omitted role, state, interaction, policy, chain stage, or evidence binding, and create terminals only
for genuinely new authoritative surfaces. Append the bound discovery source and canonicalize new
evidence once. Do not erase the first reconnaissance or rebuild the graph from the remediation packet.

Every accepted packet remains immutable inside `accepted_packets`; normalization deduplicates
product capabilities without rewriting Subagent evidence. Canonicalize cited evidence once, add
reverse claim links, and reconcile roles, discovered surfaces, the three primary containers,
investigation items, and coverage counts.

Use `item_templates` and `enum_contract` as the executable shape and vocabulary for every nested
record. Do not replace structured availability, interaction, evidence-group, conflict, input,
dependency, non-functional, reachability, or dead-code records with prose strings.

Every detailed feature also records `material_conflicts` and `high_impact_assessment`; the latter
binds the main-Agent risk decision, canonical risk categories, second-investigation decision, and
rationale. A material direct production-evidence conflict always produces two blinded tasks. A
high-impact feature without such a conflict follows its recorded second-investigation decision.

The normalization action is complete only after accepted packet evidence has been synthesized into
canonical evidence, roles, surfaces, current or non-current features, isolated evidence where
needed, terminal investigation items, reverse references, and reconciled coverage counts. Do not
validate or record the graph while it still contains template markers. First replace or remove
every illustrative record, classify every authoritative discovered surface to exactly one terminal,
and complete every required chain and evidence binding. Validation and transactional acceptance
occur in EVIDENCE_ADJUDICATION, not while normalization is still authoring the graph.

When `session-next` returns `REPAIR_GRAPH_MECHANICS`, run its exact command as one state action. The
deterministic tool may derive only canonical evidence reverse links, reconciled counts,
unambiguous feature-to-investigation-item coverage links, and owner-task assignment bookkeeping.
It must not choose feature identity, state, confidence, role meaning, terminal classification,
conflict materiality, or any other product semantics.

For `CORRECT_FEATURE_GRAPH`, correct every returned `validation_errors` entry in the same action,
then run `validate-graph` and checkpoint before responding. Preserve accepted packet bytes and all
unrelated validated semantic records during every correction; do not fix one error and defer the
rest when the complete deterministic error set is already available.

For `RECORD_VALID_FEATURE_GRAPH`, record `artifact_event_template` unchanged and checkpoint before
transitioning to deep research. The recorded digest binds the accepted graph; changing the graph
afterward requires revalidation rather than reusing that acceptance.

## Current behavior and product intent

Adjudicate `current_behavior`, `product_intent`, and `intent_delta` separately for every material
claim.

Production code, runtime wiring, runtime configuration, and supported build or deployment
conditions establish `current_behavior`. Product documents establish `product_intent`; they never
replace established reachable, non-dead production behavior.

Record no product-intent source found when formal sources are absent. Do not infer intent from
naming alone. Use project-designated authority to order product-intent sources and terminology, not
to replace observed production behavior.

Classify `intent_delta` with evidence-supported descriptions such as agreement, undocumented
implementation, unimplemented intent, stale documentation, or another explicit difference. A
code-versus-document mismatch is intent_delta rather than Uncertain or conflicting by itself.

Reachable, non-dead implementation remains current when a document omits or denies it. Preserve the
document as contrary intent evidence. Formal intent without reachable implementation becomes a
declared or planned non-current candidate according to the document's temporal claim.

Availability conditions include version, platform, deployment, configuration, feature flag,
license, plan, and edition and remain separate from roles and feature state. Record each condition's
supported value and evidence. A reachable supported condition prevents classifying the entire
function as disabled.

## Reachability, dead code, and chain coverage

Adjudicate `production_reachability` from routes, APIs, commands, SDK exports, plugin registration,
scheduled jobs, event subscriptions, message consumers, framework discovery, startup registration,
supported conditional paths, and calls from another reachable production chain.

Perform `dead_code_assessment` only when reachability is uncertain or absent. Before concluding
dead code, check `production_callers`, `registration`, `exports`, `supported_builds`,
`configuration`, `dynamic_loading`, and `external_surfaces`. Test-only, example-only,
unsupported-build, and development-tool references do not establish a current function. Unresolved
dynamic reachability stays `UNKNOWN` and enters deep research.

Every detailed feature has exactly eight chain_coverage stages:

1. `entry`
2. `role-and-permission`
3. `trigger-and-preconditions`
4. `business-rules`
5. `data-and-state-changes`
6. `external-side-effects`
7. `success-failure-and-boundary-results`
8. `test-or-contract-evidence`

Each stage is exactly SUPPORTED, NOT_APPLICABLE, MISSING, or UNKNOWN. A `SUPPORTED` stage cites
locatable evidence. A `NOT_APPLICABLE` stage records a feature-specific rationale. A `MISSING`
stage records confirmed absence of a required link. An `UNKNOWN` stage records completed scope and
remaining uncertainty.

Treat existence, reachable entry, role access, observable result, data and state effects,
availability conditions, and failure or boundary handling as separate material claims. Do not let
one supported chain stage stand in for another.

## State and confidence adjudication

Assign exactly one feature state:

| State | Adjudication rule |
| --- | --- |
| `Implemented` | Reachable connected behavior; every material chain stage is supported or justifiably not applicable. |
| `Partially implemented` | Reachability exists, but a material chain stage or core entry, branch, or support is missing. |
| `Declared` | Formal product intent exists without reachable current implementation. |
| `Planned` | Formal evidence explicitly places the function in future work without reachable current implementation. |
| `Disabled or deprecated` | No discovered supported current condition enables the entry, or replacement or deprecation is explicit. |
| `Uncertain or conflicting` | Reachability or behavior remains unresolved, comparable production sources conflict, or equal-authority intent conflicts remain without reachable behavior. |

Test-only evidence does not establish a current function. Disabled implementation with product
identity remains non-current. Unreachable implementation becomes isolated only after the complete
reachability and dead-code checks.

Assign exactly one confidence level:

| Confidence | Adjudication rule |
| --- | --- |
| `High` | Reachability, implementation, and test or contract evidence support every material current-behavior claim. |
| `Medium` | Production implementation or configuration exists, but part of the path or independent verification is incomplete. |
| `Low` | Reachability depends on weak inference, unresolved dynamic wiring, unresolved comparable-code conflict, or unresolved equal-authority intent conflict without reachable behavior. |

Any uncertain material claim about existence, reachability, role access, outcome, data effect, or
availability prevents High confidence. Any material UNKNOWN stage prevents High confidence and
enters deep research. Low confidence always enters deep research before final output.

After deep research, retain Low confidence, the unresolved stage, completed scope, key evidence,
and residual unknown when a material current-behavior claim remains unresolved. Human review may
follow as a non-blocking evidence request; it does not replace main-Agent re-adjudication.

## Evidence hierarchy, conflicts, and sensitivity

Prioritize reachable production surface or runtime registration, production call chain and runtime
configuration, supported build, deployment, and availability conditions, executable tests or
contracts, product documents, then naming or structural inference.

Use the hierarchy claim by claim. A lower-priority source can add detail or contrary evidence but
cannot erase a stronger current-behavior observation. A project-designated source can control intent
and terminology without replacing production facts.

Every material feature claim has direct evidence or a named evidence group containing direct
evidence. Give each canonical evidence reference one stable evidence_id and attach claim_ids without
duplicating the evidence record. One evidence record may support several claims.

An inherited interaction must share the same verified call chain and have no independent state,
permission, data, failure, or external-side-effect claim. Record the inheritance link explicitly.
An independent effect or branch requires its own locatable evidence.

Preserve both sides of comparable production conflicts and equal-authority product-intent
conflicts. If reachable behavior exists, keep its code-supported state and describe the intent
conflict in `intent_delta`. Without reachable behavior, retain the conflict in `product_intent` and
use uncertain state with Low confidence. Independent investigations receive the same stable
snapshot and raw scope without seeing each other's conclusions.

Every evidence path is relative to evidence_base and remote evidence is bound to the analyzed
commit. Prefer a symbol, line, route, command, contract, test, or document anchor. Record evidence
type, snapshot ID, claim IDs, and external-access decision bindings using existing graph fields.

Never copy secrets, tokens, keys, credentials, or personal data into evidence. Redact
credential-bearing addresses. Record sensitive evidence by safe location, type, and supported claim
without reproducing the value. External evidence requires its resolved typed decision and task,
action, and target bindings.
