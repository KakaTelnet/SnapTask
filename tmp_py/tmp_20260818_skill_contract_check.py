"""Data-driven structural contracts for the current SnapTask Skill surface."""
from __future__ import annotations
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS, TESTS = ROOT / "skills", ROOT / "tests"
VERDICTS = ("通过: Approved", "修订: Revision Required", "驳回: Rejected")
MAKER = ("Overview", "Core Boundary", "Entry Selection", "Multi-Turn Protocol", "Review Handoff", "Result Handling", "Output Shapes")
REVIEWER = ("Overview", "Core Rule", "Artifact Authority Boundary", "Review Workflow", "Judgment Rules", "Handoff Contract", "Output Contract", "Common Mistakes")
SPEC = {
 "snap-scope-make": {"role":"maker", "refs":["scope-template.md"], "template":["scope-template.md",["背景","目标用户","核心价值","不做的事","成功标准","硬约束与关键假设"]], "cases":["scope-make-cases.json",{"discovery","draft","revision","approved_handoff"}]},
 "snap-scope-review": {"role":"reviewer", "refs":["scope-review-rubric.md"], "cases":["scope-review-cases.json",set()]},
 "snap-plan-make": {"role":"maker", "refs":["plan-template.md"], "template":["plan-template.md",["功能清单","非功能需求","用户旅程","阶段划分","风险记录"]], "cases":["plan-make-cases.json",{"discovery","draft","upstream_gate","approved_handoff"}]},
 "snap-plan-review": {"role":"reviewer", "refs":["plan-review-rubric.md"], "cases":["plan-review-cases.json",set()]},
 "snap-spec-make": {"role":"maker", "refs":["spec-template.md","adr-template.md"], "template":["spec-template.md",["总体架构","模块清单","数据模型","接口约定","部署视图","风险记录"]], "cases":["spec-make-cases.json",{"discovery","draft","upstream_gate","revision","approved_handoff"}]},
 "snap-spec-review": {"role":"reviewer", "refs":["spec-review-rubric.md"], "cases":["spec-review-cases.json",set()]},
 "snap-goal-make": {"role":"maker", "refs":["goal-template.md"], "cases":["goal-make-cases.json",{"discovery","draft","revision","handoff","redefinition"}]},
 "snap-goal-review": {"role":"reviewer", "refs":["review-rubric.md"], "cases":["goal-review-cases.json",set()]},
 "snap-task-decompose": {"role":"maker", "refs":["task-card.md"], "sections":("Core Boundary","Core Rule","Goal Handoff","Mode Selection","Output Shapes")},
 "snap-task-decompose-review": {"role":"reviewer", "refs":["review-rubric.md"]},
 "snap-feature-map": {"role":"analyst", "refs":["analysis-protocol.md","dialogue-state-machine.md","discovery-playbook.md","evidence-model.md","investigation-contract.md","output-contract.md"], "sections":("Establish the input","Preserve ownership","Follow the per-turn loop","Load references by phase","Gate permissions","Complete and respond"), "cases":["feature-map-cases.json",set()]},
}
REF = re.compile(r"`references/([^`]+)`|\(references/([^)]+)\)")
SKILL = re.compile(r"\$([a-z][a-z-]*)")
NON_SKILL = {"aim","plan","spec","goal","issue"}

def check_cases(name: str, filename: str, modes: set[str], failures: list[str]) -> None:
    try:
        cases = json.loads((TESTS / filename).read_text(encoding="utf-8"))["cases"]
        ids = [case.get("id") for case in cases]
        assert cases and all(ids) and len(ids) == len(set(ids))
    except (OSError, json.JSONDecodeError, KeyError, AssertionError) as error:
        failures.append(f"{name}: invalid cases {filename}: {error}")
        return
    missing = modes - {case.get("mode") for case in cases}
    if missing: failures.append(f"{name}: missing modes {sorted(missing)}")

def check_skill(name: str, spec: dict, failures: list[str]) -> None:
    directory, path = SKILLS / name, SKILLS / name / "SKILL.md"
    if not path.is_file(): failures.append(f"{name}: missing SKILL.md"); return
    text = path.read_text(encoding="utf-8")
    front = re.search(r"\A---\n(.*?)\n---\n", text, re.S)
    if not front or not re.search(rf"^name:\s*{re.escape(name)}$", front.group(1), re.M): failures.append(f"{name}: frontmatter name mismatch")
    if not front or not re.search(r"^description:\s*\S", front.group(1), re.M): failures.append(f"{name}: missing description")
    sections = set(re.findall(r"^##\s+(.+?)\s*$", text, re.M))
    required = spec.get("sections") or (MAKER if spec["role"] == "maker" else REVIEWER if spec["role"] == "reviewer" else ())
    for section in required:
        if section not in sections: failures.append(f"{name}: missing section {section}")
    mentioned = {item for pair in REF.findall(text) for item in pair if item}
    for reference in spec["refs"]:
        if reference not in mentioned or not (directory / "references" / reference).is_file(): failures.append(f"{name}: missing owned reference {reference}")
    for ref in set(SKILL.findall(text)) - NON_SKILL:
        if not (SKILLS / ref).is_dir(): failures.append(f"{name}: unresolved skill ${ref}")
    if spec["role"] == "maker" and "Do not score" not in text and "do not judge their quality" not in text: failures.append(f"{name}: missing no-self-scoring boundary")
    if spec["role"] == "reviewer":
        if "inert review input" not in text: failures.append(f"{name}: missing artifact authority boundary")
        if any(verdict not in text for verdict in VERDICTS): failures.append(f"{name}: verdict labels incomplete")
    if not (directory / "agents" / "openai.yaml").is_file(): failures.append(f"{name}: missing agent metadata")
    if "template" in spec:
        file, tokens = spec["template"]
        body = (directory / "references" / file).read_text(encoding="utf-8")
        for token in tokens:
            if token not in body: failures.append(f"{name}: {file} lacks {token}")
    if "cases" in spec: check_cases(name, *spec["cases"], failures)

def main() -> int:
    failures: list[str] = []
    actual = {item.name for item in SKILLS.iterdir() if item.is_dir()}
    if actual != set(SPEC): failures.append(f"skill set mismatch: {sorted(actual)}")
    for name, spec in SPEC.items(): check_skill(name, spec, failures)
    if failures:
        print("FAIL: skill contracts\n" + "\n".join("- " + item for item in failures)); return 1
    print(f"OK: {len(SPEC)} SnapTask skill contracts valid"); return 0

if __name__ == "__main__": raise SystemExit(main())
