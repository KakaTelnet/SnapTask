"""Check Spec generation-to-review E2E case contracts."""

from __future__ import annotations

import json
from pathlib import Path

from tmp_20260728_run_spec_e2e_evals import (
    GENERATION_TIMEOUT_SECONDS,
    build_generation_prompt,
    build_review_input,
    combined_architecture_decisions,
    load_cases,
    validate_generated_output,
)


ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "tests" / "spec-e2e-cases.json"
HARNESS = ROOT / "tmp_py" / "tmp_20260728_run_spec_e2e_evals.py"


def main() -> int:
    """Validate the compact E2E corpus without invoking a model."""
    assert GENERATION_TIMEOUT_SECONDS >= 1800
    assert CASES.exists(), "missing tests/spec-e2e-cases.json"
    assert HARNESS.exists(), "missing Spec E2E harness"
    harness_source = HARNESS.read_text(encoding="utf-8")
    assert "REVIEW_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)" in harness_source
    payload = json.loads(CASES.read_text(encoding="utf-8"))
    assert payload.get("schema_version") == 1
    cases = load_cases()
    assert len(cases) >= 2
    ids = [str(case["id"]) for case in cases]
    assert len(ids) == len(set(ids))
    required_decisions = {
        "approved-api-docs-zh": [
            "transactional outbox",
            "broker ack",
            "定期对账",
            "Catalog Import consumer",
            "Search Index consumer",
            "GetServiceCatalog",
            "FailureAuditEvent",
            "FirstCallCompleted",
            "72 小时",
            "UNSAFE_EXAMPLE",
            "Git 权限撤销 webhook",
            "document_id+source_revision",
            "ADR-003",
            "AcknowledgeOutboxPublished",
            "GetSyncCheckpoint",
            "原始 evidence 立即删除",
            "BeginRepositoryScan",
            "ApplyScanItem",
            "CommitRepositoryScan",
            "TOMBSTONE",
            "repository_commit_seq",
            "GetCurrentRepositoryVersion",
            "HR onboarding directory",
            "不得替换",
            "IndexRepositoryCommit",
            "i<e<c",
            "ClaimOutboxBatch",
            "RenewOutboxLease",
            "AcquireRepositorySyncLease",
            "fencing_token",
            "AuthzDecisionCache",
            "permission_epoch",
            "GetApiDocumentVersion",
            "FirstCallChallenge",
            "X-SnapTask-Challenge",
            "compare-and-set",
            "RepositoryScanCommand",
            "ProcessRepositoryScan",
            "唯一 consumer",
            "跨可用区",
            "content-addressed key",
            "15 分钟从 Git source_revision",
            "AcceptanceCohort",
            "slot_number 1..10",
            "existing acceptance control plane",
            "Catalog Control mTLS API",
            "GetCommittedRepositoryManifest",
            "EnrollM1Candidate",
            "FinalizeM1Cohort",
            "scan_attempt_id",
            "AdoptRepositoryScan",
            "catalog-content",
            "metadata.repository_commit_seq",
            "M0 owner",
            "M2 owner",
            "M3",
            "月 availability",
            "IssueFirstCallChallenge",
            "RepositoryScanCommitted",
            "catalog-manifests/",
            "RepositoryManifest(",
            "ScanAttempt(",
            "ingestion_watermark",
            "IDENTITY_WATERMARK_BREACH",
            "RolloutState(",
            "TransitionRollout",
            "valid_from_catalog_version",
            "SNAPSHOT_EXPIRED",
            "EXTERNAL_CAPABILITY_BLOCKED",
            "/internal/access/git-revocation",
            "openapi_document_utf8",
            "content_object_version",
            "service-mapping.yaml",
            "ServiceDocument(",
            "first_login_at+72小时",
            "last_verified_at≤30秒",
            "SECURITY_AUTHZ_LEAK",
            "Catalog Control另有 operational SLI",
            "DeadLetterRecord(",
            "DeadLetterRequested",
            "CandidatePoolEntry(",
            "SealM1Cohort",
            "SERIALIZABLE",
            "SEALED_SELECTED",
            "completion_deadline=first_login_at+72小时",
            "token_expires_at",
            "GetDeadLetterStatus",
            "CatalogGarbageCollector",
            "GarbageCollectionCandidate(",
            "M0 PENDING/OFF_ALL",
            "M2 FAILED/current target=OFF",
            "M3 FAILED/all repository flags保持ON/search OFF",
            "RetryRollout(",
            "INVALID_TRANSITION",
            "M0_PENDING→M0_RUNNING",
            "M3_RUNNING→COMPLETE_PASSED",
            "X-Event-Id",
            "REVISION_GAP",
            "EVENT_ID_CONFLICT",
            "SearchApiDocuments(",
            "index_generation_by_repository",
            "SEARCH_SNAPSHOT_EXPIRED",
            "RATE_LIMITED",
            "ScanAuditEvent(",
            "RolloutAuditEvent(",
            "rollout_transition_id",
            "SearchIndexDlq",
            "SearchIndexDeadLetter",
            "publish-before-ack",
            "FirstCallEvidence",
            "SandboxCallObserved",
            "FirstCall Evidence consumer",
            "FirstCallCompleted(",
            "M0_CAPABILITY_PASS",
            "M1_10_OF_10_PASS",
            "ACTIVE_REPOSITORY_72H_PASS",
            "ALL_REPOSITORIES_72H_PASS",
            "M3_24H_PASS",
            "EVIDENCE_BINDING_MISMATCH",
            "GetFirstCallValidationSnapshot",
            "validation_snapshot_id",
            "ApprovedSandboxEndpoint",
            "FirstCallValidationRevoked",
            "M0通过evidence的唯一规范artifact_type是M0_CAPABILITY_PASS",
            "M1_SYNC_SLO_PASS",
            "M1_SYNC_SLO_FAIL",
            "FirstCallAttemptFailed",
            "REPLAYED_CONFLICT",
            "DEADLINE_EXCEEDED",
            "FailureAuditEvent名称废弃",
            "AuthorizeRepositoryAccess",
            "RepositoryAccessRevoked",
            "AUTHZ_REVOKED",
            "targeting_state=UNBOUND|SEALED",
            "Service catalog页预算",
            "Document detail页",
            "Search页",
            "第一步按X-Event-Id",
            "Access Outbox publisher",
            "AccessOutboxEvent(",
            "SELECT FOR UPDATE SKIP LOCKED",
            "端到端撤权challenge吊销p99≤60秒",
            "enabled-surface",
            "Search在flag OFF前不进入分母",
            "完整轻量manifest",
            "CAPACITY_EXCEEDED",
            "RegisterRepositoryScanCommand",
            "consumer绝不在batch不存在时先比较current_attempt_id",
            "validation_profile_revision",
            "RevalidateRepositoryScan",
            "REVALIDATION_STARTED",
            "恰好13种状态、17条有向转换",
            "M2_RUNNING→M2_RUNNING是其中一条正式自循环转换",
            "总和1+2+3+2+5+1+1=15",
            "轮询最终间隔收紧为60秒",
            "RepositoryAuthorizationBinding(",
            "ReauthorizeRepositoryBinding",
            "FirstCallAuthorizationGrant(",
            "M1_PILOT_NFR_PASS",
            "M1_PILOT_NFR_FAIL",
            "三个artifact同时有效",
            "RuntimeFlagSnapshot",
            "GetRuntimeFlagSnapshot",
            "RuntimeFlagsChanged",
            "FLAG_SNAPSHOT_EXPIRED",
            "HMAC-SHA256分桶",
            "0..999为10%",
            "M1不使用百分比分桶",
            "pilot ACTIVE_REPOSITORY_72H_PASS",
            "四个artifact",
            "search_page_sample_count",
            "OperationalOverride(",
            "ApplyOperationalOverride",
            "ResolveOperationalOverride",
        ],
        "approved-atomic-readme-zh": [
            "docs_api_v1 → docs_api",
            "## Quickstart",
            "make verify-readme-quickstart",
            "example-ok",
            "300 秒",
            "恰好一处",
        ],
    }
    for case in cases:
        decisions = combined_architecture_decisions(case)
        assert case["aim_status"] == "通过: Approved"
        assert case["plan_status"] == "通过: Approved"
        assert case["expected_review_status"] == "通过: Approved"
        assert case["required_generation_fragments"]
        assert case["architecture_decisions"]
        for fragment in required_decisions[str(case["id"])]:
            assert fragment in decisions, (
                f"{case['id']}: missing confirmed decision {fragment!r}"
            )
        if case["id"] == "approved-api-docs-zh":
            assert "连续 10 名新工程师" in str(case["plan"])
        prompt = build_generation_prompt(case)
        assert "skills/spec-make/SKILL.md" in prompt
        assert str(case["aim"]) in prompt
        assert str(case["plan"]) in prompt
        assert str(case["architecture_decisions"]) in prompt
        for key, value in case.items():
            if key.startswith("architecture_decisions_"):
                assert str(value) in prompt
        review_input = build_review_input(case, "# Spec Draft\nplaceholder")
        assert review_input["normative_decision_ledger"] == decisions

    allowed_upstream_status = {
        "required_generation_fragments": ["Spec Draft", "部署视图"],
    }
    allowed_output = (
        "# Spec Draft\n部署视图:\n"
        "进入条件: Aim 与 Plan 状态均为 `通过: Approved`。"
    )
    assert validate_generated_output(allowed_upstream_status, allowed_output) == []

    forbidden_review = "# Spec Draft\n部署视图:\n审核结果: 通过: Approved"
    failures = validate_generated_output(allowed_upstream_status, forbidden_review)
    assert any("forbidden review marker" in item for item in failures)
    print(f"OK: {len(cases)} spec E2E cases valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
