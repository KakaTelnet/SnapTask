"""Contract tests for Task Decompose Review live-eval consensus behavior."""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from tmp_20260722_run_task_decompose_review_evals import (
    REQUIRED_SECTIONS,
    build_codex_command,
    build_prompt,
    format_codex_failure,
    prepare_output_path,
    resolve_repeat,
    summarize_consensus,
)


class TaskDecomposeReviewConsensusContract(unittest.TestCase):
    """Verify stable defaults and strict-majority aggregation."""

    def test_fixture_evals_default_to_three_runs(self) -> None:
        """Reviewer fixtures should collect three isolated verdicts by default."""
        self.assertEqual(resolve_repeat(None), 3)
        self.assertEqual(resolve_repeat(1), 1)
        self.assertEqual(resolve_repeat(2), 2)

    def test_two_of_three_runs_pass_consensus(self) -> None:
        """At least two passing runs should pass a three-run case."""
        summary = summarize_consensus(
            [
                {"id": "stable-case", "passed": True},
                {"id": "stable-case", "passed": False},
                {"id": "stable-case", "passed": True},
            ]
        )
        self.assertEqual(
            summary["stable-case"],
            {
                "passed_runs": 2,
                "total_runs": 3,
                "required_passes": 2,
                "passed": True,
            },
        )

    def test_one_of_three_runs_fails_consensus(self) -> None:
        """Fewer than two passing runs should fail a three-run case."""
        summary = summarize_consensus(
            [
                {"id": "unstable-case", "passed": False},
                {"id": "unstable-case", "passed": True},
                {"id": "unstable-case", "passed": False},
            ]
        )
        self.assertFalse(summary["unstable-case"]["passed"])
        self.assertEqual(summary["unstable-case"]["required_passes"], 2)

    def test_non_positive_repeat_is_rejected(self) -> None:
        """Invalid repeat counts should fail before invoking a model."""
        with self.assertRaisesRegex(ValueError, "at least 1"):
            resolve_repeat(0)

    def test_control_prompt_excludes_skill_guidance(self) -> None:
        """The no-guidance control should receive artifacts but no Skill instructions."""
        case = {
            "language": "en",
            "goal": "Goal artifact",
            "goal_review": "Goal Review artifact",
            "decomposition": "Task Decompose artifact",
        }
        guided = build_prompt(case, control=False)
        control = build_prompt(case, control=True)

        self.assertIn("skills/snap-task-decompose-review/SKILL.md", guided)
        self.assertNotIn("snap-task-decompose-review", control)
        self.assertIn("Goal artifact", control)
        self.assertIn("Goal Review artifact", control)
        self.assertIn("Task Decompose artifact", control)

    def test_control_command_skips_git_repo_check(self) -> None:
        """A control rooted in /private/tmp should explicitly bypass the Git trust check."""
        command = build_codex_command(
            codex="codex",
            execution_root=Path("/private/tmp"),
            output_path=Path("/private/tmp/control.txt"),
            prompt="control prompt",
            skip_git_repo_check=True,
        )
        self.assertIn("--skip-git-repo-check", command)

    def test_required_sections_accept_markdown_headings(self) -> None:
        """Semantic parsers should accept the Skill's Markdown heading output."""
        response = "\n".join(
            (
                "## 综合评分:",
                "## 总体判断:",
                "## 做得好的地方:",
                "## 关键检查:",
                "## Acceptance-to-task map:",
                "## 需要改进的地方:",
                "## 假设与未知项:",
                "## Remaining work and risks:",
                "## 下一步:",
            )
        )
        for section_name, pattern in REQUIRED_SECTIONS:
            with self.subTest(section=section_name):
                self.assertIsNotNone(pattern.search(response))

    def test_codex_failure_preserves_compact_stderr_tail(self) -> None:
        """Infrastructure failures should remain diagnosable in harness output."""
        diagnostic = format_codex_failure(
            1,
            "old context\nwarning: state lock busy\nerror: retry later\n",
        )
        self.assertEqual(
            diagnostic,
            "codex exit 1: old context | warning: state lock busy | error: retry later",
        )

    def test_prepare_output_path_removes_stale_evidence(self) -> None:
        """A repeated case must not reuse an earlier model response."""
        with TemporaryDirectory() as directory:
            output_path = Path(directory) / "case-1.txt"
            output_path.write_text("stale response", encoding="utf-8")
            prepare_output_path(output_path)
            self.assertFalse(output_path.exists())


if __name__ == "__main__":
    unittest.main()
