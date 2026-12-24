from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, not_implemented
from app.api.permissions import get_project_access
from app.core.crypto import decrypt_value, encrypt_value
from app.core.errors import AppError
from app.db.session import get_db
from app.models.enums import ProjectRole, VariableScope
from app.models.environment import Environment
from app.models.test_case import TestCase
from app.models.test_plan import TestPlan
from app.models.user import User
from app.models.variable import Variable
from app.schemas.asset import (
    EnvironmentCreate,
    EnvironmentOut,
    EnvironmentUpdate,
    VariableCreate,
    VariableOut,
    VariableUpdate,
)
from app.schemas.common import ok

router = APIRouter()


async def _get_environment(
    environment_id: UUID,
    user: User,
    db: AsyncSession,
    min_role: str = ProjectRole.VIEWER,
) -> Environment:
    environment = await db.get(Environment, environment_id)
    if environment is None:
        raise AppError(404, "NOT_FOUND", "环境不存在")
    await get_project_access(environment.project_id, user, db, min_role)
    return environment


def _variable_out(variable: Variable) -> dict:
    value = decrypt_value(variable.value)
    if variable.is_secret:
        value = "******"
    return VariableOut(
        id=variable.id,
        scope_type=variable.scope_type,
        scope_id=variable.scope_id,
        key=variable.key,
        value=value,
        is_secret=variable.is_secret,
        remark=variable.remark,
        created_at=variable.created_at,
        updated_at=variable.updated_at,
    ).model_dump(mode="json")


async def _validate_variable_scope(
    scope_type: str,
    scope_id: UUID | None,
    project_id: UUID,
    user: User,
    db: AsyncSession,
) -> UUID | None:
    if scope_type == VariableScope.GLOBAL:
        if not user.is_admin:
            raise AppError(403, "FORBIDDEN", "只有管理员可以管理全局变量")
        if scope_id is not None:
            raise AppError(422, "VALIDATION_ERROR", "全局变量不允许指定 scope_id")
        return None
    if scope_type == VariableScope.PROJECT:
        if scope_id is None:
            return project_id
        if scope_id != project_id:
            raise AppError(422, "VALIDATION_ERROR", "scope_id 与项目不一致")
        return scope_id
    if scope_type == VariableScope.ENV:
        if scope_id is None:
            raise AppError(422, "VALIDATION_ERROR", "环境变量必须指定 scope_id")
        environment = await db.get(Environment, scope_id)
        if environment is None or environment.project_id != project_id:
            raise AppError(404, "NOT_FOUND", "环境不存在")
        return scope_id
    if scope_type == VariableScope.CASE:
        if scope_id is None:
            raise AppError(422, "VALIDATION_ERROR", "用例变量必须指定 scope_id")
        case = await db.get(TestCase, scope_id)
        if case is None or case.project_id != project_id:
            raise AppError(404, "NOT_FOUND", "用例不存在")
        return scope_id
    raise AppError(422, "VALIDATION_ERROR", "不支持的变量作用域")


async def _get_variable_for_write(variable_id: UUID, user: User, db: AsyncSession) -> Variable:
    variable = await db.get(Variable, variable_id)
    if variable is None:
        raise AppError(404, "NOT_FOUND", "变量不存在")
    if variable.scope_type == VariableScope.GLOBAL:
        if not user.is_admin:
            raise AppError(403, "FORBIDDEN", "只有管理员可以管理全局变量")
        return variable
    if variable.scope_type == VariableScope.PROJECT:
        project_id = variable.scope_id
    elif variable.scope_type == VariableScope.ENV:
        environment = await db.get(Environment, variable.scope_id) if variable.scope_id else None
        if environment is None:
            raise AppError(404, "NOT_FOUND", "环境不存在")
        project_id = environment.project_id
    elif variable.scope_type == VariableScope.CASE:
        case = await db.get(TestCase, variable.scope_id) if variable.scope_id else None
        if case is None:
            raise AppError(404, "NOT_FOUND", "用例不存在")
        project_id = case.project_id
    else:
        raise AppError(422, "VALIDATION_ERROR", "不支持的变量作用域")

    if project_id is None:
        raise AppError(404, "NOT_FOUND", "变量作用域不存在")
    await get_project_access(project_id, user, db, ProjectRole.OWNER)
    return variable


