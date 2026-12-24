from fastapi import APIRouter

from app.api.deps import not_implemented

router = APIRouter()


@router.post("/plans/{plan_id}/run")
async def webhook_run_plan(plan_id: str):
    not_implemented("webhook run plan")
