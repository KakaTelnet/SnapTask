# SnapTask

SnapTask is a plugin for Codex and Claude Code that turns rough project intent into independently reviewed planning artifacts and verifiable AI-agent task cards. It prevents downstream work from silently weakening approved goals, product decisions, architecture contracts, or evidence requirements.

It also includes a standalone Feature Map workflow that analyzes an existing local directory or Git repository and produces an evidence-backed product feature inventory without changing the analyzed source.

Throughout the skill contracts, `$skill-name` is prose notation meaning "the skill-name skill". Invoke it as `$skill-name` in Codex and `/skill-name` in Claude Code.

## Workflows

### Project planning

```text
$snap-scope-make -> $snap-scope-review -> [$snap-plan-make -> $snap-plan-review] -> $snap-spec-make -> $snap-spec-review
```

- Scope defines users, value, boundaries, success criteria, hard constraints, and critical assumptions as one required direction gate.
- Plan is an optional product-planning gate for priorities, journeys, phases, NFRs, and delivery risks. If created, it must be approved before Spec.
- Spec defines architecture, module and data ownership, interfaces, deployment, and ADRs.

After `$snap-spec-review`, the approved bundle is technical authority. `$snap-spec-to-goals` is planned but not yet installed.

### Module execution

```text
$snap-goal-make -> $snap-goal-review -> $snap-task-decompose -> $snap-task-decompose-review
```

- Goal turns a concrete intent into an outcome or bounded investigation with acceptance evidence.
- Task Decompose creates low-conflict, independently verifiable task cards and execution order.

### Existing-product analysis

```text
$snap-feature-map -> evidence-backed Markdown feature map
```

- Feature Map inventories product behavior, roles, surfaces, conditions, and uncertainty from repository evidence.
- It is a standalone analyst workflow, not a Maker or Reviewer stage in the planning pipelines.

## Why Maker And Reviewer Are Separate

Maker skills create and revise artifacts but never score their own work. Reviewer skills independently return one exact verdict:

- `通过: Approved`
- `修订: Revision Required`
- `驳回: Rejected`

Approved artifacts remain unchanged through handoff. Rejected artifacts stop the pipeline instead of being cosmetically rewritten downstream.

## Use

After this plugin is installed and enabled, invoke the skill matching the current stage. Typical starting prompts are:

```text
Use $snap-scope-make to turn this project idea into a complete Scope.
Use $snap-plan-make when an approved Scope needs product planning before architecture design.
Use $snap-goal-make to turn this module request into a verifiable Goal.
Use $snap-task-decompose to turn this approved Goal into task cards.
Use $snap-feature-map to analyze this repository and produce an evidence-backed product feature map.
```

This repository does not currently document a public marketplace installation command. Development-only temporary marketplace paths are not supported installation instructions.

## Repository Development

There is no build step. Run model-free structural validation with the checked-in virtual environment:

```bash
./venv/bin/python3 tmp_py/tmp_20260729_run_full_static_regression.py
jq empty .codex-plugin/plugin.json .claude-plugin/plugin.json tests/*.json
git diff --check
```

Live evaluation harnesses call `codex`, consume model capacity, and retain outputs under `/private/tmp/snap-*-evals`. Use `--list` where supported and select one case before running a full consensus evaluation.

See `AGENTS.md` for the compact repository change map, `CLAUDE.md` for detailed contributor guidance, and `ai_docs/notes/20260806-1805_文档索引.md` for document authority and history.
