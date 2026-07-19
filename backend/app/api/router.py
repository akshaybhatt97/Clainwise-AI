from fastapi import APIRouter

from app.api import dev_routes
from app.api.routes import analytics, claims, policy_documents, workflow
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(claims.router, prefix="/claims", tags=["claims"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["analytics"])
api_router.include_router(
    policy_documents.router,
    prefix="/policy-documents",
    tags=["policy-documents"],
)
api_router.include_router(workflow.router, prefix="/workflow", tags=["workflow"])
if settings.dev_endpoints_enabled:
    api_router.include_router(dev_routes.router, prefix="/dev", tags=["dev"])
