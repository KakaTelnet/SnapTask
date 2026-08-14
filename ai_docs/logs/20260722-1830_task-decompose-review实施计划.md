# Task Decompose Review 实施计划

> 文档状态：已执行的历史实施计划。文中的 `Ready` 和 `Proposed` 是当时状态，不是当前待办；当前行为以 Skill、fixtures 和合同脚本为准。

## 目标行为

新增独立、只审核的 `task-decompose-review` Skill，并通过静态合同、受控 fixture live eval 和代表性端到端评估，证明 `task-decompose` 能正确处理上游 Goal 状态、保持合同边界并生成低冲突且可验证的任务卡。

## 已冻结合同

- 新 Skill 名称：`task-decompose-review`。
- 首行 verdict：`拆分审核结果: 通过: Approved`、`拆分审核结果: 修订: Revision Required`、`拆分审核结果: 驳回: Rejected`。
- 输入：Goal、Goal Review 结果、Task Decompose 输出、用户明确的 bypass 或补充决定。
- 8 个硬门槛：上游门禁、验收覆盖、合同保持、任务独立、依赖顺序、冲突风险、验证出口、完成可见性。
- 受控 fixture：10 个，分布为 3 Approved、5 Revision Required、2 Rejected，覆盖 Markdown、YAML、JSON、文本。
- live eval：默认 3 次，严格多数 2/3 作为 case-level 门禁。
- 端到端：Approved、Revision Required、Rejected、Unreviewed 四类上游状态。
- 首轮不覆盖 Work Loop 长期状态管理，不重构现有 harness。

## Task TDCR-01：建立静态 RED 合同

Status: Ready — 设计与必需字段已批准。  
Goal: 在新 Skill 不存在时，用自动化合同准确暴露缺失项。  
Allowed changes: `tmp_py/tmp_20260722_task_decompose_review_contract.py`、`AGENTS.md` 的测试命令列表。  
Forbidden changes: 不创建 `skills/task-decompose-review/`，不修改现有 `task-decompose`。  
Dependent contracts: 已冻结合同和 `skills/task-decompose/references/task-card.md`。  
Invariants to preserve: Maker、Goal Reviewer 的合同测试不变。  
Verification exit: 在项目 venv 中运行新合同脚本，确认因缺少新 Skill、rubric、metadata 和 fixtures 而失败，而不是语法或路径错误。  
Conflict risk: Low；新增独立脚本。  
Parallel suitability: Serial；后续所有任务依赖该 RED 合同。  
Next action: 写测试并观察预期失败。

## Task TDCR-02：初始化并实现最小审核 Skill

Status: Proposed — 等待 TDCR-01 RED 证据。  
Goal: 创建通过基础合同的 `task-decompose-review` Skill 和 rubric。  
Allowed changes: `skills/task-decompose-review/SKILL.md`、`agents/openai.yaml`、`references/review-rubric.md`。  
Forbidden changes: 不修改 `task-decompose` 生成协议，不创建 README 或额外说明文件。  
Dependent contracts: TDCR-01、官方 `skill-creator` 初始化和快速校验规则。  
Invariants to preserve: 只审核、不执行、不默认重写；Goal Review 仍是上游事实。  
Verification exit: 新合同从缺少 Skill 的失败推进到仅剩 fixture 缺失；官方 `quick_validate.py` 通过。  
Conflict risk: Medium；Skill 与 rubric 必须保持 verdict 和硬门槛一致。  
Parallel suitability: Serial。  
Next action: 使用官方初始化脚本创建骨架，再以最小内容替换占位符。

## Task TDCR-03：建立受控 fixture corpus 与 loader

Status: Proposed — 等待审核合同稳定。  
Goal: 建立能独立测试审核器判断力的 10 个多格式配对样本。  
Allowed changes: `tests/task-decompose-review-fixtures.json`、`tests/task-decompose-review-fixtures/`、`tmp_py/tmp_20260722_task_decompose_review_fixtures.py`。  
Forbidden changes: fixture 不读取现有 Goal Reviewer 的预期结果作为隐藏答案；不把测试 metadata 混入模型输入。  
Dependent contracts: verdict 分布、8 个硬门槛、四格式覆盖。  
Invariants to preserve: 每个样本包含原始 Goal、Goal Review、拆分结果和独立 expected verdict。  
Verification exit: loader 能加载全部 10 个样本；合同验证唯一 ID、3/5/2 分布、格式覆盖、payload 长度和 metadata 隔离。  
Conflict risk: Medium；样本判定必须与 rubric 一致。  
Parallel suitability: Serial；先冻结 schema，再写样本。  
Next action: 先写 manifest/loader 失败断言，再逐个补齐样本。

