# SnapTask Agent Guide

## Repository Shape

- This plugin has no build or package-manager step. `.codex-plugin/plugin.json` and `.claude-plugin/plugin.json` expose the same eight skills from `skills/`.
- `$skill-name` inside a SKILL.md is prose notation meaning "the skill-name skill", not a literal command. Invoke it as `$skill-name` in Codex and `/skill-name` in Claude Code.
- The project pipeline is `snap-scope-make -> snap-scope-review -> snap-spec-make -> snap-spec-review`; it currently stops at `snap-spec-review` because `rules-make` and `tasks-make` are not implemented.
- The module pipeline is `snap-goal-make -> snap-goal-review -> snap-task-decompose -> snap-task-decompose-review`.
- A Scope is one gate over two parts (`aim.md` + `plan.md`). Merging the gate did not merge the files: per-part hashes keep a Plan-only edit from falsely invalidating everything downstream of the Aim half.
- Pipeline state lives in `.snaptask/manifest.json`. `tools/snaptask_state.py check <stage>` decides whether a stage may run; `record <artifact>` writes a verdict and the hashes it covers. Approval is read from the manifest, never inferred from artifact prose.
- Each skill owns its behavior in `skills/<name>/SKILL.md`, launcher metadata in `agents/openai.yaml`, and templates or rubrics in `references/`. Do not create hidden cross-skill reference dependencies.
- Maker and Reviewer roles are intentionally separate: Makers never score their own artifact, Reviewers never rewrite it, and approved Aim, Plan, Spec/ADR, and Goal snapshots remain unchanged through handoff.
- Preserve the verdict labels exactly: `通过: Approved`, `修订: Revision Required`, and `驳回: Rejected`.

## Change Map

- Behavior changes normally require the owning `SKILL.md`, a focused durable case in `tests/*.json`, and the matching spec entry or live harness in `tmp_py/` to stay synchronized.
- `tests/goal-fixtures.json` and `tests/task-decompose-review-fixtures.json` index multi-format files in sibling fixture directories; update both the index and fixture when changing that corpus.
- `tmp_20260818_skill_contract_check.py` drives every structural check from one `SPEC` table. Adding a skill, a reference, a case mode, or a required section means editing that table, not writing a new script. It asserts structure and resolution, never prose, so wording may be tightened freely.
- Renaming a required section, breaking a `$skill-name` cross-reference, or dropping a Reviewer's Artifact Authority Boundary will fail that check. All three are intentional tripwires.
- So is dropping a project-layer Maker's `check <stage>` call or a Reviewer's `record <artifact>` call, or naming a stage that `tools/snaptask_state.py` does not define. The checker imports the tool's real `STAGES` and `ARTIFACTS` tables rather than restating them, so the two cannot drift apart.
- `tests/spec-e2e-cases.json` carries its normative ledger as the ordered array `architecture_decision_blocks`; append a new block at the end rather than adding a key.
- For Spec work, an indexed `Normative Contract Ledger` is part of the complete bundle and must remain verbatim; the Spec and ADRs trace to it rather than replacing it with summaries.

## Verification

Use the checked-in virtual environment; do not invoke system Python.

```bash
# All structural contracts, harness discovery, and all eight skill validators; no model calls
./venv/bin/python3 tmp_py/tmp_20260729_run_full_static_regression.py

# All eight skill contracts from one spec table
./venv/bin/python3 tmp_py/tmp_20260818_skill_contract_check.py

# Model-free case discovery, then one focused live evaluation
./venv/bin/python3 tmp_py/tmp_20260818_run_scope_make_evals.py --list
./venv/bin/python3 tmp_py/tmp_20260818_run_scope_make_evals.py --ids draft-complete-zh --repeat 1

# Repository-wide data and whitespace checks not included by the static runner
jq empty .codex-plugin/plugin.json .claude-plugin/plugin.json tests/*.json
git diff --check
```

- The full static runner locates `quick_validate.py` via `SNAPTASK_QUICK_VALIDATE`, then the default `skill-creator` install paths. When it is absent the runner prints `SKIP` and still passes; Skill validation is simply not part of that run.
- Live eval harnesses call `codex`, write retained output under `/private/tmp/snap-*-evals`, and can be slow or costly. Use `--list` first and `--ids` for one case; Plan, Spec, and Task Decompose Reviewer/E2E harnesses otherwise default to three-run strict-majority consensus.
- Harnesses take comma-separated `--ids`. The Goal Maker harness supports `--validate-existing` to recheck retained outputs without model calls.
- E2E harnesses generate with the Maker and review that generated artifact in a fresh context; do not substitute an expected fixture output for the generated handoff.
