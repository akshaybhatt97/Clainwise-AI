from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.bedrock_config import bedrock_settings
from app.core.config import settings
from app.db import init_db


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="ClaimWise AI backend bootstrap for insurance claim adjudication workflows.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    def startup_event() -> None:
        # This keeps the bootstrap demo self-starting while remaining compatible with later migrations.
        init_db()

    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/health", tags=["system"])
    def health_check() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "claimwise-backend",
            "app_env": settings.app_env,
            "bedrock_retrieval_enabled": bedrock_settings.retrieval_enabled,
            "bedrock_explanations_enabled": bedrock_settings.explanation_enabled,
        }

    return app


app = create_app()
