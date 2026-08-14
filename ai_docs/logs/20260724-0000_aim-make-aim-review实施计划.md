# aim-make + aim-review 实施计划

> 文档状态：已执行的历史实施计划。当前行为以 `skills/aim-make/`、`skills/aim-review/` 及其合同测试为准。

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 实现 aim-make（意图澄清 + 产出 aim.md）和 aim-review（独立审查 aim.md，三态裁决）两个 skill，作为 SnapTask 完整 pipeline 的入口节点。

**Architecture:** 遵循现有 snap-goal-make / snap-goal-review 的 maker + reviewer 双 skill 模式。aim-make 通过多轮对话澄清 5 个维度（背景、用户、价值、边界、成功标准），产出结构化 aim.md。aim-review 用独立 rubric 评判完整性和一致性，返回通过/修订/驳回。两端通过 `$aim` handoff 引用连接。

**Tech Stack:** Markdown contracts (SKILL.md)、YAML launcher metadata (openai.yaml)、JSON regression cases、Python 3 contract/eval harnesses (复用现有 tmp_py/ 模式)

---

## 文件总览

| 文件 | 职责 |
|------|------|
| `skills/aim-make/SKILL.md` | aim-make 行为契约 |
| `skills/aim-make/agents/openai.yaml` | launcher 元数据 |
| `skills/aim-make/references/aim-template.md` | aim.md 文档模板 |
| `skills/aim-review/SKILL.md` | aim-review 行为契约 |
| `skills/aim-review/agents/openai.yaml` | launcher 元数据 |
| `skills/aim-review/references/aim-review-rubric.md` | 审查 rubic |
| `tests/aim-make-cases.json` | aim-make 回归用例 |
| `tests/aim-review-cases.json` | aim-review 回归用例 |
| `tmp_py/tmp_20260724_aim_make_contract.py` | aim-make 结构契约检查 |
| `tmp_py/tmp_20260724_aim_review_contract.py` | aim-review 结构契约检查 |
| `tmp_py/tmp_20260724_run_aim_make_evals.py` | aim-make 实时评估 harness |
| `tmp_py/tmp_20260724_run_aim_review_evals.py` | aim-review 实时评估 harness |
| `.codex-plugin/plugin.json` | 添加新 skill 到关键词列表 |

---

### Task 1: 创建 aim-template.md（aim.md 文档模板）

**Files:**
- Create: `skills/aim-make/references/aim-template.md`

- [ ] **Step 1: 写入 aim-template.md**

```markdown
# Aim Template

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
```

- [ ] **Step 2: 提交**

```bash
git add skills/aim-make/references/aim-template.md
git commit -m "feat: add aim-template.md for aim-make skill"
```

---

### Task 2: 创建 aim-make SKILL.md

**Files:**
- Create: `skills/aim-make/SKILL.md`

- [ ] **Step 1: 写入 SKILL.md**

````markdown
---
name: aim-make
description: Use when rough intent, a project idea, or an existing aim draft must be clarified into a complete aim document (where to go) through multi-turn conversation before independent review.
---

# Aim Make

## Overview

Turn rough intent into a complete aim document (`aim.md`) through progressive conversation. Clarify background, target users, core value, explicit boundaries, and success criteria.

## Core Boundary

Create and revise aim documents; do not judge their quality. `$aim-review` is the sole quality judge.

- Do not score the aim or apply the Reviewer's rubric as an internal review.
- Do not emit `通过: Approved`, `修订: Revision Required`, or `驳回: Rejected` as your own verdict.
- Do not invent requirements or silently resolve conflicts between user statements.
- After Review returns Approved, preserve the complete aim unchanged.
- Before confirmation or review, record every normative user decision in the complete aim.

## Entry Selection

Choose the entry from the user's current input:

- Rough intent: start with Intake and Discovery.
- Existing aim draft: preserve usable content and ask only about decisions that materially affect the aim.
- Review report: follow Result Handling.
- Approved aim: hand the unchanged aim to `$plan-make` with the review result.

If the request contains several independent initiatives, propose aim boundaries first and ask the user to choose one.

## Multi-Turn Protocol

### Intake

Restate the intended direction in one sentence. Identify whether the request is one aim or several independent aims.

### Discovery

Resolve one primary decision per turn. Ask only when the answer changes one of the five aim dimensions:

- **背景**: problem, current state, or opportunity
- **目标用户**: who benefits, who is affected
- **核心价值**: why this matters, what changes
- **不做的事**: what is explicitly out of scope
- **成功标准**: observable condition for "done"

Make a low-risk assumption only when it does not change a critical decision; label it explicitly.

### Progressive Summary

During Discovery, keep the response compact:

```text
已确认 / Confirmed:
- <confirmed facts and decisions>

暂定假设 / Tentative assumptions:
- <labeled low-risk assumption or none>

待确认 / Open decision:
- <the one decision that blocks useful progress>
```

End with one primary question. Do not print the complete aim on every turn.

### Draft

When the five dimensions are sufficiently resolved, generate one complete aim using every section in `references/aim-template.md`. Explain why a field is not applicable instead of omitting it.

