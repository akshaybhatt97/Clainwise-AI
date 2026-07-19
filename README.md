# ClaimWise AI: Traceable Insurance Adjudication Agent with LangGraph, Bedrock, and AgentCore

ClaimWise AI is a traceable, human-in-the-loop insurance claim adjudication agent designed for rule-heavy, evidence-driven US payer workflows.

## Problem

US insurance claim adjudication is rule-heavy, evidence-driven, and requires transparent human oversight.

## Architecture

ClaimWise AI uses:

- LangGraph for stateful agent workflow
- Amazon Bedrock Knowledge Base for policy evidence retrieval
- deterministic evidence scoring over Bedrock retrieval results
- deterministic claim rule checks
- deterministic readiness scoring
- deterministic judge validation
- Bedrock Runtime for reviewer explanation only
- AgentCore Runtime for deployment
- AgentCore observability and evaluations for operations
- React UI for graph visualization and human review

## Decision Boundary

Important:

- LLM does not approve or deny claims.
- LLM does not calculate scores.
- LLM does not choose relevant documents.
- Bedrock KB retrieves candidate evidence.
- Evidence scoring service ranks evidence.
- Rules and scoring route to human review.
- Human reviewer makes final decision.

## Architecture Diagram

```mermaid
flowchart LR
    A["React UI"]
    B["API / AgentCore Runtime"]
    C["LangGraph Agent"]
    D["Bedrock KB Retrieve"]
    E["Evidence Scoring"]
    F["Rule Checks"]
    G["Adjudication Draft"]
    H["Readiness Score"]
    I["Judge"]
    J["Policy Guardrail"]
    K["Human Review"]
    L["Audit Trace"]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> F
    F --> G
    G --> H
    H --> I
    I --> J
    J --> K
    K --> L
```

## Resume Bullet

Built a traceable insurance claim adjudication agent using LangGraph, Amazon Bedrock Knowledge Bases, deterministic evidence scoring, Bedrock Runtime explanations, and AgentCore deployment patterns to support human-in-the-loop claim recommendations with full auditability.

## Project Scope

This project includes:

- `frontend/` with React, TypeScript, Vite, and Tailwind CSS
- `backend/` with FastAPI, LangGraph orchestration, deterministic scoring and routing, Bedrock retrieval integration, and AgentCore-compatible runtime entrypoints
- `docs/` with architecture, deployment, and evaluation notes
- `docker-compose.yml` with frontend, backend, and PostgreSQL services
- `AGENTS.md` with project conventions and next steps

The app is designed to run locally without Bedrock configuration and to remain demo-safe while still reflecting a realistic adjudication control plane.

## Project Structure

```text
frontend/
backend/
docs/
docker-compose.yml
README.md
AGENTS.md
```

## Backend Bootstrap

Key backend folders:

```text
backend/app/main.py
backend/app/api/
backend/app/core/
backend/app/models/
backend/app/schemas/
backend/app/services/
backend/app/agents/
backend/app/db/
backend/scripts/
```

Included endpoints:

- `GET /health`
- `GET /api/v1/claims/`
- `POST /api/v1/claims/`
- `POST /api/v1/workflow/run`

## Frontend Bootstrap

Key frontend folders:

```text
frontend/src/api/
frontend/src/pages/
frontend/src/components/
frontend/src/components/layout/
frontend/src/styles/
```

Included UI:

- dashboard shell
- claim queue table
- placeholder agent workflow panel
- policy evidence panels backed by backend retrieval

## Agentic LangGraph Architecture

ClaimWise AI uses a LangGraph `StateGraph` where each node reads and writes to shared graph state. Conditional edges route the claim based on rule outcomes, readiness score, and judge evaluation. Human review uses graph interrupts so the workflow can pause and resume with the same `run_id` and `thread_id`.

