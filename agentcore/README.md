# AgentCore Runtime Package

This folder contains ClaimWise AI deployment helpers for Amazon Bedrock AgentCore Runtime.

Included files:

- `runtime-config.example.json`
- this README

## Purpose

The AgentCore runtime entrypoint for this project is:

```text
backend/agentcore_app.py
```

That entrypoint wraps the existing LangGraph adjudication workflow and returns a safe runtime response for AgentCore execution.

## Before You Deploy

1. Keep ClaimWise AI in mock-data mode only.
2. Confirm `backend/agentcore_app.py` works locally.
3. Validate seeded claims and LangGraph workflow behavior.
4. Set Bedrock environment values in AgentCore configuration, not in source control.

## Example Runtime Config

Use `runtime-config.example.json` as a starting point. Replace placeholder values only inside your secure AgentCore or AWS deployment setup.

## Local Validation

From the repo root:

```bash
cd backend
python scripts/seed.py
python scripts/test_agentcore_local.py
```

## Notes

- Do not store real AWS secrets in this folder.
- Do not commit real Bedrock Knowledge Base IDs, model IDs, or account-specific settings.
- Use mock insurance data only.