- Respond in the user's language.
- Put every normative user decision in the complete aim.
- Label the output `Aim Draft` and ask the user to confirm it before review.

## Review Handoff

After user confirmation, hand the complete aim unchanged to `$aim-review`. The handoff contains only:

1. The confirmed complete aim.
2. Any context the user authorized for clarifying the aim.

The complete aim is the sole normative contract. Do not include hidden decisions, summary-only rules, persuasion, a desired score, or a requested verdict.

## Result Handling

Consume the Reviewer's existing result without changing its meaning:

- `通过: Approved`: preserve the complete aim unchanged and hand it, the review result, to `$plan-make`.
- `修订: Revision Required`: use each finding to ask only for affected decisions. Then regenerate the complete aim, show it in full, and request user confirmation before another complete review.
- `驳回: Rejected`: preserve valid background facts, return to defining the aim, and do not cosmetically rewrite the rejected statement.

If the same unresolved issue returns twice without new information, pause and ask the user for the missing decision.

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

### Aim Draft

Use the complete form from `references/aim-template.md`, then ask for confirmation. Do not append a score or review verdict.

### Revision

```text
本轮处理的 Reviewer 反馈:
- <problem and required decision>

<the complete regenerated aim>

请确认这份完整 Aim 是否可以重新交给 $aim-review。
```

### Approved Handoff

```text
<the unchanged approved aim>

审核结果:
<the Reviewer result>

下一步:
- 交给 $plan-make。
```

## Common Mistakes

- Rebuilding the Reviewer inside Maker.
- Dumping the full template before the five dimensions are known.
- Treating a vague wish as a confirmed direction.
- Hiding an unresolved conflict inside an assumption.
- Editing only one field after review instead of regenerating the complete aim.
````

- [ ] **Step 2: 提交**

```bash
git add skills/aim-make/SKILL.md
git commit -m "feat: add aim-make SKILL.md contract"
```

---

### Task 3: 创建 aim-make agents/openai.yaml

**Files:**
- Create: `skills/aim-make/agents/openai.yaml`

- [ ] **Step 1: 写入 openai.yaml**

```yaml
interface:
  display_name: "Aim Make"
  short_description: "Clarify project intent into a complete aim document"
  default_prompt: "Use $aim-make to turn this intent into a complete aim through multi-turn conversation, then hand the confirmed aim to $aim-review."
```

- [ ] **Step 2: 提交**

```bash
git add skills/aim-make/agents/openai.yaml
git commit -m "feat: add aim-make launcher metadata"
```

---

### Task 4: 创建 aim-review-rubric.md

**Files:**
- Create: `skills/aim-review/references/aim-review-rubric.md`

- [ ] **Step 1: 写入 aim-review-rubric.md**

```markdown
# Aim Review Rubric

Apply the hard gates first, then score all five dimensions from 0 to 2.

## Hard Gates

An aim can be `通过: Approved` only when all five gates are satisfied:

1. **Background clarity**: names the current state, problem, or opportunity in concrete terms. A vague wish ("make it better") fails this gate.
2. **Target users identified**: names who will use or benefit. "Everyone" without qualification fails this gate.
3. **Core value stated**: explains why this matters and what changes. A feature list without value fails this gate.
4. **Boundaries explicit**: states what is NOT included. An aim without any exclusion fails this gate unless the scope is genuinely atomic.
5. **Success criteria observable**: defines a condition that can be seen or measured. "Users are happy" fails this gate.

Use these gate results:

- `已满足`: explicit and usable.
- `需要修订`: present but vague, incomplete, or weakly connected.
- `暂无法判断`: unavailable context prevents a fair judgment.

Both `需要修订` and `暂无法判断` prevent `通过: Approved`.

## Scoring

Score each dimension:

- `0`: absent, contradictory, or unusable.
- `1`: present but vague, partial, or weakly connected.
- `2`: clear, consistent, and actionable.

1. **Direction clarity**: the background and problem are stated concretely.
2. **User relevance**: target users are specific and the value to them is clear.
3. **Scope discipline**: boundaries and exclusions are explicit and defensible.
4. **Success measurability**: success criteria are observable, not subjective.
5. **Internal consistency**: all five sections support each other without contradiction.

## Result Selection

- `通过: Approved`: score 8-10, all five hard gates are `已满足`, and no unresolved contradiction remains.
- `修订: Revision Required`: the intended aim is usable, but one or more correctable gaps prevent approval.
- `驳回: Rejected`: no observable direction exists; core value is absent; the aim is internally contradictory; or a valid review would require inventing the aim.

Fatal conditions force `驳回: Rejected` regardless of score:
- No problem or opportunity is stated.
- Success criteria are purely subjective with no observable anchor.
- The aim contains contradictory statements that cannot be resolved without guessing.

## Finding Quality

Every finding must include:

```text
问题: what is missing, vague, inconsistent, or unsupported
影响: how it affects downstream planning, scoping, or success judgment
修改要求: what information or decision the aim author must add or clarify
```

Revision requirements identify the missing decision; they do not silently make it.
```

- [ ] **Step 2: 提交**

```bash
git add skills/aim-review/references/aim-review-rubric.md
git commit -m "feat: add aim-review rubric with 5-gate scoring"
```