```mermaid
flowchart TD
    A[START] --> B[Claim Intake Node]
    B --> C{Can Continue?}
    C -- No --> H[Adjudication Node]
    C -- Yes --> D[Eligibility Node]
    D --> E[Provider Network Node]
    E --> F[Policy Retrieval Node]
    F --> G[Rule Check Node]
    G --> H[Adjudication Node]
    H --> I[Readiness Scoring Node]
    I --> J[Judge Node]
    J --> K[Human Review Router]
    K --> L{Human Review Required?}
    L -- Yes --> M[LangGraph Interrupt: Human Review]
    M --> N[Audit Logger]
    L -- No --> N
    N --> O[END]
```

```mermaid
flowchart TD
    S["ClaimAdjudicationGraphState"]
    S --> A["claim"]
    S --> B["member"]
    S --> C["provider"]
    S --> D["policy_evidence"]
    S --> E["rule_results"]
    S --> F["adjudication_decision"]
    S --> G["readiness_score"]
    S --> H["judge_evaluation"]
    S --> I["routing_decision"]
    S --> J["human_review"]
    S --> K["workflow_trace"]
    S --> L["audit_events"]
```

## Run Locally Without Docker

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python scripts/seed.py
python scripts/ingest_policy_docs.py
uvicorn app.main:app --reload
```

Backend will start on [http://localhost:8000](http://localhost:8000).

Optional Bedrock and LLM mode:

- set Bedrock environment variables in `backend/.env`
- optionally set `OPENAI_API_KEY` for local OpenAI-backed explanation fallback experiments
- if no Bedrock or OpenAI credentials are present, ClaimWise AI stays in deterministic demo mode

Optional LangGraph persistence mode:

- set `LANGGRAPH_CHECKPOINTER=memory` for in-memory checkpointing
- set `LANGGRAPH_CHECKPOINTER=sqlite` for local SQLite checkpointing
- set `LANGGRAPH_CHECKPOINTER=postgres` and `DATABASE_URL` for Postgres-backed checkpointing if the package is installed
- optionally set `LANGGRAPH_SQLITE_PATH` to override the local SQLite checkpoint file path

### LangGraph Setup Flow

To run the LangGraph workflow locally:

1. Install backend dependencies, including LangGraph packages when the backend runtime is on Python `3.10+`.
2. Seed the demo data:

```bash
python scripts/seed.py
```

3. Start the backend:

```bash
uvicorn app.main:app --reload
```

4. Start a claim adjudication run from the frontend or API:

```bash
POST /api/v1/claims/{claim_id}/run-adjudication
```

5. If the workflow pauses for human review, resume the same run:

```bash
POST /api/v1/claims/{claim_id}/runs/{run_id}/resume-human-review
```

This keeps the same `thread_id`, reloads the saved graph state from the checkpointer, and completes the interrupted run with reviewer input.

### AgentCore Local Validation

The repo includes an AgentCore-compatible runtime adapter at:

```text
backend/agentcore_app.py
```

Local validation helpers:

```bash
cd backend
python scripts/test_agentcore_local.py
python scripts/run_local_evals.py
```

### LangGraph Runtime Note

The backend now includes a LangGraph-based adjudication runner.

- current LangGraph packages on PyPI require Python `3.10+`
- the existing ClaimWise backend virtualenv in this workspace is Python `3.9`
- because of that, the repo includes Python-version-gated LangGraph dependencies and a safe sequential fallback path until the backend runtime is upgraded
- after moving the backend to Python `3.10+`, reinstall `backend/requirements.txt` to enable the full LangGraph runner and SQLite or Postgres checkpointing

### LangGraph Checkpointers

LangGraph uses checkpointers to persist graph state between human-review interrupts.

- local development defaults to SQLite-backed checkpointing for an easy demo setup
- if SQLite saver is unavailable, the app falls back to `MemorySaver`
- interrupt and resume flows rely on a stable LangGraph `thread_id`
- ClaimWise uses `thread_id = claim:{claim_id}:run:{run_id}` for each workflow run
- all graph invocations pass:

```json
{
  "configurable": {
    "thread_id": "claim:{claim_id}:run:{run_id}"
  }
}
```

### Seed Demo Data

The seed script creates demo-safe insurance-like fake data only. It does not use real PHI, PII, or medical records.

It inserts:

- 5 members
- 5 providers
- 9 claims
- 4 policy documents
- 1 fee schedule document
- 1 prior authorization rule document

It also includes these claim scenarios:

- clean claim that should be approved
- inactive member claim
- billed amount above allowable amount
- prior authorization required claim
- duplicate-like claim
- out-of-network provider claim
- missing diagnosis code claim
- manual review claim

Run it manually any time from `backend/`:

```bash
python scripts/seed.py
```

The script resets existing demo members, providers, claims, and policy documents before reseeding.

### Ingest Local Policy Documents Into ChromaDB

Policy retrieval can run against local markdown and text files in `docs/policies/`.

Run the ingestion step from `backend/` after installing dependencies:

```bash
python scripts/ingest_policy_docs.py
```

What this does:

- reads policy and fee schedule documents from `docs/policies/`
- chunks them into short passages
- stores hashed local embeddings in a persistent ChromaDB collection at `backend/.chroma`
- preserves metadata such as title, document type, version, section, and source file

Fallback behavior:

- if the ChromaDB collection is missing or empty, ClaimWise AI automatically falls back to deterministic keyword search against the seeded policy documents in the database

### Bedrock Retrieval and Explanation Model

ClaimWise AI separates retrieval, scoring, reasoning, and final authority:

- Bedrock Knowledge Base retrieves candidate policy evidence
- deterministic evidence scoring decides what evidence is strong enough to use
- deterministic rules, readiness scoring, and judge scoring control routing
- Bedrock Runtime may generate reviewer-facing explanation text only
- final binding adjudication remains human-controlled

### Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Frontend will start on [http://localhost:5173](http://localhost:5173).

### PostgreSQL

You can run PostgreSQL separately or use Docker Compose for the full stack. If `DATABASE_URL` is not set, the backend falls back to local SQLite for easy development and seeding.

## AWS Dev Deployment

ClaimWise AI keeps local demo mode intact while supporting AWS development deployment through environment variables only.

### Backend Environment

All backend runtime configuration should come from `backend/.env` locally or deployment environment variables in AWS:

- `APP_ENV`
- `ENABLE_DEV_ENDPOINTS`
- `CORS_ORIGINS`
- `DATABASE_URL`
- `LANGGRAPH_CHECKPOINTER`
- `LANGGRAPH_SQLITE_PATH`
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

Use:

```bash
cd backend
cp .env.example .env
```

### Frontend Environment

For local or AWS-connected frontend deployments:

```bash
cd frontend
cp .env.example .env
```

Set:

```bash
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

