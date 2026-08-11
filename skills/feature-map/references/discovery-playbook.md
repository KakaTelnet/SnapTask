# Discovery Playbook

## Contents

- [Discovery loop](#discovery-loop)
- [Top-down product-entry tracing](#top-down-product-entry-tracing)
- [Bottom-up runtime-wiring tracing](#bottom-up-runtime-wiring-tracing)
- [Surface checklist](#surface-checklist)
- [Reachability and dead-code search](#reachability-and-dead-code-search)
- [Documents, roles, conditions, and old maps](#documents-roles-conditions-and-old-maps)
- [Exclusions, blocked scope, and coverage](#exclusions-blocked-scope-and-coverage)

## Discovery loop

Use the deterministic inventory as the coverage baseline. Discovery converts inventory candidates
into bounded product-surface and investigation candidates; it does not adjudicate final feature
identity, state, or confidence.

Trace both product-entry chains and runtime-wiring chains for every candidate domain. Alternate
directions until each inventoried surface, registration, source area, document lead, and conditional
path has a terminal investigation item or an explicit exclusion.

For each pass:

1. Select a business domain, role branch, cross-cutting function, or runtime surface.
2. Trace product-entry candidates downward to observable results and effects.
3. Trace runtime-wiring candidates upward to a product actor and goal.
4. Record locatable evidence and the scanned and unscanned scope.
5. Create a referral for evidence outside the assigned boundary; do not expand scope silently.
6. Return candidate functions and isolated capabilities for main-Agent adjudication.

Start with breadth, then validate depth. Initial reconnaissance must identify candidate products,
roles, domains, surfaces, integrations, flags, and system capabilities. It must also trace one
representative chain per candidate domain. Representative chains guide planning but never replace
per-feature chain validation.

## Top-down product-entry tracing

Top-down discovery starts from product-visible entries and follows role and permission, trigger and
preconditions, business rules, data and state effects, external effects, observable results, and
failure boundaries.

Start at visible or invocable entries such as pages, menus, routes, forms, administrative consoles,
API endpoints, commands, exports, plugin contributions, notifications, or scheduled behavior. A
graphical page is not required: a supported API, CLI, SDK, job, event consumer, or integration can
be a product entry.

At each entry, record:

- Surface ID, channel, route, command, event, schema, or registration.
- Role or system actor and the evidence for access.
- Availability conditions and supported variants.
- Trigger, preconditions, inputs, and validation.
- Business rules, authorization, and data scope.
- Data changes, state transitions, and durable effects.
- External target, sync or async behavior, retry, compensation, and failure handling.
- Success, failure, boundary, and observable product results.
- Test, contract, or product-document leads.

Follow calls across packages and services when they remain inside authorized lookup scope. Stop at a
clear external boundary and record the effect rather than inventing behavior beyond repository
evidence. Refer permission-bearing validation needs to the main Agent.

## Bottom-up runtime-wiring tracing

Bottom-up discovery starts from runtime registrations, exports, consumers, jobs, events,
configuration, and supported builds and traces toward a product actor, goal, business object, and
observable result.

Search framework bootstrap, dependency injection, route registration, schema aggregation, command
registration, package exports, plugin manifests, build inclusion, deployment configuration,
schedulers, event subscriptions, message brokers, consumers, reflection, convention discovery,
dynamic imports, feature flags, and integration adapters.

For each runtime-wired candidate:

1. Locate the registration, export, subscription, supported build, or caller.
2. Trace into implementation, policy, state, data, and external effects.
3. Trace back to an invoking role, system actor, product purpose, and surface.
4. Record unsupported, disabled, test-only, example-only, or development-only conditions.
5. Preserve unresolved dynamic wiring as an `UNKNOWN` reachability lead for deep research.

Do not infer a feature from naming or directory position alone. A technically significant module
without product identity remains an isolated-capability candidate until a goal, business object,
observable result, and reachability chain are established.

## Surface checklist

Inventory and trace every applicable surface family:

| Surface | Search leads |
| --- | --- |
| `Web` | pages, routes, navigation, forms, loaders, actions, client state, server handlers |
| `admin` | consoles, approval queues, operator tools, privileged routes, audit views |
| `API` | REST endpoints, controllers, middleware, auth, request and response contracts |
| `RPC/schema` | RPC registration, GraphQL, protobuf, IDL, schema resolvers, generated bindings |
| `webhook` | inbound verification, event parsing, outbound delivery, retry, signing, failure logs |
| `CLI` | command trees, flags, exit behavior, prompts, config, machine-readable output |
| `SDK` | public exports, clients, methods, types, examples, compatibility guarantees |
| `plugin` | manifests, extension points, activation, contributions, host registrations |
| `job` | schedules, queues, workers, retries, idempotency, result visibility |
| `event` | publishers, topics, payloads, subscriptions, ordering, delivery semantics |
| `consumer` | message handlers, stream processors, dead-letter paths, state effects |
| `notification` | templates, recipients, preferences, channels, delivery and bounce handling |
| `import/export` | file formats, mappings, validation, partial failure, download and upload paths |
| `integration` | adapters, targets, auth boundaries, sync direction, retries, reconciliation |
| `permissions` | role guards, policies, scopes, approval authority, tenant and data isolation |
| `flags` | feature toggles, rollout rules, defaults, kill switches, conditional registration |
| `builds` | included targets, supported variants, packaging, generated registries |
| `versions` | compatibility branches, migrations, deprecation, version gates |
| `platforms` | OS, device, browser, runtime, region, deployment topology |
| `state machines` | states, transitions, guards, approvals, terminal and recovery paths |
| `data effects` | persistence, mutation, deletion, audit, ownership, consistency |
| `external effects` | payments, messages, storage, provisioning, irreversible operations |
| `documents` | requirements, product specifications, runbooks, architecture, design decisions |

For each surface type, record discovered, scanned, mapped, isolated, excluded, blocked, and
unresolved counts. Preserve the surface ID and one terminal reference instead of duplicating its
full details across coverage sections.

## Reachability and dead-code search

Search routes, APIs, commands, SDK exports, plugin registration, scheduled jobs, event
subscriptions, message consumers, framework discovery, startup registration, and calls from
another reachable production chain.

Establish reachability with supported current configuration and build conditions. Record the entry,
registration, export, conditional path, caller, and relevant availability evidence. Test-only,
example-only, unsupported-build, or development-tool references do not establish current
production reachability.

Before calling implementation dead code, check production callers, registration, exports,
supported builds, configuration, reflection or dynamic loading, and external invocation surfaces.
Use the graph's existing reachability-check fields: `production_callers`, `registration`, `exports`,
`supported_builds`, `configuration`, `dynamic_loading`, and `external_surfaces`.

Classify as isolated only after the completed search fails to establish an independently verifiable
product function. If reflection, convention loading, configuration, supported builds, or external
invocation remains unresolved, record `UNKNOWN`, not dead code, and send the bounded question to
deep research.

## Documents, roles, conditions, and old maps

Use production code and runtime wiring for current behavior. Use documents for product_intent and
intent_delta, never to override reachable, non-dead production behavior.

Search formal requirements, product specifications, design documents, project-designated sources
of truth, README files, contracts, release notes, and tests. Separate a documented product goal
from current execution. A document-only function becomes a Declared or Planned candidate; a
code-versus-document mismatch becomes an intent-delta lead.

Treat old feature-map*.md files as non-authoritative leads only. Exclude them from snapshot identity
and inventory evidence. Reconfirm every useful lead against the current stable snapshot; never copy
an old state, confidence, count, or feature conclusion into the new graph.

Treat roles as a first-class discovery axis rather than an availability condition. Search guards,
policy code, route constraints, data filters, approval chains, tenant isolation, tests, contracts,
and documents. Record a placeholder-role candidate when a material role branch exists but the actor
is unknown; do not fold it into generic user or administrator roles.

Record version, platform, deployment, configuration, feature flag, license, plan, and edition
separately from roles and state. Trace supported and unsupported conditional paths. If one supported
condition enables a function, preserve that reachable behavior and record the condition rather than
calling the whole function disabled.

## Exclusions, blocked scope, and coverage

Exclude third-party dependencies, version-control metadata, caches, build outputs, coverage
results, generated files, and large binaries from deep analysis by default. Still inspect
manifests, lock files, build configuration, and deployment configuration. Record an explicit
exception before using first-party code from an excluded-looking directory or generated output as
the only evidence.

Every inventoried product surface receives exactly one terminal classification. Use the graph's
surface classifications: `CURRENT_FEATURE`, `NON_CURRENT_FUNCTION`, `ISOLATED_EVIDENCE`,
`EXCLUDED`, `BLOCKED`, `NOT_PRODUCT`, or `UNRESOLVED`. Use investigation-item classifications
without inventing competing terminal fields.

Use only these blocked reason categories:

- `PERMISSION_DENIED`
- `UNREADABLE_OR_CORRUPT_CONTENT`
- `MISSING_DEPENDENCY_OR_GENERATED_CONTENT`
- `MISSING_SUBMODULE_OR_LFS_DATA`
- `UNAUTHORIZED_EXECUTION`
- `UNAVAILABLE_EXTERNAL_SOURCE`

For blocked items, record reason_category, affected_paths, affected_surfaces, roles, domains,
affected_claim_ids, evidence_chain_ids, attempted_static_alternatives, residual_impact, and
supporting_ids. Link the item to its existing primary container and affected coverage references.

Localize blocked impact. Search permitted static alternatives before declaring a block. Reconcile
blocked counts by reason category with investigation items, per-surface counts, coverage references,
and residual unknowns. Never reduce unrelated confidence because one surface or evidence lead is
blocked.