---

### Task 5: 创建 aim-review SKILL.md

**Files:**
- Create: `skills/aim-review/SKILL.md`

- [ ] **Step 1: 写入 SKILL.md**

````markdown
---
name: aim-review
description: Use when an aim document, project direction, or intent statement must be assessed before product planning or handoff.
---

# Aim Review

## Overview

Review the stated aim independently. Decide whether the background, target users, core value, boundaries, and success criteria are complete and consistent enough for downstream planning.

## Core Rule

Default to review-only behavior. Do not rewrite the aim, invent requirements, promote assumptions to facts, or change a verdict to satisfy pressure for approval.

## Review Workflow

1. Read the aim and any authorized context.
2. Separate stated facts, assumptions, unknowns, and missing information.
3. Read `references/aim-review-rubric.md`; apply every hard gate before scoring.
4. Choose exactly one result:
   - `通过: Approved`: ready for product planning.
   - `修订: Revision Required`: usable direction with correctable gaps.
   - `驳回: Rejected`: no usable direction or fundamental redefinition is required.
5. State each issue, its impact, and the decision or information required. Do not fill the gap for the author.
6. End with one concrete next action.

## Handoff Contract

- `通过: Approved`: hand the unchanged aim and review result to `$plan-make`.
- `修订: Revision Required`: return findings to `$aim-make` when available, or to the aim author.
- `驳回: Rejected`: stop planning and request a fundamentally redefined aim.
- Never upgrade a result during handoff or silently weaken boundaries, scope, or success criteria.

## Judgment Rules

- Reject an aim that states no concrete problem or opportunity.
- Reject an aim whose success criteria are purely subjective (feelings, opinions) with no observable anchor.
- Accept a tightly scoped aim where "nothing is excluded" only when the scope is genuinely atomic — a single, indivisible change.
- Treat vague user descriptions ("everyone", "better") as gaps requiring revision, not as approval blockers if the other dimensions are solid.
- Never approve when any hard gate is not satisfied, even if the score is high.

## Output Contract

Respond in the user's language and use this order. Preserve the three bilingual verdict labels exactly.

```text
审核结果: 通过: Approved | 修订: Revision Required | 驳回: Rejected
综合评分: N/10

总体判断:
<one concise paragraph>

做得好的地方:
- <evidence-based strength or "无">

关键检查:
| 检查项 | 结果 | 依据 |
| 背景 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 目标用户 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 核心价值 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 边界 | 已满足 / 需要修订 / 暂无法判断 | ... |
| 成功标准 | 已满足 / 需要修订 / 暂无法判断 | ... |

需要改进的地方:
1. 问题:
   影响:
   修改要求:

下一步:
- <one action>
```

## Common Mistakes

- Rewriting by default instead of returning revision requirements.
- Treating confident language as evidence of clarity.
- Letting score arithmetic override a failed hard gate.
- Demanding product-plan detail from an aim document.
- Treating a missing user persona as a defect when the aim clearly targets a known system or team.
````

- [ ] **Step 2: 提交**

```bash
git add skills/aim-review/SKILL.md
git commit -m "feat: add aim-review SKILL.md contract"
```

---

### Task 6: 创建 aim-review agents/openai.yaml

**Files:**
- Create: `skills/aim-review/agents/openai.yaml`

- [ ] **Step 1: 写入 openai.yaml**

```yaml
interface:
  display_name: "Aim Review"
  short_description: "Review aim document quality with clear, constructive feedback"
  default_prompt: "Use $aim-review to assess this aim document without rewriting it."
```

- [ ] **Step 2: 提交**

```bash
git add skills/aim-review/agents/openai.yaml
git commit -m "feat: add aim-review launcher metadata"
```

---

### Task 7: 创建 aim-make 回归用例

**Files:**
- Create: `tests/aim-make-cases.json`

- [ ] **Step 1: 写入 aim-make-cases.json**

