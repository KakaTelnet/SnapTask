# Scope Template

A Scope is two documents reviewed as one gate. Emit both parts under their own headings so the managed state can retain them as `aim.md` and `plan.md`. Use every section; write why a field is not applicable instead of omitting it.

## Aim

```text
背景:
<current state, problem, or opportunity>

目标用户:
<who benefits or is affected>

核心价值:
<why this matters and what changes>

不做的事:
<explicit boundaries>

成功标准:
<observable condition for done>
```

## Plan

```text
功能清单:
P0 / P1 / P2:
- 功能 / Feature:
  用户价值 / User value:
  Aim trace:

非功能需求:
- 类别 / Category:
  约束 / Constraint:
  验证方式 / Verification:

用户旅程:
- 触发 / Trigger:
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

P0 is the coherent minimum outcome. Priority is not phase. Every P0 feature traces to Aim; a boundary mismatch is a Scope inconsistency.
