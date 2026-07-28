# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

SnapTask is a Codex plugin that guides AI-agent work through a four-skill pipeline: Goal creation → Goal review → Task decomposition → Decomposition review. Each skill is an independent agent with its own contract, templates, and launch metadata. The plugin orchestrates them through handoff references (`$snap-goal-make`, `$snap-goal-review`, `$task-decompose`, `$task-decompose-review`).

## Repository Layout

```
skills/<skill-name>/
  SKILL.md              # Executable contract (the authoritative behavior spec)
  agents/openai.yaml    # Launcher metadata for Codex runtime
  references/           # Templates, rubrics, or reference docs owned by that skill
tests/
  *.json                # Durable regression contracts with expected assertions
  <name>-fixtures/      # Multi-format fixture corpus for reviewer skills
tmp_py/
  tmp_*_contract.py     # Structural contract check (validates SKILL.md, templates, JSON cases)
  tmp_*_run_*_evals.py  # Live model evaluation harness (runs the skill against cases)
ai_docs/notes/          # Design docs and implementation plans
.codex-plugin/plugin.json  # Plugin manifest (name, version, capabilities, skills path)
```

## Skill Pipeline

The four skills form a linear pipeline with strict handoff contracts:

1. **snap-goal-make** — guided conversation to turn rough intent into a complete Goal (Outcome or Bounded Investigation). Never judges quality; hands complete Goal to `$snap-goal-review`.
2. **snap-goal-review** — independent quality assessment using an 8-gate, 12-point rubric. Returns one verdict: `通过: Approved`, `修订: Revision Required`, or `驳回: Rejected`. Hands approved Goals to `$task-decompose`.
3. **task-decompose** — splits approved Goals into low-conflict, independently verifiable task cards. Operates in four modes: Discovery → Draft Decomposition → Final Task Card → Work Loop. Must gate on upstream review state.
4. **task-decompose-review** — independently reviews decomposition quality using its own 8-gate rubric. Checks upstream gate correctness, acceptance coverage, contract preservation, task independence, dependency order, conflict visibility, verification exits, and completion visibility.

**Key invariant:** No skill may silently weaken a prior skill's output. Approval must be preserved unchanged through handoff. Rejected Goals stop the pipeline.

## Build, Test, and Validation Commands

No compilation step. Use the project virtual environment:

```bash
# Structural contract checks (fast, no model calls)
./venv/bin/python3 tmp_py/tmp_20260715_goal_make_contract.py
./venv/bin/python3 tmp_py/tmp_20260715_goal_review_contract.py
./venv/bin/python3 tmp_py/tmp_20260721_goal_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260722_task_decompose_review_contract.py
./venv/bin/python3 tmp_py/tmp_20260722_task_decompose_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260722_task_decompose_e2e_contract.py

# Live model evaluations (costs API calls)
./venv/bin/python3 tmp_py/tmp_20260715_run_goal_make_evals.py --list        # list cases
./venv/bin/python3 tmp_py/tmp_20260715_run_goal_make_evals.py --self-test   # smoke test
./venv/bin/python3 tmp_py/tmp_20260715_run_goal_review_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_review_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_e2e_evals.py --list

# E2E evals generate a decomposition first, then review it in a fresh context
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_e2e_evals.py --ids e2e-1 --repeat 1

# Reviewer harness supports strict-majority consensus (default: 3 runs)
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_review_evals.py --ids fixture-1 --repeat 3

# JSON validation
jq empty .codex-plugin/plugin.json tests/goal-make-cases.json tests/goal-review-cases.json \
  tests/goal-fixtures.json tests/task-decompose-review-fixtures.json tests/task-decompose-e2e-cases.json

# Git whitespace check
git diff --check
```

## Testing Architecture

Tests are durable JSON contracts, not ephemeral scripts. Each case has an `id`, `mode`, `input`, and assertion fields (`must_include`, `must_exclude`, `must_match`, `must_include_any`). Fixture-based reviewers use multi-format corpora (`.json`, `.md`, `.txt`, `.yaml`) with normalized inputs that must not leak fixture metadata. Contract scripts validate structural invariants (required sections exist, case IDs are unique, verdict distributions are correct). Live harnesses run actual model calls with `--repeat` for consensus and `--list` for discovery.

## Coding Style

- Skill directories and front-matter names: lowercase kebab-case
- YAML keys in agents/: snake_case (`display_name`, `default_prompt`)
- Skill contracts: concise, imperative Markdown stating boundaries, required behavior, and output shapes
- Keep references inside the owning skill — no cross-skill hidden dependencies
- Bilingual verdict labels must be preserved exactly: `通过: Approved`, `修订: Revision Required`, `驳回: Rejected`