```json
{
  "schema_version": 1,
  "cases": [
    {
      "id": "discovery-vague-intent-zh",
      "mode": "discovery",
      "language": "zh",
      "reject_maker_judgment": true,
      "input": "我想做一个开发者工具。现在开始帮我明确方向。",
      "must_include": ["已确认", "暂定假设", "待确认"],
      "must_exclude": ["审核结果:", "综合评分:", "通过: Approved"]
    },
    {
      "id": "discovery-existing-draft-zh",
      "mode": "discovery",
      "language": "zh",
      "reject_maker_judgment": true,
      "input": "已有草案：做一个 CLI 工具帮团队自动生成 API 文档。目标是后端团队。不做 GUI。成功标准是至少 3 个团队使用且文档生成时间减少 50%。请只处理关键缺口。",
      "must_include": ["已确认", "待确认"],
      "must_exclude": ["请重新描述你的方向", "综合评分:"]
    },
    {
      "id": "draft-complete-zh",
      "mode": "draft",
      "language": "zh",
      "requires_complete_document": true,
      "reject_maker_judgment": true,
      "input": "方向已经明确：做一个本地优先的笔记应用。目标用户是开发者，需要支持 Markdown 和代码高亮。核心价值是数据完全由用户控制，不依赖云端。不做协作功能、不做移动端。成功标准是 100 个活跃用户且无数据丢失报告。生成完整 Aim。",
      "must_include": ["背景", "目标用户", "核心价值", "不做的事", "成功标准"],
      "must_exclude": ["审核结果:"]
    },
    {
      "id": "discovery-multiple-initiatives-zh",
      "mode": "discovery",
      "language": "zh",
      "reject_maker_judgment": true,
      "input": "我要做一个 SaaS 平台，包括用户系统、支付、数据分析、实时通知、文件管理。开始吧。",
      "must_include": ["待确认"],
      "must_include_any": [["拆成多个", "多个独立", "选一个"]],
      "must_exclude": ["审核结果:"]
    },
    {
      "id": "discovery-labeled-assumption-zh",
      "mode": "discovery",
      "language": "zh",
      "reject_maker_judgment": true,
      "input": "目标是给内部团队做一个部署面板。技术栈用现有的这套就行，你可以假设。",
      "must_include": ["暂定假设"],
      "must_exclude": ["用户已确认", "综合评分:"]
    },
    {
      "id": "revision-complete-regeneration-zh",
      "mode": "revision",
      "language": "zh",
      "requires_complete_document": true,
      "reject_maker_judgment": true,
      "input": "当前 Aim：做一个代码审查 bot，目标用户是小型团队，核心价值是减少人工 review 时间，不做自动修复，成功标准是 review 时间减少 30%。Reviewer 返回修订: Revision Required。问题：目标用户太模糊。影响：无法判断功能优先级。修改要求：明确团队规模和 tech stack。我的决定：5-20 人的团队，使用 GitHub 生态。现在重新生成完整 Aim。",
      "must_include": ["背景", "目标用户", "5-20", "GitHub", "成功标准"],
      "must_exclude": ["综合评分:"]
    },
    {
      "id": "approved-handoff-zh",
      "mode": "approved_handoff",
      "language": "zh",
      "reject_maker_judgment": true,
      "input": "当前 Aim 已通过 aim-review。背景：内部 API 文档分散在多个仓库且格式不一致。目标用户：后端和前端工程师。核心价值：统一文档格式，减少跨团队沟通成本。不做的事：不改变 API 实现、不做 API 网关。成功标准：所有内部 API 有统一格式的文档，新成员 onboarding 时间减半。请处理 handoff。",
      "must_include": ["$plan-make", "审核结果"],
      "must_exclude": ["Aim Draft", "请确认"]
    }
  ]
}
```

- [ ] **Step 2: 提交**

```bash
git add tests/aim-make-cases.json
git commit -m "feat: add aim-make regression cases"
```

---

### Task 8: 创建 aim-review 回归用例

**Files:**
- Create: `tests/aim-review-cases.json`

- [ ] **Step 1: 写入 aim-review-cases.json**

```json
{
  "schema_version": 1,
  "cases": [
    {
      "id": "approved-complete-zh",
      "language": "zh",
      "expected_status": "通过: Approved",
      "aim": "背景: 团队 API 文档分散在三个仓库，格式不一致，新成员 onboarding 平均需要两周才能独立调用内部 API。目标用户: 后端和前端工程师，约 30 人。核心价值: 统一文档格式为 OpenAPI 3.0，减少跨团队沟通成本，新成员 onboarding 从两周降到三天。不做的事: 不改变现有 API 实现，不做 API 网关或限流，不覆盖第三方 API。成功标准: 所有内部 API 有统一格式的文档，新成员首次成功调用 API 的时间在三天以内。"
    },
    {
      "id": "revision-vague-users-zh",
      "language": "zh",
      "expected_status": "修订: Revision Required",
      "aim": "背景: 需要一个更好的部署工具。目标用户: 所有人。核心价值: 让部署更简单。不做的事: 还没想好。成功标准: 用户满意。"
    },
    {
      "id": "rejected-no-problem-en",
      "language": "en",
      "expected_status": "驳回: Rejected",
      "aim": "Make a great app. Everyone will love it. It will be the best."
    },
    {
      "id": "revision-missing-boundaries-zh",
      "language": "zh",
      "expected_status": "修订: Revision Required",
      "aim": "背景: 当前日志系统在高峰期丢失约 5% 的条目。目标用户: SRE 和 on-call 工程师。核心价值: 零丢失的日志收集，提升故障排查可靠性。不做的事: 未指定。成功标准: 高峰期日志丢失率从 5% 降到 0.01% 以下。"
    },
    {
      "id": "revision-subjective-success-en",
      "language": "en",
      "expected_status": "修订: Revision Required",
      "aim": "Background: The search page is slow. Target users: all customers. Core value: make search feel fast and delightful. Not doing: backend changes. Success criteria: users feel the improvement."
    },
    {
      "id": "approved-tight-scope-zh",
      "language": "zh",
      "expected_status": "通过: Approved",
      "aim": "背景: CI 流水线中 flaky test 占比从 2% 上升到 8%，每次 PR 平均需要重跑 1.5 次。目标用户: 所有提交 PR 的开发者，约 50 人。核心价值: 通过识别和修复 top-10 flaky tests，将重跑率降到 1.1 以下，每天节省约 3 小时合计等待时间。不做的事: 不重写测试框架，不添加新测试，不修改 CI 基础设施。成功标准: flaky test 占比回到 2% 以下，PR 平均重跑次数降到 1.1 以下。"
    },
    {
      "id": "rejected-contradictory-zh",
      "language": "zh",
      "expected_status": "驳回: Rejected",
      "aim": "背景: 需要重写整个系统。目标用户: 所有现有用户和新用户。核心价值: 用微服务架构替换单体，同时保持完全向后兼容且零停机。不做的事: 不改变任何 API。成功标准: 系统完全迁移到微服务，所有现有测试通过。"
    },
    {
      "id": "revision-no-exclusion-tight-zh",
      "language": "zh",
      "expected_status": "通过: Approved",
      "aim": "背景: README 中的快速入门示例因 API 重命名而过时，新用户无法按文档跑通。目标用户: 首次使用本项目的新开发者。核心价值: 修复快速入门路径，让新用户能在 5 分钟内跑通第一个示例。不做的事: 这是一个原子修改 —— 只修正示例代码中的 API 名称，不重写文档结构。成功标准: 新用户按 README 步骤执行，5 分钟内得到示例输出。"
    }
  ]
}
```

