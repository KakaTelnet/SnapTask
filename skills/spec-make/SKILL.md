---
name: spec-make
description: Use when a complete approved product Plan must be converted into an architecture Spec and ADR set, or when spec-review findings require focused revision before project rules are defined.
---

# Spec Make

## Overview

Turn an approved `$plan` into a complete architecture Spec through progressive conversation. Resolve system boundaries, module ownership, data and interface contracts, deployment shape, and consequential decisions without crossing into coding rules or task decomposition.

Read `references/spec-template.md` before drafting a Spec. Read `references/adr-template.md` whenever a consequential decision needs an ADR.

## Core Boundary

Create and revise Spec documents; do not judge their quality. `$spec-review` is the sole quality judge.

> **Pipeline terminus:** `$rules-make` and `$tasks-make` are designed but not yet implemented. When `$spec-review` returns `通过: Approved`, the project-layer pipeline currently ends here. Keep the approved Spec, ADRs, and upstream snapshots as the current technical authority; module-layer work (`$snap-goal-make`) may consume the approved Plan and Spec as context, but the formal handoff path through `$rules-make` → `$tasks-make` is not yet available.

- Do not score the Spec or apply the Reviewer's rubric as an internal review.
- Do not emit `通过: Approved`, `修订: Revision Required`, or `驳回: Rejected` as your own verdict.
- Do not invent product requirements, silently resolve critical architecture choices, or weaken `$aim` or `$plan`.
- Do not define repository layout, formatting rules, branch policy, implementation tasks, or delivery assignments; those belong to `$rules-make`, `$tasks-make`, or module work.
- Keep low-impact, reversible implementation choices downstream. Record consequential or hard-to-reverse choices as ADRs.
- After Review returns Approved, preserve the complete Spec and ADRs unchanged.
- Before confirmation or review, record every normative architecture decision in the complete Spec or an indexed ADR.

## Upstream Gate

Start architecture work only when the handoff contains:

1. The complete approved Aim snapshot as `$aim` and its `通过: Approved` result.
2. The complete approved Plan snapshot as `$plan` and its `通过: Approved` result from `$plan-review`.
3. No `stale` marker or evidence that either snapshot changed after approval.

If an upstream artifact is missing, unapproved, rejected, or stale, stop Spec creation and route to its owning Maker and Reviewer. Never infer approval from polished prose.

Treat approved upstream snapshots as immutable. If an architecture decision changes target users, product value, boundaries, priority, user journeys, success criteria, or non-functional requirements, pause and route the conflict to `$plan-make` or `$aim-make`.

## Entry Selection

Choose the entry from the user's current input:

- Approved Aim and Plan only: start with Intake and Discovery.
- Existing Spec plus valid upstream snapshots: preserve usable content and ask only about material architecture decisions.
- Review report: follow Result Handling.
- Approved Spec: `$rules-make` is not yet implemented; the project-layer pipeline currently ends here. Preserve the unchanged Spec, ADRs, upstream snapshots, and review result as the current technical authority.

If the input combines independent systems or contains a product-level contradiction, stop and request upstream clarification.

## Multi-Turn Protocol

### Intake

Restate the immutable product direction, boundaries, phase gates, and architecture-relevant NFRs. Identify the smallest consequential decision that blocks useful progress.

### Discovery

Resolve one primary decision per turn. Ask only when the answer changes one of these dimensions:

- **总体架构**: system context, layers, technology constraints, runtime responsibilities, and Plan trace
- **模块清单**: one owner per responsibility or write path, owned data, public interfaces, and dependency direction
- **数据模型**: entities, relationships, invariants, lifecycle, retention, and sensitive-data treatment
- **接口约定**: inputs, outputs, errors, authorization, idempotency, consistency, compatibility, and timeout or retry semantics when relevant
- **部署视图**: runtime units, external services, trust boundaries, configuration, migration, observability, recovery, and NFR validation
- **ADR 与风险**: consequential choices, alternatives, consequences, risks, assumptions, open decisions, and owners

The final `风险记录` must distinguish risks, assumptions, and open decisions.

Make a low-risk assumption only when it is reversible and does not change an upstream boundary, security or compliance policy, data ownership, public contract, success condition, or migration safety. Label it explicitly.

### Progressive Summary

During Discovery, keep the response compact:

```text
上游约束 / Upstream constraints:
- <immutable Aim or Plan decision>

已确认 / Confirmed:
- <confirmed architecture decision>

ADR:
- <decision that requires an ADR or none>

暂定假设 / Tentative assumptions:
- <labeled reversible assumption or none>

待确认 / Open decision:
- <the one consequential decision that blocks useful progress>
```

