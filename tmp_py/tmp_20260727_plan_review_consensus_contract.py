"""Check strict-majority behavior in the Plan Review harness."""

from __future__ import annotations

from tmp_20260727_run_plan_review_evals import (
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

    english_response = """Verdict: 修订: Revision Required
Overall score: 7/10

Overall assessment:
The Plan is usable but incomplete.

What Works Well:
- The core path is clear.

Key checks:
| Check | Result | Evidence |
| Upstream validity | Satisfied | Approved Aim supplied. |
| Aim consistency | Satisfied | Boundaries preserved. |
| Features and priorities | Needs revision | P0 is incomplete. |
| Non-functional requirements | Satisfied | Constraints are measurable. |
| User journey | Satisfied | Outcome and failures are covered. |
| Phases and exit conditions | Needs revision | Exit evidence is missing. |
| Risks and uncertainties | Satisfied | Owners are named. |

Required improvements:
1. Problem: P0 is incomplete.
   Impact: The Aim cannot be proven.
   Required change: Complete the P0 outcome.

Next step:
- Return findings to $plan-make.
"""
    failures = validate_response(
        {"expected_status": "修订: Revision Required"},
        english_response,
        returncode=0,
        stderr="",
    )
    assert failures == [], failures
    print("OK: plan-review strict-majority consensus valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