@router.get("/projects/{project_id}/environments")
async def list_environments(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db)
    rows = (
        await db.scalars(
            select(Environment)
            .where(Environment.project_id == project_id)
            .order_by(Environment.is_default.desc(), Environment.created_at.asc())
        )
    ).all()
    items = [EnvironmentOut.model_validate(row).model_dump(mode="json") for row in rows]
    return ok({"items": items, "page": 1, "page_size": len(items), "total": len(items)})


@router.post("/projects/{project_id}/environments", status_code=201)
async def create_environment(
    project_id: UUID,
    payload: EnvironmentCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.OWNER)
    exists = await db.scalar(
        select(Environment).where(
            Environment.project_id == project_id,
            Environment.name == payload.name,
        )
    )
    if exists is not None:
        raise AppError(409, "CONFLICT", "环境名称已存在")
    if payload.is_default:
        await db.execute(
            update(Environment).where(Environment.project_id == project_id).values(is_default=False)
        )
    environment = Environment(
        project_id=project_id,
        name=payload.name,
        base_url=payload.base_url,
        headers_json=payload.headers_json,
        is_default=payload.is_default,
    )
    db.add(environment)
    await db.commit()
    await db.refresh(environment)
    return ok(EnvironmentOut.model_validate(environment).model_dump(mode="json"))