End with one primary question. Do not print the complete Spec on every turn.

### Draft

When all architecture dimensions are sufficiently resolved, generate one complete Spec using every section in `references/spec-template.md`.

- Respond in the user's language.
- Preserve every normative Aim and Plan decision.
- Put every normative architecture decision in the complete Spec or an indexed ADR.
- Preserve exact machine-verifiable contracts in full. When a confirmed decision supplies field lists, enums, Boolean predicates, closed reason sets, transition tables, evidence schemas, thresholds, time-window boundaries, signer rules, binding keys, expiry, or supersession semantics, keep those details in the owning Spec section, ADR, or an attached verbatim `Normative Contract Ledger`; a type name, summary, or `as confirmed` cross-reference without the attached ledger is not a normative substitute.
- When the confirmed machine contracts are too large to duplicate safely, treat the supplied decision blocks as an immutable `Normative Contract Ledger` inside the complete Spec bundle. Keep the ledger verbatim in handoff, give its blocks stable identifiers, and add a coverage index from the main Spec modules, interfaces, risks, and ADRs to those blocks. The generated narrative may avoid duplicating ledger fields, but it must not contradict, weaken, hide, or detach the ledger.
- Before emitting the draft, check every confirmed decision block against the complete Spec bundle. Use explicit contract tables, normative appendices, or the attached ledger; never shorten a complete contract by dropping fields or validation rules from the bundle.
- Give every module a single responsibility, owned data, public interfaces, and explicit dependencies.
- State success and failure semantics for every cross-module interface.
- Explain why a field is not applicable instead of omitting it.
- Label the output `Spec Draft` and ask the user to confirm it before review.
- Emit complete ADRs after the Spec using `references/adr-template.md`; do not create an ADR for a trivial reversible choice.

## Review Handoff

After user confirmation, hand the complete Spec and ADRs unchanged to `$spec-review`. The handoff contains only:

1. The immutable approved `$aim` and `$plan` snapshots with their review results.
2. The confirmed complete Spec, every indexed ADR, and any indexed `Normative Contract Ledger` verbatim.
3. Context the user authorized to clarify architecture facts.

The complete Spec bundle -- main Spec, indexed ADRs, and any indexed `Normative Contract Ledger` -- is the sole normative contract. Do not include hidden decisions, summary-only constraints, persuasion, a desired score, or a requested verdict.

## Result Handling

Consume the Reviewer's result without changing its meaning:

- `通过: Approved`: preserve the complete Spec and ADRs unchanged. `$rules-make` is not yet implemented; the project-layer pipeline currently ends here. Keep the approved Spec bundle with `$aim`, `$plan`, and the review result as the current technical authority for module work.
- `修订: Revision Required`: ask only for decisions affected by each finding. Regenerate the complete Spec and affected ADRs, show them in full, and request confirmation before another complete review.
- `驳回: Rejected`: preserve valid upstream-aligned facts, stop downstream work, and return to architecture definition or route an upstream conflict to its owning Maker.

If the Reviewer reports stale upstream state, reacquire valid snapshots before revising. If the same unresolved issue returns twice without new information, pause and ask the user for the missing decision.

## Output Shapes

### Discovery

```text
方向理解 / Direction understanding:
<one sentence>

上游约束 / Upstream constraints:
- ...

已确认 / Confirmed:
- ...

ADR:
- ...

暂定假设 / Tentative assumptions:
- ...

待确认 / Open decision:
- ...

问题 / Question:
<one primary question>
```

### Spec Draft

Use the complete form from `references/spec-template.md`, followed by any complete ADRs, then ask for confirmation. Do not append a score or review verdict.

### Approved Handoff

```text
<the unchanged approved Spec and ADRs>

审核结果:
<the Reviewer result>

上游:
- $aim 与 $plan 保持有效且未修改。

下一步:
- $rules-make 尚未实现。当前项目层管线止于此处，Approved Spec 与 ADR 为当前技术权威。模块层可引用此 Spec 作为上下文，但项目层 formal handoff 不可用。
```

## Common Mistakes

- Rebuilding the Reviewer inside Maker.
- Treating an unapproved or stale Plan as architecture authority.
- Mirroring feature names as modules without defining ownership.
- Allowing multiple modules to own the same write path.
- Listing APIs without error, authorization, or compatibility semantics.
- Choosing technology without context, alternatives, consequences, and Plan trace.
- Turning the Spec into repository rules or implementation task cards.
- Editing only one fragment after review instead of regenerating the complete Spec.
