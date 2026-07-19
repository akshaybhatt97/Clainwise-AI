# AWS Dev Deployment

This guide covers a safe AWS development deployment path for ClaimWise AI while preserving the existing local demo mode.

## Principles

- backend must run locally and in AWS
- all runtime configuration comes from environment variables
- no secrets are committed
- Bedrock integration is optional
- local SQLite and deterministic demo mode remain available when AWS services are not configured

## 1. S3 Policy Doc Upload

If you plan to back Bedrock Knowledge Base retrieval with managed documents:

1. create or choose an S3 bucket for dev policy content
2. upload mock policy documents only
3. organize documents by domain or type, for example:

```text
s3://your-dev-bucket/claimwise/policies/
s3://your-dev-bucket/claimwise/fee-schedules/
s3://your-dev-bucket/claimwise/prior-auth/
```

Recommended content:

- mock dental policies
- mock vision policies
- mock fee schedules
- mock prior authorization rules

Do not upload:

- real member data
- real claims
- PHI
- PII
- medical records

## 2. Bedrock Knowledge Base Setup

To enable managed retrieval:

1. create a Bedrock Knowledge Base in your AWS dev account
2. connect it to the S3 document source
3. choose an embeddings configuration supported in your region
4. finish sync or ingestion
5. record the resulting Knowledge Base ID securely in environment configuration

Required backend environment values for Bedrock retrieval:

- `AWS_REGION`
- `BEDROCK_KNOWLEDGE_BASE_ID`
- `ENABLE_BEDROCK_RETRIEVAL=true`

Optional narrative generation values:

- `BEDROCK_GENERATION_MODEL_ID`
- `ENABLE_BEDROCK_EXPLANATIONS=true`
- `ENABLE_BEDROCK_JUDGE_SUMMARY=true`
- `BEDROCK_GUARDRAIL_ID`
- `BEDROCK_GUARDRAIL_VERSION`

## 3. Local KB Retrieval Test

Before deploying, validate Bedrock retrieval locally.

Backend setup:

```bash
cd backend
cp .env.example .env
python scripts/seed.py
uvicorn app.main:app --reload
```

Use the dev verification route:

```bash
POST /api/v1/dev/test-bedrock-retrieval
```

Sample input:

```json
{
  "query": "office visit CPT 99213 outpatient coverage allowed amount"
}
```

You can also validate scoring:

```bash
POST /api/v1/dev/test-evidence-scoring
```

## 4. Backend Environment Variables

Core backend variables:

- `APP_ENV`
- `ENABLE_DEV_ENDPOINTS`
- `CORS_ORIGINS`
- `DATABASE_URL`
- `LANGGRAPH_CHECKPOINTER`
- `LANGGRAPH_SQLITE_PATH`
- `HOST`
- `PORT`
- `UVICORN_RELOAD`

AWS and Bedrock variables:

- `AWS_REGION`
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `AWS_PROFILE`
- `BEDROCK_KNOWLEDGE_BASE_ID`
- `BEDROCK_RETRIEVAL_TOP_K`
- `BEDROCK_GENERATION_MODEL_ID`
- `BEDROCK_EMBEDDING_MODEL_ID`
- `BEDROCK_GUARDRAIL_ID`
- `BEDROCK_GUARDRAIL_VERSION`
- `ENABLE_BEDROCK_RETRIEVAL`
- `ENABLE_BEDROCK_EXPLANATIONS`
- `ENABLE_BEDROCK_JUDGE_SUMMARY`

AgentCore-related values:

- `AGENTCORE_AGENT_NAME`
- `AGENTCORE_ENTRYPOINT`

Reference template:

```text
backend/.env.example
```

## 5. AgentCore Deployment Path

ClaimWise AI includes an AgentCore-compatible runtime adapter at:

```text
backend/agentcore_app.py
```

Helpful files:

- `agentcore/runtime-config.example.json`
- `agentcore/README.md`
- `docs/AGENTCORE_RUNTIME_DEPLOYMENT.md`

Suggested flow:

1. validate local `invoke()` behavior
2. configure Bedrock environment values in AWS
3. deploy `backend/agentcore_app.py` through your AgentCore runtime path
4. validate demo claims only

## 6. Frontend Environment Variable

Frontend uses:

```text
VITE_API_BASE_URL
```

Set it locally or in your frontend deployment environment:

```bash
VITE_API_BASE_URL=https://your-dev-backend.example.com/api/v1
```

Local default template:

```text
frontend/.env.example
```

## 7. Verification Endpoints

Safe health endpoint:

- `GET /health`

Dev verification endpoints:

- `GET /api/v1/dev/aws-status`
- `POST /api/v1/dev/test-bedrock-retrieval`
- `POST /api/v1/dev/test-evidence-scoring`
- `POST /api/v1/dev/test-bedrock-explanation`

These are only enabled when:

- `APP_ENV=dev`

or

- `ENABLE_DEV_ENDPOINTS=true`

## 8. Cleanup Checklist

When AWS dev testing is complete:

- disable dev verification endpoints if no longer needed
- remove temporary AWS credentials from local shell sessions
- delete or rotate temporary access keys used for testing
- remove temporary S3 mock uploads if they are no longer needed
- stop unused containers or compute resources
- verify no local `.env` files are committed
- confirm no logs or artifacts contain sensitive data

## 9. Local Demo Mode Still Supported

ClaimWise AI still supports local demo mode when AWS services are unavailable.

Fallback behavior:

- SQLite is used if `DATABASE_URL` is not set
- deterministic workflow still runs without Bedrock
- local keyword retrieval remains available when Bedrock retrieval is disabled
- local demo claims continue to work without AWS credentials
