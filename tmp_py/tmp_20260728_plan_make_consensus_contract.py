"""Check strict-majority behavior in the Plan Make harness."""

from __future__ import annotations

from tmp_20260727_run_plan_make_evals import resolve_repeat, summarize_consensus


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
    print("OK: plan-make strict-majority consensus valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
