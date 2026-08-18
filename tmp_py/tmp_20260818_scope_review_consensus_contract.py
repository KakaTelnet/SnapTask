"""Check strict-majority behavior and gate coverage in the Scope Review harness."""

from __future__ import annotations

from tmp_20260818_run_scope_review_evals import (
    build_prompt,
    render_scope,
    resolve_repeat,
    summarize_consensus,
    validate_response,
)


APPROVED_SHAPE = """Verdict: 修订: Revision Required
Overall score: 7/10

Overall assessment:
The scope is usable but incomplete.

What Works Well:
- The core path is clear.

Key checks:
| Check | Applicable part | Result | Evidence |
| Background | aim | Satisfied | The problem is concrete. |
| Users and core value | aim | Satisfied | Thirty engineers are named. |
| Boundaries | aim | Satisfied | Exclusions are explicit. |
| Success criteria | aim | Satisfied | Three-day first call is observable. |
| Features and priorities | plan | Needs revision | P0 is incomplete. |
| Non-functional requirements | plan | Satisfied | Constraints are measurable. |
| Journeys and phases | plan | Needs revision | Exit evidence is missing. |
| Risks and internal consistency | aim+plan | Satisfied | Owners are named. |

Required improvements:
1. Part: plan
   Problem: P0 is incomplete.
   Impact: The success criteria cannot be proven.
   Required change: Complete the P0 outcome.

Next step:
- Return findings to $snap-scope-make.
"""


def main() -> int:
    """Exercise defaults, aggregation, and gate coverage without model calls."""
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

    case = {"expected_status": "修订: Revision Required"}
    assert validate_response(case, APPROVED_SHAPE, returncode=0, stderr="") == []

    # Dropping the part-attribution column must fail: without it a later
    # re-review cannot be scoped to the half that actually changed.
    without_parts = APPROVED_SHAPE.replace(" | aim+plan |", " |")
    without_parts = without_parts.replace(" | aim |", " |").replace(" | plan |", " |")
    without_parts = without_parts.replace("| Applicable part ", "")
    failures = validate_response(case, without_parts, returncode=0, stderr="")
    assert any("part attribution" in item for item in failures), failures

    # Dropping a single gate must fail rather than pass on the other seven.
    missing_gate = APPROVED_SHAPE.replace("| Boundaries | aim | Satisfied |", "|")
    failures = validate_response(case, missing_gate, returncode=0, stderr="")
    assert any("boundaries" in item for item in failures), failures

    # Both prompt shapes are supported: two parts for unit cases, one blob for
    # the E2E handoff of whatever the Maker generated.
    two_part = build_prompt({"language": "zh", "aim": "AIM-TEXT", "plan": "PLAN-TEXT"})
    assert "AIM-TEXT" in two_part and "PLAN-TEXT" in two_part
    assert "part 1 of 2" in two_part

    blob = build_prompt({"language": "zh", "scope": "GENERATED-SCOPE"})
    assert "GENERATED-SCOPE" in blob
    assert "part 1 of 2" not in blob
    assert "as generated" in render_scope({"scope": "X"})

    print("OK: scope-review strict-majority consensus valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
