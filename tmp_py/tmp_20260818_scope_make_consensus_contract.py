"""Check strict-majority behavior in the Scope Make harness."""

from __future__ import annotations

from tmp_20260818_run_scope_make_evals import (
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

    # Quoting an upstream verdict during handoff is required, not a violation.
    handoff_case = {
        "mode": "approved_handoff",
        "reject_maker_judgment": True,
        "must_include": ["$snap-spec-make"],
    }
    handoff_output = (
        "完整 Scope 保持不变。\n"
        "审核结果: 通过: Approved\n"
        "综合评分: 9/10\n"
        "下一步: 交给 $snap-spec-make。"
    )
    assert validate_response(handoff_case, handoff_output) == []

    # Emitting one in any other mode is the Maker scoring its own work.
    discovery_failures = validate_response(
        {"mode": "discovery", "reject_maker_judgment": True},
        "综合评分: 9/10\n待确认: P0 范围。",
    )
    assert any("maker emitted verdict marker" in item for item in discovery_failures)

    approval_failures = validate_response(
        {"mode": "draft", "reject_maker_judgment": True},
        "Scope Draft\n审核结果: 通过: Approved",
    )
    assert any("maker emitted verdict marker" in item for item in approval_failures)

    # A draft must carry both parts; missing either is a contract failure.
    both_parts = {
        "mode": "draft",
        "must_include": ["背景", "成功标准", "功能清单", "风险记录"],
    }
    aim_only = validate_response(both_parts, "背景: ...\n成功标准: ...")
    assert any("功能清单" in item for item in aim_only), aim_only
    assert any("风险记录" in item for item in aim_only)

    print("OK: scope-make strict-majority consensus valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
