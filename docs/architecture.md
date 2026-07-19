# ClaimWise AI Architecture Notes

This bootstrap intentionally uses deterministic placeholder agents rather than live LLM calls.

Initial building blocks:

- `frontend/` for the reviewer dashboard and API client
- `backend/` for FastAPI routes, services, and placeholder workflow agents
- `docker-compose.yml` for app + database local orchestration

Planned later upgrades:

- replace local document search placeholder with Chroma or Qdrant
- replace deterministic agent steps with LangGraph orchestration
- add authentication, audit logging, and reviewer assignment flows
