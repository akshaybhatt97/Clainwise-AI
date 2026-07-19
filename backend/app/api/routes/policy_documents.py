from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.models.policy_document import PolicyDocument
from app.schemas.policy_document import PolicyDocumentResponse

router = APIRouter()


@router.get("", response_model=list[PolicyDocumentResponse])
def list_policy_documents(db: Session = Depends(get_db)) -> list[PolicyDocumentResponse]:
    documents = (
        db.query(PolicyDocument)
        .order_by(PolicyDocument.document_type.asc(), PolicyDocument.title.asc())
        .all()
    )
    return [PolicyDocumentResponse.model_validate(document) for document in documents]