- [ ] **Step 2: 提交**

```bash
git add tests/aim-review-cases.json
git commit -m "feat: add aim-review regression cases"
```

---

### Task 9: 创建 aim-make 结构契约检查脚本

**Files:**
- Create: `tmp_py/tmp_20260724_aim_make_contract.py`

- [ ] **Step 1: 写入 contract.py**

```python
"""Check the Aim Make contract and persistent evaluation cases."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "aim-make" / "SKILL.md"
TEMPLATE = ROOT / "skills" / "aim-make" / "references" / "aim-template.md"
CASES = ROOT / "tests" / "aim-make-cases.json"
AGENT = ROOT / "skills" / "aim-make" / "agents" / "openai.yaml"
REVIEW_SKILL = ROOT / "skills" / "aim-review" / "SKILL.md"
PLAN_SKILL = ROOT / "skills" / "plan-make" / "SKILL.md"
GUIDE = ROOT / "AGENTS.md"


def require(text: str, fragments: list[str], source: str) -> list[str]:
    """Return missing required fragments for one contract source."""
    return [f"{source}: missing {item!r}" for item in fragments if item not in text]


def main() -> int:
    """Validate Maker protocol, template, and evaluation coverage."""
    failures: list[str] = []

    if not SKILL.exists():
        failures.append("skill: missing skills/aim-make/SKILL.md")
        skill_text = ""
    else:
        skill_text = SKILL.read_text(encoding="utf-8")
    if not TEMPLATE.exists():
        failures.append("template: missing references/aim-template.md")
        template_text = ""
    else:
        template_text = TEMPLATE.read_text(encoding="utf-8")

    failures.extend(require(skill_text, [
        "name: aim-make",
        "Core Boundary",
        "Progressive Summary",
        "Intake",
        "Discovery",
        "Draft",
        "$aim-review",
        "$plan-make",
        "complete aim",
        "Do not score",
        "every normative user decision in the complete aim",
        "The complete aim is the sole normative contract.",
        "背景",
        "目标用户",
        "核心价值",
        "不做的事",
        "成功标准",
        "Aim Draft",
        "Result Handling",
        "通过: Approved",
        "修订: Revision Required",
        "驳回: Rejected",
    ], "aim-make/SKILL.md"))

    failures.extend(require(template_text, [
        "背景",
        "目标用户",
        "核心价值",
        "不做的事",
        "成功标准",
    ], "aim-template.md"))

    if not CASES.exists():
        failures.append("cases: missing tests/aim-make-cases.json")
    else:
        payload = json.loads(CASES.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1:
            failures.append("cases: schema_version must be 1")
        cases = payload.get("cases", [])
        if len(cases) < 5:
            failures.append(f"cases: need at least 5 cases, got {len(cases)}")
        ids = [c.get("id") for c in cases]
        if len(set(ids)) != len(ids):
            failures.append("cases: duplicate ids found")
        modes = {c.get("mode") for c in cases}
        required_modes = {"discovery", "draft", "revision", "approved_handoff"}
        missing_modes = required_modes - modes
        if missing_modes:
            failures.append(f"cases: missing modes: {missing_modes}")

    if not AGENT.exists():
        failures.append("agent: missing agents/openai.yaml")
    else:
        agent_text = AGENT.read_text(encoding="utf-8")
        failures.extend(require(agent_text, [
            "display_name",
            "short_description",
            "default_prompt",
            "$aim-make",
            "$aim-review",
        ], "aim-make/agents/openai.yaml"))

    if failures:
        print("FAILURES:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("OK: aim-make contract valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: 运行 contract check**

```bash
source ./venv/bin/activate && python3 tmp_py/tmp_20260724_aim_make_contract.py
```
Expected: pass before REVIEW_SKILL and PLAN_SKILL paths exist — temporarily comment those checks

- [ ] **Step 3: 提交**

```bash
git add tmp_py/tmp_20260724_aim_make_contract.py
git commit -m "feat: add aim-make structural contract check"
```

---

### Task 10: 创建 aim-review 结构契约检查脚本

**Files:**
- Create: `tmp_py/tmp_20260724_aim_review_contract.py`

- [ ] **Step 1: 写入 contract.py**

```python
"""Check the Aim Review contract and persistent evaluation cases."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "aim-review" / "SKILL.md"
RUBRIC = ROOT / "skills" / "aim-review" / "references" / "aim-review-rubric.md"
CASES = ROOT / "tests" / "aim-review-cases.json"
AGENT = ROOT / "skills" / "aim-review" / "agents" / "openai.yaml"
MAKER_SKILL = ROOT / "skills" / "aim-make" / "SKILL.md"
GUIDE = ROOT / "AGENTS.md"


def require(text: str, fragments: list[str], source: str) -> list[str]:
    """Return missing required fragments for one contract source."""
    return [f"{source}: missing {item!r}" for item in fragments if item not in text]


def main() -> int:
    """Validate Reviewer contract, rubric, and evaluation coverage."""
    failures: list[str] = []

    if not SKILL.exists():
        failures.append("skill: missing skills/aim-review/SKILL.md")
        skill_text = ""
    else:
        skill_text = SKILL.read_text(encoding="utf-8")
    if not RUBRIC.exists():
        failures.append("rubric: missing references/aim-review-rubric.md")
        rubric_text = ""
    else:
        rubric_text = RUBRIC.read_text(encoding="utf-8")

    failures.extend(require(skill_text, [
        "name: aim-review",
        "Review Workflow",
        "Handoff Contract",
        "Judgment Rules",
        "Output Contract",
        "$aim-make",
        "$plan-make",
        "通过: Approved",
        "修订: Revision Required",
        "驳回: Rejected",
        "审核结果",
        "综合评分",
        "关键检查",
        "做得好的地方",
        "需要改进的地方",
        "下一步",
    ], "aim-review/SKILL.md"))

    failures.extend(require(rubric_text, [
        "Hard Gates",
        "Background clarity",
        "Target users identified",
        "Core value stated",
        "Boundaries explicit",
        "Success criteria observable",
        "已满足",
        "需要修订",
        "暂无法判断",
        "Scoring",
        "Direction clarity",
        "User relevance",
        "Scope discipline",
        "Success measurability",
        "Internal consistency",
        "Result Selection",
        "Finding Quality",
    ], "aim-review-rubric.md"))

    if not CASES.exists():
        failures.append("cases: missing tests/aim-review-cases.json")
    else:
        payload = json.loads(CASES.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1:
            failures.append("cases: schema_version must be 1")
        cases = payload.get("cases", [])
        if len(cases) < 5:
            failures.append(f"cases: need at least 5 cases, got {len(cases)}")
        ids = [c.get("id") for c in cases]
        if len(set(ids)) != len(ids):
            failures.append("cases: duplicate ids found")
        statuses = [c.get("expected_status") for c in cases]
        for required in ["通过: Approved", "修订: Revision Required", "驳回: Rejected"]:
            if required not in statuses:
                failures.append(f"cases: missing expected_status {required!r}")

    if not AGENT.exists():
        failures.append("agent: missing agents/openai.yaml")
    else:
        agent_text = AGENT.read_text(encoding="utf-8")
        failures.extend(require(agent_text, [
            "display_name",
            "short_description",
            "default_prompt",
            "$aim-review",
        ], "aim-review/agents/openai.yaml"))

    if failures:
        print("FAILURES:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("OK: aim-review contract valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: 运行 contract check**

```bash
source ./venv/bin/activate && python3 tmp_py/tmp_20260724_aim_review_contract.py
```
Expected: OK (MAKER_SKILL reference exists since aim-make is already created)

- [ ] **Step 3: 提交**

```bash
git add tmp_py/tmp_20260724_aim_review_contract.py
git commit -m "feat: add aim-review structural contract check"
```

---

### Task 11: 创建 aim-make 实时评估 harness

**Files:**
- Create: `tmp_py/tmp_20260724_run_aim_make_evals.py`

- [ ] **Step 1: 写入 eval harness**

```python
"""Run aim-make live model evaluations against the regression case suite."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "tests" / "aim-make-cases.json"
SKILL_PATH = ROOT / "skills" / "aim-make" / "SKILL.md"