## Task TDCR-04：建立 Reviewer live harness 与共识自测

Status: Proposed — 等待 fixture loader GREEN。  
Goal: 在隔离上下文中调用新审核 Skill，并用稳定的 run-level 与 case-level 合同判断结果。  
Allowed changes: `tmp_py/tmp_20260722_run_task_decompose_review_evals.py`、`tmp_py/tmp_20260722_task_decompose_review_consensus_contract.py`。  
Forbidden changes: 不复用模型自己的解释替代 expected verdict；不读取无关仓库文件。  
Dependent contracts: `--list`、`--ids`、`--repeat`、3-run 默认和严格多数规则。  
Invariants to preserve: 原始输出写入 `/private/tmp`；单次失败保留；只有 case-level 共识决定退出码。  
Verification exit: 2/3 通过、1/3 失败、显式 repeat 和 fixture 默认值均有 RED-GREEN 单元证据；`--list` 加载 10 个案例且不调用模型。  
Conflict risk: Low；独立 harness。  
Parallel suitability: Serial；live eval 依赖它。  
Next action: 先写共识合同，再实现最小 harness。

## Task TDCR-05：稳定审核器行为

Status: Proposed — 等待静态链路全绿。  
Goal: 证明 `task-decompose-review` 能稳定识别 10 个受控样本。  
Allowed changes: 仅根据真实失败最小修改新 Skill、rubric 或对应 fixture。  
Forbidden changes: 不降低硬门槛，不为追逐单次随机 verdict 无限扩写 fixture。  
Dependent contracts: 受控 corpus 和 live harness。  
Invariants to preserve: 先代表性样本、后全量；同一具体缺口最多两轮修正，无新证据时转为共识判断。  
Verification exit: 先运行 Approved/Revision/Rejected 各一个代表性案例；健康后运行 10 个案例的 3-run 共识并达到 10/10 case pass。  
Conflict risk: Medium；模型判定存在非确定性。  
Parallel suitability: Serial。  
Next action: 运行小范围 live eval 并阅读每个失败报告。

## Task TDCR-06：建立四状态端到端评估

Status: Proposed — 仅在 Reviewer 自身稳定后开始。  
Goal: 验证 `task-decompose` 的真实输出能被独立审核者接受。  
Allowed changes: 端到端 case manifest、loader 和独立 harness；只有确证生成合同缺口时才修改 `task-decompose/SKILL.md`。  
Forbidden changes: 不让生成器看到 reviewer expected verdict；不在同一模型上下文中生成和审核。  
Dependent contracts: Approved、Revision Required、Rejected、Unreviewed 四类输入规则。  
Invariants to preserve: 两次独立模型调用；分别保存生成结果和审核结果；区分生成失败与审核失败。  
Verification exit: 四类代表性场景均产生正确模式行为，并由新鲜审核上下文给出 `通过: Approved`；采用 3-run、2/3 共识。  
Conflict risk: High；双模型非确定性与调用成本叠加。  
Parallel suitability: Serial。  
Next action: 先单案例运行，再扩展四类状态。

## Task TDCR-07：全量回归与交付检查

Status: Proposed — 等待前六项完成。  
Goal: 证明新增第四个 Skill 没有破坏现有 SnapTask 主链路。  
Allowed changes: `AGENTS.md` 测试命令和必要的插件发现 metadata。  
Forbidden changes: 不重构无关代码，不吞入临时输出或 `__pycache__`。  
Dependent contracts: Maker、Goal Reviewer、Task Decompose Review 的所有静态与行为证据。  
Invariants to preserve: 插件仍从 `./skills/` 发现 Skill；现有 verdict 和交接协议不变。  
Verification exit: 官方 Skill 校验、所有合同脚本、harness 自测、manifest 解析、代表性及全量 live eval、`git diff --check` 全部通过；工作区仅包含预期文件。  
Conflict risk: Low。  
Parallel suitability: Guard/check。  
Next action: 汇总 exact commands、退出码、run/case totals 和剩余风险。

## 执行顺序

```text
TDCR-01 -> TDCR-02 -> TDCR-03 -> TDCR-04 -> TDCR-05 -> TDCR-06 -> TDCR-07
```

所有任务串行执行。原因不是文件数量，而是每一步都冻结下一步依赖的审核合同、fixture schema 或行为 oracle。
