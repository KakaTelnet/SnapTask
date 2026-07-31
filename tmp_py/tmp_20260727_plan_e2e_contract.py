"""Check Plan generation-to-review E2E case and prompt contracts."""

from __future__ import annotations

from tmp_20260727_run_plan_e2e_evals import (
    build_generation_prompt,
    load_cases,
    validate_generated_output,
)


def main() -> int:
    """Validate the compact E2E corpus without invoking a model."""
    cases = load_cases()
    assert len(cases) >= 2
    ids = [str(case["id"]) for case in cases]
    assert len(ids) == len(set(ids))
    for case in cases:
        assert case["aim_status"] == "通过: Approved"
        assert case["expected_review_status"] == "通过: Approved"
        assert case["required_generation_fragments"]
        prompt = build_generation_prompt(case)
        assert "skills/plan-make/SKILL.md" in prompt
        assert str(case["aim"]) in prompt
        assert str(case["planning_decisions"]) in prompt
        assert prompt.count(str(case["expected_review_status"])) == 1

    api_docs = next(case for case in cases if case["id"] == "approved-api-docs-zh")
    api_decisions = str(api_docs["planning_decisions"])
    assert "M2 依赖 M1 推广到三仓库并交付增量同步" in api_decisions
    assert "M3 依赖 M2 交付全文搜索" in api_decisions

    allowed_upstream_status = {
        "required_generation_fragments": ["Plan Draft", "阶段划分"],
    }
    allowed_output = (
        "# Plan Draft\n阶段划分:\n"
        "进入条件: Aim 状态为 `通过: Approved`。"
    )
    assert validate_generated_output(allowed_upstream_status, allowed_output) == []

    forbidden_review = "# Plan Draft\n阶段划分:\n审核结果: 通过: Approved"
    failures = validate_generated_output(allowed_upstream_status, forbidden_review)
    assert any("forbidden review marker" in item for item in failures)
    print(f"OK: {len(cases)} plan E2E cases valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
