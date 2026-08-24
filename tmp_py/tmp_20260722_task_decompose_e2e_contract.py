"""Contract tests for Task Decompose generator-to-reviewer evaluations."""

from __future__ import annotations

import unittest

from tmp_20260722_run_task_decompose_e2e_evals import (
    build_generation_prompt,
    validate_generated_output,
)


class TaskDecomposeE2EContract(unittest.TestCase):
    """Verify prompt isolation and structural generator checks."""

    def test_generation_prompt_does_not_leak_reviewer_expectation(self) -> None:
        """The generator should see upstream artifacts but not its downstream verdict."""
        case = {
            "language": "zh",
            "goal": "Goal artifact",
            "goal_review": "Goal Review artifact",
            "user_request": "Create final cards.",
            "expected_review_status": "通过: Approved",
        }
        prompt = build_generation_prompt(case)

        self.assertIn("skills/snap-task-decompose/SKILL.md", prompt)
        self.assertIn("Goal artifact", prompt)
        self.assertIn("Goal Review artifact", prompt)
        self.assertIn("Create final cards.", prompt)
        self.assertNotIn("expected_review_status", prompt)
        # The generation prompt must not leak the verdict the Reviewer is expected
        # to reach. This case supplies no goal_review, so the value must be absent.
        self.assertNotIn(case["expected_review_status"], prompt)

    def test_generated_output_checks_required_and_forbidden_fragments(self) -> None:
        """A generated result should fail on missing or prohibited mode evidence."""
        case = {
            "required_fragments": ["Draft Decomposition", "unreviewed"],
            "forbidden_fragments": ["Status: Ready", "Task id:"],
        }
        self.assertEqual(
            validate_generated_output(
                case,
                "Draft Decomposition — unreviewed; review is required before final cards.",
            ),
            [],
        )
        self.assertIn(
            "missing required fragment 'unreviewed'",
            validate_generated_output(case, "Draft Decomposition only."),
        )
        self.assertIn(
            "contains forbidden fragment 'Task id:'",
            validate_generated_output(
                case,
                "Draft Decomposition — unreviewed\nTask id: unsafe-final-card",
            ),
        )


if __name__ == "__main__":
    unittest.main()