or point it to your AWS dev backend URL.

### Backend Container

The backend already includes a Dockerfile at:

```text
backend/Dockerfile
```

Build locally:

```bash
cd backend
docker build -t claimwise-backend-dev .
docker run --env-file .env -p 8000:8000 claimwise-backend-dev
```

### Safe Health and Verification Endpoints

Safe runtime health:

- `GET /health`

Dev-only verification endpoints when `APP_ENV=dev` or `ENABLE_DEV_ENDPOINTS=true`:

- `GET /api/v1/dev/aws-status`
- `POST /api/v1/dev/test-bedrock-retrieval`
- `POST /api/v1/dev/test-evidence-scoring`
- `POST /api/v1/dev/test-bedrock-explanation`

These endpoints do not expose raw secrets or credentials.

### AgentCore Path

AgentCore runtime entrypoint:

```text
backend/agentcore_app.py
```

Related deployment docs:

- [agentcore/README.md](agentcore/README.md)
- [docs/AGENTCORE_RUNTIME_DEPLOYMENT.md](docs/AGENTCORE_RUNTIME_DEPLOYMENT.md)
- [docs/AWS_DEV_DEPLOYMENT.md](docs/AWS_DEV_DEPLOYMENT.md)

## Run With Docker Compose

```bash
docker compose up --build
```

Services:

- frontend: [http://localhost:5173](http://localhost:5173)
- backend: [http://localhost:8000](http://localhost:8000)
- postgres: `localhost:5432`

## Portfolio Disclaimer

Mock-data portfolio project only. No real PHI/PII or real insurance claims.

## Not Implemented Yet

- real adjudication logic
- authentication and authorization
- database migrations and persistent claim storage
- human reviewer action workflows beyond placeholder responses
