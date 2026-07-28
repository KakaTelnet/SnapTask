"""Check Plan generation-to-review E2E case and prompt contracts."""

from __future__ import annotations

from tmp_20260727_run_plan_e2e_evals import build_generation_prompt, load_cases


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
    print(f"OK: {len(cases)} plan E2E cases valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
