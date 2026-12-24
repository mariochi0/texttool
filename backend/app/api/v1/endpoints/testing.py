from fastapi import APIRouter

from app.api.deps import not_implemented

router = APIRouter()


@router.get("/projects/{project_id}/cases")
async def list_cases(project_id: str):
    not_implemented("list cases")


@router.post("/projects/{project_id}/cases")
async def create_case(project_id: str):
    not_implemented("create case")


@router.get("/cases/{case_id}")
async def get_case(case_id: str):
    not_implemented("get case")


@router.patch("/cases/{case_id}")
async def update_case(case_id: str):
    not_implemented("update case")


@router.delete("/cases/{case_id}")
async def delete_case(case_id: str):
    not_implemented("delete case")


@router.get("/cases/{case_id}/versions")
async def list_case_versions(case_id: str):
    not_implemented("list case versions")


@router.post("/cases/{case_id}/versions")
async def create_case_version(case_id: str):
    not_implemented("create case version")


@router.post("/cases/{case_id}/submit-review")
async def submit_case_review(case_id: str):
    not_implemented("submit case review")


@router.post("/cases/{case_id}/approve")
async def approve_case(case_id: str):
    not_implemented("approve case")


@router.post("/cases/{case_id}/reject")
async def reject_case(case_id: str):
    not_implemented("reject case")


@router.post("/cases/{case_id}/deprecate")
async def deprecate_case(case_id: str):
    not_implemented("deprecate case")


@router.post("/cases/{case_id}/debug")
async def debug_case(case_id: str):
    not_implemented("debug case")


@router.post("/cases/{case_id}/runs")
async def run_case(case_id: str):
    not_implemented("run single case")


@router.get("/projects/{project_id}/plans")
async def list_plans(project_id: str):
    not_implemented("list plans")


@router.post("/projects/{project_id}/plans")
async def create_plan(project_id: str):
    not_implemented("create plan")


@router.get("/plans/{plan_id}")
async def get_plan(plan_id: str):
    not_implemented("get plan")


@router.patch("/plans/{plan_id}")
async def update_plan(plan_id: str):
    not_implemented("update plan")


@router.delete("/plans/{plan_id}")
async def delete_plan(plan_id: str):
    not_implemented("delete plan")


@router.put("/plans/{plan_id}/cases")
async def set_plan_cases(plan_id: str):
    not_implemented("set plan cases")


@router.post("/plans/{plan_id}/activate")
async def activate_plan(plan_id: str):
    not_implemented("activate plan")


@router.post("/plans/{plan_id}/archive")
async def archive_plan(plan_id: str):
    not_implemented("archive plan")


@router.post("/plans/{plan_id}/runs")
async def trigger_plan_run(plan_id: str):
    not_implemented("trigger plan run")


@router.get("/projects/{project_id}/runs")
async def list_runs(project_id: str):
    not_implemented("list runs")


@router.get("/runs/{run_id}")
async def get_run(run_id: str):
    not_implemented("get run")


@router.get("/runs/{run_id}/executions")
async def list_run_executions(run_id: str):
    not_implemented("list run executions")


@router.get("/runs/{run_id}/report")
async def get_run_report(run_id: str):
    not_implemented("get run report")


@router.post("/runs/{run_id}/gate/evaluate")
async def evaluate_quality_gate(run_id: str):
    not_implemented("evaluate quality gate")


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str):
    not_implemented("cancel run")


@router.get("/executions/{execution_id}")
async def get_execution(execution_id: str):
    not_implemented("get execution")


@router.get("/executions/{execution_id}/steps")
async def list_execution_steps(execution_id: str):
    not_implemented("list execution steps")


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
