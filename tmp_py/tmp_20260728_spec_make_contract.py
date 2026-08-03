"""Check the Spec Make contract and persistent evaluation cases."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "spec-make" / "SKILL.md"
SPEC_TEMPLATE = ROOT / "skills" / "spec-make" / "references" / "spec-template.md"
ADR_TEMPLATE = ROOT / "skills" / "spec-make" / "references" / "adr-template.md"
CASES = ROOT / "tests" / "spec-make-cases.json"
AGENT = ROOT / "skills" / "spec-make" / "agents" / "openai.yaml"


def require(text: str, fragments: list[str], source: str) -> list[str]:
    """Return missing required fragments for one contract source."""
    return [f"{source}: missing {item!r}" for item in fragments if item not in text]


def main() -> int:
    """Validate Maker protocol, templates, and evaluation coverage."""
    failures: list[str] = []

    sources = {
        "spec-make/SKILL.md": SKILL,
        "spec-template.md": SPEC_TEMPLATE,
        "adr-template.md": ADR_TEMPLATE,
    }
    texts: dict[str, str] = {}
    for name, path in sources.items():
        if not path.exists():
            failures.append(f"{name}: missing {path.relative_to(ROOT)}")
            texts[name] = ""
        else:
            texts[name] = path.read_text(encoding="utf-8")

    failures.extend(require(texts["spec-make/SKILL.md"], [
        "name: spec-make",
        "Core Boundary",
        "Upstream Gate",
        "Intake",
        "Discovery",
        "Progressive Summary",
        "Draft",
        "$aim",
        "$plan",
        "$plan-review",
        "$spec-review",
        "$rules-make",
        "complete Spec",
        "Do not score",
        "sole normative contract",
        "exact machine-verifiable contracts",
        "Normative Contract Ledger",
        "总体架构",
        "模块清单",
        "数据模型",
        "接口约定",
        "部署视图",
        "ADR",
        "风险记录",
        "Spec Draft",
        "Result Handling",
        "通过: Approved",
        "修订: Revision Required",
        "驳回: Rejected",
        "stale",
    ], "spec-make/SKILL.md"))
    failures.extend(require(texts["spec-template.md"], [
        "总体架构",
        "Plan trace",
        "模块清单",
        "Owned data",
        "数据模型",
        "Invariant",
        "接口约定",
        "Errors",
        "部署视图",
        "Trust boundary",
        "ADR 索引",
        "风险记录",
    ], "spec-template.md"))
    failures.extend(require(texts["adr-template.md"], [
        "ADR",
        "Status",
        "Context",
        "Decision",
        "Alternatives",
        "Consequences",
        "Plan trace",
    ], "adr-template.md"))

    if not CASES.exists():
        failures.append("cases: missing tests/spec-make-cases.json")
    else:
        payload = json.loads(CASES.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1:
            failures.append("cases: schema_version must be 1")
        cases = payload.get("cases", [])
        if len(cases) < 6:
            failures.append(f"cases: need at least 6 cases, got {len(cases)}")
        ids = [case.get("id") for case in cases]
        if len(ids) != len(set(ids)):
            failures.append("cases: duplicate ids found")
        required_modes = {
            "discovery", "draft", "upstream_gate", "revision", "approved_handoff"
        }
        modes = {case.get("mode") for case in cases}
        if missing := required_modes - modes:
            failures.append(f"cases: missing modes: {missing}")
        cases_by_id = {case.get("id"): case for case in cases}
        fixture_contracts = {
            "discovery-approved-plan-zh": [
                "完整 $aim 快照",
                "目标用户",
                "范围",
                "成功标准",
                "完整 $plan 快照",
                "阶段门槛",
                "非功能约束",
                "$aim-review: 通过: Approved",
                "$plan-review: 通过: Approved",
            ],
            "discovery-data-ownership-zh": [
                "完整 $aim 快照",
                "完整 $plan 快照",
                "$aim-review: 通过: Approved",
                "$plan-review: 通过: Approved",
                "未 stale",
                "唯一写入所有者",
            ],
            "revision-complete-regeneration-zh": [
                "完整 $aim 快照",
                "完整 $plan 快照",
                "当前完整 Spec",
                "总体架构",
                "模块清单",
                "数据模型",
                "接口约定",
                "部署视图",
                "当前 ADR",
                "$spec-review: 修订: Revision Required",
                "风险记录",
            ],
        }
        for case_id, fragments in fixture_contracts.items():
            case = cases_by_id.get(case_id)
            if case is None:
                failures.append(f"cases: missing required fixture {case_id!r}")
                continue
            failures.extend(require(
                case.get("input", ""),
                fragments,
                f"cases/{case_id}/input",
            ))

    if not AGENT.exists():
        failures.append("agent: missing skills/spec-make/agents/openai.yaml")
    else:
        agent_text = AGENT.read_text(encoding="utf-8")
        failures.extend(require(agent_text, [
            "display_name",
            "short_description",
            "default_prompt",
            "$spec-make",
            "$spec-review",
        ], "spec-make/agents/openai.yaml"))

    if failures:
        print("FAILURES:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("OK: spec-make contract valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
