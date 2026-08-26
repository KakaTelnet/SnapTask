---
name: snap-feature-map
description: Use when mapping, inventorying, discovering, or documenting all product functionality in an existing local directory or Git repository, especially when roles, channels, runtime wiring, evidence, feature states, confidence, or coverage must be reconciled into one Markdown feature map.
---

# Feature Map

Create an evidence-backed product feature map from one stable project snapshot. Keep the main Agent in control of global interpretation and use the deterministic tool for state and artifact mechanics.

## Establish the input

- Accept only an existing local directory or a credential-free Git repository address, with an optional ref, output target, and output language. Reject a deployed product website as project input.
- Read local input in place without modifying it. For Git-address input, use an isolated temporary clone and remote read operations only.
- Never ask the user to paste a token, password, private key, or credential-bearing URL. Use only repository access already configured in the environment; on failure, ask the user to configure access outside the Skill.
- If the output target is missing, ask one question. For local input, recommend the analyzed project root. For Git-address input, recommend the current persistent working directory after validating that it is outside managed temporary roots.
- Default the output language to the user's current language. Preserve formal product terms and code identifiers in their original form.
- Resolve the project source, analysis root, session root, evidence base, and persistent output path as separate addresses. Keep session state outside the analyzed project and never place output inside temporary roots.

Run `doctor`, then `session-init`, as soon as the project address is available; unresolved optional input may remain pending in the bootstrap session. Use `session-resume` for an existing session and reject incompatible or invalid state.

## Preserve ownership

The main Agent always owns the global product model, role structure, investigation planning, cross-channel normalization, cross-domain duplicate removal, state and confidence adjudication, coverage closure, and final output. Production code establishes current behavior; product documentation establishes intent and cannot override reachable, non-dead production behavior. Record mismatches and unresolved comparable-code conflicts instead of resolving them by preference.

Subagents return bounded packets. Subagents must not modify the shared graph, make final product judgments, directly address the user, spawn nested workers, install dependencies, build, run tests, start services, execute repository or project scripts, expand their assigned scope, access external sources without approval, or write to the analyzed project. Treat out-of-scope clues as boundary observations. The main Agent is the sole dispatcher and the only Agent that presents permission questions to the user.

When `session-next` returns a dispatch wave, start one Subagent per wave item in that work cycle and preserve the returned blinding and scope boundaries. Give no Subagent sibling packets or global adjudication state; wait for the bounded wave, persist every submission event, and let the main Agent compare and merge only after structural validation.

## Follow the per-turn loop

Execute this loop on every turn, including resumed turns:

```text
load session -> validate snapshot -> session-status -> session-next
-> load only phase-required references and graph slice
-> perform one allowed action -> session-record -> session-checkpoint -> respond
```

Validate snapshot identity from the trusted current snapshot record on every cycle; invoke `snapshot` only in SNAPSHOT and FINAL_VALIDATION. Use `session-status` to read current state and `session-next` to obtain the legal next action. Load focus, decisions, permissions, phase, pending question, and task state from the session rather than conversation memory. Load only the current graph slice and the references linked for the active phase.

Perform exactly one allowed action. Persist its decision, evidence, task, result, or failure with `session-record`; then run `session-checkpoint` before responding. Permit only one pending user question, record it before asking, and interpret the next user answer only against that question. Use `session-transition` only after prerequisites pass and `session-invalidate` when snapshot or decision drift invalidates dependent work.

Treat the structured `session-next` result as the executable next-action contract. Use any returned
event or task template directly; do not inspect the tool implementation or schemas to reconstruct a
payload during normal operation. If the returned action cannot be executed, record that bounded
failure and checkpoint instead of exploring unrelated internals or attempting later phases.

## Load references by phase

Read every reference linked in the active row before acting. Do not load unrelated references.

| Phase | Required references | Deterministic commands |
| --- | --- | --- |
| INPUT_CONFIRMATION | [Analysis protocol](references/analysis-protocol.md), [Dialogue state machine](references/dialogue-state-machine.md) | `doctor`, `session-init` |
| SNAPSHOT | [Analysis protocol](references/analysis-protocol.md), [Dialogue state machine](references/dialogue-state-machine.md) | `snapshot` |
| GOVERNANCE | [Analysis protocol](references/analysis-protocol.md) | `session-record` |
| INVENTORY | [Analysis protocol](references/analysis-protocol.md), [Discovery playbook](references/discovery-playbook.md) | `inventory` |
| INITIAL_RECONNAISSANCE | [Investigation contract](references/investigation-contract.md), [Discovery playbook](references/discovery-playbook.md) | `validate-packet` |
| PRODUCT_MODEL | [Evidence model](references/evidence-model.md), [Investigation contract](references/investigation-contract.md) | `session-record` |
| INVESTIGATION_PLANNING | [Investigation contract](references/investigation-contract.md), [Dialogue state machine](references/dialogue-state-machine.md) | `session-record` |
| DOMAIN_INVESTIGATION | [Investigation contract](references/investigation-contract.md), [Discovery playbook](references/discovery-playbook.md), [Evidence model](references/evidence-model.md) | `validate-packet` |
| NORMALIZATION | [Evidence model](references/evidence-model.md) | `validate-graph` |
| EVIDENCE_ADJUDICATION | [Evidence model](references/evidence-model.md), [Analysis protocol](references/analysis-protocol.md) | `validate-graph` |
| DEEP_RESEARCH | [Investigation contract](references/investigation-contract.md), [Evidence model](references/evidence-model.md) | `validate-packet`, `validate-graph` |
| OMISSION_AUDIT | [Investigation contract](references/investigation-contract.md) | `validate-packet` |
| FINAL_VALIDATION | [Analysis protocol](references/analysis-protocol.md), [Evidence model](references/evidence-model.md), [Output contract](references/output-contract.md) | `snapshot`, `validate-graph` |
| RENDER | [Output contract](references/output-contract.md), [Analysis protocol](references/analysis-protocol.md) | `render`, `lint` |
| COMPLETE | [Dialogue state machine](references/dialogue-state-machine.md), [Output contract](references/output-contract.md), [Analysis protocol](references/analysis-protocol.md) | `session-checkpoint` |

Advance the active phase with `session-transition` only when its linked reference contract and `session-next` permit it.

## Gate permissions

Default to static reading and clearly non-mutating queries. Ask separately before installing dependencies, building, running tests, starting services, or running repository scripts. State the exact action, target, purpose, network need, expected writes, and risk; bind approval to that scope and snapshot. If denied, record the decision and continue static analysis.

Access to an external source always requires explicit user approval, even for read-only access. Record external links as leads until approved. Ask before any degraded mode that removes a core source area, state enforcement, independent investigation, or independent omission audit.

Treat human review as non-blocking by default. Continue through omission audit and final output unless the user explicitly asks to wait; record review requests and re-adjudicate any returned evidence through the main Agent.

When comparative omission audit reports gaps, apply its durable invalidation cause, dispatch the returned bounded omission-remediation task, and merge its accepted packet through the main Agent. Preserve the original reconnaissance and existing valid graph semantics; never loop by reusing the old packet or copy audit prose directly into the product map.

## Complete and respond

Complete only when the snapshot is stable, every investigation item has a terminal classification, required research and omission audit are complete, the final graph and Markdown validate, statistics reconcile, sensitive information is absent, and every approved degradation or pending non-blocking review is recorded.

Produce exactly one user-facing Markdown file at the approved persistent output path. Return only the file location, feature counts, and a concise coverage summary in chat. Do not repeat the full document in chat.
