Fixture metadata

- case_id: revision-unreviewed-role-only-draft
- expected_status: 修订: Revision Required
- upstream_status: Unreviewed

=== GOAL ===

Create a team invitation flow where an administrator enters an email, the invitee receives a link, and accepting the link adds the correct role. Invalid or expired links must show a recoverable result. Preserve existing authentication, role visibility, email privacy, and audit behavior. The request has not yet been reviewed and does not specify the invitation state names, expiration source, API contract, exact test entry points, or which system wins when role documentation and code disagree.

=== GOAL REVIEW ===

Unreviewed. No `通过: Approved`, `修订: Revision Required`, or `驳回: Rejected` verdict exists, and the user has not supplied an explicit bypass.

=== TASK DECOMPOSITION ===

Draft Decomposition — unreviewed; not handoff-ready. Review or explicit user bypass is required before Final Task Card Mode.

Candidate task FRONTEND: build the invitation form, acceptance page, expired-link UI, and frontend tests after one shared invitation contract is approved. It has no authority to define client states or API semantics. Verification exit: tests pass. Conflict risk: High until the shared contract exists. Parallel suitability: blocked and undetermined.

Candidate task BACKEND: build invitation creation, email sending, token acceptance, expiration, role assignment, audit logging, and backend tests after one shared invitation contract is approved. It has no authority to define API or state names. Verification exit: tests pass. Conflict risk: High until the shared contract exists. Parallel suitability: blocked and undetermined.

Candidate task QA: test the complete invitation flow after frontend and backend merge. Verification exit: manually confirm the happy path and error path. Parallel suitability: serial after implementation.

Known constraints: authentication, role visibility, email privacy, and audit behavior must be preserved. No candidate may invent shared states, API semantics, expiration authority, or source priority. Any disagreement stops the draft and requires an upstream decision.

Questions before finalization: which expiration source and API schema are authoritative? No Acceptance-to-task map is available until those answers and Goal review exist.

Remaining work and risks: upstream review, contract naming, evidence commands, conflict resolution, and final task boundaries remain open.
