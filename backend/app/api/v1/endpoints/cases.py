import time
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.permissions import get_project_access
from app.core.crypto import decrypt_value
from app.core.errors import AppError
from app.db.session import get_db
from app.models.enums import CaseStatus, ExecutionStatus, ProjectRole, TriggerType, VariableScope
from app.models.environment import Environment
from app.models.execution import Execution, StepResult, TestRun
from app.models.module import Module
from app.models.test_case import CaseVersion, TestCase
from app.models.user import User
from app.models.variable import Variable
from app.schemas.case import (
    CaseCreate,
    CaseDetailOut,
    CaseRejectRequest,
    CaseUpdate,
    CaseVersionCreate,
    CaseVersionOut,
    DebugRequest,
    ExecutionOut,
    StepResultOut,
)
from app.schemas.common import ok
from app.services.dsl import validate_case_content
from app.services.execution import execute_case_content_dispatch

router = APIRouter()


async def _get_case(
    case_id: UUID,
    user: User,
    db: AsyncSession,
    min_role: str = ProjectRole.VIEWER,
) -> TestCase:
    case = await db.get(TestCase, case_id)
    if case is None:
        raise AppError(404, "NOT_FOUND", "用例不存在")
    await get_project_access(case.project_id, user, db, min_role)
    return case


async def _validate_module(project_id: UUID, module_id: UUID | None, db: AsyncSession) -> None:
    if module_id is None:
        return
    module = await db.get(Module, module_id)
    if module is None or module.project_id != project_id:
        raise AppError(404, "NOT_FOUND", "模块不存在")


