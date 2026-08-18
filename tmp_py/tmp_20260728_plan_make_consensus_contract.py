"""Check strict-majority behavior in the Plan Make harness."""

from __future__ import annotations

from tmp_20260727_run_plan_make_evals import (
    resolve_repeat,
    summarize_consensus,
    validate_response,
)


def main() -> int:
    """Exercise defaults and strict-majority aggregation without model calls."""
    assert resolve_repeat(None) == 3
    assert resolve_repeat(1) == 1
    try:
        resolve_repeat(0)
    except ValueError:
        pass
    else:
        raise AssertionError("repeat=0 must fail")

    results = [
        {"id": "a", "passed": True},
        {"id": "a", "passed": False},
        {"id": "a", "passed": True},
        {"id": "b", "passed": True},
        {"id": "b", "passed": False},
        {"id": "b", "passed": False},
    ]
    summary = summarize_consensus(results)
    assert summary["a"] == {
        "passed_runs": 2,
        "total_runs": 3,
        "required_passes": 2,
        "passed": True,
    }
    assert summary["b"]["required_passes"] == 2
    assert summary["b"]["passed"] is False

    handoff_case = {
        "mode": "approved_handoff",
        "reject_maker_judgment": True,
        "must_include": ["$snap-spec-make"],
    }
    handoff_output = (
        "完整 Plan 保持不变。\n"
        "审核结果: 通过: Approved\n"
        "综合评分: 9/10\n"
        "下一步: 交给 $snap-spec-make。"
    )
    assert validate_response(handoff_case, handoff_output) == []

    discovery_case = {
        "mode": "discovery",
        "reject_maker_judgment": True,
    }
    discovery_failures = validate_response(
        discovery_case,
        "综合评分: 9/10\n待确认: P0 范围。",
    )
    assert any("maker emitted verdict marker" in item for item in discovery_failures)
    print("OK: plan-make strict-majority consensus valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
