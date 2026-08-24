# Spec Review Rubric

Apply the hard gates first, then score all five dimensions from 0 to 2.

## Hard Gates

A Spec can be `通过: Approved` only when all eight gates are satisfied:

1. **Upstream validity**: a complete, approved, non-`stale` Scope snapshot and result are present; when Plan exists, its approved current snapshot and result are present; every indexed ADR is supplied.
2. **Upstream consistency**: architecture preserves Scope boundaries, success criteria, and hard constraints, plus Plan priorities, journeys, phase gates, and NFRs when Plan exists.
3. **Architecture closure**: system context, layers, runtime responsibilities, technology constraints, and upstream trace form one usable architecture path without hidden critical components.
4. **Module boundaries**: every module has one clear responsibility, owned data, public interfaces, and explicit dependency direction; no cycle, shared-write ambiguity, or ownerless responsibility remains.
5. **Data integrity**: relevant entities, relationships, invariants, lifecycle, retention, migration, and sensitive-data handling are explicit enough to protect product and compliance semantics.
6. **Interface contracts**: cross-module contracts define inputs, outputs, errors, authorization, and relevant idempotency, consistency, compatibility, timeout, retry, or rate-limit behavior.
7. **Deployment and operations**: runtime units, external dependencies, trust boundaries, configuration and secrets, rollout or migration, observability, recovery, and NFR verification are explicit or defensibly not applicable.
8. **Decision and risk closure**: consequential choices have ADR context, alternatives, consequences, status, and upstream trace; critical risks, assumptions, and open decisions have impact and mitigation, owner, or validation path.

Use these gate results:

- `已满足`: explicit, usable, and consistent.
- `需要修订`: present but vague, incomplete, contradictory, or unsafe.
- `暂无法判断`: unavailable authorized context prevents a fair judgment.

Both `需要修订` and `暂无法判断` prevent `通过: Approved`.

## Scoring

Score each dimension:

- `0`: absent, contradictory, or unusable.
- `1`: present but vague, partial, or weakly connected.
- `2`: clear, consistent, and actionable.

1. **Upstream traceability**: architecture and ADRs preserve and trace Scope and an existing Plan.
2. **Boundary discipline**: module ownership, dependency direction, and write authority are unambiguous.
3. **Contract completeness**: data and interface semantics cover success, failure, security, and evolution.
4. **Operational feasibility**: deployment, migration, observability, recovery, and NFR validation are proportionate and usable.
5. **Decision quality**: consequential choices, alternatives, consequences, risks, assumptions, and open decisions are explicit.

## Result Selection

- `通过: Approved`: score 8-10, all eight hard gates are `已满足`, and no critical ambiguity or contradiction remains.
- `修订: Revision Required`: a coherent architecture exists, but one or more correctable gaps prevent safe handoff.
- `驳回: Rejected`: the central architecture violates approved boundaries, has no usable path, or valid review would require wholesale invention.

Fatal conditions force `驳回: Rejected` regardless of score:

- The architecture changes an explicit product boundary, security policy, or required NFR instead of implementing it.
- No coherent responsibility and data-ownership path exists.
- The core data or interface model is internally unsafe and cannot be repaired without replacing the central approach.

Invalid or stale upstream normally yields Revision because the Spec may be reusable after upstream approval is restored. Explicitly Rejected upstream stops the pipeline.

## Finding Quality

Every finding must include:

```text
问题: what is missing, vague, inconsistent, unsupported, or unsafe
影响: how it affects upstream fidelity, ownership, data, interfaces, operations, or downstream rules
修改要求: what architecture decision or evidence the Spec author must add or clarify
```

Findings identify missing decisions; they do not silently make them.
