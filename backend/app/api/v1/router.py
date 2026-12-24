from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai,
    assets,
    auth,
    cases,
    health,
    plans,
    projects,
    recorder,
    system,
    testing,
    webhooks,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(projects.router, tags=["projects"])
api_router.include_router(assets.router, tags=["assets"])
api_router.include_router(cases.router, tags=["testing"])
api_router.include_router(plans.router, tags=["testing"])
api_router.include_router(recorder.router, tags=["recording"])
api_router.include_router(testing.router, tags=["testing"])
api_router.include_router(ai.router, tags=["ai"])
api_router.include_router(system.router, tags=["system"])
api_router.include_router(webhooks.router, prefix="/webhooks", tags=["webhooks"])
