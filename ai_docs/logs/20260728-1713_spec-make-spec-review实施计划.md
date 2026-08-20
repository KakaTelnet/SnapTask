# Spec Make / Spec Review 实施计划

> 文档状态：历史实施与验证记录，保留截至 2026-07-29 的证据和剩余条件。当前行为以 `skills/spec-make/`、`skills/spec-review/` 及其合同测试为准。

**日期：2026-07-28**  
**状态：Maker / Reviewer 全量 live eval 完成；复杂 E2E 证据闭环中**

## 目标

在已通过的 `$plan` 与 `rules-make` 之间建立独立的 `spec-make` / `spec-review` Skill 对：

- `spec-make`：把已批准且未失效的 Aim 与 Plan 转换为完整 `spec.md`，并为重要架构决策生成 ADR。
- `spec-review`：独立检查架构边界、数据与接口契约、部署视图和决策闭合度，返回通过、修订或驳回。

两者继续使用 SnapTask 的五层验证：静态合同、持久行为 case、三次严格多数 live eval、生成到独立审核 E2E、全量回归。

## 文档合同

完整 Spec 必须包含：

1. 总体架构：系统上下文、分层、技术选择、关键约束和与 Plan 的追溯。
2. 模块清单：每个模块的单一职责、拥有的数据、对外接口和依赖。
3. 数据模型：核心实体、关系、不变量、生命周期及敏感数据处理。
4. 接口约定：输入、输出、错误、权限、幂等或一致性语义和兼容性要求。
5. 部署视图：运行单元、依赖服务、网络或信任边界、配置、迁移与可观测性；不适用时说明原因。
6. ADR 索引：重要且难以逆转的架构决策、备选方案、后果和状态。
7. 风险记录：架构风险、假设、开放决策、影响及处理责任。

## 核心边界

- 仅接受完整、已批准、非 `stale` 的 `$aim` 与 `$plan` 快照。
- Spec 必须保留 Aim 和 Plan 的目标用户、价值、范围、优先级、非功能约束、旅程和阶段门槛。
- Maker 不评分、不代替 Reviewer，不静默发明产品需求，也不进入代码任务、目录规范、分支流程或实现排期。
- Reviewer 只审核，不重写 Spec，不替作者选择技术或补造事实。
- 关键架构选择必须进入 ADR；低影响、易逆转的局部选择可留给下游。
- Approved 原样交给 `$rules-make`；Revision 返回 `$spec-make`；Rejected 停止下游。

## Reviewer 硬门槛

Spec 只有在以下门槛全部满足时才能 Approved：

1. 上游 Aim 与 Plan 有效、已批准且未失效。
2. 架构与产品目标、边界、优先级和非功能约束一致。
3. 系统上下文、分层和运行职责完整且没有隐含的关键组件。
4. 模块职责、所有权、接口和依赖清楚，无循环或共享写入歧义。
5. 数据实体、关系、不变量、生命周期和敏感数据边界足以支撑 Plan。
6. 接口合同包含成功与失败语义、权限和适用的一致性、幂等、版本或兼容性约束。
7. 部署、迁移、配置、可观测性、恢复和信任边界与相关 NFR 对齐。
8. 关键决策有 ADR；关键风险、假设和开放决策均有影响与处理路径。

任何 `需要修订` 或 `暂无法判断` 都阻止 Approved。根本违反上游边界、没有可用架构路径或必须由 Reviewer wholesale 发明架构时为 Rejected。

## 实施与验证顺序

1. 建立 Maker、Reviewer 和 E2E 静态合同，先确认缺少 Skill 与 fixture 时为 RED。
2. 使用官方 `skill-creator` 初始化两个 Skill，生成 UI 元数据。
3. 实现 Spec 模板、ADR 模板、Reviewer rubric 和三态 handoff。
4. 增加 Maker、Reviewer 与 E2E 持久 JSON case，覆盖中英文、stale、边界冲突、原子项目和有状态系统。
5. 实现三次严格多数 harness；先运行小范围 live eval，再运行全量。
6. 运行 Maker → 新上下文 Reviewer E2E；只依据真实 finding 修复，不降低硬门槛。
7. 回归 Aim、Plan、Goal、Task Decompose 的全部静态合同、Skill 校验、JSON 与 diff 检查。

## 完成标准

- 两个 Skill 通过官方 `quick_validate.py`。
- Maker 与 Reviewer 全量 case 均达到三次严格多数共识。
- 至少两条 Spec E2E case 达到三次严格多数共识。
- ADR、stale、Rejected stop、Revision 回流和 Approved 原样 handoff 均有静态与行为证据。
- 现有 SnapTask 验证无退化，且没有未披露的剩余验证类别。