def _serialize_case(
    case: TestCase,
    *,
    current_version: CaseVersion | None,
    version_count: int,
    content: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload = CaseDetailOut(
        id=case.id,
        project_id=case.project_id,
        module_id=case.module_id,
        type=case.type,
        name=case.name,
        description=case.description,
        priority=case.priority,
        tags=[str(tag) for tag in (case.tags or [])],
        status=case.status,
        source=case.source,
        current_version_id=case.current_version_id,
        current_version=current_version.version if current_version else None,
        version_count=version_count,
        created_by=case.created_by,
        updated_by=case.updated_by,
        created_at=case.created_at,
        updated_at=case.updated_at,
        published_at=case.published_at,
        content=content,
    )
    return payload.model_dump(mode="json")


async def _case_detail(
    case: TestCase, db: AsyncSession, include_content: bool = True
) -> dict[str, Any]:
    current_version = (
        await db.get(CaseVersion, case.current_version_id) if case.current_version_id else None
    )
    version_count = (
        await db.scalar(
            select(func.count()).select_from(CaseVersion).where(CaseVersion.case_id == case.id)
        )
        or 0
    )
    return _serialize_case(
        case,
        current_version=current_version,
        version_count=version_count,
        content=current_version.content_json if current_version and include_content else None,
    )


@router.get("/projects/{project_id}/cases")
async def list_cases(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    case_type: Annotated[str | None, Query(alias="type")] = None,
    status: str | None = None,
    module_id: UUID | None = None,
    keyword: str | None = None,
    tag: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    await get_project_access(project_id, user, db)
    stmt = select(TestCase).where(TestCase.project_id == project_id)
    if case_type:
        stmt = stmt.where(TestCase.type == case_type)
    if status:
        stmt = stmt.where(TestCase.status == status)
    if module_id is not None:
        stmt = stmt.where(TestCase.module_id == module_id)
    if keyword:
        pattern = f"%{keyword}%"
        stmt = stmt.where(
            or_(TestCase.name.ilike(pattern), TestCase.description.ilike(pattern))
        )

    if tag:
        all_rows = list(
            (await db.scalars(stmt.order_by(TestCase.updated_at.desc()))).all()
        )
        filtered = [row for row in all_rows if tag in (row.tags or [])]
        total = len(filtered)
        rows = filtered[(page - 1) * page_size : page * page_size]
    else:
        total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = list(
            (
                await db.scalars(
                    stmt.order_by(TestCase.updated_at.desc())
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )

    version_ids = [row.current_version_id for row in rows if row.current_version_id]
    versions: dict[UUID, CaseVersion] = {}
    if version_ids:
        versions = {
            version.id: version
            for version in (
                await db.scalars(select(CaseVersion).where(CaseVersion.id.in_(version_ids)))
            ).all()
        }
    counts: dict[UUID, int] = {}
    if rows:
        count_rows = await db.execute(
            select(CaseVersion.case_id, func.count())
            .where(CaseVersion.case_id.in_([row.id for row in rows]))
            .group_by(CaseVersion.case_id)
        )
        counts = {case_id: count for case_id, count in count_rows.all()}

    items = [
        _serialize_case(
            row,
            current_version=versions.get(row.current_version_id),
            version_count=counts.get(row.id, 0),
        )
        for row in rows
    ]
    return ok({"items": items, "page": page, "page_size": page_size, "total": total})


@router.post("/projects/{project_id}/cases", status_code=201)
async def create_case(
    project_id: UUID,
    payload: CaseCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.MEMBER)
    await _validate_module(project_id, payload.module_id, db)
    content = validate_case_content(payload.content)

    case = TestCase(
        project_id=project_id,
        module_id=payload.module_id,
        type=payload.type,
        name=payload.name,
        description=payload.description,
        priority=payload.priority,
        tags=payload.tags,
        status=CaseStatus.DRAFT,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(case)
    await db.flush()

    version = CaseVersion(
        case_id=case.id,
        version=1,
        content_json=content,
        change_note="初始版本",
        created_by=user.id,
    )
    db.add(version)
    await db.flush()
    case.current_version_id = version.id
    await db.commit()
    await db.refresh(case)
    return ok(await _case_detail(case, db))


@router.get("/cases/{case_id}")
async def get_case(
    case_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    include_content: bool = False,
):
    case = await _get_case(case_id, user, db)
    return ok(await _case_detail(case, db, include_content=include_content))


@router.patch("/cases/{case_id}")
async def update_case(
    case_id: UUID,
    payload: CaseUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    case = await _get_case(case_id, user, db, ProjectRole.MEMBER)
    fields = payload.model_dump(exclude_unset=True)
    if "name" in fields and fields["name"] is None:
        raise AppError(422, "VALIDATION_ERROR", "用例名称不能为空")
    if "module_id" in fields:
        await _validate_module(case.project_id, fields["module_id"], db)
    if "priority" in fields and fields["priority"] is None:
        raise AppError(422, "VALIDATION_ERROR", "优先级不能为空")
    if "tags" in fields and fields["tags"] is None:
        raise AppError(422, "VALIDATION_ERROR", "标签不能为空")
    for key, value in fields.items():
        setattr(case, key, value)
    case.updated_by = user.id
    await db.commit()
    await db.refresh(case)
    return ok(await _case_detail(case, db))


@router.delete("/cases/{case_id}")
async def delete_case(
    case_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    case = await _get_case(case_id, user, db, ProjectRole.MEMBER)
    if case.status != CaseStatus.DRAFT:
        raise AppError(409, "CONFLICT", "只有草稿状态的用例可以删除")
    await db.delete(case)
    await db.commit()
    return ok(None)


@router.get("/cases/{case_id}/versions")
async def list_case_versions(
    case_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    case = await _get_case(case_id, user, db)
    stmt = select(CaseVersion).where(CaseVersion.case_id == case.id)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        (
            await db.scalars(
                stmt.order_by(CaseVersion.version.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    items = [CaseVersionOut.model_validate(row).model_dump(mode="json") for row in rows]
    return ok({"items": items, "page": page, "page_size": page_size, "total": total})


@router.post("/cases/{case_id}/versions", status_code=201)
async def create_case_version(
    case_id: UUID,
    payload: CaseVersionCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    case = await _get_case(case_id, user, db, ProjectRole.MEMBER)
    latest = await db.scalar(
        select(CaseVersion)
        .where(CaseVersion.case_id == case.id)
        .order_by(CaseVersion.version.desc())
        .limit(1)
    )
    current_version = latest.version if latest else 0
    if payload.base_version != current_version:
        raise AppError(
            409,
            "CASE_VERSION_CONFLICT",
            "用例版本已变化，请刷新后重试",
            details={"current_version": current_version},
        )
    content = validate_case_content(payload.content)
    version = CaseVersion(
        case_id=case.id,
        version=current_version + 1,
        content_json=content,
        change_note=payload.change_note,
        created_by=user.id,
    )
    db.add(version)
    await db.flush()
    case.current_version_id = version.id
    case.updated_by = user.id
    await db.commit()
    await db.refresh(version)
    return ok(CaseVersionOut.model_validate(version).model_dump(mode="json"))


@router.post("/cases/{case_id}/submit-review")
async def submit_case_review(
    case_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    case = await _get_case(case_id, user, db, ProjectRole.MEMBER)
    if case.status != CaseStatus.DRAFT:
        raise AppError(409, "CONFLICT", "只有草稿状态的用例可以提交评审")
    case.status = CaseStatus.IN_REVIEW
    case.updated_by = user.id
    await db.commit()
    await db.refresh(case)
    return ok(await _case_detail(case, db))


@router.post("/cases/{case_id}/approve")
async def approve_case(
    case_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    case = await _get_case(case_id, user, db, ProjectRole.OWNER)
    if case.status != CaseStatus.IN_REVIEW:
        raise AppError(409, "CONFLICT", "只有待评审状态的用例可以发布")
    case.status = CaseStatus.PUBLISHED
    case.published_at = datetime.now(UTC)
    case.updated_by = user.id
    await db.commit()
    await db.refresh(case)
    return ok(await _case_detail(case, db))


@router.post("/cases/{case_id}/reject")
async def reject_case(
    case_id: UUID,
    payload: CaseRejectRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    case = await _get_case(case_id, user, db, ProjectRole.OWNER)
    if case.status != CaseStatus.IN_REVIEW:
        raise AppError(409, "CONFLICT", "只有待评审状态的用例可以驳回")
    case.status = CaseStatus.DRAFT
    case.updated_by = user.id
    await db.commit()
    await db.refresh(case)
    return ok(await _case_detail(case, db))


@router.post("/cases/{case_id}/deprecate")
async def deprecate_case(
    case_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    case = await _get_case(case_id, user, db, ProjectRole.OWNER)
    if case.status == CaseStatus.DEPRECATED:
        raise AppError(409, "CONFLICT", "用例已经是废弃状态")
    case.status = CaseStatus.DEPRECATED
    case.updated_by = user.id
    await db.commit()
    await db.refresh(case)
    return ok(await _case_detail(case, db))


async def _resolve_debug_environment(
    project_id: UUID,
    payload: DebugRequest,
    db: AsyncSession,
) -> Environment:
    if payload.env_id is not None:
        environment = await db.get(Environment, payload.env_id)
        if environment is None or environment.project_id != project_id:
            raise AppError(404, "NOT_FOUND", "环境不存在")
        return environment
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
    if environment is not None:
        return environment
    if not payload.base_url:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "项目还没有配置环境，请提供调试目标地址或先创建环境",
        )
    if not payload.base_url.startswith(("http://", "https://")):
        raise AppError(422, "VALIDATION_ERROR", "调试目标地址必须以 http:// 或 https:// 开头")
    environment = Environment(
        project_id=project_id,
        name="调试环境",
        base_url=payload.base_url,
        headers_json={},
        is_default=True,
    )
    db.add(environment)
    await db.flush()
    return environment


async def _load_case_variables(
    *,
    project_id: UUID,
    case_id: UUID,
    env_id: UUID,
    content_variables: dict[str, Any],
    db: AsyncSession,
) -> tuple[dict[str, Any], set[str]]:
    rows = list(
        (
            await db.scalars(
                select(Variable).where(
                    or_(
                        and_(
                            Variable.scope_type == VariableScope.GLOBAL,
                            Variable.scope_id.is_(None),
                        ),
                        and_(
                            Variable.scope_type == VariableScope.PROJECT,
                            Variable.scope_id == project_id,
                        ),
                        and_(
                            Variable.scope_type == VariableScope.ENV,
                            Variable.scope_id == env_id,
                        ),
                        and_(
                            Variable.scope_type == VariableScope.CASE,
                            Variable.scope_id == case_id,
                        ),
                    )
                )
            )
        ).all()
    )
    order = {
        VariableScope.GLOBAL: 0,
        VariableScope.PROJECT: 1,
        VariableScope.ENV: 2,
        VariableScope.CASE: 3,
    }
    variables: dict[str, Any] = {}
    secrets: set[str] = set()
    for variable in sorted(rows, key=lambda item: order.get(item.scope_type, 0)):
        value = decrypt_value(variable.value)
        variables[variable.key] = value
        if variable.is_secret:
            secrets.add(value)
    for key, value in (content_variables or {}).items():
        variables[str(key)] = value
    return variables, secrets


async def _execute_case(
    case: TestCase,
    payload: DebugRequest,
    trigger: str,
    user: User,
    db: AsyncSession,
) -> dict[str, str]:
    if case.current_version_id is None:
        raise AppError(409, "CASE_NO_VERSION", "用例没有可用版本")
    version = await db.get(CaseVersion, case.current_version_id)
    if version is None:
        raise AppError(409, "CASE_NO_VERSION", "用例当前版本不存在")
    content = validate_case_content(version.content_json)
    steps = content.get("steps") or []
    if not steps:
        raise AppError(422, "VALIDATION_ERROR", "用例没有可执行步骤")
    if payload.step_index is not None and payload.step_index >= len(steps):
        raise AppError(422, "VALIDATION_ERROR", "step_index 超出步骤范围")

    environment = await _resolve_debug_environment(case.project_id, payload, db)
    variables, secrets = await _load_case_variables(
        project_id=case.project_id,
        case_id=case.id,
        env_id=environment.id,
        content_variables=content.get("variables") or {},
        db=db,
    )

    now = datetime.now(UTC)
    run = TestRun(
        project_id=case.project_id,
        trigger=trigger,
        env_id=environment.id,
        status=ExecutionStatus.RUNNING,
        triggered_by=user.id,
        started_at=now,
    )
    db.add(run)
    await db.flush()
    execution = Execution(
        run_id=run.id,
        project_id=case.project_id,
        case_id=case.id,
        case_version_id=version.id,
        env_id=environment.id,
        status=ExecutionStatus.RUNNING,
        snapshot_json={
            "case_name": case.name,
            "case_version": version.version,
            "env_id": str(environment.id),
            "base_url": environment.base_url,
            "step_index": payload.step_index,
        },
        started_at=now,
    )
    db.add(execution)
    await db.flush()
    # 先提交执行记录，释放数据库写锁，避免 UI 步骤访问同一后端时被自身事务阻塞
    await db.commit()

    started = time.perf_counter()
    try:
        results = await execute_case_content_dispatch(
            content,
            project_id=case.project_id,
            base_url=environment.base_url,
            env_headers=environment.headers_json or {},
            variables=variables,
            secret_values=secrets,
            step_index=payload.step_index,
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
    if failed_count:
        final_status = ExecutionStatus.FAILED
    elif error_count:
        final_status = (
            ExecutionStatus.TIMEOUT
            if any(item["status"] == "timeout" for item in results)
            else ExecutionStatus.ERROR
        )
    else:
        final_status = ExecutionStatus.SUCCESS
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
    run.status = final_status
    run.stats_json = stats
    run.finished_at = finished
    await db.commit()
    return {"run_id": str(run.id), "execution_id": str(execution.id)}


@router.post("/cases/{case_id}/debug", status_code=202)
async def debug_case(
    case_id: UUID,
    payload: DebugRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    case = await _get_case(case_id, user, db, ProjectRole.MEMBER)
    return ok(await _execute_case(case, payload, TriggerType.DEBUG, user, db))


@router.post("/cases/{case_id}/runs", status_code=202)
async def run_case(
    case_id: UUID,
    payload: DebugRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    case = await _get_case(case_id, user, db, ProjectRole.MEMBER)
    return ok(await _execute_case(case, payload, TriggerType.MANUAL, user, db))


@router.get("/executions/{execution_id}")
async def get_execution(
    execution_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    execution = await db.get(Execution, execution_id)
    if execution is None:
        raise AppError(404, "NOT_FOUND", "执行记录不存在")
    await get_project_access(execution.project_id, user, db)
    return ok(ExecutionOut.model_validate(execution).model_dump(mode="json"))


@router.get("/executions/{execution_id}/steps")
async def list_execution_steps(
    execution_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    execution = await db.get(Execution, execution_id)
    if execution is None:
        raise AppError(404, "NOT_FOUND", "执行记录不存在")
    await get_project_access(execution.project_id, user, db)
    rows = list(
        (
            await db.scalars(
                select(StepResult)
                .where(StepResult.execution_id == execution_id)
                .order_by(StepResult.step_index.asc())
            )
        ).all()
    )
    items = [StepResultOut.model_validate(row).model_dump(mode="json") for row in rows]
    return ok({"items": items, "page": 1, "page_size": len(items), "total": len(items)})
