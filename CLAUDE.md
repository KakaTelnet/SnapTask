# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

SnapTask is a Codex plugin with nine Skills: a managed Scope/Spec project layer, a Goal/task-decomposition module layer, and the standalone `snap-feature-map` analyst workflow. The project layer (Scope → Spec) produces state-managed planning artifacts with independent quality gates. The module layer (Goal → task decomposition) turns approved Goals into verifiable task cards.

The current pipeline implements four Maker/Reviewer pairs (eight Skills). `snap-feature-map` is the ninth Skill and operates outside both pipelines. `$snap-spec-to-goals` is designed but not yet implemented.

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
ai_docs/notes/          # Current design and roadmap references; see its dated index
ai_docs/logs/           # Historical design, implementation, and validation records
.codex-plugin/plugin.json  # Plugin manifest (name, version, capabilities, skills path)
```

## Skill Pipeline

### Project Layer (planning documents)

1. **snap-scope-make** — guided conversation that creates a Scope: Aim and Plan as one confirmed revision.
2. **snap-scope-review** — independent eight-gate review of Scope before architecture work.
3. **snap-spec-make** — turns approved Scope into a complete Spec, ledger, and ADR collection.
4. **snap-spec-review** — independently verifies the complete Spec bundle and its immutable Scope trace.

### Module Layer (per-module execution)

7. **snap-goal-make** — guided conversation to turn rough intent into a complete Goal (Outcome or Bounded Investigation). Supports authorized context reading. Never judges quality.
6. **snap-goal-review** — independent quality assessment using the standard three-state verdict. Hands approved Goals to `$snap-task-decompose`.
7. **snap-task-decompose** — splits approved Goals into low-conflict, independently verifiable task cards.
8. **snap-task-decompose-review** — independently reviews decomposition quality, dependencies, and verification exits.

### Standalone Analysis

9. **snap-feature-map** — analyzes an existing local directory or Git repository and produces one evidence-backed Markdown product feature map. It remains independent of managed Scope/Spec state.

**Key invariant:** No skill may silently weaken a prior skill's output. Approval must be preserved unchanged through handoff. Rejected artifacts stop the pipeline.

### Planned Extensions

| Pair | Design Priority | Status |
|------|----------------|--------|
| rules-make / rules-review | P2 | Not implemented |
| tasks-make / tasks-review | P0 | Not implemented |
| `$issue` feedback loop | P2 | Not implemented |

## Build, Test, and Validation Commands

No compilation step. Use the project virtual environment:

```bash
# Full static regression (all contract checks + skill validation + harness discovery)
./venv/bin/python3 tmp_py/tmp_20260729_run_full_static_regression.py

# Structural contract check for all eleven skills (fast, no model calls)
./venv/bin/python3 tmp_py/tmp_20260818_skill_contract_check.py

# Harness unit tests: consensus arithmetic and prompt building
./venv/bin/python3 tmp_py/tmp_20260721_goal_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260722_task_decompose_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260722_task_decompose_e2e_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_plan_make_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260727_plan_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260727_plan_e2e_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_spec_make_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_spec_review_consensus_contract.py
./venv/bin/python3 tmp_py/tmp_20260728_spec_e2e_contract.py

# Live model evaluations (costs API calls)
./venv/bin/python3 tmp_py/tmp_20260715_run_goal_make_evals.py --self-test   # smoke test
./venv/bin/python3 tmp_py/tmp_20260715_run_goal_review_evals.py --fixtures --list
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_review_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_e2e_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260724_run_aim_make_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260724_run_aim_review_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260727_run_plan_make_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260727_run_plan_review_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260727_run_plan_e2e_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260728_run_spec_make_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260728_run_spec_review_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260728_run_spec_e2e_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260810_run_feature_map_evals.py --self-test
./venv/bin/python3 tmp_py/tmp_20260810_run_feature_map_evals.py --list

# E2E evals generate an artifact first, then review it in a fresh context
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_e2e_evals.py --ids e2e-1 --repeat 1

# Task Decompose Reviewer defaults to three-run strict-majority consensus
./venv/bin/python3 tmp_py/tmp_20260722_run_task_decompose_review_evals.py --ids fixture-1 --repeat 3

# JSON validation (all test files)
jq empty .codex-plugin/plugin.json .claude-plugin/plugin.json tests/*.json

# Git whitespace check
git diff --check
```

## Testing Architecture

Tests are durable JSON contracts, not ephemeral scripts. Each case has an `id`, `mode`, `input`, and assertion fields (`must_include`, `must_exclude`, `must_match`, `must_include_any`). Maker cases use `reject_maker_judgment` to prevent the Maker from scoring its own output. Fixture-based reviewers use multi-format corpora (`.json`, `.md`, `.txt`, `.yaml`) with normalized inputs that must not leak fixture metadata.

`tmp_20260818_skill_contract_check.py` validates every skill from one spec table: frontmatter matches the directory, every `$skill-name` cross-reference resolves, every `references/` path exists, required sections are present, Reviewers carry the injection defense and exact verdict labels, case corpora cover the required modes and verdicts, fixture loaders cover their directories without leaking metadata, and harnesses expose their validator API and CLI flags. It asserts no prose, so wording can be tightened without breaking tests. Consensus contracts verify strict-majority agreement across multiple runs. Live harnesses run actual model calls with `--repeat` for consensus and `--list` for discovery.

Live-eval defaults differ by generation. Aim Maker/Reviewer and Goal Maker use one run. Goal Reviewer uses one run for compact cases and three runs with `--fixtures`. Plan Maker/Reviewer/E2E, Spec Maker/Reviewer/E2E, and Task Decompose Reviewer/E2E use three-run strict-majority consensus. Pass `--repeat 1` for a focused diagnostic when the harness supports it.

E2E harnesses generate an artifact in a fresh context, then pass that generated artifact (not the case's expected output) through the corresponding Reviewer.

The Spec Maker accepts a Normative Contract Ledger of confirmed architecture decisions that must be preserved verbatim. Its E2E case `approved-api-docs-zh` is a deliberate heavyweight fixture that stress-tests this contract-preservation behavior.

## Coding Style

- Skill directories and front-matter names: lowercase kebab-case
- YAML keys in agents/: snake_case (`display_name`, `default_prompt`)
- Skill contracts: concise, imperative Markdown stating boundaries, required behavior, and output shapes
- Keep references inside the owning skill — no cross-skill hidden dependencies
- Bilingual verdict labels must be preserved exactly: `通过: Approved`, `修订: Revision Required`, `驳回: Rejected`
