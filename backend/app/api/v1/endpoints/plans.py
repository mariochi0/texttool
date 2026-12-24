import time
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.permissions import get_project_access
from app.api.v1.endpoints.cases import _load_case_variables
from app.core.errors import AppError
from app.db.session import get_db
from app.models.enums import (
    CaseStatus,
    ExecutionStatus,
    PlanStatus,
    ProjectRole,
    TriggerType,
)
from app.models.environment import Environment
from app.models.execution import Execution, StepResult, TestRun
from app.models.test_case import CaseVersion, TestCase
from app.models.test_plan import PlanCase, TestPlan
from app.models.user import User
from app.schemas.common import ok
from app.schemas.plan import (
    PlanCaseItem,
    PlanCaseSet,
    PlanCreate,
    PlanDetailOut,
    PlanRunRequest,
    PlanUpdate,
    RunExecutionOut,
    RunOut,
)
from app.services.dsl import validate_case_content
from app.services.execution import execute_case_content_dispatch

router = APIRouter()


async def _get_environment_for_project(
    env_id: UUID, project_id: UUID, db: AsyncSession
) -> Environment:
    environment = await db.get(Environment, env_id)
    if environment is None or environment.project_id != project_id:
        raise AppError(404, "NOT_FOUND", "环境不存在")
    return environment


async def _default_environment(project_id: UUID, db: AsyncSession) -> Environment:
    environment = await db.scalar(
        select(Environment)
        .where(Environment.project_id == project_id, Environment.is_default.is_(True))
        .limit(1)
    )
    if environment is None:
        environment = await db.scalar(
            select(Environment)
            .where(Environment.project_id == project_id)
            .order_by(Environment.created_at.asc())
            .limit(1)
        )
    if environment is None:
        raise AppError(422, "VALIDATION_ERROR", "项目还没有配置环境，请先在项目设置中创建环境")
    return environment


async def _get_plan(
    plan_id: UUID, user: User, db: AsyncSession, min_role: str = ProjectRole.VIEWER
) -> TestPlan:
    plan = await db.get(TestPlan, plan_id)
    if plan is None:
        raise AppError(404, "NOT_FOUND", "测试计划不存在")
    await get_project_access(plan.project_id, user, db, min_role)
    return plan


async def _plan_cases(plan_id: UUID, db: AsyncSession) -> list[dict]:
    rows = (
        await db.execute(
            select(PlanCase, TestCase, CaseVersion.version)
            .join(TestCase, PlanCase.case_id == TestCase.id)
            .outerjoin(CaseVersion, TestCase.current_version_id == CaseVersion.id)
            .where(PlanCase.plan_id == plan_id)
            .order_by(PlanCase.sort_order.asc(), TestCase.name.asc())
        )
    ).all()
    return [
        PlanCaseItem(
            case_id=case.id,
            name=case.name,
            type=case.type,
            priority=case.priority,
            status=case.status,
            module_id=case.module_id,
            current_version=version,
            sort_order=plan_case.sort_order,
        ).model_dump(mode="json")
        for plan_case, case, version in rows
    ]


async def _serialize_plan(
    plan: TestPlan, db: AsyncSession, *, include_cases: bool = False
) -> dict:
    environment = await db.get(Environment, plan.env_id)
    case_count = (
        await db.scalar(
            select(func.count()).select_from(PlanCase).where(PlanCase.plan_id == plan.id)
        )
        or 0
    )
    payload = PlanDetailOut(
        id=plan.id,
        project_id=plan.project_id,
        name=plan.name,
        description=plan.description,
        env_id=plan.env_id,
        env_name=environment.name if environment else None,
        cron=plan.cron,
        strategy_json=plan.strategy_json or {},
        status=plan.status,
        case_count=case_count,
        created_by=plan.created_by,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        cases=await _plan_cases(plan.id, db) if include_cases else [],
    )
    return payload.model_dump(mode="json")


