from __future__ import annotations

from typing import Any, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ClaimWise AI"
    app_env: str = "dev"
    enable_dev_endpoints: bool = False
    api_prefix: str = "/api/v1"
    database_url: Optional[str] = None
    langgraph_checkpointer: str = "sqlite"
    langgraph_sqlite_path: str = "./.langgraph/claimwise_workflow_checkpoints.sqlite"
    host: str = "0.0.0.0"
    port: int = 8000
    uvicorn_reload: bool = True
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4.1-mini"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: Any) -> Any:
        if value is None or value == "":
            return [
                "http://localhost:5173",
                "http://127.0.0.1:5173",
            ]
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                return value
            return [item.strip() for item in stripped.split(",") if item.strip()]
        return value

    @property
    def resolved_database_url(self) -> str:
        return self.database_url or "sqlite:///./claimwise.db"

    @property
    def dev_endpoints_enabled(self) -> bool:
        return self.app_env.lower() == "dev" or self.enable_dev_endpoints


settings = Settings()
