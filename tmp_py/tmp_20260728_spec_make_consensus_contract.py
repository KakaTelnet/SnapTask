"""Check strict-majority behavior in the Spec Make harness."""

from __future__ import annotations

from tmp_20260728_run_spec_make_evals import (
    CODEX_TIMEOUT_SECONDS,
    resolve_repeat,
    summarize_consensus,
    validate_response,
)


def main() -> int:
    """Exercise defaults, aggregation, and Maker judgment boundaries."""
    assert CODEX_TIMEOUT_SECONDS >= 600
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
        "must_include": ["当前技术权威"],
    }
    handoff_output = (
        "完整 Spec 与 ADR 保持不变。\n"
        "审核结果: 通过: Approved\n"
        "综合评分: 9/10\n"
        "下一步: 项目层管线止于此处，Approved Spec 与 ADR 为当前技术权威。"
    )
    assert validate_response(handoff_case, handoff_output) == []

    discovery_case = {"mode": "discovery", "reject_maker_judgment": True}
    failures = validate_response(
        discovery_case,
        "架构审核结果: 通过: Approved\n待确认: 数据所有权。",
    )
    assert any("maker emitted verdict marker" in item for item in failures)
    print("OK: snap-spec-make strict-majority consensus valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
