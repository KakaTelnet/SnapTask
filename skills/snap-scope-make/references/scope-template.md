# Scope Template

A scope is two documents reviewed as one gate. Emit both parts under their own headings so they can be stored as `aim.md` and `plan.md`.

Use every section. When a field does not apply, state why instead of omitting it. Respond in the user's language.

## Aim

```text
背景:
<current state, problem, or opportunity in one sentence>

目标用户:
<who will use or benefit from this>

核心价值:
<what problem this solves and why it is worth doing>

不做的事:
<explicit boundaries to prevent scope creep>

成功标准:
<how we will know this is done — observable, not a feeling>
```

## Plan

```text
功能清单:
P0:
- 功能 / Feature:
  用户价值 / User value:
  Aim trace:

P1:
- 功能 / Feature:
  用户价值 / User value:
  Aim trace:

P2:
- 功能 / Feature:
  用户价值 / User value:
  Aim trace:

非功能需求:
- 类别 / Category:
  约束 / Constraint:
  验证方式 / Verification:

用户旅程:
- 旅程 / Journey:
  触发 / Trigger:
  核心步骤 / Steps:
  成功结果 / Success outcome:
  关键失败状态 / Failure states:

阶段划分:
- 阶段 / Phase:
  交付物 / Deliverables:
  依赖 / Dependencies:
  进入条件 / Entry condition:
  退出条件 / Exit condition:

风险记录:
- 类型 / Type: risk | assumption | open decision
  内容 / Description:
  影响 / Impact:
  处理方式或责任人 / Mitigation or owner:
```

## Rules

- Every P0 feature carries an `Aim trace` back to a line in the Aim part. A feature with no trace is either out of scope or the Aim part is incomplete.
- Priority and phase are different: P0 / P1 / P2 express product priority; phases express delivery order, dependencies, and observable exit conditions.
- Write `无` with a reason when a priority, constraint category, or risk type is not applicable.
- The Plan part never restates the Aim part in weakened form. If they disagree, the disagreement is the finding.
