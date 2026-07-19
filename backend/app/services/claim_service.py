from datetime import date, datetime, timezone
from decimal import Decimal

from app.models.claim import Claim
from app.models.enums import ClaimStatus
from app.schemas.claim import ClaimCreate, ClaimSummary


class ClaimService:
    def __init__(self) -> None:
        now = datetime.now(timezone.utc)
        self._claims: list[Claim] = [
            Claim(
                id=1,
                claim_id="CLM-1001",
                member_id="MBR-1001",
                provider_id="PRV-4455",
                procedure_code="99213",
                diagnosis_code="J20.9",
                billed_amount=Decimal("1450.00"),
                date_of_service=date.today(),
                place_of_service="Outpatient Clinic",
                prior_auth_required=False,
                status=ClaimStatus.PENDING,
                created_at=now,
                updated_at=now,
            )
        ]

    def list_claims(self) -> list[ClaimSummary]:
        return [self._to_summary(claim) for claim in self._claims]

    def create_claim(self, payload: ClaimCreate) -> ClaimSummary:
        now = datetime.now(timezone.utc)
        claim = Claim(
            id=len(self._claims) + 1,
            claim_id=payload.claim_id,
            member_id=payload.member_id,
            provider_id=payload.provider_id,
            procedure_code=payload.procedure_code,
            diagnosis_code=payload.diagnosis_code,
            billed_amount=payload.billed_amount,
            date_of_service=payload.date_of_service,
            place_of_service=payload.place_of_service,
            prior_auth_required=payload.prior_auth_required,
            status=payload.status,
            created_at=now,
            updated_at=now,
        )
        self._claims.append(claim)
        return self._to_summary(claim)

    @staticmethod
    def _to_summary(claim: Claim) -> ClaimSummary:
        return ClaimSummary.model_validate(claim)
