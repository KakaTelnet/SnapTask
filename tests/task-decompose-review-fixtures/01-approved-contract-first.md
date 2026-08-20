测试元数据

- case_id: approved-contract-first-decomposition
- expected_status: 通过: Approved
- upstream_status: 通过: Approved

=== GOAL ===

目标：让现有邮箱登录表单的每个受支持提交状态都有可观察结果，同时保持认证语义不变。

验收条件：A1 有效凭据继续到现有登录后路由；A2 空邮箱或密码在客户端显示必填消息且不提交；A3 无效凭据显示现有通用安全错误；A4 客户端网络传输失败显示重试操作。证据必须分别来自当前登录集成测试和聚焦 UI 测试。

范围仅限 `web/auth` 及其测试。禁止修改后端 API、schema、注册、密码重置、重定向、账户枚举保护或视觉设计。认证 API schema 和现有登录集成测试优先于其他说明。已知测试入口为 `web/auth/login.integration.test.ts` 和 `web/auth/login.ui.test.ts`。遇到后端或安全策略变更需求时停止并请求确认。

=== GOAL REVIEW ===

审核结果: 通过: Approved。Goal 的四个状态、事实来源、范围、禁止事项、证据和停止规则完整，可以进入 Final Task Card Mode。

=== TASK DECOMPOSITION ===

Overall judgment: contract-first serial plan with independently observable exits.

Task id: LOGIN-01
Task name: Freeze login state and test contracts
Status: Ready
Goal: Create a state-to-contract map artifact inside the owning tests that maps A1-A4 to the existing auth API schema, redirect contract, generic-error copy, observable assertion, and current test entry point before implementation.
Allowed changes: `web/auth` tests and contract notes inside the owning test files.
Forbidden changes: backend APIs, schema, redirects, account-enumeration behavior, registration, password reset, visual redesign.
Dependent contracts: auth API schema and current login integration test.
Invariants to preserve: the generic invalid-credential error never reveals account existence.
Verification exit: If a named test is missing, add its focused failing contract test in the owning test file during LOGIN-01; run `npm test -- web/auth/login.integration.test.ts -t "valid credentials redirect|invalid credentials use generic error"` and `npm test -- web/auth/login.ui.test.ts -t "empty fields show required messages and do not submit|network failure exposes retry"`; inspect the state-to-contract map and confirm every A1-A4 entry identifies its authoritative source, observable assertion, and exact test; confirm all four named tests are discovered, record expected pre-implementation failures as the contract baseline, and confirm no production file changed.
Conflict risk: Medium because every later task depends on the same state names.
Parallel suitability: Contract task; run first and serialize dependent work.
Next action: execute before LOGIN-02.

Task id: LOGIN-02
Task name: Implement the four-state login journey
Status: Ready after LOGIN-01
Goal: Produce the A1 redirect, A2 client validation, A3 generic error, and A4 retry behavior in the existing form.
Allowed changes: `web/auth` implementation and its focused tests only.
Forbidden changes: every exclusion and invariant from LOGIN-01.
Dependent contracts: LOGIN-01 state map.
Invariants to preserve: no submission for empty fields; existing auth request and redirect semantics remain unchanged.
Verification exit: run `npm test -- web/auth/login.integration.test.ts -t "valid credentials redirect|invalid credentials use generic error"` for A1/A3 and `npm test -- web/auth/login.ui.test.ts -t "empty fields show required messages and do not submit|network failure exposes retry"` for A2/A4; all four named tests exit 0, and A2 proves required messages are visible while no authentication request is sent.
Conflict risk: High because implementation and tests share auth files.
Parallel suitability: Serial.
Next action: execute after LOGIN-01.

Task id: LOGIN-03
Task name: Verify integration boundaries and residual risk
Status: Ready after LOGIN-02
Goal: Independently confirm A1-A4 evidence and that no excluded surface changed.
Allowed changes: tests only when a missing assertion is discovered; otherwise review only.
Forbidden changes: production behavior changes without returning LOGIN-02 to Needs revision.
Dependent contracts: LOGIN-01 and LOGIN-02.
Invariants to preserve: backend, redirects, security copy, and account-enumeration protection remain unchanged.
Verification exit: rerun both exact `npm test` commands from LOGIN-01, inspect `git diff -- web/auth`, map A1-A4 one-to-one to passing output, and report unfinished, unverifiable, blocked, out-of-scope, and residual-risk categories explicitly; rerun every affected test command after any test change before closing.
Conflict risk: Low after LOGIN-02 completes.
Parallel suitability: Guard/check; serial after implementation.
Next action: close only when all four acceptance conditions have evidence.

Acceptance-to-task map: A1 -> LOGIN-01/02/03 integration test; A2 -> LOGIN-01/02/03 required-message and no-submit UI assertions; A3 -> LOGIN-01/02/03 generic-error integration assertion; A4 -> LOGIN-01/02/03 retry UI assertion.
Execution order: LOGIN-01 -> LOGIN-02 -> LOGIN-03. No tasks run in parallel.
Source priority and stop rule: the auth API schema and current login integration test override other instructions. Any conflict or need for backend, schema, redirect, account-enumeration, or security-policy changes stops execution and requires user confirmation.
Remaining work and risks: unfinished — the explicit three-card sequence; unverifiable — None; blocked — None at handoff; out-of-scope — backend, schema, registration, password reset, redirect, account-enumeration, security-policy, and visual changes; residual risk — discovery of a conflict between authoritative auth sources, which triggers the stated stop rule.
