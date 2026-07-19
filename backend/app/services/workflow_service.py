from app.db import SessionLocal
from app.schemas.workflow import WorkflowRequest, WorkflowResponse
from app.services.langgraph_adjudication_service import run_claim_adjudication_workflow


def run_claim_adjudication(claim_id: str) -> WorkflowResponse:
    with SessionLocal() as db:
        return run_claim_adjudication_workflow(db, claim_id)


class WorkflowService:
    def run(self, payload: WorkflowRequest) -> WorkflowResponse:
        return run_claim_adjudication(payload.claim_id)
