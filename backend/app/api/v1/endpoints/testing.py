from fastapi import APIRouter

from app.api.deps import not_implemented

router = APIRouter()


@router.post("/runs/{run_id}/gate/evaluate")
async def evaluate_quality_gate(run_id: str):
    not_implemented("evaluate quality gate")


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str):
    not_implemented("cancel run")


@router.get("/executions/{execution_id}/artifacts")
async def list_execution_artifacts(execution_id: str):
    not_implemented("list execution artifacts")


@router.post("/executions/{execution_id}/cancel")
async def cancel_execution(execution_id: str):
    not_implemented("cancel execution")


@router.post("/executions/{execution_id}/retry")
async def retry_execution(execution_id: str):
    not_implemented("retry execution")


@router.get("/artifacts/{artifact_id}/url")
async def get_artifact_url(artifact_id: str):
    not_implemented("get artifact url")


@router.get("/executions/{execution_id}/defects")
async def list_execution_defects(execution_id: str):
    not_implemented("list execution defects")


@router.post("/executions/{execution_id}/defects")
async def create_execution_defect(execution_id: str):
    not_implemented("create execution defect")


@router.delete("/defect-links/{defect_link_id}")
async def delete_defect_link(defect_link_id: str):
    not_implemented("delete defect link")