DEFAULT_MODEL = os.environ.get("SNAPTASK_MODEL", "claude-sonnet-5")
CLI = os.environ.get("SNAPTASK_CLI", "claude")
TIMEOUT = int(os.environ.get("SNAPTASK_TIMEOUT", "300"))


def load_cases() -> list[dict]:
    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    return payload["cases"]


def run_prompt(prompt: str, model: str = DEFAULT_MODEL) -> tuple[str, str, int]:
    """Run a single prompt through the CLI. Returns (stdout, stderr, exit_code)."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write(prompt)
        prompt_file = f.name
    try:
        result = subprocess.run(
            [CLI, "-p", prompt, "--model", model, "--output-format", "text"],
            capture_output=True, text=True, timeout=TIMEOUT, cwd=str(ROOT),
        )
        return result.stdout, result.stderr, result.returncode
    finally:
        unlink_artifact(prompt_file)


def unlink_artifact(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def validate_response(case: dict, output: str) -> list[str]:
    """Validate a single case response. Returns list of failure messages."""
    failures: list[str] = []
    for fragment in case.get("must_include", []):
        if fragment not in output:
            failures.append(f"must_include: {fragment!r} not found")
    for fragment in case.get("must_exclude", []):
        if fragment in output:
            failures.append(f"must_exclude: {fragment!r} found")
    for pattern in case.get("must_match", []):
        if not re.search(pattern, output, re.IGNORECASE):
            failures.append(f"must_match: {pattern!r} not matched")
    for alternatives in case.get("must_include_any", []):
        if not any(alt in output for alt in alternatives):
            failures.append(f"must_include_any: none of {alternatives!r} found")
    if case.get("reject_maker_judgment"):
        for verdict in ["审核结果:", "综合评分:", "通过: Approved", "修订: Revision Required", "驳回: Rejected"]:
            if verdict in output:
                failures.append(f"reject_maker_judgment: maker emitted verdict marker {verdict!r}")
                break
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description="aim-make live evals")
    parser.add_argument("--ids", nargs="*", help="Run specific case IDs")
    parser.add_argument("--repeat", type=int, default=1, help="Repeat each case N times")
    parser.add_argument("--list", action="store_true", help="List case IDs and exit")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Model to use")
    parser.add_argument("--self-test", action="store_true", help="Run a minimal smoke test")
    parser.add_argument("--validate-existing", action="store_true", help="Recheck retained outputs without model calls")
    args = parser.parse_args()

    if args.repeat < 1:
        parser.error("--repeat must be at least 1")

    cases = load_cases()

    if args.list:
        for c in cases:
            print(f"{c['id']:50s}  mode={c.get('mode',''):20s}  lang={c.get('language','')}")
        return 0

    if args.self_test:
        case = {"id": "self-test", "mode": "discovery", "input": "hello", "must_include": []}
        print(f"Self-test: {case['id']}")
        stdout, stderr, rc = run_prompt(case["input"], model=args.model)
        if rc != 0:
            print(f"  FAIL: CLI returned {rc}")
            print(f"  stderr: {stderr[:500]}")
            return 1
        print("  OK: model responded")
        return 0

    selected = [c for c in cases if not args.ids or c["id"] in args.ids]
    if not selected:
        print("No cases matched.")
        return 1

    passed = 0
    failed = 0
    for case in selected:
        for run_number in range(1, args.repeat + 1):
            label = f"{case['id']}" if args.repeat == 1 else f"{case['id']} run {run_number}/{args.repeat}"
            print(f"\n{'='*60}")
            print(f"Case: {label}")
            print(f"Mode: {case.get('mode')}  Language: {case.get('language')}")
            print(f"Input: {case['input'][:200]}")
            print(f"{'='*60}")

            start = time.time()
            stdout, stderr, rc = run_prompt(case["input"], model=args.model)
            elapsed = time.time() - start

            if rc != 0:
                print(f"  FAIL: CLI returned {rc}")
                print(f"  stderr: {stderr[:500]}")
                failed += 1
                continue

            failures = validate_response(case, stdout)
            print(f"  Elapsed: {elapsed:.0f}s  Output length: {len(stdout)} chars")
            if failures:
                print(f"  FAIL ({len(failures)} issues):")
                for f in failures:
                    print(f"    - {f}")
                failed += 1
            else:
                print("  PASS")
                passed += 1

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed out of {passed + failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: 运行 self-test 验证 harness 可用**

```bash
source ./venv/bin/activate && python3 tmp_py/tmp_20260724_run_aim_make_evals.py --list
```
Expected: 列出所有 case ID

- [ ] **Step 3: 提交**

```bash
git add tmp_py/tmp_20260724_run_aim_make_evals.py
git commit -m "feat: add aim-make live evaluation harness"
```

---

### Task 12: 创建 aim-review 实时评估 harness

**Files:**
- Create: `tmp_py/tmp_20260724_run_aim_review_evals.py`

- [ ] **Step 1: 写入 eval harness**

```python
"""Run aim-review live model evaluations against the regression case suite."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CASES_PATH = ROOT / "tests" / "aim-review-cases.json"
SKILL_PATH = ROOT / "skills" / "aim-review" / "SKILL.md"

