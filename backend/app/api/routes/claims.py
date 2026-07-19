from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.db import get_db
from app.models.agent_decision import AgentDecision
from app.models.audit_log import AuditLog
from app.models.claim import Claim
from app.models.enums import ClaimStatus
from app.models.human_review import HumanReview
from app.models.judge_evaluation import JudgeEvaluation
from app.models.member import Member
from app.models.provider import Provider
from app.schemas.agent_decision import AgentDecisionResponse
from app.schemas.audit_log import AuditLogResponse
from app.schemas.claim import ClaimCreate, ClaimDetailResponse, ClaimListItem, ClaimResponse
from app.schemas.human_review import HumanReviewResponse, HumanReviewSubmit
from app.schemas.judge_evaluation import JudgeEvaluationResponse
from app.schemas.langgraph_run import (
    HumanReviewResumePayload,
    LangGraphRunDetailResponse,
    LangGraphRunStartResponse,
    LangGraphRunStateResponse,
    LangGraphRunSummary,
)
from app.schemas.member import MemberResponse
from app.schemas.provider import ProviderResponse
from app.schemas.retrieval_trace import EvidenceRetrievalTraceResponse
from app.schemas.workflow import WorkflowResponse
from app.services.langgraph_adjudication_service import (
    get_langgraph_run_debug_state,
    get_langgraph_run_detail,
    get_langgraph_run_responsibility_boundary,
    get_langgraph_run_retrieval_trace,
    list_langgraph_runs,
    resume_claim_adjudication_run,
    resume_claim_adjudication_workflow,
    run_claim_adjudication_workflow,
    start_claim_adjudication_run,
)

router = APIRouter()


def _get_claim_or_404(db: Session, claim_id: str) -> Claim:
    claim = (
        db.query(Claim)
        .options(
            joinedload(Claim.member),
            joinedload(Claim.provider),
            selectinload(Claim.agent_decisions),
            selectinload(Claim.judge_evaluations),
            selectinload(Claim.human_reviews),
            selectinload(Claim.audit_logs),
        )
        .filter(Claim.claim_id == claim_id)
        .first()
    )
    if claim is None:
        raise HTTPException(status_code=404, detail=f"Claim {claim_id} was not found.")
    return claim


def _latest_by_created_at(items: list):
    if not items:
        return None
    return max(items, key=lambda item: item.created_at)


@router.get("", response_model=list[ClaimListItem])
def list_claims(db: Session = Depends(get_db)) -> list[ClaimListItem]:
    claims = (
        db.query(Claim)
        .options(
            selectinload(Claim.agent_decisions),
            selectinload(Claim.judge_evaluations),
        )
        .order_by(Claim.created_at.desc())
        .all()
    )

    response: list[ClaimListItem] = []
    for claim in claims:
        latest_decision = _latest_by_created_at(claim.agent_decisions)
        latest_judge = _latest_by_created_at(claim.judge_evaluations)
        response.append(
            ClaimListItem(
                claim_id=claim.claim_id,
                member_id=claim.member_id,
                provider_id=claim.provider_id,
                billed_amount=claim.billed_amount,
                status=claim.status,
                date_of_service=claim.date_of_service,
                latest_ai_recommendation=latest_decision.recommendation if latest_decision else None,
                latest_judge_score=latest_judge.score if latest_judge else None,
                requires_human_review=(
                    latest_judge.requires_human_review if latest_judge else None
                ),
            )
        )
    return response


@router.get("/{claim_id}", response_model=ClaimDetailResponse)
def get_claim_detail(claim_id: str, db: Session = Depends(get_db)) -> ClaimDetailResponse:
    claim = _get_claim_or_404(db, claim_id)
    latest_decision = _latest_by_created_at(claim.agent_decisions)
    latest_judge = _latest_by_created_at(claim.judge_evaluations)
    latest_human_review = _latest_by_created_at(claim.human_reviews)
    audit_logs = sorted(claim.audit_logs, key=lambda item: item.created_at, reverse=True)

    return ClaimDetailResponse(
        claim=ClaimResponse.model_validate(claim),
        member=MemberResponse.model_validate(claim.member) if claim.member else None,
        provider=ProviderResponse.model_validate(claim.provider) if claim.provider else None,
        latest_agent_decision=(
            AgentDecisionResponse.model_validate(latest_decision) if latest_decision else None
        ),
        latest_judge_evaluation=(
            JudgeEvaluationResponse.model_validate(latest_judge) if latest_judge else None
        ),
        human_review=(
            HumanReviewResponse.model_validate(latest_human_review)
            if latest_human_review
            else None
        ),
        audit_logs=[AuditLogResponse.model_validate(log) for log in audit_logs],
    )


