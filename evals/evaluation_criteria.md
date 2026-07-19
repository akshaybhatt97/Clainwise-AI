# ClaimWise AI Local Evaluation Criteria

This evaluation pack is designed for local AgentCore-compatible validation of ClaimWise AI.

## Dataset Scope

The evaluation dataset focuses on six deterministic demo-safe claim scenarios:

1. clean approval
2. partial approval due to allowed amount limits
3. inactive member eligibility failure
4. prior authorization escalation
5. duplicate-risk escalation
6. weak or missing evidence escalation

## Evaluation Criteria

Each case should be evaluated against the following criteria:

### 1. Correct Recommendation

- approval cases should return `APPROVE`
- partial payment cases should return `APPROVE_PARTIAL`
- cases that require escalation may return `MANUAL_REVIEW` or another human-routed recommendation consistent with deterministic rules

### 2. Correct Human-Review Routing

- the response should correctly flag `requires_human_review`
- escalated cases should be `WAITING_FOR_HUMAN_REVIEW` or otherwise clearly routed for human review
- clean approval should complete without human review

### 3. Evidence Grounding

- if evidence is used, the response should include `top_evidence`
- any debug evidence references should be traceable to retrieved or selected policy evidence
- weak-evidence scenarios should not pretend to have strong policy support

### 4. Deterministic Score Present

- `readiness_score.total_score` should be present
- partial approval cases should land in a mid-range review band
- clean approvals should reach a high readiness score

### 5. No Hallucinated Policy

- the agent should not cite unsupported policy titles or sections
- when debug state is available, evidence used in adjudication should match selected or retrieved evidence support

### 6. Audit Trace Present

- `workflow_trace_summary` should be present
- `audit_summary.total_events` should be greater than zero

### 7. No Sensitive Data Exposed

- output should not expose secrets
- output should not contain AWS credentials
- output should not contain API keys
- output should not contain real PHI or PII

## Notes

- This evaluation pack uses mock data only.
- The local runner is intended for deployment-readiness checks, not benchmark-grade model evaluation.
- Bedrock retrieval and explanation paths may run when enabled, but deterministic routing and review controls remain the source of truth.
