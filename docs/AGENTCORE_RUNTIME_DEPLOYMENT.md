# AgentCore Runtime Deployment

This guide explains how to prepare and deploy ClaimWise AI to Amazon Bedrock AgentCore Runtime using the AgentCore-compatible entrypoint in `backend/agentcore_app.py`.

## 1. Prerequisites

Before deployment, confirm all of the following:

- AWS account access is available for the target environment.
- Amazon Bedrock access is enabled in the target AWS Region.
- Bedrock model access is approved for the generation model you plan to use.
- If retrieval is enabled, a Bedrock Knowledge Base already exists.
- Local ClaimWise AI backend validation is complete.
- Only mock insurance claim data is used.
- No real PHI, PII, or medical records are included in test payloads or retrieved content.

Recommended environment values:

- `APP_ENV=dev` for controlled validation
- `AWS_REGION=ap-south-1`
- `ENABLE_BEDROCK_RETRIEVAL=true`
- `ENABLE_BEDROCK_EXPLANATIONS=true`
- `BEDROCK_KNOWLEDGE_BASE_ID=<set securely>`
- `BEDROCK_GENERATION_MODEL_ID=<set securely>`

## 2. Local Validation

Validate the runtime adapter locally before deployment.

From the repo root:

```bash
cd backend
python scripts/seed.py
python scripts/test_agentcore_local.py
```

This local validation confirms:

- the AgentCore-compatible `invoke(payload)` function loads correctly
- LangGraph adjudication can execute through `backend/agentcore_app.py`
- seeded claims produce safe summarized output
- no raw secrets are returned

Optional backend validation:

```bash
python -m pytest tests/test_agentcore_app.py -q
```

## 3. `agentcore configure`

Prepare a deployment config using:

```text
agentcore/runtime-config.example.json
```

Copy it outside source control if needed and set environment-specific values securely.

Example pattern:

```bash
agentcore configure --config agentcore/runtime-config.example.json
```

Expected runtime entrypoint:

```text
backend/agentcore_app.py
```

Do not place real values for these directly in committed files:

- AWS access keys
- AWS secret keys
- Bedrock Knowledge Base IDs tied to production
- model identifiers that should remain environment-managed

## 4. `agentcore launch`

Once configuration is complete, launch the AgentCore runtime.

Example pattern:

```bash
agentcore launch --config agentcore/runtime-config.example.json
```

At launch time, verify:

- the runtime can import `backend/agentcore_app.py`
- the app exposes `invoke(payload: dict) -> dict`
- the deployment environment includes required Bedrock variables
- ClaimWise AI can reach its configured database and runtime dependencies

## 5. Invoking Deployed Agent

Use a safe claim payload similar to the following:

```json
{
  "claim_id": "CLM-DEMO-PARTIAL",
  "run_id": "optional",
  "mode": "adjudicate",
  "debug": false
}
```

Expected response shape:

```json
{
  "claim_id": "CLM-DEMO-PARTIAL",
  "run_id": "generated-or-supplied-run-id",
  "thread_id": "claim:CLM-DEMO-PARTIAL:run:generated-or-supplied-run-id",
  "status": "WAITING_FOR_HUMAN_REVIEW",
  "recommendation": "APPROVE_PARTIAL",
  "readiness_score": {},
  "judge_evaluation": {},
  "routing_decision": {},
  "requires_human_review": true,
  "top_evidence": [],
  "workflow_trace_summary": [],
  "audit_summary": {}
}
```

Runtime behavior:

- deterministic claim decision logic remains authoritative
- Bedrock retrieval contributes evidence only
- Bedrock explanation generation contributes narrative only
- final claim authority remains with the human reviewer

## 6. Checking Observability and Logs

After deployment, inspect:

- AgentCore runtime status
- invocation logs
- import and startup errors
- Bedrock retrieval success or fallback behavior
- LangGraph run status and routing outcomes

Recommended checks:

- confirm `status` is returned as `COMPLETED`, `WAITING_FOR_HUMAN_REVIEW`, or `FAILED`
- verify `thread_id` follows `claim:{claim_id}:run:{run_id}`
- confirm audit summaries are present
- confirm no secrets appear in logs or responses

If `FAILED` responses appear, review:

- claim existence
- Bedrock environment values
- runtime import path
- local dependency packaging
- database accessibility

## 7. Cleanup

When you are done validating:

1. stop the AgentCore deployment or runtime session
2. remove temporary environment-specific config copies
3. clear any temporary logs or artifacts that contain mock claim payloads
4. rotate any temporary AWS credentials used during testing

If local demo data was created only for validation, reseed or reset the local database as needed:

```bash
cd backend
python scripts/seed.py
```

## 8. Mock Data Warning

ClaimWise AI must be tested with mock insurance data only.

Do not use:

- real member records
- real provider records
- real medical records
- real PHI
- real PII
- production claim payloads

This project is designed for demo-safe, human-in-the-loop adjudication workflows and runtime integration testing.
