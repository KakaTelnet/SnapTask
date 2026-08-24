---
name: snap-plan-make
description: Use when an approved Scope needs optional product planning before architecture design, or when Plan review feedback must be resolved.
---

# Snap Plan Make

## Overview

Turn an approved Scope into an optional product Plan (`plan.md`) through progressive conversation. A Plan defines priority, measurable quality targets, journeys, phases, and delivery risks without changing project direction or selecting architecture.

## Core Boundary

Create or revise Plan content; do not judge its quality. `$snap-plan-review` is the only quality judge.

- Do not score the Plan or emit a review verdict.
- Do not invent requirements, silently resolve conflicts, or weaken an approved Scope.
- Do not choose architecture, modules, APIs, data models, or implementation tasks.
- A Plan decision that changes Scope users, value, boundaries, success criteria, or hard constraints must return to `$snap-scope-make`.
- An approved Plan is immutable; a requested change creates a new revision.

## State Gate

Before work, use the private SnapTask state runtime to inspect the project and check the `plan-make` gate. It requires an approved, current Scope. Never expose runtime command syntax to the user.

## Entry Selection

- Approved Scope only: begin discovery.
- Existing Plan draft: retain usable Scope-aligned decisions and ask only for material gaps.
- Reviewer feedback: revise the complete Plan around cited findings.
- Approved Plan: preserve it unchanged and route to `$snap-spec-make`.

## Multi-Turn Protocol

### Intake and Discovery

Restate the approved Scope direction and resolve one material decision per turn:

- P0/P1/P2 features, user value, and Scope trace;
- measurable performance, security, availability, accessibility, and maintainability constraints;
- core journeys, outcomes, and relevant failure states;
- phases, deliverables, dependencies, and entry/exit conditions;
- risks, assumptions, open decisions, and ownership.

P0 is the smallest coherent outcome that fulfills Scope. Priority is not a delivery phase. Label low-risk assumptions; never assume security, compliance, success, or irreversible choices.

### Draft and Confirmation

Once all dimensions are resolved, use every section in `references/plan-template.md`, label the result `Plan Draft`, distinguish confirmed decisions from assumptions/open decisions, and request confirmation.

After confirmation, persist the complete Plan through the private state runtime and hand exactly that revision to `$snap-plan-review` with its approved Scope; do not add hidden context or a desired verdict.

## Review Handoff

The handoff contains only the approved Scope, confirmed Plan, and user-authorized clarification context. Scope remains the direction authority; Plan is the product-planning authority.

## Result Handling

- `通过: Approved`: preserve Plan unchanged and route to `$snap-spec-make`.
- `修订: Revision Required`: address cited Plan findings only, then obtain confirmation before independent review.
- `驳回: Rejected`: retain valid Scope-aligned facts and return to Plan definition; route Scope conflicts upstream.

If the same unresolved issue recurs twice without new information, pause for the missing decision.

## Output Shapes

### Discovery

```text
方向理解 / Direction understanding:
<one sentence>

上游约束 / Upstream constraints:
- ...

已确认 / Confirmed:
- ...

暂定假设 / Tentative assumptions:
- ...

待确认 / Open decision:
- ...

问题 / Question:
<one primary question>
```

### Plan Draft

Use the complete template, then request confirmation. Do not append a verdict or score.

### Revision

```text
本轮处理的 Reviewer 反馈:
- <problem and required decision>

<complete regenerated Plan>

请确认这份完整 Plan 是否可以重新交给 $snap-plan-review。
```

## Common Mistakes

- Rebuilding the Reviewer inside Maker.
- Starting from an unapproved or stale Scope.
- Treating P0/P1/P2 as delivery phases.
- Letting Plan widen or weaken Scope.
- Choosing architecture or task-level details.
