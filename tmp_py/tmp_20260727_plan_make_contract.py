"""Check the Plan Make contract and persistent evaluation cases."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "plan-make" / "SKILL.md"
TEMPLATE = ROOT / "skills" / "plan-make" / "references" / "plan-template.md"
CASES = ROOT / "tests" / "plan-make-cases.json"
AGENT = ROOT / "skills" / "plan-make" / "agents" / "openai.yaml"


def require(text: str, fragments: list[str], source: str) -> list[str]:
    """Return missing required fragments for one contract source."""
    return [f"{source}: missing {item!r}" for item in fragments if item not in text]


def main() -> int:
    """Validate Maker protocol, template, and evaluation coverage."""
    failures: list[str] = []

    if not SKILL.exists():
        failures.append("skill: missing skills/plan-make/SKILL.md")
        skill_text = ""
    else:
        skill_text = SKILL.read_text(encoding="utf-8")
    if not TEMPLATE.exists():
        failures.append("template: missing references/plan-template.md")
        template_text = ""
    else:
        template_text = TEMPLATE.read_text(encoding="utf-8")

    failures.extend(require(skill_text, [
        "name: plan-make",
        "Core Boundary",
        "Upstream Gate",
        "Progressive Summary",
        "Intake",
        "Discovery",
        "Draft",
        "$aim",
        "$aim-review",
        "$plan-review",
        "$spec-make",
        "complete plan",
        "Do not score",
        "every normative user decision in the complete plan",
        "The complete plan is the sole normative contract.",
        "功能清单",
        "非功能需求",
        "用户旅程",
        "阶段划分",
        "风险记录",
        "P0",
        "P1",
        "P2",
        "Plan Draft",
        "Result Handling",
        "通过: Approved",
        "修订: Revision Required",
        "驳回: Rejected",
        "stale",
    ], "plan-make/SKILL.md"))

    failures.extend(require(template_text, [
        "功能清单",
        "P0",
        "P1",
        "P2",
        "非功能需求",
        "用户旅程",
        "阶段划分",
        "风险记录",
        "Aim trace",
        "Exit condition",
    ], "plan-template.md"))

    if not CASES.exists():
        failures.append("cases: missing tests/plan-make-cases.json")
    else:
        payload = json.loads(CASES.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1:
            failures.append("cases: schema_version must be 1")
        cases = payload.get("cases", [])
        if len(cases) < 6:
            failures.append(f"cases: need at least 6 cases, got {len(cases)}")
        ids = [case.get("id") for case in cases]
        if len(set(ids)) != len(ids):
            failures.append("cases: duplicate ids found")
        modes = {case.get("mode") for case in cases}
        required_modes = {
            "discovery", "draft", "upstream_gate", "revision", "approved_handoff"
        }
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
            "$plan-make",
            "$plan-review",
        ], "plan-make/agents/openai.yaml"))

    if failures:
        print("FAILURES:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("OK: plan-make contract valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
