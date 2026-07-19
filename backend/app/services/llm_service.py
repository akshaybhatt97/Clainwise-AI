from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Optional

from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings
from app.models.enums import JudgeVerdict, RecommendationType
from app.schemas.workflow import (
    AdjudicationDecisionPayload,
    JudgeEvaluationPayload,
    PolicyEvidenceSnippet,
    RuleResult,
)


class LLMAdjudicationOutput(BaseModel):
    recommendation: RecommendationType
    approved_amount: Decimal = Field(ge=0)
    denied_amount: Decimal = Field(ge=0)
    confidence: float = Field(ge=0, le=1)
    reason_code: str
    explanation: str
    evidence_used: list[str] = Field(default_factory=list)
    human_review_required: bool = False


class LLMJudgeOutput(BaseModel):
    verdict: JudgeVerdict
    score: float = Field(ge=0, le=1)
    hallucination_detected: bool = False
    policy_evidence_used_correctly: bool = True
    issues: list[str] = Field(default_factory=list)
    requires_human_review: bool = False


@dataclass
class LLMResult:
    enabled: bool
    used: bool
    invalid_output: bool
    content: Optional[BaseModel] = None
    error: Optional[str] = None


class LLMService:
    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        self.api_key = api_key if api_key is not None else settings.openai_api_key
        self.model = model if model is not None else settings.openai_model

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    def generate_adjudication_reasoning(
        self,
        *,
        claim: dict[str, Any],
        member_eligibility_result: list[dict[str, Any]],
        provider_result: list[dict[str, Any]],
        policy_evidence: list[PolicyEvidenceSnippet | dict[str, Any]],
        rule_results: list[RuleResult | dict[str, Any]],
        deterministic_decision: AdjudicationDecisionPayload,
    ) -> LLMResult:
        if not self.enabled:
            return LLMResult(enabled=False, used=False, invalid_output=False)

        system_prompt = (
            "You are assisting an insurance claim adjudication demo system. "
            "You may propose structured adjudication reasoning, but you do not make a final binding decision. "
            "Return valid JSON only."
        )
        user_prompt = {
            "claim": claim,
            "member_eligibility_result": member_eligibility_result,
            "provider_result": provider_result,
            "policy_evidence": [self._serialize_payload(snippet) for snippet in policy_evidence],
            "rule_results": [self._serialize_payload(result) for result in rule_results],
            "deterministic_decision": self._serialize_payload(deterministic_decision),
            "task": (
                "Generate a structured adjudication explanation. "
                "Recommendation fields must stay logically consistent with the supplied evidence and rules."
            ),
        }
        return self._parse_with_openai(
            response_model=LLMAdjudicationOutput,
            system_prompt=system_prompt,
            user_payload=user_prompt,
        )

    def generate_judge_reasoning(
        self,
        *,
        adjudication_decision: AdjudicationDecisionPayload,
        policy_evidence: list[PolicyEvidenceSnippet | dict[str, Any]],
        rule_results: list[RuleResult | dict[str, Any]],
        deterministic_judge: JudgeEvaluationPayload,
    ) -> LLMResult:
        if not self.enabled:
            return LLMResult(enabled=False, used=False, invalid_output=False)

        system_prompt = (
            "You are validating an AI-generated insurance claim recommendation for a demo system. "
            "You may critique the reasoning but you do not make a final binding decision. "
            "Return valid JSON only."
        )
        user_prompt = {
            "adjudication_decision": self._serialize_payload(adjudication_decision),
            "evidence": [self._serialize_payload(snippet) for snippet in policy_evidence],
            "rule_results": [self._serialize_payload(result) for result in rule_results],
            "deterministic_judge": self._serialize_payload(deterministic_judge),
            "task": "Assess whether the adjudication reasoning is well supported and return structured judge reasoning.",
        }
        return self._parse_with_openai(
            response_model=LLMJudgeOutput,
            system_prompt=system_prompt,
            user_payload=user_prompt,
        )

    def _parse_with_openai(
        self,
        *,
        response_model: type[BaseModel],
        system_prompt: str,
        user_payload: dict[str, Any],
    ) -> LLMResult:
        try:
            from openai import OpenAI
        except ImportError as exc:
            return LLMResult(
                enabled=True,
                used=False,
                invalid_output=True,
                error=f"OpenAI package not installed: {exc}",
            )

        try:
            client = OpenAI(api_key=self.api_key)
            completion = client.beta.chat.completions.parse(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": str(user_payload)},
                ],
                response_format=response_model,
            )
            parsed = completion.choices[0].message.parsed
            if parsed is None:
                return LLMResult(
                    enabled=True,
                    used=True,
                    invalid_output=True,
                    error="No parsed response was returned by the LLM.",
                )
            return LLMResult(enabled=True, used=True, invalid_output=False, content=parsed)
        except ValidationError as exc:
            return LLMResult(
                enabled=True,
                used=True,
                invalid_output=True,
                error=f"Validation failed for structured LLM output: {exc}",
            )
        except Exception as exc:  # pragma: no cover
            return LLMResult(
                enabled=True,
                used=True,
                invalid_output=True,
                error=f"LLM call failed: {exc}",
            )

    def _serialize_payload(self, value: Any) -> Any:
        if hasattr(value, "model_dump"):
            return value.model_dump(mode="json")
        if isinstance(value, dict):
            return {key: self._serialize_payload(item) for key, item in value.items()}
        if isinstance(value, list):
            return [self._serialize_payload(item) for item in value]
        if isinstance(value, tuple):
            return [self._serialize_payload(item) for item in value]
        return value
