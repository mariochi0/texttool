from fastapi import APIRouter

from app.api.deps import not_implemented

router = APIRouter()


@router.get("/projects/{project_id}/ai/config")
async def get_ai_config(project_id: str):
    not_implemented("get ai config")


@router.put("/projects/{project_id}/ai/config")
async def update_ai_config(project_id: str):
    not_implemented("update ai config")


@router.post("/projects/{project_id}/ai/case-drafts")
async def generate_case_drafts(project_id: str):
    not_implemented("generate ai case drafts")


@router.post("/projects/{project_id}/ai/step-drafts")
async def generate_step_drafts(project_id: str):
    not_implemented("generate ai step drafts")


@router.post("/projects/{project_id}/ai/test-points")
async def generate_test_points(project_id: str):
    not_implemented("generate ai test points")


@router.post("/executions/{execution_id}/ai/triage")
async def triage_execution_failure(execution_id: str):
    not_implemented("ai failure triage")


@router.get("/projects/{project_id}/ai/suggestions")
async def list_ai_suggestions(project_id: str):
    not_implemented("list ai suggestions")


@router.get("/ai/suggestions/{suggestion_id}")
async def get_ai_suggestion(suggestion_id: str):
    not_implemented("get ai suggestion")


@router.patch("/ai/suggestions/{suggestion_id}")
async def update_ai_suggestion(suggestion_id: str):
    not_implemented("update ai suggestion")


@router.post("/ai/suggestions/{suggestion_id}/accept")
async def accept_ai_suggestion(suggestion_id: str):
    not_implemented("accept ai suggestion")


@router.post("/ai/suggestions/{suggestion_id}/reject")
async def reject_ai_suggestion(suggestion_id: str):
    not_implemented("reject ai suggestion")


@router.post("/ai/suggestions/{suggestion_id}/feedback")
async def feedback_ai_suggestion(suggestion_id: str):
    not_implemented("ai suggestion feedback")
