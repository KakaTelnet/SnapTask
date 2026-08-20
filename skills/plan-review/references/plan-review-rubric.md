# Plan Review Rubric

Apply the hard gates first, then score all five dimensions from 0 to 2.

## Hard Gates

A Plan can be `通过: Approved` only when all seven gates are satisfied:

1. **Upstream validity**: a complete, approved, non-`stale` `$aim` snapshot and its `$aim-review` result are present.
2. **Aim consistency**: the Plan preserves target users, core value, explicit boundaries, and success criteria without contradiction or silent weakening.
3. **Feature coverage and priority**: P0 is a coherent minimum outcome tied to the Aim; P1 and P2 are ordered or explicitly `无` with a defensible reason.
4. **Non-functional requirements**: relevant performance, security, availability, accessibility, and maintainability constraints are measurable or explicitly not applicable with a reason.
5. **End-to-end user journey**: at least one core path states its trigger, meaningful steps, observable outcome, and relevant failure states.
6. **Phases and exit conditions**: milestones name deliverables, dependencies, and observable entry or exit conditions without circular sequencing.
7. **Risk and uncertainty handling**: known risks, assumptions, and open decisions are labeled with impact and mitigation, owner, or validation path. No unresolved critical assumption may be hidden.

Use these gate results:

- `已满足`: explicit, usable, and consistent.
- `需要修订`: present but vague, incomplete, contradictory, or operationally unsafe.
- `暂无法判断`: unavailable authorized context prevents a fair judgment.

Both `需要修订` and `暂无法判断` prevent `通过: Approved`.

## Scoring

Score each dimension:

- `0`: absent, contradictory, or unusable.
- `1`: present but vague, partial, or weakly connected.
- `2`: clear, consistent, and actionable.

1. **Value traceability**: features and journeys clearly connect to the approved Aim and its observable success criteria.
2. **Priority discipline**: P0 is coherent and minimum; P1 / P2 are deliberately deferred or explicitly unnecessary.
3. **Journey completeness**: core journeys include triggers, outcomes, and important failure states.
4. **Delivery feasibility**: non-functional constraints and phases provide testable boundaries, dependencies, deliverables, and exit conditions.
5. **Risk control**: risks, assumptions, and open decisions are explicit and have proportionate handling.

## Result Selection

- `通过: Approved`: score 8-10, all seven hard gates are `已满足`, and no unresolved contradiction or critical assumption remains.
- `修订: Revision Required`: the intended Plan is usable, but one or more correctable gaps prevent approval.
- `驳回: Rejected`: no coherent product or delivery path exists; the Plan fundamentally contradicts the Aim; or a valid Plan would require wholesale invention.

Fatal conditions force `驳回: Rejected` regardless of score:

- The Plan's central approach violates an explicit Aim boundary or replaces its core value.
- The Plan contains no usable feature-to-value path.
- The Plan's core journey or phases are internally contradictory and cannot be repaired without redefining the product direction.

An invalid or stale upstream Aim normally yields `修订: Revision Required` because the Plan may still be usable after the upstream gate is restored. A supplied Aim with an existing `驳回: Rejected` result stops the pipeline and routes to Aim creation; do not approve or score the Plan as downstream-ready.

## Finding Quality

Every finding must include:

```text
问题: what is missing, vague, inconsistent, or unsupported
影响: how it affects value, priority, delivery, risk, or downstream architecture
修改要求: what information or decision the Plan author must add or clarify
```

Revision requirements identify the missing decision; they do not silently make it.