@router.get("/projects/{project_id}/plans")
async def list_plans(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    status: str | None = None,
    keyword: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    await get_project_access(project_id, user, db)
    stmt = select(TestPlan).where(TestPlan.project_id == project_id)
    if status:
        stmt = stmt.where(TestPlan.status == status)
    if keyword:
        pattern = f"%{keyword}%"
        stmt = stmt.where(or_(TestPlan.name.ilike(pattern), TestPlan.description.ilike(pattern)))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        (
            await db.scalars(
                stmt.order_by(TestPlan.updated_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    items = [await _serialize_plan(plan, db) for plan in rows]
    return ok({"items": items, "page": page, "page_size": page_size, "total": total})


@router.post("/projects/{project_id}/plans", status_code=201)
async def create_plan(
    project_id: UUID,
    payload: PlanCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.MEMBER)
    if payload.env_id is not None:
        environment = await _get_environment_for_project(payload.env_id, project_id, db)
    else:
        environment = await _default_environment(project_id, db)
    plan = TestPlan(
        project_id=project_id,
        name=payload.name,
        description=payload.description,
        env_id=environment.id,
        cron=payload.cron,
        strategy_json=payload.strategy_json,
        status=PlanStatus.DRAFT,
        created_by=user.id,
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return ok(await _serialize_plan(plan, db, include_cases=True))


@router.get("/plans/{plan_id}")
async def get_plan(
    plan_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    plan = await _get_plan(plan_id, user, db)
    return ok(await _serialize_plan(plan, db, include_cases=True))


@router.patch("/plans/{plan_id}")
async def update_plan(
    plan_id: UUID,
    payload: PlanUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    plan = await _get_plan(plan_id, user, db, ProjectRole.MEMBER)
    fields = payload.model_dump(exclude_unset=True)
    if "name" in fields and fields["name"] is None:
        raise AppError(422, "VALIDATION_ERROR", "计划名称不能为空")
    if "env_id" in fields:
        if fields["env_id"] is None:
            raise AppError(422, "VALIDATION_ERROR", "环境不能为空")
        await _get_environment_for_project(fields["env_id"], plan.project_id, db)
    if "strategy_json" in fields and fields["strategy_json"] is None:
        raise AppError(422, "VALIDATION_ERROR", "执行策略不能为空")
    for key, value in fields.items():
        setattr(plan, key, value)
    await db.commit()
    await db.refresh(plan)
    return ok(await _serialize_plan(plan, db, include_cases=True))


@router.delete("/plans/{plan_id}")
async def delete_plan(
    plan_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    plan = await _get_plan(plan_id, user, db, ProjectRole.OWNER)
    if plan.status not in (PlanStatus.DRAFT, PlanStatus.ARCHIVED):
        raise AppError(409, "CONFLICT", "只有草稿或已归档的计划可以删除")
    await db.delete(plan)
    await db.commit()
    return ok(None)


@router.put("/plans/{plan_id}/cases")
async def set_plan_cases(
    plan_id: UUID,
    payload: PlanCaseSet,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    plan = await _get_plan(plan_id, user, db, ProjectRole.MEMBER)
    unique_ids: list[UUID] = []
    for case_id in payload.case_ids:
        if case_id not in unique_ids:
            unique_ids.append(case_id)
    if unique_ids:
        rows = (
            await db.scalars(
                select(TestCase).where(
                    TestCase.id.in_(unique_ids), TestCase.project_id == plan.project_id
                )
            )
        ).all()
        found = {row.id for row in rows}
        missing = [str(case_id) for case_id in unique_ids if case_id not in found]
        if missing:
            raise AppError(404, "NOT_FOUND", f"用例不存在：{', '.join(missing)}")
    await db.execute(delete(PlanCase).where(PlanCase.plan_id == plan.id))
    for index, case_id in enumerate(unique_ids):
        db.add(PlanCase(plan_id=plan.id, case_id=case_id, sort_order=index))
    await db.commit()
    return ok(await _serialize_plan(plan, db, include_cases=True))


@router.post("/plans/{plan_id}/activate")
async def activate_plan(
    plan_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    plan = await _get_plan(plan_id, user, db, ProjectRole.OWNER)
    plan.status = PlanStatus.ACTIVE
    await db.commit()
    await db.refresh(plan)
    return ok(await _serialize_plan(plan, db, include_cases=True))


@router.post("/plans/{plan_id}/archive")
async def archive_plan(
    plan_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    plan = await _get_plan(plan_id, user, db, ProjectRole.OWNER)
    plan.status = PlanStatus.ARCHIVED
    await db.commit()
    await db.refresh(plan)
    return ok(await _serialize_plan(plan, db, include_cases=True))


def _execution_status(results: list[dict]) -> str:
    if any(item["status"] == "failed" for item in results):
        return ExecutionStatus.FAILED
    if any(item["status"] in ("error", "timeout") for item in results):
        return (
            ExecutionStatus.TIMEOUT
            if any(item["status"] == "timeout" for item in results)
            else ExecutionStatus.ERROR
        )
    return ExecutionStatus.SUCCESS


async def _run_case_in_plan(
    *,
    plan: TestPlan,
    case: TestCase,
    environment: Environment,
    run: TestRun,
    user: User,
    db: AsyncSession,
) -> tuple[str, int]:
    started = time.perf_counter()
    started_at = datetime.now(UTC)
    if case.current_version_id is None:
        raise AppError(409, "CASE_NO_VERSION", f"用例「{case.name}」没有可用版本")
    version = await db.get(CaseVersion, case.current_version_id)
    if version is None:
        raise AppError(409, "CASE_NO_VERSION", f"用例「{case.name}」当前版本不存在")
    content = validate_case_content(version.content_json)
    variables, secrets = await _load_case_variables(
        project_id=case.project_id,
        case_id=case.id,
        env_id=environment.id,
        content_variables=content.get("variables") or {},
        db=db,
    )
    execution = Execution(
        run_id=run.id,
        project_id=case.project_id,
        case_id=case.id,
        case_version_id=version.id,
        env_id=environment.id,
        status=ExecutionStatus.RUNNING,
        snapshot_json={
            "plan_id": str(plan.id),
            "case_name": case.name,
            "case_version": version.version,
            "env_id": str(environment.id),
            "base_url": environment.base_url,
        },
        started_at=started_at,
    )
    db.add(execution)
    await db.flush()
    await db.commit()
    try:
        results = await execute_case_content_dispatch(
            content,
            project_id=case.project_id,
            base_url=environment.base_url,
            env_headers=environment.headers_json or {},
            variables=variables,
            secret_values=secrets,
            db=db,
        )
    except Exception as exc:  # noqa: BLE001
        results = [
            {
                "step_index": 0,
                "step_type": "internal",
                "name": "执行器",
                "status": "error",
                "duration_ms": 0,
                "error_type": "internal",
                "error_message": f"执行器异常: {exc}",
            }
        ]
    duration_ms = int((time.perf_counter() - started) * 1000)
    passed = sum(1 for item in results if item["status"] == "success")
    failed_count = sum(1 for item in results if item["status"] == "failed")
    error_count = sum(1 for item in results if item["status"] in ("error", "timeout"))
    skipped = sum(1 for item in results if item["status"] == "skipped")
    final_status = _execution_status(results)
    stats = {
        "total": len(results),
        "passed": passed,
        "failed": failed_count,
        "error": error_count,
        "skipped": skipped,
        "duration_ms": duration_ms,
    }
    first_error = next(
        (
            item.get("error_message")
            for item in results
            if item["status"] not in ("success", "skipped")
        ),
        None,
    )
    for item in results:
        db.add(
            StepResult(
                execution_id=execution.id,
                step_index=item["step_index"],
                step_type=item["step_type"],
                name=item.get("name"),
                status=item["status"],
                duration_ms=item.get("duration_ms"),
                request_json=item.get("request_json"),
                response_json=item.get("response_json"),
                assertions_json=item.get("assertions_json"),
                extracted_json=item.get("extracted_json"),
                error_type=item.get("error_type"),
                error_message=item.get("error_message"),
                log_text=item.get("log_text"),
            )
        )
    finished = datetime.now(UTC)
    execution.status = final_status
    execution.duration_ms = duration_ms
    execution.stats_json = stats
    execution.error_message = first_error
    execution.finished_at = finished
    await db.commit()
    return str(final_status), duration_ms


@router.post("/plans/{plan_id}/runs", status_code=202)
async def trigger_plan_run(
    plan_id: UUID,
    payload: PlanRunRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    plan = await _get_plan(plan_id, user, db, ProjectRole.MEMBER)
    if plan.status == PlanStatus.ARCHIVED:
        raise AppError(409, "CONFLICT", "已归档的计划不能执行")
    environment = (
        await _get_environment_for_project(payload.env_id, plan.project_id, db)
        if payload.env_id is not None
        else await db.get(Environment, plan.env_id)
    )
    if environment is None or environment.project_id != plan.project_id:
        raise AppError(404, "NOT_FOUND", "环境不存在")

    plan_case_rows = (
        await db.execute(
            select(PlanCase.case_id, TestCase)
            .join(TestCase, PlanCase.case_id == TestCase.id)
            .where(PlanCase.plan_id == plan.id)
            .order_by(PlanCase.sort_order.asc())
        )
    ).all()
    allowed_ids = {case.id for _, case in plan_case_rows}
    if payload.case_ids:
        requested = [case_id for case_id in payload.case_ids if case_id in allowed_ids]
    else:
        requested = [case.id for _, case in plan_case_rows]
    case_map = {case.id: case for _, case in plan_case_rows}
    executable = [
        case_map[case_id]
        for case_id in requested
        if case_map[case_id].status == CaseStatus.PUBLISHED
    ]
    if not executable:
        raise AppError(
            422, "VALIDATION_ERROR", "计划中没有可执行的已发布用例，请先发布用例并加入计划"
        )

    now = datetime.now(UTC)
    run = TestRun(
        project_id=plan.project_id,
        plan_id=plan.id,
        trigger=TriggerType.MANUAL,
        env_id=environment.id,
        status=ExecutionStatus.RUNNING,
        triggered_by=user.id,
        callback_url=payload.callback_url,
        started_at=now,
    )
    db.add(run)
    await db.flush()
    await db.commit()

    overall_started = time.perf_counter()
    passed_count = 0
    failed_count = 0
    error_count = 0
    skipped_count = 0
    for case in executable:
        try:
            case_status, _ = await _run_case_in_plan(
                plan=plan,
                case=case,
                environment=environment,
                run=run,
                user=user,
                db=db,
            )
            if case_status == ExecutionStatus.SUCCESS:
                passed_count += 1
            elif case_status == ExecutionStatus.FAILED:
                failed_count += 1
            else:
                error_count += 1
        except AppError:
            error_count += 1
        except Exception:
            error_count += 1
    duration_ms = int((time.perf_counter() - overall_started) * 1000)
    total = len(executable)
    if failed_count:
        run_status = ExecutionStatus.FAILED
    elif error_count:
        run_status = ExecutionStatus.ERROR
    else:
        run_status = ExecutionStatus.SUCCESS
    run.status = run_status
    run.stats_json = {
        "total": total,
        "passed": passed_count,
        "failed": failed_count,
        "error": error_count,
        "skipped": skipped_count,
        "pass_rate": round(passed_count / total, 4) if total else 0,
        "duration_ms": duration_ms,
    }
    run.finished_at = datetime.now(UTC)
    await db.commit()
    return ok({"run_id": str(run.id), "status": run.status})


async def _get_run(run_id: UUID, user: User, db: AsyncSession) -> TestRun:
    run = await db.get(TestRun, run_id)
    if run is None:
        raise AppError(404, "NOT_FOUND", "执行批次不存在")
    await get_project_access(run.project_id, user, db)
    return run


@router.get("/projects/{project_id}/runs")
async def list_runs(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    plan_id: UUID | None = None,
    status: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    await get_project_access(project_id, user, db)
    stmt = select(TestRun).where(TestRun.project_id == project_id)
    if plan_id is not None:
        stmt = stmt.where(TestRun.plan_id == plan_id)
    if status:
        stmt = stmt.where(TestRun.status == status)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        (
            await db.scalars(
                stmt.order_by(TestRun.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    items = [RunOut.model_validate(row).model_dump(mode="json") for row in rows]
    return ok({"items": items, "page": page, "page_size": page_size, "total": total})


@router.get("/runs/{run_id}")
async def get_run(
    run_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    run = await _get_run(run_id, user, db)
    return ok(RunOut.model_validate(run).model_dump(mode="json"))


@router.get("/runs/{run_id}/executions")
async def list_run_executions(
    run_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    run = await _get_run(run_id, user, db)
    rows = (
        await db.execute(
            select(Execution, TestCase.name, CaseVersion.version)
            .join(TestCase, Execution.case_id == TestCase.id)
            .outerjoin(CaseVersion, Execution.case_version_id == CaseVersion.id)
            .where(Execution.run_id == run.id)
            .order_by(Execution.created_at.asc())
        )
    ).all()
    items = [
        RunExecutionOut(
            execution_id=execution.id,
            case_id=execution.case_id,
            case_name=name,
            case_version=version,
            status=execution.status,
            duration_ms=execution.duration_ms,
            stats_json=execution.stats_json or {},
            error_message=execution.error_message,
            started_at=execution.started_at,
            finished_at=execution.finished_at,
        ).model_dump(mode="json")
        for execution, name, version in rows
    ]
    return ok({"items": items, "page": 1, "page_size": len(items), "total": len(items)})


@router.get("/runs/{run_id}/report")
async def get_run_report(
    run_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    run = await _get_run(run_id, user, db)
    executions_response = await list_run_executions(run_id, user, db)
    cases = executions_response["data"]["items"]
    return ok(
        {
            "run_id": str(run.id),
            "plan_id": str(run.plan_id) if run.plan_id else None,
            "env_id": str(run.env_id),
            "status": run.status,
            "stats": run.stats_json or {},
            "cases": cases,
        }
    )
