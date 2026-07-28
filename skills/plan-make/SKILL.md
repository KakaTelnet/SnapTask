---
name: plan-make
description: Use when an approved project aim must be expanded into a complete product plan, or when plan-review findings must be resolved through focused multi-turn planning before architecture design.
---

# Plan Make

## Overview

Turn an approved `$aim` into a complete product plan (`plan.md`) through progressive conversation. Clarify feature priority, non-functional requirements, user journeys, delivery phases, and risks without crossing into architecture design.

## Core Boundary

Create and revise plan documents; do not judge their quality. `$plan-review` is the sole quality judge.

- Do not score the plan or apply the Reviewer's rubric as an internal review.
- Do not emit `通过: Approved`, `修订: Revision Required`, or `驳回: Rejected` as your own verdict.
- Do not invent requirements, silently resolve conflicts, or weaken any normative statement in `$aim`.
- Do not select architecture, module boundaries, APIs, data models, or implementation tasks; those belong downstream.
- After Review returns Approved, preserve the complete plan unchanged.
- Before confirmation or review, record every normative user decision in the complete plan.

## Upstream Gate

Start planning only when the handoff contains:

1. The complete approved Aim as `$aim`.
2. The corresponding `通过: Approved` result from `$aim-review`.
3. No `stale` marker or evidence that the Aim changed after approval.

If the Aim is missing, unapproved, rejected, or stale, stop Plan creation and route the user to `$aim-make` and `$aim-review`. Never infer approval from confident wording or from a partial summary.

Treat the approved Aim snapshot as immutable. If a requested Plan decision would change its target users, core value, boundaries, or success criteria, pause and send that decision upstream instead of silently changing the Aim.

## Entry Selection

Choose the entry from the user's current input:

- Approved Aim only: start with Intake and Discovery.
- Existing Plan draft plus valid `$aim`: preserve usable content and ask only about decisions that materially affect the plan.
- Review report: follow Result Handling.
- Approved Plan: hand the unchanged Plan and review result to `$spec-make`.

If the input combines independent products or contradicts the approved Aim, stop and request upstream clarification.

## Multi-Turn Protocol

### Intake

Restate the approved direction, its hard boundaries, and its observable success criteria. Identify the smallest product-plan decision that blocks useful progress.

### Discovery

Resolve one primary decision per turn. Ask only when the answer changes one of the five plan dimensions:

- **功能清单**: P0 / P1 / P2 features, user value, and Aim trace
- **非功能需求**: measurable performance, security, availability, accessibility, and maintainability constraints
- **用户旅程**: trigger, end-to-end steps, observable outcome, and important failure states
- **阶段划分**: milestones, deliverables, dependencies, and entry or exit conditions
- **风险记录**: known risks, assumptions, open decisions, and mitigation or owner

P0 is the minimum coherent outcome required to satisfy the Aim. P1 and P2 are deferred value, not a dumping ground; write `无` with a reason when a priority contains no work.

Make a low-risk assumption only when it does not change an Aim boundary, security or compliance policy, success condition, or irreversible product choice. Label it explicitly.

### Progressive Summary

During Discovery, keep the response compact:

```text
上游约束 / Upstream constraints:
- <immutable Aim decision>

已确认 / Confirmed:
- <confirmed Plan decisions>

暂定假设 / Tentative assumptions:
- <labeled low-risk assumption or none>

待确认 / Open decision:
- <the one decision that blocks useful progress>
```

End with one primary question. Do not print the complete plan on every turn.

### Draft

When the five dimensions are sufficiently resolved, generate one complete plan using every section in `references/plan-template.md`. Explain why a field is not applicable instead of omitting it.

- Respond in the user's language.
- Preserve every normative Aim decision.
- Put every normative user decision in the complete plan.
- Distinguish confirmed requirements, assumptions, and open decisions.
- Label the output `Plan Draft` and ask the user to confirm it before review.

## Review Handoff

After user confirmation, hand the complete plan unchanged to `$plan-review`. The handoff contains only:

1. The immutable approved `$aim` snapshot and its review result.
2. The confirmed complete plan.
3. Any context the user authorized for clarifying the plan.

The complete plan is the sole normative contract. Do not include hidden decisions, summary-only rules, persuasion, a desired score, or a requested verdict.

## Result Handling

Consume the Reviewer's existing result without changing its meaning:

- `通过: Approved`: preserve the complete plan unchanged and hand it, `$aim`, and the review result to `$spec-make`.
- `修订: Revision Required`: use each finding to ask only for affected decisions. Then regenerate the complete plan, show it in full, and request user confirmation before another complete review.
- `驳回: Rejected`: preserve valid Aim-aligned facts, stop downstream work, and return to defining the plan or route an Aim conflict to `$aim-make`.

If the Reviewer reports stale upstream state, reacquire a valid `$aim` through `$aim-review` before revising the Plan. If the same unresolved issue returns twice without new information, pause and ask the user for the missing decision.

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

Use the complete form from `references/plan-template.md`, then ask for confirmation. Do not append a score or review verdict.

### Revision

```text
本轮处理的 Reviewer 反馈:
- <problem and required decision>

<the complete regenerated plan>

请确认这份完整 Plan 是否可以重新交给 $plan-review。
```

### Approved Handoff

```text
<the unchanged approved plan>

审核结果:
<the Reviewer result>

上游:
- $aim 保持有效且未修改。

下一步:
- 交给 $spec-make。
```

## Common Mistakes

- Rebuilding the Reviewer inside Maker.
- Starting from an unapproved or stale Aim.
- Treating P0 / P1 / P2 as calendar phases instead of priority.
- Listing features without connecting them to user value and the Aim.
- Hiding a critical open decision inside an assumption.
- Choosing architecture or task-level implementation details in a product plan.
- Editing only one field after review instead of regenerating the complete plan.
