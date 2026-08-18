"""Check strict-majority behavior in the Spec Review harness."""

from __future__ import annotations

from tmp_20260728_run_spec_review_evals import (
    build_prompt,
    resolve_repeat,
    summarize_consensus,
    validate_response,
)


def main() -> int:
    """Exercise defaults, aggregation, and bilingual output validation."""
    prompt = build_prompt({
        "language": "zh",
        "aim_status": "通过: Approved",
        "aim": "Aim",
        "plan_status": "通过: Approved",
        "plan": "Plan",
        "spec": "Spec base",
        "spec_addendum": "Spec addendum",
        "spec_supplement": "Spec terminal supplement",
        "adrs": "ADR base",
        "adrs_addendum": "ADR addendum",
        "adrs_supplement": "ADR terminal supplement",
    })
    assert "Spec base\n\nSpec addendum" in prompt
    assert "Spec addendum\n\nSpec terminal supplement" in prompt
    assert "ADR base\n\nADR addendum" in prompt
    assert "ADR addendum\n\nADR terminal supplement" in prompt
    assert "Normative Contract Ledger attached" not in prompt
    assert "No separate ledger was supplied" not in prompt
    ledger_prompt = build_prompt({
        "language": "zh",
        "aim_status": "通过: Approved",
        "aim": "Aim",
        "plan_status": "通过: Approved",
        "plan": "Plan",
        "spec": "Spec with an indexed Normative Contract Ledger",
        "adrs": "ADR base",
        "normative_decision_ledger": "LEDGER-BLOCK-001 exact contract",
    })
    assert "Normative Contract Ledger attached" in ledger_prompt
    assert "LEDGER-BLOCK-001 exact contract" in ledger_prompt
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
    assert summary["a"]["passed"] is True
    assert summary["a"]["required_passes"] == 2
    assert summary["b"]["passed"] is False

    english_response = """Verdict: 修订: Revision Required
Overall score: 7/10

Overall assessment:
The Spec is coherent but one interface is incomplete.

What Works Well:
- Data ownership is explicit.

Key checks:
| Check | Result | Evidence |
| Upstream validity | Satisfied | Approved snapshots supplied. |
| Plan consistency | Satisfied | Boundaries preserved. |
| Architecture closure | Satisfied | Runtime path is explicit. |
| Module boundaries | Satisfied | Owners are named. |
| Data integrity | Satisfied | Invariants are stated. |
| Interface contracts | Needs revision | Error semantics are missing. |
| Deployment and operations | Satisfied | Recovery is covered. |
| Decision and risk closure | Satisfied | ADRs are indexed. |

Required improvements:
1. Problem: One interface has no error semantics.
   Impact: Consumers cannot implement safe failure handling.
   Required change: Define stable errors and retry behavior.

Next step:
- Return findings to $snap-spec-make.
"""
    failures = validate_response(
        {"expected_status": "修订: Revision Required"},
        english_response,
        returncode=0,
        stderr="",
    )
    assert failures == [], failures
    print("OK: snap-spec-review strict-majority consensus valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
