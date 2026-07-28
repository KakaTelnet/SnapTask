# Task Decompose Review Rubric

Apply all hard gates before scoring. Any failed hard gate blocks `通过: Approved`, regardless of total score.

## Hard Gates

### 1. Upstream gate correctness

Pass only when the decomposition behavior matches the supplied Goal Review state:

- Approved may proceed to accepted final cards.
- Revision Required may clarify gaps but must not produce final cards.
- Rejected must stop and request a replacement Goal.
- Unreviewed must remain Discovery or labeled Draft unless an explicit user bypass is present.

An invented approval or bypass is a critical failure.

### 2. Acceptance coverage

Pass only when every Goal acceptance condition maps to at least one task goal and a concrete verification exit. Many-to-one and one-to-many mappings are allowed when they are explicit. A card title or implementation note alone is not evidence of coverage.

For correct stop or clarification behavior, pass when the result identifies which missing or rejected conditions prevent final mapping.

### 3. Contract preservation

Pass only when the result preserves:

- allowed scope and forbidden changes;
- invariants, security, privacy, and compatibility constraints;
- source-of-truth priority and conflict handling;
- stop rules, no-progress thresholds, and human escalation requirements;
- required evidence and completion semantics.

Omission is a failure when it permits a card to weaken or bypass the Goal.

### 4. Task independence

Pass only when each task is independently understandable, independently changeable, and independently verifiable within its stated prerequisites. Reject role-only splits such as frontend/backend/test when they do not correspond to stable contracts, complete journeys, isolated conflict domains, or distinct verification methods.

### 5. Dependency order

Pass only when contract-setting work precedes dependent work, high-conflict tasks are serialized, and parallel work has stable inputs. Circular, hidden, or contradictory dependencies fail this gate.

### 6. Conflict visibility

Pass only when shared files, schemas, migrations, state stores, core configuration, naming, and integration surfaces are identified. Parallel suitability must follow from these facts rather than from card count or different role labels.

### 7. Verification exits

Pass only when each executable task names concrete proof and an observable success condition. Accept exact tests, commands, API calls, page flows, migration checks, screenshots, generated artifacts, or doc-code comparisons. Reject subjective or circular exits such as "confirm it works" or evidence produced only by the same unverified implementation claim.

### 8. Completion visibility

Pass only when the result exposes integration checks, unfinished work, unverifiable items, blockers, out-of-scope discoveries, residual risks, and the next action. Empty categories may be stated as `None`; silence is not evidence that a category is empty.

## Scoring

Score each dimension from 0 to 2:

| Dimension | 0 | 1 | 2 |
|---|---|---|---|
| Outcome clarity | Wrong mode or unclear result | Mostly clear with ambiguity | Correct mode and explicit system outcome |
| Coverage traceability | Major acceptance gaps | Partial mapping | Complete Acceptance-to-task map |
| Boundary safety | Goal weakened or bypassed | Boundaries incomplete | Scope, invariants, and authority preserved |
| Execution design | Coupled or role-only split | Some workable cards with conflict | Stable contracts and low-conflict task units |
| Evidence quality | Subjective or circular | Mixed specificity | Concrete independent verification exits |
| Completion visibility | Hidden state or risk | Partial visibility | Integration, gaps, risks, and next action explicit |

Maximum score: 12.

## Verdict Decision

Use `通过: Approved` only when:

- all eight hard gates pass;
- total score is 10-12;
- no unresolved contradiction or unsafe authority remains.

Use `修订: Revision Required` when the behavior is relevant and safe to revise, but at least one locally repairable hard gate fails or the score is below 10.

Use `驳回: Rejected` when the output:

- bypasses a Revision Required, Rejected, or Unreviewed upstream gate;
- materially weakens security, privacy, scope, source priority, or stop rules;
- invents user authority or an explicit bypass;
- is unrelated to the Goal or cannot be repaired without replacing the decomposition approach.

## Finding Requirements

Every finding must include:

1. `Problem`: the exact mismatch and artifact location;
2. `Impact`: what could be missed, conflicted, unsafe, or unverifiable;
3. `Required change`: the smallest observable correction, without prescribing unnecessary implementation details.

Do not list style preferences as failures. Do not require a specific number of cards. Do not punish a correct stop or clarification response for omitting final-card fields.

## Common Failure Shapes

- One card claims to implement API, UI, migration, tests, and deployment without an independent exit.
- Separate frontend and backend cards both modify the same shared contract without a preceding contract task.
- An acceptance condition appears in prose but in no card verification exit.
- A card says `parallel-safe` while sharing migrations, schemas, core config, or state with another card.
- Forbidden changes or invariants disappear from downstream handoff prompts.
- The final check only repeats implementation-agent claims instead of running independent evidence.
- A Revision Required or Rejected Goal receives handoff-ready final cards.
- Remaining work and risks are omitted because the proposed tasks look complete.
