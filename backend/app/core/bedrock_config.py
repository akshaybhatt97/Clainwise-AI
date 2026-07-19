from __future__ import annotations

from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class BedrockSettings(BaseSettings):
    aws_region: Optional[str] = None
    aws_access_key_id: Optional[str] = None
    aws_secret_access_key: Optional[str] = None
    aws_profile: Optional[str] = None

    bedrock_knowledge_base_id: Optional[str] = None
    bedrock_retrieval_top_k: int = 8
    bedrock_generation_model_id: Optional[str] = None
    bedrock_embedding_model_id: Optional[str] = None
    bedrock_guardrail_id: Optional[str] = None
    bedrock_guardrail_version: Optional[str] = None

    enable_bedrock_retrieval: bool = False
    enable_bedrock_explanations: bool = False
    enable_bedrock_judge_summary: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def has_explicit_local_credentials(self) -> bool:
        return bool(
            self.aws_profile
            or (self.aws_access_key_id and self.aws_secret_access_key)
        )

    @property
    def retrieval_enabled(self) -> bool:
        return bool(self.enable_bedrock_retrieval and self.bedrock_knowledge_base_id)

    @property
    def explanation_enabled(self) -> bool:
        return bool(
            self.enable_bedrock_explanations and self.bedrock_generation_model_id
        )

    @property
    def judge_summary_enabled(self) -> bool:
        return bool(
            self.enable_bedrock_judge_summary and self.bedrock_generation_model_id
        )

    @property
    def guardrail_config(self) -> Optional[dict[str, str]]:
        if not self.bedrock_guardrail_id or not self.bedrock_guardrail_version:
            return None
        return {
            "guardrailIdentifier": self.bedrock_guardrail_id,
            "guardrailVersion": self.bedrock_guardrail_version,
        }


bedrock_settings = BedrockSettings()
