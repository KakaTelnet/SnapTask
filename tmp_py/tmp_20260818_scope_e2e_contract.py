"""Check Scope generation-to-review E2E case and prompt contracts."""

from __future__ import annotations

from tmp_20260818_run_scope_e2e_evals import (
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
        assert case["expected_review_status"] == "通过: Approved"
        assert case["required_generation_fragments"]
        prompt = build_generation_prompt(case)
        assert "skills/snap-scope-make/SKILL.md" in prompt
        assert str(case["intent"]) in prompt
        assert str(case["scope_decisions"]) in prompt
        # The generation prompt must never carry the expected verdict.
        assert str(case["expected_review_status"]) not in prompt
        # A scope has no upstream gate; nothing should imply one.
        assert "aim_status" not in prompt
        # Both parts must be demanded, or the E2E only proves half the merge.
        fragments = {str(f) for f in case["required_generation_fragments"]}
        assert "Scope Draft" in fragments
        assert fragments & {"背景", "成功标准"}, "aim half not asserted"
        assert fragments & {"功能清单", "P0", "风险记录"}, "plan half not asserted"

    api_docs = next(case for case in cases if case["id"] == "approved-api-docs-zh")
    decisions = str(api_docs["scope_decisions"])
    assert "M2 依赖 M1 推广到三仓库并交付增量同步" in decisions
    assert "M3 依赖 M2 交付全文搜索" in decisions

    allowed = {"required_generation_fragments": ["Scope Draft", "阶段划分"]}
    allowed_output = "# Scope Draft\n阶段划分:\n进入条件: 三个仓库均可读。"
    assert validate_generated_output(allowed, allowed_output) == []

    forbidden = "# Scope Draft\n阶段划分:\n审核结果: 通过: Approved"
    failures = validate_generated_output(allowed, forbidden)
    assert any("forbidden review marker" in item for item in failures)

    scored = "# Scope Draft\n阶段划分:\n综合评分: 9/10"
    failures = validate_generated_output(allowed, scored)
    assert any("forbidden review marker" in item for item in failures)

    print(f"OK: {len(cases)} scope E2E cases valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
