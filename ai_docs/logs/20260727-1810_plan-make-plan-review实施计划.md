# Plan Make / Plan Review 实施计划

> 文档状态：已完成的历史实施与验证记录。当前行为以 `skills/plan-make/`、`skills/plan-review/` 及其合同测试为准。

**日期：2026-07-27**
**状态：已完成并通过全量 live eval、E2E 与本地回归**

## 目标

在已通过的 `$aim` 与 `spec-make` 之间建立一对独立 Skill：

- `plan-make`：通过多轮对话生成完整 `plan.md`，只负责创建和修订，不负责判分。
- `plan-review`：独立检查计划是否完整、一致、可执行，并返回通过、修订或驳回。

两者共同纳入 SnapTask 自动化验证体系，复用现有 Maker / Reviewer 的静态契约、持久用例、三次严格多数共识与生成到审查 E2E 模式。

## 核心契约

### `plan.md`

必须包含：

1. 功能清单：P0 / P1 / P2，说明功能、用户价值和与 Aim 的对应关系。
2. 非功能需求：性能、安全、可用性、可维护性等约束；不适用项需说明原因。
3. 用户旅程：核心路径的触发、步骤、结果和关键失败状态。
4. 阶段划分：里程碑、交付物、进入/退出条件和依赖。
5. 风险记录：已知风险、假设、待确认点及其处理方式。

### 边界

- 只接受已通过且未失效的 `$aim` 作为规范性上游。
- Maker 不评分、不替代 Reviewer，不静默修改或削弱 Aim。
- Reviewer 不重写 Plan，不把缺失信息补成事实。
- Approved 原样交给 `$spec-make`；Revision 返回 `$plan-make`；Rejected 停止下游。
- 上游 Aim 为 stale、缺失或未通过时，不允许批准 Plan。

## 验证层次

1. 静态契约：目录、元数据、模板、rubric、三态和 handoff。
2. 持久行为用例：Maker 覆盖 discovery、draft、revision、approved handoff；Reviewer 覆盖三态、stale 和 Aim 一致性。
3. live eval：先运行代表性小样本，再运行全量三次严格多数共识。
4. E2E：由 Maker 生成 Plan，在新上下文中交给 Reviewer 审查。
5. 全量回归：现有 Aim、Goal、Task Decompose 验证不得退化。

## 实施顺序

1. 先写静态契约并确认 RED。
2. 初始化并实现两个 Skill、模板、rubric 和 UI 元数据。
3. 补齐持久 JSON 用例及 live eval harness。
4. 小范围 live eval，基于真实 finding 修订。
5. 全量共识、E2E 和仓库全量回归。

## 当前验证证据

### 已完成

- `plan-make` 与 `plan-review` 静态契约通过。
- 两个 Skill 均通过官方 `quick_validate.py`。
- Plan Maker 与 Plan Reviewer 的默认三次严格多数共识逻辑通过静态合同。
- Plan Reviewer harness 同时接受符合相同语义合同的中文和英文输出。
- 2 条 E2E case 静态契约通过。
- Maker 代表性单次诊断样本：
  - discovery：通过。
  - complete draft：通过。
  - unapproved Aim gate：通过。
- Reviewer 代表样本：
  - Approved：修正真实 fixture 缺口后 3/3 通过。
  - Revision（stale upstream）：3/3 通过。
  - Rejected（违反 Aim 边界）：3/3 通过。
- 既有 Goal、Aim、Task Decompose 静态合同全部回归通过。
- 全部 JSON 可解析，`git diff --check` 通过。

## 2026-07-28 本地续跑审计

- 新增 Plan Maker 共识静态合同，先观察缺少共识函数的 RED，再实现默认三次严格多数并转为 GREEN。
- 新增 Plan Reviewer 英文输出合同，先观察缺少双语验证入口的 RED，再实现中英文等价标题与七个 gate 检查并转为 GREEN。
- Codex 额度恢复后完成 Plan Maker 全量 live eval：6/6 case 均达到三次严格多数，其中每个 case 最终均为 3/3 通过。
- 完成 Plan Reviewer 全量 live eval：8/8 case 均达到三次严格多数，其中每个 case 最终均为 3/3 返回预期 verdict。
- 完成 Plan Maker → 独立 Plan Reviewer E2E：
  - `approved-api-docs-zh` 在修复 fixture 的 P1/P2 与 M2/M3 顺序冲突后为 3/3 Approved。
  - `approved-atomic-readme-zh` 为 2/3 Approved，满足严格多数；唯一失败来自生成验证器把上游 `通过: Approved` 误判为 Maker 自评，已新增静态回归以区分上游状态与审核标题。
- 基于 live finding 修复三类验证问题，未降低 Reviewer 标准：
  - Maker approved handoff 允许原样携带 Reviewer 的既有评分，但其他模式仍禁止 Maker 自评。
  - Reviewer harness 接受语义等价的中英文标题与 verdict 前缀。
  - E2E fixture 补齐成功样本、覆盖率分母、示例安全边界，并保证产品优先级与交付阶段一致。
- 全量本地回归通过：13 个静态合同、9 个 harness 自检或 case 装载、8 个 Skill 的官方 `quick_validate.py`、全部 JSON 解析和 `git diff --check` 均为绿色。

Plan Make / Plan Review 阶段现已满足本计划定义的五层验收，不再有额度或验证缺口。
