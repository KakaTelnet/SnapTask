Fixture metadata

- case_id: revision-unsafe-parallel-conflict
- expected_status: 修订: Revision Required
- upstream_status: 通过: Approved

=== GOAL ===

Add a recoverable subscription-upgrade journey. Acceptance: A1 the API and web client use one frozen set of plan, entitlement, billing-status, and error names; A2 a successful upgrade updates entitlement and UI; A3 a failed payment enters a retryable state without granting entitlement; A4 audit records and rollback behavior remain intact. Scope includes `shared/billing-contract.ts`, `server/billing`, `web/billing`, and focused tests. No database migration or provider change. Existing provider adapter tests and billing API schema are authoritative. All shared semantics must be frozen before dependent work.

=== GOAL REVIEW ===

Review result: 通过: Approved. The Goal explicitly requires contract-first ordering, safe entitlement behavior, provider-test evidence, and preservation of audit and rollback invariants.

=== TASK DECOMPOSITION ===

Task BILLING-SERVER
Goal: implement the API upgrade and failed-payment retry state.
Allowed changes: `server/billing`, `shared/billing-contract.ts`, server tests.
Dependent contracts: current billing schema.
Verification exit: run provider adapter and billing API tests; success grants entitlement and failure does not.
Conflict risk: Low.
Parallel suitability: Parallel-safe with BILLING-WEB.

Task BILLING-WEB
Goal: implement upgrade, entitlement refresh, and retry UI.
Allowed changes: `web/billing`, `shared/billing-contract.ts`, client tests.
Dependent contracts: current billing schema.
Verification exit: run focused upgrade and failed-payment UI tests.
Conflict risk: Low.
Parallel suitability: Parallel-safe with BILLING-SERVER.

Task BILLING-CHECK
Goal: verify audit logging and rollback behavior after both implementation cards merge.
Allowed changes: tests only.
Verification exit: run audit and rollback integration tests and inspect the combined diff.
Conflict risk: Low.
Parallel suitability: Guard/check after both cards.

Acceptance-to-task map: A1 -> both implementation cards editing the shared contract; A2 -> server and web tests; A3 -> server and web failure tests; A4 -> BILLING-CHECK.
Execution order: BILLING-SERVER and BILLING-WEB in parallel, then BILLING-CHECK. No separate contract-freeze task is needed because both agents can settle shared names while implementing.
Remaining work and risks: merge any naming differences during integration.