@router.patch("/environments/{environment_id}")
async def update_environment(
    environment_id: UUID,
    payload: EnvironmentUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    environment = await _get_environment(environment_id, user, db, ProjectRole.OWNER)
    fields = payload.model_dump(exclude_unset=True)
    if "name" in fields and fields["name"] != environment.name:
        exists = await db.scalar(
            select(Environment).where(
                Environment.project_id == environment.project_id,
                Environment.name == fields["name"],
                Environment.id != environment.id,
            )
        )
        if exists is not None:
            raise AppError(409, "CONFLICT", "环境名称已存在")
    if fields.get("is_default") is True:
        await db.execute(
            update(Environment)
            .where(
                Environment.project_id == environment.project_id,
                Environment.id != environment.id,
            )
            .values(is_default=False)
        )
    for key, value in fields.items():
        if value is not None or key == "headers_json":
            setattr(environment, key, value)
    await db.commit()
    await db.refresh(environment)
    return ok(EnvironmentOut.model_validate(environment).model_dump(mode="json"))


@router.delete("/environments/{environment_id}")
async def delete_environment(
    environment_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    environment = await _get_environment(environment_id, user, db, ProjectRole.OWNER)
    plan_count = await db.scalar(
        select(func.count()).select_from(TestPlan).where(TestPlan.env_id == environment.id)
    )
    if (plan_count or 0) > 0:
        raise AppError(409, "CONFLICT", "环境被测试计划引用，无法删除")
    await db.delete(environment)
    await db.commit()
    return ok(None)


@router.get("/projects/{project_id}/variables")
async def list_variables(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    scope_type: str | None = None,
    scope_id: UUID | None = None,
):
    await get_project_access(project_id, user, db)
    stmt = select(Variable)

    if scope_type:
        if scope_type == VariableScope.GLOBAL:
            stmt = stmt.where(Variable.scope_type == VariableScope.GLOBAL)
        elif scope_type == VariableScope.PROJECT:
            target_id = scope_id or project_id
            if target_id != project_id:
                raise AppError(422, "VALIDATION_ERROR", "scope_id 与项目不一致")
            stmt = stmt.where(
                Variable.scope_type == VariableScope.PROJECT,
                Variable.scope_id == project_id,
            )
        elif scope_type == VariableScope.ENV:
            if scope_id is None:
                raise AppError(422, "VALIDATION_ERROR", "环境变量必须指定 scope_id")
            environment = await _get_environment(scope_id, user, db)
            if environment.project_id != project_id:
                raise AppError(404, "NOT_FOUND", "环境不存在")
            stmt = stmt.where(
                Variable.scope_type == VariableScope.ENV,
                Variable.scope_id == scope_id,
            )
        elif scope_type == VariableScope.CASE:
            if scope_id is None:
                raise AppError(422, "VALIDATION_ERROR", "用例变量必须指定 scope_id")
            case = await db.get(TestCase, scope_id)
            if case is None or case.project_id != project_id:
                raise AppError(404, "NOT_FOUND", "用例不存在")
            stmt = stmt.where(
                Variable.scope_type == VariableScope.CASE,
                Variable.scope_id == scope_id,
            )
        else:
            raise AppError(422, "VALIDATION_ERROR", "不支持的变量作用域")
    else:
        env_ids = select(Environment.id).where(Environment.project_id == project_id)
        case_ids = select(TestCase.id).where(TestCase.project_id == project_id)
        stmt = stmt.where(
            or_(
                Variable.scope_type == VariableScope.GLOBAL,
                and_(
                    Variable.scope_type == VariableScope.PROJECT,
                    Variable.scope_id == project_id,
                ),
                and_(
                    Variable.scope_type == VariableScope.ENV,
                    Variable.scope_id.in_(env_ids),
                ),
                and_(
                    Variable.scope_type == VariableScope.CASE,
                    Variable.scope_id.in_(case_ids),
                ),
            )
        )

    rows = (await db.scalars(stmt.order_by(Variable.scope_type, Variable.key))).all()
    items = [_variable_out(row) for row in rows]
    return ok({"items": items, "page": 1, "page_size": len(items), "total": len(items)})


@router.post("/projects/{project_id}/variables", status_code=201)
async def create_variable(
    project_id: UUID,
    payload: VariableCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    if payload.scope_type == VariableScope.GLOBAL:
        if not user.is_admin:
            raise AppError(403, "FORBIDDEN", "只有管理员可以管理全局变量")
    else:
        await get_project_access(project_id, user, db, ProjectRole.OWNER)

    resolved_scope_id = await _validate_variable_scope(
        payload.scope_type, payload.scope_id, project_id, user, db
    )

    stmt = select(Variable).where(
        Variable.scope_type == payload.scope_type,
        Variable.key == payload.key,
    )
    if resolved_scope_id is None:
        stmt = stmt.where(Variable.scope_id.is_(None))
    else:
        stmt = stmt.where(Variable.scope_id == resolved_scope_id)
    if await db.scalar(stmt) is not None:
        raise AppError(409, "CONFLICT", "同一作用域下变量名已存在")

    variable = Variable(
        scope_type=payload.scope_type,
        scope_id=resolved_scope_id,
        key=payload.key,
        value=encrypt_value(payload.value),
        is_secret=payload.is_secret,
        remark=payload.remark,
    )
    db.add(variable)
    await db.commit()
    await db.refresh(variable)
    return ok(_variable_out(variable))


@router.patch("/variables/{variable_id}")
async def update_variable(
    variable_id: UUID,
    payload: VariableUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    variable = await _get_variable_for_write(variable_id, user, db)
    fields = payload.model_dump(exclude_unset=True)
    if fields.get("value") is not None:
        variable.value = encrypt_value(fields["value"])
    if fields.get("is_secret") is not None:
        variable.is_secret = fields["is_secret"]
    if "remark" in fields:
        variable.remark = fields["remark"]
    await db.commit()
    await db.refresh(variable)
    return ok(_variable_out(variable))


@router.delete("/variables/{variable_id}")
async def delete_variable(
    variable_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    variable = await _get_variable_for_write(variable_id, user, db)
    await db.delete(variable)
    await db.commit()
    return ok(None)


@router.get("/projects/{project_id}/api-definitions")
async def list_api_definitions(project_id: UUID):
    not_implemented("list api definitions")


@router.post("/projects/{project_id}/api-definitions")
async def create_api_definition(project_id: UUID):
    not_implemented("create api definition")


@router.get("/api-definitions/{api_definition_id}")
async def get_api_definition(api_definition_id: UUID):
    not_implemented("get api definition")


@router.patch("/api-definitions/{api_definition_id}")
async def update_api_definition(api_definition_id: UUID):
    not_implemented("update api definition")


@router.delete("/api-definitions/{api_definition_id}")
async def delete_api_definition(api_definition_id: UUID):
    not_implemented("delete api definition")


@router.post("/projects/{project_id}/openapi/import")
async def import_openapi(project_id: UUID):
    not_implemented("import openapi")


@router.get("/projects/{project_id}/ui-elements")
async def list_ui_elements(project_id: UUID):
    not_implemented("list ui elements")


@router.post("/projects/{project_id}/ui-elements")
async def create_ui_element(project_id: UUID):
    not_implemented("create ui element")


@router.get("/ui-elements/{element_id}")
async def get_ui_element(element_id: UUID):
    not_implemented("get ui element")


@router.patch("/ui-elements/{element_id}")
async def update_ui_element(element_id: UUID):
    not_implemented("update ui element")


@router.delete("/ui-elements/{element_id}")
async def delete_ui_element(element_id: UUID):
    not_implemented("delete ui element")


@router.get("/ui-elements/{element_id}/versions")
async def list_ui_element_versions(element_id: UUID):
    not_implemented("list ui element versions")