## 2026-07-28 实施与验证记录

### 已完成

- 按官方 `skill-creator` 初始化并实现 `spec-make` 与 `spec-review`。
- 完成 Spec、ADR、Reviewer rubric、UI 元数据与插件入口。
- 建立 6 条 Maker case、8 条 Reviewer case、2 条生成到独立审核 E2E case。
- 建立 Maker、Reviewer 三次严格多数 harness 与 E2E harness。
- 5 个 Spec 静态合同全部通过，两个 Skill 均通过官方 `quick_validate.py`。
- 加入 Spec 后的 18 个全仓库静态合同、10 个 Skill 结构验证、全部 JSON 与 `git diff --check` 均通过。

### 小范围 live eval

- Spec Maker 完整 Draft：1/1 通过。
- Spec Reviewer Rejected 边界冲突：1/1 返回预期 Rejected。
- Spec Reviewer 可修订共享写冲突：补齐其余架构合同后，1/1 返回预期 Revision。
- Spec Reviewer Approved fixture 的连续 Revision finding 均为真实缺口，已依次补齐：
  - P0-P2 与 M0-M3 的架构承接、退出与回退条件；
  - ImportSpec、DocumentVersionCommitted、Browse 与 Search 接口语义；
  - 唯一写者、版本保留、staging 内容传递和摘要校验；
  - Git 权限权威、撤权时效、webhook 防伪与 fail-closed；
  - 安全示例分类与发布门禁；
  - 全页面性能 SLI、月可用性 SLI、RPO/RTO 验收；
  - Search service 的运行单元、mTLS、验签密钥与 ADR-004。
- 额度恢复并取得具体数据外发授权后，`approved-complete-zh` 复审返回预期 Approved，1/1 通过。

这些修订均增强 fixture 和合同，没有降低 Reviewer hard gate。

## 2026-07-29 全量验证记录

### Spec Maker

- 6/6 case 均取得三次严格多数共识。
- `discovery-approved-plan-zh` 与 `revision-complete-regeneration-zh` 的初始 fixture 只有“输入完整”声明、没有真实完整快照；补齐 Approved Aim / Plan 和当前 Spec / ADR / Reviewer finding 后，定向复跑均为 3/3。
- Maker 与 E2E 的单次生成 timeout 从 300 秒提高到 600 秒；复杂 E2E 出现真实 600 秒超时后，E2E 上限进一步提高到 900 秒。超时仍直接计失败并保留诊断。

### Spec Reviewer

- 8/8 case 均取得三次严格多数共识。
- `revision-missing-adr-migration-zh` 在消除与零停机 Plan 的直接矛盾后为 3/3 Revision。
- `approved-complete-zh` 在补齐性能预算和运行合同后最终为 3/3 Approved；此前 2/3 中的少数派性能 finding 被确认有效并修复，没有用多数票忽略。

### Spec E2E

- `approved-atomic-readme-zh`：生成 3/3，独立 Reviewer 3/3 Approved，已完成。
- `approved-api-docs-zh`：生成链路已多次 3/3 成功，但独立 Reviewer 持续发现真实架构缺口，尚未取得最终三次严格多数。
- 已依据 live finding 逐步固化：
  - 仓库级原子扫描、TOMBSTONE、增量 delta、checkpoint、fencing 与接管；
  - Catalog / Access transactional outbox、DLQ publish-before-ack 和 GC；
  - Search 四态收敛、alias checkpoint、稳定分页和运行时 flag；
  - FirstCall challenge、当前仓库授权、证据消费、固定 cohort 与 72 小时门槛；
  - M0-M3 evidence、严格 rollout 状态机、稳定 canary 分桶和完成后运营 override；
  - 页面性能、同步、新鲜度、月 availability、RPO / RTO 与外部能力验证。
- 最新 fixture 的静态合同通过；最近一次诊断已完成 Spec 生成，但 Reviewer 调用因 Codex usage limit 未产生结果。该次不得计作行为失败或通过。

### 全量静态回归

- 18/18 SnapTask 静态合同通过。
- 3/3 Spec harness `--list` 检查通过。
- 10/10 Skill 通过官方 `quick_validate.py`。
- 合计 31/31 回归检查通过。
- `.codex-plugin/plugin.json` 与 `tests/*.json` 全部通过 `jq empty`。
- `git diff --check` 通过。

### 剩余完成条件

1. 额度恢复后，对最新 `approved-api-docs-zh` 先执行一次诊断性 E2E。
2. 诊断 Approved 后执行正式三次；至少 2/3 Approved，且任何少数派真实 finding 必须先修复。
3. 两条 E2E 都取得严格多数后，重新运行 31 项静态回归、JSON 与 diff 检查，再做完成审计。
