from fastapi import APIRouter

from app.schemas.workflow import WorkflowRequest, WorkflowResponse
from app.services.workflow_service import WorkflowService

router = APIRouter()
workflow_service = WorkflowService()


@router.post("/run", response_model=WorkflowResponse)
def run_workflow(payload: WorkflowRequest) -> WorkflowResponse:
    return workflow_service.run(payload)
