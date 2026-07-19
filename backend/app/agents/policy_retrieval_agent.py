from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.agents.state import ClaimAdjudicationState
from app.models.policy_document import PolicyDocument
from app.schemas.provider import ProviderResponse
from app.schemas.workflow import PolicyEvidenceSnippet, WorkflowNodeResult
from app.services.policy_rag_service import PolicyRAGService


class PolicyRetrievalAgent:
    def __init__(self) -> None:
        self.rag_service = PolicyRAGService()

    def run(self, state: ClaimAdjudicationState, db: Session) -> WorkflowNodeResult:
        rag_evidence = self.rag_service.query_policy_evidence(
            procedure_code=state.claim.procedure_code,
            diagnosis_code=state.claim.diagnosis_code,
            place_of_service=state.claim.place_of_service,
            prior_auth_required=state.claim.prior_auth_required,
            provider=self._serialize_provider(state.provider),
            top_k=5,
        )
        if rag_evidence:
            state.retrieved_policy_evidence = rag_evidence
            search_terms = self.rag_service.build_query_terms(
                procedure_code=state.claim.procedure_code,
                diagnosis_code=state.claim.diagnosis_code,
                place_of_service=state.claim.place_of_service,
                prior_auth_required=state.claim.prior_auth_required,
                provider=self._serialize_provider(state.provider),
            )
            return WorkflowNodeResult(
                name="Policy Retrieval Agent",
                status="completed",
                summary=f"Retrieved {len(rag_evidence)} ChromaDB policy evidence snippet(s) for this claim.",
                details={
                    "evidence_count": len(rag_evidence),
                    "matched_documents": [item.document_title for item in rag_evidence],
                    "search_terms": search_terms,
                    "retrieval_mode": "chromadb",
                    "index_available": self.rag_service.index_exists(),
                },
            )

        documents = db.query(PolicyDocument).order_by(PolicyDocument.document_type, PolicyDocument.title).all()
        search_terms = {
            state.claim.procedure_code.lower(),
            state.claim.diagnosis_code.lower(),
            state.claim.place_of_service.lower(),
        }
        if state.claim.prior_auth_required:
            search_terms.update({"prior authorization", "prior auth", "elective"})
        if state.provider is not None:
            search_terms.add(state.provider.network_status.value.replace("_", " ").lower())

        evidence: list[PolicyEvidenceSnippet] = []
        for document in documents:
            haystack = f"{document.title} {document.document_type} {document.content}".lower()
            matched_terms = [term for term in search_terms if term and term in haystack]
            if not matched_terms:
                continue

            snippet = self._build_snippet(document.content, matched_terms[0])
            evidence.append(
                PolicyEvidenceSnippet(
                    document_title=document.title,
                    document_type=document.document_type,
                    version=document.version,
                    section="General",
                    source_file=f"database::{document.title}",
                    matched_on=matched_terms,
                    snippet=snippet,
                    relevance_score=min(1.0, 0.35 + 0.15 * len(matched_terms)),
                )
            )

        state.retrieved_policy_evidence = evidence
        return WorkflowNodeResult(
            name="Policy Retrieval Agent",
            status="completed",
            summary=(
                f"Retrieved {len(evidence)} policy evidence snippet(s) for deterministic review."
                if evidence
                else "No deterministic policy matches were found for this claim."
            ),
            details={
                "evidence_count": len(evidence),
                "matched_documents": [item.document_title for item in evidence],
                "search_terms": sorted(search_terms),
                "retrieval_mode": "keyword_fallback",
                "index_available": self.rag_service.index_exists(),
            },
        )

    @staticmethod
    def _build_snippet(content: str, term: str) -> str:
        content_lower = content.lower()
        index = content_lower.find(term)
        if index == -1:
            return content[:180]
        start = max(0, index - 60)
        end = min(len(content), index + 120)
        return content[start:end].strip()

    @staticmethod
    def _serialize_provider(provider: Optional[object]) -> Optional[ProviderResponse]:
        if provider is None:
            return None
        return ProviderResponse.model_validate(provider)
