# Investigation Contract

## Contents

- [Reconnaissance and planning](#reconnaissance-and-planning)
- [Investigation-item ownership](#investigation-item-ownership)
- [Main-Agent task contract](#main-agent-task-contract)
- [Subagent packet contract](#subagent-packet-contract)
- [Permissions and hard boundaries](#permissions-and-hard-boundaries)
- [Task lifecycle, referrals, and waves](#task-lifecycle-referrals-and-waves)
- [Low-confidence and independent research](#low-confidence-and-independent-research)
- [Human review and omission audit](#human-review-and-omission-audit)
- [Convergence](#convergence)

## Reconnaissance and planning

After deterministic inventory, dispatch exactly one reconnaissance Subagent before any ordinary
domain Subagent. Bind it to the current `session_id`, `snapshot_id`, inventory artifact, exclusions,
read scopes, permission decisions, and sensitive-information rules.

Reconnaissance covers candidate products, roles, domains, surfaces, integrations, flags, and system
capabilities. Trace at least one representative end-to-end chain for every candidate domain. Each
representative chain follows product entry, role and permission, trigger and preconditions,
business rules, data and state effects, external effects, observable success or failure, and test
or contract evidence where present.

The packet reports product topology, roles, domains, product-surface candidates, representative
chains, evidence distribution, scanned and unscanned scope, conflicts, unknowns, and recommended
semantic boundaries. It is planning evidence, not an authoritative completeness result and not a
substitute for per-feature chain validation.

The main Agent compares the reconnaissance packet with deterministic inventory before deciding
fanout. Resolve inventory areas not represented by the packet during main-Agent reconciliation and
investigation planning. A small monolith may use zero ordinary domain Subagents after
reconnaissance. The main Agent sizes and partitions tasks by product semantics, never by file count
or directory layout.

Use domain, role, product goal, business object, state machine, product surface, or cross-cutting
capability as task boundaries. Keep feature-ID deduplication, cross-channel normalization,
cross-domain judgment, global role structure, and final state and confidence adjudication with the
main Agent.

## Investigation-item ownership

Inventory and reconnaissance create investigation items for product surfaces, product-document
claims, role or permission branches, business state transitions, availability conditions, isolated
production implementation, isolated tests, planned-work markers, deprecation evidence, and
external-evidence leads.

Every investigation item has exactly one owner_task_id. Secondary tasks may contribute evidence
but never replace the primary owner. Every item records item_id, item_type, owner_task_id,
terminal_classification, primary_container, and primary_id. Its `primary_id` resolves to exactly
one record in its declared primary container.

| Item terminal | Meaning |
| --- | --- |
| `MAPPED` | Product item mapped to a current or non-current feature. |
| `TECHNICAL_ONLY` | Evidence does not establish an independently verifiable product function. |
| `DEPRECATED` | Product item is explicitly non-current through deprecation. |
| `EXCLUDED` | Item is outside confirmed analysis scope with a recorded reason. |
| `BLOCKED` | Item cannot be resolved within authorized evidence and has a blocked-impact record. |
| `UNRESOLVED` | Authorized investigation is complete but material uncertainty remains. |

| Primary container | Runtime graph collection |
| --- | --- |
| `CURRENT_FEATURE` | `current_features` |
| `NON_CURRENT_FUNCTION` | `non_current_functions` |
| `ISOLATED_EVIDENCE` | `isolated_evidence` |

A BLOCKED item records the complete blocked-impact taxonomy and supporting IDs. The impact record
contains `reason_category`, `affected_paths`, `affected_surfaces`, `roles`, `domains`,
`affected_claim_ids`, `evidence_chain_ids`, `attempted_static_alternatives`, `residual_impact`, and
`supporting_ids`. Use only the blocked reason categories defined by the graph contract.

## Main-Agent task contract

Create tasks through `task-created` with `status` equal to `PLANNED`. Task protocol_version is
exactly 1.0 and every task belongs to the current session_id and snapshot_id. Use the current
session task shape without a parallel task schema.

Treat `session-next` as the executable authority for the next state action. When `session-next`
returns `event_template`, write that exact object to the event file and change only fields
explicitly marked for main-Agent input. The initial reconnaissance template uses `permissions` as
an object registry, never an array. Do not inspect `feature_map_tool.py` or a JSON schema to
discover an event or task payload during normal operation. A missing or unusable template is a
deterministic-tool failure to record; it is not a reason to reverse-engineer the implementation.

For `DISPATCH_SUBAGENT_AND_SUBMIT`, give the Subagent the returned `task` and `packet_template`;
fill every null semantic field from evidence, then persist `submission_event_template` exactly. For
`DISPATCH_SUBAGENT_WAVE_AND_SUBMIT`, dispatch one Subagent per `wave` item in the same work cycle.
Give each Subagent only its own task, packet template, item templates, and authorized scope; never
expose sibling packets or blinded findings. Persist every packet and exact submission event before
ending the cycle; do not partially submit a wave. The main Agent retains all cross-task comparison,
normalization, and adjudication.
For
`CORRECT_AND_VALIDATE_PACKET`, correct only the returned `validation_errors` against
`packet_template` and run `validate-packet` in the same bounded correction transaction. Treat
`correction_allowed_fields` as an exact allowlist and preserve every other field from
`rejected_packet_path`; the deterministic validator rejects a lossy replacement even when the
replacement is otherwise schema-valid.
Use every returned `packet_item_templates` object as the exact shape for repeated nested items;
replace its placeholder values but do not replace an object with a path string. Never run
`validate-packet` while the task is `RUNNING`: persist the packet and the returned submission event
in the same work cycle. If `session-next` returns `SUBMIT_EXISTING_PACKET`, persist its
`event_template` exactly without redispatching; only a later `VALIDATE_PACKET` action validates the
submitted packet.

Treat a surface ID as one observable product entry or trigger, not as a channel label shared by
unrelated functions. Candidate-function `surface_ids` may cite only discovered surface IDs and one
surface ID may not be owned by multiple candidate functions. Use distinct stable IDs such as
per-route, per-command, per-job, or per-event entries while retaining the channel in descriptive
fields. Set `production_reachability` to exactly `REACHABLE`, `UNREACHABLE`, or `UNKNOWN` from
static evidence. A `REACHABLE` candidate surface must terminate in a current or non-current product
function backed by reachable code; it cannot be erased into isolated evidence. Packet role
capabilities and candidate-function role assignments form one bidirectional set and must reconcile
without inventing a global adjudication.

For `BUILD_PRODUCT_MODEL`, derive the bounded product boundary, roles, semantic domains, surfaces,
capability candidates, referrals, unresolved questions, and fanout recommendation from every path in
`input_packet_paths`. The first broad-and-deep reconnaissance remains the global base; each later
omission-remediation packet augments it and never replaces it. Write the returned `product_model_template` to `output_path`, replacing null
semantic values with evidence-backed content, then persist `artifact_event_template` exactly. For
`PLAN_INVESTIGATIONS`, write `plan_template` to `output_path` and make one explicit
`fanout_decision`: use `RECONNAISSANCE_ONLY` with zero tasks only when one small semantic product
boundary needs no ordinary domain Subagent; otherwise use `DOMAIN_TASKS` and instantiate complete,
non-overlapping tasks from `task_item_template`. Bind the plan to the exact `source_packets` set; a
new remediation packet makes an older plan stale and requires a fresh planning judgment.
`REPAIR_INVESTIGATION_PLAN` changes only returned
`validation_errors`. In `DOMAIN_INVESTIGATION`, follow each returned task action and persist
`CLOSE_INVESTIGATION_PLAN.event_template` only after every planned task is `ACCEPTED` or `BLOCKED`.

For `PLAN_DEEP_RESEARCH`, write the returned plan unchanged; execute every Low-confidence,
material-conflict, and required high-impact task, preserving sibling task blinding. Merge accepted
packets through `MERGE_DEEP_RESEARCH`, add each returned investigation-item template to its owning
task, and re-adjudicate the affected graph claims before recording completion.

For `DISPATCH_BLIND_OMISSION_AUDIT`, do not expose the draft graph; the same independent auditor
receives the blind artifact and graph only in `DISPATCH_COMPARATIVE_OMISSION_AUDIT`. Record
`RECORD_CLEAR_OMISSION_AUDIT.artifact_event_template` only for a validated CLEAR comparison; for
GAPS_FOUND, apply `INVALIDATE_OMISSION_GAPS.cause_template` and resume from its earliest affected
phase. Audit findings remain investigation inputs and never become final graph claims directly.

| Task field | Required content |
| --- | --- |
| `task_id` | Stable unique task identifier. |
| `session_id` | Current session identifier. |
| `snapshot_id` | Current stable snapshot identifier. |
| `protocol_version` | Exactly `1.0`. |
| `status` | Current runtime task status. |
| `task_type` | Reconnaissance, domain, role, low-confidence, conflict, high-impact, or audit purpose. |
| `assigned_subagent_id` | Assigned investigator identity. |
| `creation_reason` | Evidence-backed reason the task exists. |
| `priority` | Main-Agent scheduling priority. |
| `independence_group` | Group binding independent investigations. |
| `blinded_from_task_ids` | Tasks whose packets and conclusions must remain hidden. |
| `business_domain` | Semantic domain definition. |
| `business_objects` | In-scope business objects. |
| `target_roles` | In-scope human or system roles. |
| `assigned_investigation_item_ids` | Items owned by this task. |
| `processed_investigation_item_ids` | Owned items covered by the accepted packet. |
| `invalidated_investigation_item_ids` | Assigned items invalidated by later decisions or drift. |
| `assigned_product_surfaces` | Product surfaces the task must trace. |
| `relevant_states_entities` | Relevant state machines and entities. |
| `channels` | Web, API, CLI, SDK, plugin, job, event, or other channels. |
| `neighboring_domain_interfaces` | Explicit cross-domain interfaces. |
| `explicit_exclusions` | Semantic exclusions. |
| `primary_scope` | Evidence paths requiring deep investigation. |
| `authorized_lookup_scope` | Minimal supplemental paths allowed for chain tracing. |
| `prohibited_scope` | Protected paths that override other read scopes. |
| `permissions` | Task-bound permission registry. |
| `decision_dependencies` | Valid decisions required by this task. |
| `correction_count` | Runtime count, limited to one. |
| `invalidated` | Whether the task is barred from further transition or packet reuse. |

Default sizing is at most 20 primary investigation items, two materially distinct role workflows,
one primary business state machine, and about 4,000 tokens of instructions and summaries. Pass
evidence by path and query guidance. Exceeding a limit requires task split, merge, replan, or a
recorded main-Agent exception.

## Subagent packet contract

The Subagent returns one packet bound to its assigned task and scope. Packet schema_version is
exactly 1 and protocol_version is exactly 1.0. The packet uses every current runtime field below.

| Packet field | Required content |
| --- | --- |
| `schema_version` | Exactly `1`. |
| `protocol_version` | Exactly `1.0`. |
| `packet_id` | Stable unique packet identifier. |
| `session_id` | Current session identifier. |
| `snapshot_id` | Current stable snapshot identifier. |
| `task_id` | Owning task identifier. |
| `task_summary` | Bounded work performed and result. |
| `investigation_question` | Exact question the task answers. |
| `starting_evidence_refs` | Evidence known when work began. |
| `new_evidence_refs` | Evidence discovered in authorized scope. |
| `processed_investigation_items` | Assigned item IDs actually classified. |
| `roles` | Roles and material role variants found. |
| `candidate_functions` | Local candidate functions, not global adjudications. |
| `isolated_capabilities` | Technical or unreachable candidates. |
| `referrals` | Cross-boundary clues awaiting main-Agent classification. |
| `permission_requests` | Bounded permission needs and recorded outcomes. |
| `boundary_observations` | Observations tied to referral IDs. |
| `excluded_hypotheses` | Considered explanations rejected by evidence. |
| `conclusion` | Evidence-supported answer to the investigation question. |
| `remaining_unknowns` | Unresolved points after authorized work. |
| `coverage` | Item, surface, chain, and scope coverage. |
| `suggested_state` | Non-final feature-state suggestion. |
| `suggested_confidence` | Non-final confidence suggestion. |
| `primary_scope` | Exact task primary scope. |
| `authorized_lookup_scope` | Exact task lookup scope. |
| `prohibited_scope` | Exact task protected scope. |
| `permissions` | Approved packet-bound permission decisions used. |
| `commands_observed` | Allowed read-only commands actually executed. |
| `forbidden_action_declarations` | Complete false declarations for forbidden action kinds. |
| `independence_group` | Task independence group. |
| `blinded_from_task_ids` | Exact task blinding list. |
| `artifact_revision` | Packet artifact revision. |
| `subagent_id` | Assigned Subagent identity. |
| `discovered_surface_ids` | Unique surface IDs discovered by this packet. |
| `discovery_evidence_refs` | Canonical evidence IDs supporting surface discovery. |

Every evidence reference carries `evidence_id`, current `snapshot_id`, evidence-base-relative
`path`, and `evidence_type`, with locatable symbol or lines when available. `new_evidence_refs`
remain inside `primary_scope` or `authorized_lookup_scope`; `prohibited_scope` takes precedence.
External evidence additionally carries the exact approved access decision binding.

A packet reports suggested_state and suggested_confidence only; the main Agent assigns global
feature IDs and makes every final state and confidence judgment. validate-packet rejects missing
fields, cross-snapshot evidence, unauthorized paths or commands, and evidence outside primary_scope
or authorized_lookup_scope. It also rejects task or scope drift, duplicate IDs, forbidden action
declarations that are incomplete or true, permission bindings that do not match valid decisions,
channel-wide surface IDs shared by multiple candidate functions, and packet role/candidate links
that do not reconcile.

Every referral emitted by a packet has classification PENDING_MAIN until the main Agent classifies
it. Each `boundary_observation` references a packet referral ID. A packet never assigns a new task,
changes global ownership, or edits the graph.

## Permissions and hard boundaries

Subagents cannot build, test, start services, install dependencies, or execute repository or
project scripts. Subagents cannot contact the user, expand semantic or read scope, mutate the
analyzed source or shared graph, spawn nested workers, or access an external source without an
approved decision.

The main Agent mediates every permission request and is the only Agent that asks the user. A
Subagent may originate a concrete low-risk read-only request within its assigned semantic scope.
The request records `permission_id`, `task_id`, `expected_decision_type`, exact `action`, `target`,
`scope`, purpose, expected data, risk, requested permission, and evidence dependency. External
access always uses `EXTERNAL_ACCESS` even when read-only.

The owning task enters `WAITING_PERMISSION` and performs no permission-dependent work. Approval
must match task, action, target, scope, outcome, and decision type. Denial records the source as
unavailable and moves the task to `BLOCKED` under the current executable state machine. A later
user supersession creates a new decision and targeted invalidation; it does not silently widen the
old grant.

commands_observed contains only static-read, filesystem-observation, or git-local-read commands
inside primary_scope or authorized_lookup_scope and outside prohibited_scope. The packet declares
`build`, `test`, `start_service`, `install_dependency`, `project_script`, and
`direct_user_contact` false in `forbidden_action_declarations`.

A boundary clue becomes a PENDING_MAIN referral and boundary_observation rather than an implicit
scope expansion. Unauthorized reads, external access, execution, or writes invalidate the packet
and create a failure record. The main Agent may classify the clue as duplicate, out of scope,
main-owned, non-product, or grounds for a new task.

## Task lifecycle, referrals, and waves

Use the executable session lifecycle exactly. Structural packet validation and main-Agent semantic
acceptance remain separate gates.

| Task status | Legal next status |
| --- | --- |
| `PLANNED` | `READY` |
| `READY` | `RUNNING` or `REFERRED` |
| `RUNNING` | `SUBMITTED`, `WAITING_PERMISSION`, or `REFERRED` |
| `WAITING_PERMISSION` | `RUNNING` or `BLOCKED` |
| `SUBMITTED` | `ACCEPTED` or `CORRECTION_REQUESTED` |
| `CORRECTION_REQUESTED` | `SUBMITTED` |
| `REFERRED` | `ACCEPTED` or `BLOCKED` |
| `ACCEPTED` | Terminal. |
| `BLOCKED` | Terminal. |

Legal task transitions are PLANNED to READY; READY to RUNNING or REFERRED; RUNNING to SUBMITTED,
WAITING_PERMISSION, or REFERRED; WAITING_PERMISSION to RUNNING or BLOCKED; SUBMITTED to ACCEPTED
or CORRECTION_REQUESTED; CORRECTION_REQUESTED to SUBMITTED; and REFERRED to ACCEPTED or BLOCKED.
ACCEPTED and BLOCKED are terminal task statuses.

Allow one structured packet correction; a second invalid packet blocks the task, and repartitioning
creates a new task. An invalidated task cannot transition. New work receives a new `task_id`,
ownership assignment, dependency set, and blinded-input contract.

Run dynamic waves: plan, dispatch, validate structurally, review semantically, merge accepted
packets, classify referrals, update ownership, and replan until convergence. Split tasks when they
contain unrelated product goals, materially separate role workflows, excessive evidence, a new
domain cluster, or an independent cross-cutting capability. Merge tasks when role, object, state
machine, outcome, and evidence overlap so strongly that separate product meaning is absent.

Every referral closes as ASSIGNED, NEW_TASK, MAIN_OWNED, DUPLICATE, OUT_OF_SCOPE, or NOT_PRODUCT.
Do not close a referral merely because the originating packet was accepted.

## Low-confidence and independent research

Every Low-confidence claim enters focused deep research before final output. Group related claims
by domain, role, or call chain, but retain claim-level evidence and `chain_coverage`. Focused role
research inspects access configuration, route guards, policy code, workflow branches, tests,
contracts, and product documents before retaining an unidentified placeholder role.

Every material direct production-evidence conflict receives two independent investigations. For a
high-impact function without a direct conflict, the main Agent records whether a second independent
investigation is required, the applicable risk category, and the rationale.

| Risk category | High-impact default |
| --- | --- |
| `authorization-and-tenant-isolation` | Incorrect access or cross-tenant conclusions. |
| `money-or-billing` | Charges, credits, invoices, subscriptions, and balances. |
| `irreversible-data-operations` | Permanent deletion, migration, or destructive state change. |
| `security-and-privacy` | Secrets, identity, privacy, exposure, or protection boundaries. |
| `critical-approval` | Approval authority with material business consequence. |
| `major-external-state-transitions` | State changes with major effects outside the analyzed system. |

Independent tasks receive the same snapshot_id, bounded investigation_question, and raw evidence
scope, but each blinded_from_task_ids list prevents exposure to the other packet or conclusion. The
main Agent validates packets separately before comparison and adjudication. Store their shared
`independence_group`, keep packet evidence provenance distinct, and preserve unresolved conflict.

## Human review and omission audit

Only after required deep research is exhausted may unresolved Low-confidence findings request human
review. Record `review_id`, `status`, `blocking`, bounded `question`, and non-empty
`affected_claim_ids`. A blocking request additionally binds the approved decision, task, action,
target, and scope.

Human review is non-blocking by default; continue to omission audit and output unless an approved
HUMAN_REVIEW_BLOCKING decision says to wait. A completed review is supplemental evidence. The main
Agent evaluates its source and evidence, then re-adjudicates affected claims rather than copying the
review conclusion into the graph.

After primary work, normalization, deep research, conflicts, and required high-impact research are
accepted, start an omission-audit Agent that did not participate in primary synthesis. An
omission-audit Agent that did not participate in primary synthesis performs two independent passes.

1. Blind discovery receives the stable snapshot, analysis scope, and omission-audit contract without the draft graph.
2. Comparative audit receives the independent candidate inventory and validated draft graph without the main Agent's reasoning.

The comparison checks roles, surfaces, registrations, exports, supported conditions, state changes,
tests, flags, declared functions, isolated evidence, dead-code assessments, feature merges, feature
splits, and confidence. Material audit findings reopen the relevant investigation phase and never
enter final Markdown directly. Omission audit never substitutes for required conflict or
high-impact independent investigation.

For `GAPS_FOUND`, persist `INVALIDATE_OMISSION_GAPS.cause_template`; it always reopens
`INITIAL_RECONNAISSANCE` and carries a durable remediation identity, finding IDs, candidate leads,
blind/comparison digests, and the blind auditor's bounded evidence paths. `session-next` then creates
one `omission-remediation` Subagent task instead of reusing the original packet or repeating the
whole-project reconnaissance. The task processes every finding and returns one structurally
validated packet. The main Agent rebuilds the product model from the original and remediation
packets, replans against their exact packet set, and applies `NORMALIZE_ACCEPTED_PACKET_DELTA` before
revalidating the graph. Findings remain investigation inputs until code-backed evidence is merged.

## Convergence

Before omission audit, verify all of the following:

- Every investigation item has one valid owner and one terminal classification.
- Every product surface has a current feature, non-current function, isolated item, exclusion, blocked record, non-product record, or bounded unresolved record.
- Every task is `ACCEPTED`, `BLOCKED`, or invalidated and replaced by a new task.
- Every referral has a main-Agent terminal classification.
- Every Low-confidence, material conflict, and required high-impact investigation is accepted.
- Every independent packet pair remained blinded until separate validation completed.
- Every cross-cutting product capability has an owner.
- No task awaits correction, permission, split, or replan.
- Candidate functions are normalized across channels, roles, and domains.
- Every detailed feature has eight adjudicated `chain_coverage` stages.
- Every isolated implementation has a completed production-reachability search and dead-code assessment.
- Current behavior and product intent remain separately evidenced.
- Task graph, evidence graph, surface coverage, item ownership, primary containers, and counts validate.

Only after these checks may the state machine enter `OMISSION_AUDIT`.
