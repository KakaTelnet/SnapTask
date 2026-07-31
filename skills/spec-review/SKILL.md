---
name: spec-review
description: Use when an architecture Spec and ADR set must be independently gated for upstream fidelity, module and data ownership, interface safety, deployment readiness, and handoff quality before project rules are defined.
---

# Spec Review

## Overview

Review an architecture Spec independently. Decide whether it faithfully turns the approved `$aim` and `$plan` into a coherent, safe, and actionable technical contract for `$rules-make`.

Read `references/spec-review-rubric.md` before every review. Review only; do not rewrite the Spec or choose missing architecture decisions for the author.

## Upstream Validity Check

Before scoring:

1. Require the complete `$aim` snapshot and its `通过: Approved` result.
2. Require the complete `$plan` snapshot and its `通过: Approved` result.
3. Require the complete Spec and every ADR named in its index.
4. Check for a `stale` marker or evidence that Aim or Plan changed after approval.

If an upstream artifact is missing, unapproved, or stale, do not approve the Spec. Return `修订: Revision Required` and route Aim issues to their owning Maker and Reviewer or Plan issues to `$plan-make` and `$plan-review`. If Aim or Plan is explicitly Rejected, stop the pipeline.

Treat supplied approved snapshots as immutable. Do not use unrelated repository material as hidden authority.

## Review Workflow

1. Extract immutable product boundaries, priorities, journeys, phases, and NFRs from `$aim` and `$plan`.
2. Trace them into architecture, modules, data, interfaces, deployment, ADRs, and risks.
3. Apply all hard gates in the rubric before scoring.
4. Check each module for one clear responsibility, owned data, public interfaces, and dependency direction.
5. Check cross-module writes, cycles, hidden shared state, and interface failure semantics.
6. Check deployment, migration, trust boundaries, observability, recovery, and NFR verification in proportion to the system.
7. Verify consequential choices have ADR context, alternatives, consequences, and Plan trace.
8. Return one verdict and evidence-backed findings. Do not patch the Spec.

## Judgment Rules

- `通过: Approved`: all eight hard gates are satisfied, score is 8-10, and no critical decision, shared-write ambiguity, unsafe migration, or upstream conflict remains.
- `修订: Revision Required`: the intended architecture is usable, but one or more correctable gaps prevent safe downstream handoff.
- `驳回: Rejected`: the Spec fundamentally violates approved boundaries, has no coherent architecture path, or would require the Reviewer to invent most of the technical contract.

Do not lower a gate because implementation seems easy. Do not demand distributed-system machinery for an intentionally atomic system; require explicit simplicity and observable verification instead.

## Handoff Contract

- Approved: preserve the Spec and ADRs unchanged; hand them with `$aim`, `$plan`, and this review result to `$rules-make`.
- Revision: return findings to `$spec-make`; all affected sections and ADRs must be regenerated before full re-review.
- Rejected: stop downstream work; route an architecture problem to `$spec-make` or an upstream conflict to the owning Maker.

Do not edit an Approved artifact during handoff.

## Output Contract

Use this structure:

```text
审核结果: 通过: Approved | 修订: Revision Required | 驳回: Rejected
综合评分: <0-10>/10

总体判断:
<why the Spec is or is not safe for downstream rules>

做得好的地方:
- <evidence-backed strength or 无>

关键检查:
| 检查项 | 结果 | 证据 |
| 上游有效性 | 已满足 / 需要修订 / 暂无法判断 | ... |
| Plan 一致性 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 架构闭合度 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 模块边界 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 数据完整性 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 接口合同 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 部署与运行 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 决策与风险闭合 | 已满足 / 需要修订 / 暂无法判断 | ... |

需要改进的地方:
1. 问题: ...
   影响: ...
   修改要求: ...

假设与未知项:
- ...

剩余工作与风险:
- ...

下一步:
- ...
```

For Approved, write `无` under needed improvements and route to `$rules-make`. For Revision or Rejected, include at least one complete finding.