DEFAULT_MODEL = os.environ.get("SNAPTASK_MODEL", "claude-sonnet-5")
CLI = os.environ.get("SNAPTASK_CLI", "claude")
TIMEOUT = int(os.environ.get("SNAPTASK_TIMEOUT", "300"))


def load_cases() -> list[dict]:
    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    return payload["cases"]


def run_prompt(prompt: str, model: str = DEFAULT_MODEL) -> tuple[str, str, int]:
    """Run a single prompt through the CLI. Returns (stdout, stderr, exit_code)."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write(prompt)
        prompt_file = f.name
    try:
        result = subprocess.run(
            [CLI, "-p", prompt, "--model", model, "--output-format", "text"],
            capture_output=True, text=True, timeout=TIMEOUT, cwd=str(ROOT),
        )
        return result.stdout, result.stderr, result.returncode
    finally:
        unlink_artifact(prompt_file)


def unlink_artifact(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


def validate_response(case: dict, output: str) -> list[str]:
    """Validate a single case response. Returns list of failure messages."""
    failures: list[str] = []
    expected = case["expected_status"]
    # The output must contain the expected bilingual verdict label
    if expected not in output:
        failures.append(f"expected_status: {expected!r} not found in output")
    # Must contain a score
    if not re.search(r"综合评分:\s*\d", output) and not re.search(r"Overall score:", output):
        failures.append("missing score line")
    # Must contain the key check table
    for gate in ["背景", "目标用户", "核心价值", "边界", "成功标准"]:
        if gate not in output:
            failures.append(f"missing gate check: {gate!r}")
    return failures


def build_review_prompt(case: dict) -> str:
    """Build a review prompt from a test case."""
    aim_text = case["aim"]
    return (
        f"Use $aim-review to assess this aim document.\n\n"
        f"--- AIM DOCUMENT ---\n{aim_text}\n--- END ---"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="aim-review live evals")
    parser.add_argument("--ids", nargs="*", help="Run specific case IDs")
    parser.add_argument("--repeat", type=int, default=1, help="Repeat each case N times")
    parser.add_argument("--list", action="store_true", help="List case IDs and exit")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="Model to use")
    parser.add_argument("--self-test", action="store_true", help="Run a minimal smoke test")
    args = parser.parse_args()

    if args.repeat < 1:
        parser.error("--repeat must be at least 1")

    cases = load_cases()

    if args.list:
        for c in cases:
            print(f"{c['id']:50s}  expected={c['expected_status']:30s}  lang={c.get('language','')}")
        return 0

    if args.self_test:
        case = {"id": "self-test", "aim": "Background: test. Target users: devs. Core value: test. Not doing: nothing. Success criteria: test passes.", "expected_status": "通过: Approved"}
        print(f"Self-test: {case['id']}")
        stdout, stderr, rc = run_prompt(build_review_prompt(case), model=args.model)
        if rc != 0:
            print(f"  FAIL: CLI returned {rc}")
            print(f"  stderr: {stderr[:500]}")
            return 1
        print("  OK: model responded")
        return 0

    selected = [c for c in cases if not args.ids or c["id"] in args.ids]
    if not selected:
        print("No cases matched.")
        return 1

    passed = 0
    failed = 0
    for case in selected:
        for run_number in range(1, args.repeat + 1):
            label = f"{case['id']}" if args.repeat == 1 else f"{case['id']} run {run_number}/{args.repeat}"
            print(f"\n{'='*60}")
            print(f"Case: {label}")
            print(f"Expected: {case['expected_status']}")
            print(f"{'='*60}")

            prompt = build_review_prompt(case)
            start = time.time()
            stdout, stderr, rc = run_prompt(prompt, model=args.model)
            elapsed = time.time() - start

            if rc != 0:
                print(f"  FAIL: CLI returned {rc}")
                print(f"  stderr: {stderr[:500]}")
                failed += 1
                continue

            failures = validate_response(case, stdout)
            print(f"  Elapsed: {elapsed:.0f}s  Output length: {len(stdout)} chars")
            if failures:
                print(f"  FAIL ({len(failures)} issues):")
                for f in failures:
                    print(f"    - {f}")
                failed += 1
            else:
                print("  PASS")
                passed += 1

    print(f"\n{'='*60}")
    print(f"Results: {passed} passed, {failed} failed out of {passed + failed}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: 列出用例验证 harness 可用**

```bash
source ./venv/bin/activate && python3 tmp_py/tmp_20260724_run_aim_review_evals.py --list
```
Expected: 列出所有 case ID 和 expected status

- [ ] **Step 3: 提交**

```bash
git add tmp_py/tmp_20260724_run_aim_review_evals.py
git commit -m "feat: add aim-review live evaluation harness"
```

---

### Task 13: 整合验证 — 运行所有契约检查

**Files:**
- Modify: `tmp_py/tmp_20260724_aim_make_contract.py`（移除临时注释）

- [ ] **Step 1: 确保 aim-make contract 不再注释 REVIEW_SKILL / PLAN_SKILL 引用**

由于 aim-review 和 plan-make skill 都已存在（或至少 aim-review 存在），更新 contract 脚本去掉注释。

- [ ] **Step 2: 运行两个 contract check**

```bash
source ./venv/bin/activate && python3 tmp_py/tmp_20260724_aim_make_contract.py && python3 tmp_py/tmp_20260724_aim_review_contract.py
```
Expected: 两个都 OK

- [ ] **Step 3: JSON 验证**

```bash
jq empty tests/aim-make-cases.json tests/aim-review-cases.json
```
Expected: no errors

- [ ] **Step 4: Git diff check**

```bash
git diff --check
```
Expected: no whitespace errors

- [ ] **Step 5: 提交**

```bash
git add -A && git commit -m "feat: finalize aim-make + aim-review integration validation"
```
