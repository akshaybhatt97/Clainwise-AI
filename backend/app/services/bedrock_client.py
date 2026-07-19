from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from app.core.bedrock_config import bedrock_settings


@dataclass
class BedrockOperationResult:
    enabled: bool
    used: bool
    success: bool
    payload: Optional[dict[str, Any]] = None
    error: Optional[str] = None


class BedrockClient:
    def __init__(self) -> None:
        self.settings = bedrock_settings
        self._session = None
        self._runtime_client = None
        self._agent_runtime_client = None

    @property
    def retrieval_enabled(self) -> bool:
        return self.settings.retrieval_enabled

    @property
    def explanation_enabled(self) -> bool:
        return self.settings.explanation_enabled

    @property
    def judge_summary_enabled(self) -> bool:
        return self.settings.judge_summary_enabled

    def get_runtime_client(self):
        if self._runtime_client is not None:
            return self._runtime_client

        session = self._get_session()
        if session is None:
            return None

        try:
            self._runtime_client = session.client(
                "bedrock-runtime",
                region_name=self.settings.aws_region,
            )
        except Exception:
            self._runtime_client = None
        return self._runtime_client

    def get_agent_runtime_client(self):
        if self._agent_runtime_client is not None:
            return self._agent_runtime_client

        session = self._get_session()
        if session is None:
            return None

        try:
            self._agent_runtime_client = session.client(
                "bedrock-agent-runtime",
                region_name=self.settings.aws_region,
            )
        except Exception:
            self._agent_runtime_client = None
        return self._agent_runtime_client

    def retrieve_from_knowledge_base(
        self,
        *,
        query_text: str,
        top_k: Optional[int] = None,
    ) -> BedrockOperationResult:
        if not self.retrieval_enabled:
            return BedrockOperationResult(
                enabled=False,
                used=False,
                success=False,
                error=(
                    "Bedrock retrieval is disabled or BEDROCK_KNOWLEDGE_BASE_ID is missing."
                ),
            )

        client = self.get_agent_runtime_client()
        if client is None:
            return BedrockOperationResult(
                enabled=True,
                used=False,
                success=False,
                error="Unable to create bedrock-agent-runtime client.",
            )

        try:
            response = client.retrieve(
                knowledgeBaseId=self.settings.bedrock_knowledge_base_id,
                retrievalQuery={"text": query_text},
                retrievalConfiguration={
                    "vectorSearchConfiguration": {
                        "numberOfResults": top_k
                        or self.settings.bedrock_retrieval_top_k
                    }
                },
            )
            return BedrockOperationResult(
                enabled=True,
                used=True,
                success=True,
                payload=response,
            )
        except Exception as exc:  # pragma: no cover
            return BedrockOperationResult(
                enabled=True,
                used=True,
                success=False,
                error=f"Bedrock knowledge base retrieval failed: {exc}",
            )

    def invoke_model(
        self,
        *,
        prompt: str,
        model_id: Optional[str] = None,
        system_prompt: Optional[str] = None,
        extra_body: Optional[dict[str, Any]] = None,
    ) -> BedrockOperationResult:
        resolved_model_id = model_id or self.settings.bedrock_generation_model_id
        if not resolved_model_id:
            return BedrockOperationResult(
                enabled=False,
                used=False,
                success=False,
                error="Bedrock generation model is not configured.",
            )

        client = self.get_runtime_client()
        if client is None:
            return BedrockOperationResult(
                enabled=True,
                used=False,
                success=False,
                error="Unable to create bedrock-runtime client.",
            )

        body: dict[str, Any] = {
            "inputText": prompt,
        }
        if system_prompt:
            body["system"] = system_prompt
        if extra_body:
            body.update(extra_body)

        try:
            request_args: dict[str, Any] = {
                "modelId": resolved_model_id,
                "body": _json_dumps(body),
                "contentType": "application/json",
                "accept": "application/json",
            }
            if self.settings.guardrail_config:
                request_args.update(self.settings.guardrail_config)

            response = client.invoke_model(**request_args)
            parsed_body = _read_response_body(response.get("body"))
            return BedrockOperationResult(
                enabled=True,
                used=True,
                success=True,
                payload={
                    "raw_response": response,
                    "parsed_body": parsed_body,
                },
            )
        except Exception as exc:  # pragma: no cover
            return BedrockOperationResult(
                enabled=True,
                used=True,
                success=False,
                error=f"Bedrock model invocation failed: {exc}",
            )

    def converse(
        self,
        *,
        system_prompt: str,
        user_message: str,
        model_id: Optional[str] = None,
        inference_config: Optional[dict[str, Any]] = None,
    ) -> BedrockOperationResult:
        resolved_model_id = model_id or self.settings.bedrock_generation_model_id
        if not resolved_model_id:
            return BedrockOperationResult(
                enabled=False,
                used=False,
                success=False,
                error="Bedrock generation model is not configured.",
            )

        client = self.get_runtime_client()
        if client is None:
            return BedrockOperationResult(
                enabled=True,
                used=False,
                success=False,
                error="Unable to create bedrock-runtime client.",
            )

        request_args: dict[str, Any] = {
            "modelId": resolved_model_id,
            "system": [{"text": system_prompt}],
            "messages": [
                {
                    "role": "user",
                    "content": [{"text": user_message}],
                }
            ],
        }
        if inference_config:
            request_args["inferenceConfig"] = inference_config
        if self.settings.guardrail_config:
            request_args["guardrailConfig"] = self.settings.guardrail_config

        try:
            response = client.converse(**request_args)
            return BedrockOperationResult(
                enabled=True,
                used=True,
                success=True,
                payload=response,
            )
        except Exception as exc:  # pragma: no cover
            return BedrockOperationResult(
                enabled=True,
                used=True,
                success=False,
                error=f"Bedrock converse call failed: {exc}",
            )

    def _get_session(self):
        if self._session is not None:
            return self._session

        try:
            import boto3
        except ImportError:
            return None

        session_kwargs: dict[str, Any] = {}
        if self.settings.aws_profile:
            session_kwargs["profile_name"] = self.settings.aws_profile
        if self.settings.aws_region:
            session_kwargs["region_name"] = self.settings.aws_region
        if (
            self.settings.aws_access_key_id
            and self.settings.aws_secret_access_key
        ):
            session_kwargs["aws_access_key_id"] = self.settings.aws_access_key_id
            session_kwargs["aws_secret_access_key"] = self.settings.aws_secret_access_key

        try:
            self._session = boto3.session.Session(**session_kwargs)
        except Exception:
            self._session = None
        return self._session


def _json_dumps(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload)


def _read_response_body(body: Any) -> Any:
    if body is None:
        return None
    try:
        raw = body.read()
    except Exception:
        raw = body

    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")

    try:
        import json

        return json.loads(raw)
    except Exception:
        return raw
