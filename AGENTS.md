# Repository Guidelines

## Project Structure & Module Organization

SnapTask is a Codex plugin with project-level and module-level Maker / Reviewer pairs:

- `skills/aim-make/` turns rough project intent into a complete Aim.
- `skills/aim-review/` independently gates Aim quality before planning.
- `skills/plan-make/` turns an approved Aim into a complete product Plan.
- `skills/plan-review/` independently gates Plan quality before architecture design.
- `skills/spec-make/` turns an approved Plan into a complete architecture Spec and ADR set.
- `skills/spec-review/` independently gates Spec quality before project rules are defined.
- `skills/snap-goal-make/` turns rough intent into a complete Goal through guided conversation.
- `skills/snap-goal-review/` independently checks Goal quality and returns a verdict.
- `skills/task-decompose/` converts approved Goals into verifiable task cards.
- `skills/task-decompose-review/` independently reviews decomposition quality, gate handling, and handoff safety.

Each skill keeps its executable contract in `SKILL.md`, launcher metadata in `agents/openai.yaml`, and supporting templates or rubrics in `references/`. Plugin metadata lives in `.codex-plugin/plugin.json`. Durable behavior cases are stored in `tests/*.json`; Python contract and evaluation harnesses live in `tmp_py/`. Design and implementation notes belong in `ai_docs/notes/`.

## Build, Test, and Development Commands

There is no compilation step. Use the project virtual environment for Python checks:

```bash
./venv/bin/python3 tmp_py/tmp_20260715_goal_make_contract.py
./venv/bin/python3 tmp_py/tmp_20260715_goal_review_contract.py
./venv/bin/python3 tmp_py/tmp_20260721_goal_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260722_task_decompose_review_contract.py
./venv/bin/python3 tmp_py/tmp_20260722_task_decompose_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260722_task_decompose_e2e_contract.py
./venv/bin/python3 tmp_py/tmp_20260724_aim_make_contract.py
./venv/bin/python3 tmp_py/tmp_20260724_aim_review_contract.py
./venv/bin/python3 tmp_py/tmp_20260727_plan_make_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_plan_make_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260727_plan_review_contract.py
./venv/bin/python3 tmp_py/tmp_20260727_plan_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260727_plan_e2e_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_spec_make_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_spec_make_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_spec_review_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_spec_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_spec_e2e_contract.py
./venv/bin/python3 tmp_py/tmp_20260715_run_goal_make_evals.py --self-test
./venv/bin/python3 tmp_py/tmp_20260715_run_goal_review_evals.py --fixtures --list
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_review_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_e2e_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260727_run_plan_make_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260727_run_plan_review_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260727_run_plan_e2e_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260728_run_spec_make_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260728_run_spec_review_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260728_run_spec_e2e_evals.py --list
jq empty .codex-plugin/plugin.json tests/goal-make-cases.json tests/goal-review-cases.json tests/*.json
git diff --check
```

Run `--validate-existing` on the Maker harness to recheck retained behavior outputs without invoking a model. The Goal Reviewer contract also validates the indexed multi-format corpus in `tests/goal-fixtures.json`; pass `--fixtures` only when its live behavioral evidence must be refreshed. The Task Decompose Reviewer uses three-run strict-majority consensus by default; its E2E harness generates a decomposition first, then reviews that result in a fresh context.
The Plan Maker and Plan Reviewer both default to three-run strict-majority consensus. The Plan E2E harness generates a Plan from an approved Aim, then reviews the generated artifact in a fresh context.
The Spec Maker and Spec Reviewer use the same consensus gate. The Spec E2E harness generates a Spec and ADR set from approved Aim and Plan snapshots, then reviews the generated artifact in a fresh context.

## Coding Style & Naming Conventions

Write concise, imperative Markdown. State boundaries, required behavior, and output shapes explicitly. Keep skill directories and front-matter names in lowercase kebab-case; preserve established snake_case YAML keys such as `display_name` and `default_prompt`. Use ASCII punctuation unless localized content requires otherwise. Keep references inside the owning skill instead of creating cross-skill hidden dependencies.

## Testing Guidelines

Treat JSON cases as durable regression contracts. Every new behavior needs a focused case with required, forbidden, or structured assertions. Keep Maker creation separate from Reviewer scoring, preserve approved Aim, Plan, Spec, ADR, and Goal artifacts unchanged, and map revisions back to the owning Maker. Before submitting, run the relevant contract scripts, harness checks, JSON validation, and `git diff --check`.

## Commit & Pull Request Guidelines

Use short imperative subjects matching repository history, for example `Refine Goal maker behavior fixtures`. Keep commits scoped to one protocol or validation change. Pull requests should summarize behavior changes, list affected skills, include exact validation commands and results, link related issues, and call out contract or handoff changes. Screenshots are needed only for user-visible rendered UI changes.
