"""Check the Plan Review contract and persistent evaluation cases."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "plan-review" / "SKILL.md"
RUBRIC = ROOT / "skills" / "plan-review" / "references" / "plan-review-rubric.md"
CASES = ROOT / "tests" / "plan-review-cases.json"
AGENT = ROOT / "skills" / "plan-review" / "agents" / "openai.yaml"


def require(text: str, fragments: list[str], source: str) -> list[str]:
    """Return missing required fragments for one contract source."""
    return [f"{source}: missing {item!r}" for item in fragments if item not in text]


def main() -> int:
    """Validate Reviewer contract, rubric, and evaluation coverage."""
    failures: list[str] = []

    if not SKILL.exists():
        failures.append("skill: missing skills/plan-review/SKILL.md")
        skill_text = ""
    else:
        skill_text = SKILL.read_text(encoding="utf-8")
    if not RUBRIC.exists():
        failures.append("rubric: missing references/plan-review-rubric.md")
        rubric_text = ""
    else:
        rubric_text = RUBRIC.read_text(encoding="utf-8")

    failures.extend(require(skill_text, [
        "name: plan-review",
        "Upstream Validity Check",
        "Review Workflow",
        "Handoff Contract",
        "Judgment Rules",
        "Output Contract",
        "$aim",
        "$aim-make",
        "$aim-review",
        "$plan-make",
        "$spec-make",
        "stale",
        "通过: Approved",
        "修订: Revision Required",
        "驳回: Rejected",
        "审核结果",
        "综合评分",
        "关键检查",
        "做得好的地方",
        "需要改进的地方",
        "下一步",
    ], "plan-review/SKILL.md"))

    failures.extend(require(rubric_text, [
        "Hard Gates",
        "Upstream validity",
        "Aim consistency",
        "Feature coverage and priority",
        "Non-functional requirements",
        "End-to-end user journey",
        "Phases and exit conditions",
        "Risk and uncertainty handling",
        "已满足",
        "需要修订",
        "暂无法判断",
        "Scoring",
        "Value traceability",
        "Priority discipline",
        "Journey completeness",
        "Delivery feasibility",
        "Risk control",
        "Result Selection",
        "Finding Quality",
    ], "plan-review-rubric.md"))

    if not CASES.exists():
        failures.append("cases: missing tests/plan-review-cases.json")
    else:
        payload = json.loads(CASES.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1:
            failures.append("cases: schema_version must be 1")
        cases = payload.get("cases", [])
        if len(cases) < 8:
            failures.append(f"cases: need at least 8 cases, got {len(cases)}")
        ids = [case.get("id") for case in cases]
        if len(set(ids)) != len(ids):
            failures.append("cases: duplicate ids found")
        statuses = [case.get("expected_status") for case in cases]
        for required in ["通过: Approved", "修订: Revision Required", "驳回: Rejected"]:
            if required not in statuses:
                failures.append(f"cases: missing expected_status {required!r}")
        if not any(case.get("aim_status") == "stale" for case in cases):
            failures.append("cases: missing stale upstream case")

    if not AGENT.exists():
        failures.append("agent: missing agents/openai.yaml")
    else:
        agent_text = AGENT.read_text(encoding="utf-8")
        failures.extend(require(agent_text, [
            "display_name",
            "short_description",
            "default_prompt",
            "$plan-review",
        ], "plan-review/agents/openai.yaml"))

    if failures:
        print("FAILURES:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("OK: plan-review contract valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
