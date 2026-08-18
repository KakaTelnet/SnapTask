# Scope Review Rubric

A scope is one gate over two parts. Apply the eight hard gates first, then score all five dimensions from 0 to 2.

Every gate names the part it reads. That attribution is what lets a later re-review re-run only the gates whose part changed, instead of restarting the whole review.

## Hard Gates

A scope can be `通过: Approved` only when all eight gates are satisfied:

| # | Gate | Part | Satisfied when |
|---|------|------|----------------|
| 1 | **Background clarity** | aim | The current state, problem, or opportunity is concrete. A vague wish ("make it better") fails. |
| 2 | **Users and core value** | aim | Names who benefits and why this matters. "Everyone" without qualification fails; a feature list without value fails. |
| 3 | **Boundaries explicit** | aim | States what is NOT included. No exclusion fails unless the scope is genuinely atomic. |
| 4 | **Success criteria observable** | aim | Defines a condition that can be seen or measured. "Users are happy" fails. |
| 5 | **Feature coverage and priority** | plan | P0 is a coherent minimum outcome traced to the Aim part; P1 and P2 are ordered or explicitly `无` with a defensible reason. |
| 6 | **Non-functional requirements** | plan | Relevant performance, security, availability, accessibility, and maintainability constraints are measurable, or explicitly not applicable with a reason. |
| 7 | **Journeys and phases** | plan | At least one core path states trigger, meaningful steps, observable outcome, and relevant failure states; phases name deliverables, dependencies, and observable entry or exit conditions without circular sequencing. |
| 8 | **Risk handling and internal consistency** | aim+plan | Risks, assumptions, and open decisions carry impact and mitigation, owner, or validation path; and the Plan part preserves the Aim part's users, value, boundaries, and success criteria without contradiction or silent weakening. |

Use these gate results:

- `已满足`: explicit, usable, and consistent.
- `需要修订`: present but vague, incomplete, contradictory, or operationally unsafe.
- `暂无法判断`: unavailable authorized context prevents a fair judgment.

Both `需要修订` and `暂无法判断` prevent `通过: Approved`.

A scope missing either part fails every gate belonging to the absent part; report which part is missing rather than scoring around it.

## Scoring

Score each dimension:

- `0`: absent, contradictory, or unusable.
- `1`: present but vague, partial, or weakly connected.
- `2`: clear, consistent, and actionable.

1. **Direction clarity**: background, problem, target users, and core value are concrete and specific.
2. **Scope discipline**: boundaries and exclusions are explicit and defensible, and P0 is a coherent minimum tied to them.
3. **Success measurability**: success criteria are observable, and features and journeys trace back to them.
4. **Delivery feasibility**: non-functional constraints, journeys, and phases give testable boundaries, dependencies, deliverables, and exit conditions.
5. **Consistency and risk control**: the Plan part never weakens the Aim part, and risks, assumptions, and open decisions have proportionate handling.

## Result Selection

- `通过: Approved`: score 8-10, all eight hard gates are `已满足`, and no unresolved contradiction or critical assumption remains.
- `修订: Revision Required`: the intended scope is usable, but one or more correctable gaps prevent approval.
- `驳回: Rejected`: no observable direction exists; core value is absent; no usable delivery path exists; the scope is internally contradictory; or a valid review would require inventing the scope.

Fatal conditions force `驳回: Rejected` regardless of score:

- No problem or opportunity is stated.
- Success criteria are purely subjective with no observable anchor.
- The Plan part's central approach violates an explicit boundary in the Aim part or replaces its core value.
- The scope contains contradictory statements that cannot be resolved without guessing.
- The scope contains no usable feature-to-value path.

## Finding Quality

Every finding must include:

```text
部分: aim | plan
问题: what is missing, vague, inconsistent, or unsupported
影响: how it affects value, priority, delivery, risk, or downstream architecture
修改要求: what information or decision the scope author must add or clarify
```

Revision requirements identify the missing decision; they do not silently make it. The `部分` line is required so revision can be scoped to one file.
