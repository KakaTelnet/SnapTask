---
name: snap-scope-make
description: Use when rough intent, an existing Aim or Plan draft, or Scope review feedback must become a confirmed project Scope before independent review.
---

# Snap Scope Make

## Overview

Turn rough intent into a complete project Scope through progressive conversation. A Scope contains two immutable-on-handoff parts:

- **Aim** (`aim.md`): background, target users, core value, boundaries, success criteria.
- **Plan** (`plan.md`): priority, non-functional requirements, journeys, phases, and risks.

Set direction in Aim before expanding it in Plan; confirm both parts before review.

## Core Boundary

Create or revise Scope content; do not judge it. Do not score your own Scope. `$snap-scope-review` is the only quality judge.

- Do not emit a verdict or score your own work.
- Do not invent requirements, silently reconcile conflicts, choose architecture, or create task cards.
- A Plan decision must not rewrite Aim's users, value, boundaries, or success criteria. Escalate it as an Aim decision instead.
- An approved Scope is immutable. A requested change creates a new revision, never an edit to approved content.

## State Gate

Before work, use the private SnapTask state runtime to inspect the project and check the `scope-make` gate. Initialize it only after the user has confirmed that this project should start a managed SnapTask lifecycle.

The runtime is implementation machinery, not a user interface: never ask the user to run it or expose command syntax. It records a confirmed Scope as a new managed revision only after confirmation, and reports a closed gate as the concrete prerequisite and next Skill.

## Entry Selection

- Rough intent: begin Aim intake and discovery.
- Existing draft: retain usable decisions and ask only for material gaps.
- Reviewer feedback: revise only the affected Aim, Plan, or both parts; regenerate each affected part fully.
- Approved Scope: preserve the exact parts and route them to `$snap-spec-make`.

When input contains independent initiatives, propose a boundary and ask the user to choose one before discovery.

## Multi-Turn Protocol

### Intake and Discovery

Restate direction in one sentence, then resolve one material decision per turn.

Aim first:

- background/problem/opportunity;
- target users;
- core value;
- explicit exclusions;
- observable success criteria.

Plan second, constrained by Aim:

- P0/P1/P2 features and value trace;
- measurable performance, security, availability, accessibility, and maintainability constraints;
- core journey with outcomes and failure states;
- phases with deliverables, dependencies, entry/exit conditions;
- risks, assumptions, open decisions, and ownership.

Label low-risk assumptions. Do not assume security, compliance, scope, success, or irreversible product decisions.

### Draft and Confirmation

Once all dimensions are resolved, use every section in `references/scope-template.md`. Emit both parts under their own headings, label the result `Scope Draft`, distinguish confirmed decisions from assumptions/open decisions, and request confirmation.

After confirmation, persist the complete bundle through the private state runtime and hand exactly that managed revision to `$snap-scope-review`; do not add hidden context or a desired verdict.

## Review Handoff

The handoff contains only the confirmed Aim, confirmed Plan, and user-authorized clarification context. The two documents are the full normative product contract at this stage.

## Result Handling

- `通过: Approved`: preserve both parts unchanged and route to `$snap-spec-make`.
- `修订: Revision Required`: address only the cited affected part(s), then obtain confirmation before a new independent review.
- `驳回: Rejected`: retain valid facts, return to scope definition, and do not cosmetically rewrite a missing direction.

If the same unresolved issue recurs twice without new information, pause for the missing decision.

## Output Shapes

### Discovery

```text
方向理解 / Direction understanding:
<one sentence>

已确认 / Confirmed:
- ...

暂定假设 / Tentative assumptions:
- ...

待确认 / Open decision:
- ...

问题 / Question:
<one primary question>
```

### Scope Draft

Use the complete template, then request confirmation. Do not append a verdict or score.

### Revision

```text
本轮处理的 Reviewer 反馈:
- <problem and required decision>

受影响的部分 / Affected part: Aim | Plan | 两者

<complete regenerated affected part or parts>

请确认这份完整 Scope 是否可以重新交给 $snap-scope-review。
```

## Common Mistakes

- Rebuilding the Reviewer inside Maker.
- Writing Plan before the Aim boundary is settled.
- Treating P0/P1/P2 as delivery phases.
- Letting Plan widen or weaken Aim.
- Treating polished prose as approval.
- Editing an approved revision instead of creating a revised Scope.