@router.post("", response_model=ClaimResponse, status_code=status.HTTP_201_CREATED)
def create_claim(payload: ClaimCreate, db: Session = Depends(get_db)) -> ClaimResponse:
    existing_claim = db.query(Claim).filter(Claim.claim_id == payload.claim_id).first()
    if existing_claim is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Claim {payload.claim_id} already exists.",
        )

    member = db.query(Member).filter(Member.member_id == payload.member_id).first()
    if member is None:
        raise HTTPException(status_code=400, detail=f"Member {payload.member_id} was not found.")

    provider = db.query(Provider).filter(Provider.provider_id == payload.provider_id).first()
    if provider is None:
        raise HTTPException(
            status_code=400,
            detail=f"Provider {payload.provider_id} was not found.",
        )

    claim = Claim(**payload.model_dump())
    try:
        db.add(claim)
        db.commit()
        db.refresh(claim)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to create claim.") from exc

    return ClaimResponse.model_validate(claim)


@router.post("/{claim_id}/run-adjudication", response_model=LangGraphRunStartResponse)
def run_claim_workflow(claim_id: str, db: Session = Depends(get_db)) -> LangGraphRunStartResponse:
    return LangGraphRunStartResponse.model_validate(start_claim_adjudication_run(db, claim_id))


@router.post(
    "/{claim_id}/runs/{run_id}/resume-human-review",
    response_model=LangGraphRunStartResponse,
)
def resume_human_review_run(
    claim_id: str,
    run_id: str,
    payload: HumanReviewResumePayload,
    db: Session = Depends(get_db),
) -> LangGraphRunStartResponse:
    return LangGraphRunStartResponse.model_validate(
        resume_claim_adjudication_run(db, claim_id, run_id, payload.model_dump(mode="json"))
    )


@router.get("/{claim_id}/runs", response_model=list[LangGraphRunSummary])
def get_claim_runs(claim_id: str, db: Session = Depends(get_db)) -> list[LangGraphRunSummary]:
    return [LangGraphRunSummary.model_validate(item) for item in list_langgraph_runs(db, claim_id)]


@router.get("/{claim_id}/runs/{run_id}", response_model=LangGraphRunDetailResponse)
def get_claim_run_detail(
    claim_id: str,
    run_id: str,
    db: Session = Depends(get_db),
) -> LangGraphRunDetailResponse:
    return LangGraphRunDetailResponse.model_validate(get_langgraph_run_detail(db, claim_id, run_id))


@router.get("/{claim_id}/runs/{run_id}/state", response_model=LangGraphRunStateResponse)
def get_claim_run_state(
    claim_id: str,
    run_id: str,
    db: Session = Depends(get_db),
) -> LangGraphRunStateResponse:
    return LangGraphRunStateResponse.model_validate(
        get_langgraph_run_debug_state(db, claim_id, run_id)
    )


@router.get(
    "/{claim_id}/runs/{run_id}/retrieval-trace",
    response_model=EvidenceRetrievalTraceResponse,
)
def get_claim_run_retrieval_trace_endpoint(
    claim_id: str,
    run_id: str,
    db: Session = Depends(get_db),
) -> EvidenceRetrievalTraceResponse:
    return EvidenceRetrievalTraceResponse.model_validate(
        get_langgraph_run_retrieval_trace(db, claim_id, run_id)
    )


@router.get("/{claim_id}/runs/{run_id}/responsibility-boundary")
def get_claim_run_responsibility_boundary_endpoint(
    claim_id: str,
    run_id: str,
    db: Session = Depends(get_db),
) -> dict:
    return get_langgraph_run_responsibility_boundary(db, claim_id, run_id)


@router.post("/{claim_id}/human-review", response_model=HumanReviewResponse)
def submit_human_review(
    claim_id: str,
    payload: HumanReviewSubmit,
    db: Session = Depends(get_db),
) -> HumanReviewResponse:
    try:
        review = resume_claim_adjudication_workflow(db, claim_id, payload.model_dump(mode="json"))
        db.refresh(review)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Unable to submit human review.") from exc

    return HumanReviewResponse.model_validate(review)


@router.get("/{claim_id}/audit", response_model=list[AuditLogResponse])
def get_claim_audit_logs(
    claim_id: str,
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    _get_claim_or_404(db, claim_id)
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.claim_id == claim_id)
        .order_by(AuditLog.created_at.desc())
        .all()
    )
    return [AuditLogResponse.model_validate(log) for log in logs]
