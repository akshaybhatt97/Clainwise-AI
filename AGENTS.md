# AGENTS.md

## Project Purpose

ClaimWise AI is an agentic human-in-the-loop US insurance claim adjudication assistant.

## Domain Rule

The AI must never make a final binding claim decision. It may only recommend one of the following outcomes:

- approve
- deny
- adjust
- request information
- manual review

A human reviewer always makes the final decision.

## Architecture

The project is organized as:

- React frontend
- FastAPI backend
- PostgreSQL database

The agentic workflow should be modeled around these nodes:

- Claim Intake Agent
- Eligibility Agent
- Policy Retrieval Agent
- Rule Check Agent
- Adjudication Agent
- LLM Judge Agent
- Human Review Router
- Audit Logger

## Coding Style

- Keep code simple and readable.
- Prefer typed Pydantic schemas.
- Keep agent outputs structured as JSON.
- Add comments only where helpful.
- Do not over-engineer.
- Make every feature demo-friendly.

## Security

- Never hardcode real API keys.
- Use environment variables.
- Use mock insurance data only.
- Do not use real PHI, PII, or medical records.

## MVP Priority

- Working demo first
- Agentic workflow visible in UI
- Human-in-the-loop review
- Audit trail
