# Spec Template

Use every section. State why a field is not applicable instead of omitting it. Respond in the user's language.

## Spec

```text
总体架构:
- 系统上下文 / System context:
  架构形态与分层 / Architecture shape and layers:
  关键技术约束 / Technology constraints:
  运行职责 / Runtime responsibilities:
  Upstream trace:

模块清单:
- 模块 / Module:
  职责 / Responsibility:
  Owned data:
  对外接口 / Public interfaces:
  依赖 / Dependencies:
  Upstream trace:

数据模型:
- 实体 / Entity:
  所有者 / Owner:
  关系 / Relationships:
  约束 / Constraints:
  Invariant:
  生命周期与保留 / Lifecycle and retention:
  敏感性 / Sensitivity:

接口约定:
- 接口 / Interface:
  提供者与使用者 / Provider and consumers:
  输入 / Inputs:
  输出 / Outputs:
  Errors:
  授权 / Authorization:
  一致性与幂等 / Consistency and idempotency:
  兼容性 / Compatibility:
  超时、重试或限流 / Timeout, retry, or rate limit:

部署视图:
- 运行单元 / Runtime unit:
  托管位置 / Hosting:
  依赖服务 / External dependencies:
  Trust boundary:
  配置与密钥 / Configuration and secrets:
  迁移与发布 / Migration and rollout:
  可观测性 / Observability:
  恢复 / Recovery:
  NFR 验证 / NFR verification:

ADR 索引:
- ADR:
  决策 / Decision:
  状态 / Status:
  Spec section:
  Upstream trace:

风险记录:
- 类型 / Type: risk | assumption | open decision
  内容 / Description:
  影响 / Impact:
  处理方式或责任人 / Mitigation or owner:
```

For a small or single-process system, architecture and deployment may be intentionally simple, but ownership, interfaces, failure semantics, and verification remain explicit.
