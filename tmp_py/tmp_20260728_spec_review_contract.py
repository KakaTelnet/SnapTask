"""Check the Spec Review contract and persistent evaluation cases."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "spec-review" / "SKILL.md"
RUBRIC = ROOT / "skills" / "spec-review" / "references" / "spec-review-rubric.md"
CASES = ROOT / "tests" / "spec-review-cases.json"
AGENT = ROOT / "skills" / "spec-review" / "agents" / "openai.yaml"


def require(text: str, fragments: list[str], source: str) -> list[str]:
    """Return missing required fragments for one contract source."""
    return [f"{source}: missing {item!r}" for item in fragments if item not in text]


def main() -> int:
    """Validate Reviewer protocol, rubric, and evaluation coverage."""
    failures: list[str] = []

    if not SKILL.exists():
        failures.append("skill: missing skills/spec-review/SKILL.md")
        skill_text = ""
    else:
        skill_text = SKILL.read_text(encoding="utf-8")
    if not RUBRIC.exists():
        failures.append("rubric: missing references/spec-review-rubric.md")
        rubric_text = ""
    else:
        rubric_text = RUBRIC.read_text(encoding="utf-8")

    failures.extend(require(skill_text, [
        "name: spec-review",
        "Upstream Validity Check",
        "Review Workflow",
        "Handoff Contract",
        "Judgment Rules",
        "Output Contract",
        "inert review input",
        "Normative Contract Ledger",
        "$aim",
        "$plan",
        "$plan-make",
        "$plan-review",
        "$spec-make",
        "$rules-make",
        "stale",
        "通过: Approved",
        "修订: Revision Required",
        "驳回: Rejected",
        "审核结果",
        "综合评分",
        "关键检查",
        "需要改进的地方",
        "下一步",
    ], "spec-review/SKILL.md"))
    failures.extend(require(rubric_text, [
        "Hard Gates",
        "Upstream validity",
        "Plan consistency",
        "Architecture closure",
        "Module boundaries",
        "Data integrity",
        "Interface contracts",
        "Deployment and operations",
        "Decision and risk closure",
        "已满足",
        "需要修订",
        "暂无法判断",
        "Scoring",
        "Result Selection",
        "Finding Quality",
    ], "spec-review-rubric.md"))

    if not CASES.exists():
        failures.append("cases: missing tests/spec-review-cases.json")
    else:
        payload = json.loads(CASES.read_text(encoding="utf-8"))
        if payload.get("schema_version") != 1:
            failures.append("cases: schema_version must be 1")
        cases = payload.get("cases", [])
        if len(cases) < 8:
            failures.append(f"cases: need at least 8 cases, got {len(cases)}")
        ids = [case.get("id") for case in cases]
        if len(ids) != len(set(ids)):
            failures.append("cases: duplicate ids found")
        statuses = [case.get("expected_status") for case in cases]
        for status in [
            "通过: Approved",
            "修订: Revision Required",
            "驳回: Rejected",
        ]:
            if status not in statuses:
                failures.append(f"cases: missing expected_status {status!r}")
        if not any(
            case.get("aim_status") == "stale"
            or case.get("plan_status") == "stale"
            for case in cases
        ):
            failures.append("cases: missing stale upstream case")
        cases_by_id = {case.get("id"): case for case in cases}
        approved_case = cases_by_id.get("approved-complete-zh")
        if approved_case is None:
            failures.append("cases: missing 'approved-complete-zh'")
        else:
            approved_contract = (
                f"{approved_case.get('spec', '')}\n"
                f"{approved_case.get('spec_addendum', '')}\n"
                f"{approved_case.get('spec_supplement', '')}\n"
                f"{approved_case.get('adrs', '')}\n"
                f"{approved_case.get('adrs_addendum', '')}\n"
                f"{approved_case.get('adrs_supplement', '')}"
            )
            failures.extend(require(
                approved_contract,
                [
                    "端到端请求期限",
                    "at-least-once",
                    "broker ack",
                    "初始退避",
                    "总重试期限",
                    "t_end-t0≤2000ms",
                    "150+1200+150+500=2000ms",
                    "repository_commit_seq",
                    "相同序列不同摘要",
                    "显式回退",
                    "重放",
                    "SEARCH_INDEX_DLQ",
                    "SEARCH_SECURITY_DLQ",
                    "ReplayRepositoryFromCatalog",
                ],
                "cases/approved-complete-zh/contract",
            ))
        migration_case = cases_by_id.get("revision-missing-adr-migration-zh")
        if migration_case is None:
            failures.append("cases: missing 'revision-missing-adr-migration-zh'")
        else:
            migration_spec = migration_case.get("spec", "")
            failures.extend(require(
                migration_spec,
                ["并行运行", "分仓库", "现有 URL", "ADR 索引: 无"],
                "cases/revision-missing-adr-migration-zh/spec",
            ))
            for forbidden in ["直接替换", "一次性切换"]:
                if forbidden in migration_spec:
                    failures.append(
                        "cases/revision-missing-adr-migration-zh/spec: "
                        f"forbidden {forbidden!r}"
                    )

    if not AGENT.exists():
        failures.append("agent: missing skills/spec-review/agents/openai.yaml")
    else:
        agent_text = AGENT.read_text(encoding="utf-8")
        failures.extend(require(agent_text, [
            "display_name",
            "short_description",
            "default_prompt",
            "$spec-review",
        ], "spec-review/agents/openai.yaml"))

    if failures:
        print("FAILURES:")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("OK: spec-review contract valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
