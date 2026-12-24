import json
from typing import Annotated, Any
from uuid import UUID

import yaml
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.permissions import get_project_access
from app.core.crypto import decrypt_value, encrypt_value
from app.core.errors import AppError
from app.db.session import get_db
from app.models.api_definition import ApiDefinition
from app.models.enums import ProjectRole, VariableScope
from app.models.environment import Environment
from app.models.module import Module
from app.models.test_case import TestCase
from app.models.test_plan import TestPlan
from app.models.ui_element import UiElement, UiElementVersion
from app.models.user import User
from app.models.variable import Variable
from app.schemas.asset import (
    ApiDefinitionCreate,
    ApiDefinitionOut,
    ApiDefinitionUpdate,
    EnvironmentCreate,
    EnvironmentOut,
    EnvironmentUpdate,
    UiElementCreate,
    UiElementOut,
    UiElementUpdate,
    UiElementVersionOut,
    VariableCreate,
    VariableOut,
    VariableUpdate,
)
from app.schemas.common import ok

OPENAPI_HTTP_METHODS = {"get", "post", "put", "delete", "patch", "head", "options"}
OPENAPI_MAX_BYTES = 5 * 1024 * 1024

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


async def _validate_module_for_project(
    project_id: UUID, module_id: UUID | None, db: AsyncSession
) -> None:
    if module_id is None:
        return
    module = await db.get(Module, module_id)
    if module is None or module.project_id != project_id:
        raise AppError(404, "NOT_FOUND", "模块不存在")


async def _get_api_definition(
    api_definition_id: UUID,
    user: User,
    db: AsyncSession,
    min_role: str = ProjectRole.VIEWER,
) -> ApiDefinition:
    api_definition = await db.get(ApiDefinition, api_definition_id)
    if api_definition is None:
        raise AppError(404, "NOT_FOUND", "接口定义不存在")
    await get_project_access(api_definition.project_id, user, db, min_role)
    return api_definition


@router.get("/projects/{project_id}/api-definitions")
async def list_api_definitions(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    module_id: UUID | None = None,
    method: str | None = None,
    keyword: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    await get_project_access(project_id, user, db)
    stmt = select(ApiDefinition).where(ApiDefinition.project_id == project_id)
    if module_id is not None:
        stmt = stmt.where(ApiDefinition.module_id == module_id)
    if method:
        stmt = stmt.where(ApiDefinition.method == method.upper())
    if keyword:
        pattern = f"%{keyword}%"
        stmt = stmt.where(
            or_(ApiDefinition.name.ilike(pattern), ApiDefinition.path.ilike(pattern))
        )

    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        await db.scalars(
            stmt.order_by(ApiDefinition.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    items = [ApiDefinitionOut.model_validate(row).model_dump(mode="json") for row in rows]
    return ok({"items": items, "page": page, "page_size": page_size, "total": total})


@router.post("/projects/{project_id}/api-definitions", status_code=201)
async def create_api_definition(
    project_id: UUID,
    payload: ApiDefinitionCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.MEMBER)
    await _validate_module_for_project(project_id, payload.module_id, db)
    exists = await db.scalar(
        select(ApiDefinition).where(
            ApiDefinition.project_id == project_id,
            ApiDefinition.method == payload.method,
            ApiDefinition.path == payload.path,
        )
    )
    if exists is not None:
        raise AppError(409, "CONFLICT", "相同方法和路径的接口已存在")

    api_definition = ApiDefinition(
        project_id=project_id,
        module_id=payload.module_id,
        name=payload.name,
        method=payload.method,
        path=payload.path,
        description=payload.description,
        schema_json=payload.schema_json,
        source="manual",
    )
    db.add(api_definition)
    await db.commit()
    await db.refresh(api_definition)
    return ok(ApiDefinitionOut.model_validate(api_definition).model_dump(mode="json"))


@router.get("/api-definitions/{api_definition_id}")
async def get_api_definition(
    api_definition_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    api_definition = await _get_api_definition(api_definition_id, user, db)
    return ok(ApiDefinitionOut.model_validate(api_definition).model_dump(mode="json"))


@router.patch("/api-definitions/{api_definition_id}")
async def update_api_definition(
    api_definition_id: UUID,
    payload: ApiDefinitionUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    api_definition = await _get_api_definition(api_definition_id, user, db, ProjectRole.MEMBER)
    fields = payload.model_dump(exclude_unset=True)
    if "module_id" in fields:
        await _validate_module_for_project(
            api_definition.project_id, fields["module_id"], db
        )

    new_method = fields.get("method", api_definition.method)
    new_path = fields.get("path", api_definition.path)
    if new_method != api_definition.method or new_path != api_definition.path:
        exists = await db.scalar(
            select(ApiDefinition).where(
                ApiDefinition.project_id == api_definition.project_id,
                ApiDefinition.method == new_method,
                ApiDefinition.path == new_path,
                ApiDefinition.id != api_definition.id,
            )
        )
        if exists is not None:
            raise AppError(409, "CONFLICT", "相同方法和路径的接口已存在")

    if "module_id" in fields:
        api_definition.module_id = fields["module_id"]
    for key in ("name", "method", "path", "schema_json"):
        if key in fields and fields[key] is not None:
            setattr(api_definition, key, fields[key])
    if "description" in fields:
        api_definition.description = fields["description"]
    await db.commit()
    await db.refresh(api_definition)
    return ok(ApiDefinitionOut.model_validate(api_definition).model_dump(mode="json"))


@router.delete("/api-definitions/{api_definition_id}")
async def delete_api_definition(
    api_definition_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    api_definition = await _get_api_definition(api_definition_id, user, db, ProjectRole.MEMBER)
    await db.delete(api_definition)
    await db.commit()
    return ok(None)


def _parse_openapi(content: bytes, filename: str | None) -> dict[str, Any]:
    if len(content) > OPENAPI_MAX_BYTES:
        raise AppError(413, "PAYLOAD_TOO_LARGE", "OpenAPI 文件不能超过 5MB")
    text = content.decode("utf-8-sig", errors="replace").strip()
    if not text:
        raise AppError(422, "VALIDATION_ERROR", "OpenAPI 文件为空")
    is_yaml = bool(filename and filename.lower().endswith((".yaml", ".yml")))
    try:
        spec = yaml.safe_load(text) if is_yaml else json.loads(text)
    except Exception as exc:
        try:
            spec = yaml.safe_load(text)
        except Exception:
            raise AppError(422, "VALIDATION_ERROR", f"OpenAPI 解析失败：{exc}") from exc
    if not isinstance(spec, dict) or not (spec.get("openapi") or spec.get("swagger")):
        raise AppError(422, "VALIDATION_ERROR", "不是有效的 OpenAPI / Swagger 文档")
    return spec


def _extract_openapi_operations(spec: dict[str, Any]) -> list[dict[str, Any]]:
    paths = spec.get("paths")
    if not isinstance(paths, dict):
        raise AppError(422, "VALIDATION_ERROR", "OpenAPI 文档缺少 paths")
    is_swagger2 = "swagger" in spec and "openapi" not in spec
    operations: list[dict[str, Any]] = []
    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        path_params = path_item.get("parameters") or []
        for method, operation in path_item.items():
            lower_method = method.lower()
            if lower_method not in OPENAPI_HTTP_METHODS or not isinstance(operation, dict):
                continue
            name = (
                operation.get("summary")
                or operation.get("operationId")
                or f"{lower_method.upper()} {path}"
            )
            description = operation.get("description")
            parameters = list(path_params) + list(operation.get("parameters") or [])
            responses = operation.get("responses") or {}
            if is_swagger2:
                schema_json: dict[str, Any] = {
                    "parameters": parameters,
                    "responses": responses,
                    "consumes": operation.get("consumes", spec.get("consumes", [])),
                    "produces": operation.get("produces", spec.get("produces", [])),
                }
            else:
                schema_json = {
                    "parameters": parameters,
                    "request_body": operation.get("requestBody"),
                    "responses": responses,
                }
            operations.append(
                {
                    "method": lower_method.upper(),
                    "path": path,
                    "name": str(name)[:255],
                    "description": description,
                    "schema_json": schema_json,
                    "has_responses": isinstance(responses, dict) and bool(responses),
                }
            )
    return operations


@router.post("/projects/{project_id}/openapi/import")
async def import_openapi(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    file: Annotated[UploadFile, File()],
    module_id: Annotated[UUID | None, Form()] = None,
    strategy: Annotated[str, Form()] = "skip",
):
    await get_project_access(project_id, user, db, ProjectRole.MEMBER)
    if strategy not in {"skip", "overwrite"}:
        raise AppError(422, "VALIDATION_ERROR", "strategy 只支持 skip 或 overwrite")
    await _validate_module_for_project(project_id, module_id, db)

    spec = _parse_openapi(await file.read(), file.filename)
    operations = _extract_openapi_operations(spec)

    existing_rows = (
        await db.scalars(select(ApiDefinition).where(ApiDefinition.project_id == project_id))
    ).all()
    existing = {(row.method, row.path): row for row in existing_rows}
    summary = {"created": 0, "updated": 0, "skipped": 0, "failed": 0}
    errors: list[dict[str, Any]] = []

    for operation in operations:
        method = operation["method"]
        path = operation["path"]
        if not path.startswith("/"):
            summary["failed"] += 1
            errors.append({"method": method, "path": path, "message": "路径必须以 / 开头"})
            continue
        if not operation["has_responses"]:
            summary["failed"] += 1
            errors.append({"method": method, "path": path, "message": "缺少 response schema"})
            continue

        current = existing.get((method, path))
        if current is not None:
            if strategy == "skip":
                summary["skipped"] += 1
                continue
            current.name = operation["name"]
            current.description = operation["description"]
            current.schema_json = operation["schema_json"]
            current.source = "openapi"
            if module_id is not None:
                current.module_id = module_id
            summary["updated"] += 1
            continue

        api_definition = ApiDefinition(
            project_id=project_id,
            module_id=module_id,
            name=operation["name"],
            method=method,
            path=path,
            description=operation["description"],
            schema_json=operation["schema_json"],
            source="openapi",
        )
        db.add(api_definition)
        existing[(method, path)] = api_definition
        summary["created"] += 1

    await db.commit()
    return ok({"summary": summary, "errors": errors})


def _ui_element_out(element: UiElement, version: UiElementVersion | None) -> dict:
    return UiElementOut(
        id=element.id,
        project_id=element.project_id,
        module_id=element.module_id,
        name=element.name,
        page=element.page,
        status=element.status,
        current_version_id=element.current_version_id,
        current_version=version.version if version else None,
        locators=version.locators if version else [],
        created_by=element.created_by,
        created_at=element.created_at,
        updated_at=element.updated_at,
    ).model_dump(mode="json")


async def _get_ui_element(
    element_id: UUID,
    user: User,
    db: AsyncSession,
    min_role: str = ProjectRole.VIEWER,
) -> tuple[UiElement, UiElementVersion | None]:
    element = await db.get(UiElement, element_id)
    if element is None:
        raise AppError(404, "NOT_FOUND", "UI 元素不存在")
    await get_project_access(element.project_id, user, db, min_role)
    version = (
        await db.get(UiElementVersion, element.current_version_id)
        if element.current_version_id
        else None
    )
    return element, version


@router.get("/projects/{project_id}/ui-elements")
async def list_ui_elements(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    module_id: UUID | None = None,
    keyword: str | None = None,
    status: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    await get_project_access(project_id, user, db)
    stmt = select(UiElement).where(UiElement.project_id == project_id)
    if module_id is not None:
        stmt = stmt.where(UiElement.module_id == module_id)
    if status:
        stmt = stmt.where(UiElement.status == status)
    if keyword:
        pattern = f"%{keyword}%"
        stmt = stmt.where(or_(UiElement.name.ilike(pattern), UiElement.page.ilike(pattern)))
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        (
            await db.scalars(
                stmt.order_by(UiElement.updated_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    version_ids = [row.current_version_id for row in rows if row.current_version_id]
    versions = (
        {
            version.id: version
            for version in (
                await db.scalars(
                    select(UiElementVersion).where(UiElementVersion.id.in_(version_ids))
                )
            ).all()
        }
        if version_ids
        else {}
    )
    items = [
        _ui_element_out(row, versions.get(row.current_version_id)) for row in rows
    ]
    return ok({"items": items, "page": page, "page_size": page_size, "total": total})


@router.post("/projects/{project_id}/ui-elements", status_code=201)
async def create_ui_element(
    project_id: UUID,
    payload: UiElementCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.MEMBER)
    await _validate_module_for_project(project_id, payload.module_id, db)
    exists = await db.scalar(
        select(UiElement).where(
            UiElement.project_id == project_id, UiElement.name == payload.name
        )
    )
    if exists is not None:
        raise AppError(409, "CONFLICT", "同名 UI 元素已存在")
    element = UiElement(
        project_id=project_id,
        module_id=payload.module_id,
        name=payload.name,
        page=payload.page,
        status="active",
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(element)
    await db.flush()
    version = UiElementVersion(
        element_id=element.id,
        version=1,
        locators=[locator.model_dump() for locator in payload.locators],
        created_by=user.id,
    )
    db.add(version)
    await db.flush()
    element.current_version_id = version.id
    await db.commit()
    await db.refresh(element)
    return ok(_ui_element_out(element, version))


@router.get("/ui-elements/{element_id}")
async def get_ui_element(
    element_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    element, version = await _get_ui_element(element_id, user, db)
    return ok(_ui_element_out(element, version))


@router.patch("/ui-elements/{element_id}")
async def update_ui_element(
    element_id: UUID,
    payload: UiElementUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    element, current_version = await _get_ui_element(
        element_id, user, db, ProjectRole.MEMBER
    )
    fields = payload.model_dump(exclude_unset=True)
    if "name" in fields and fields["name"] is None:
        raise AppError(422, "VALIDATION_ERROR", "元素名称不能为空")
    if "name" in fields and fields["name"] != element.name:
        exists = await db.scalar(
            select(UiElement).where(
                UiElement.project_id == element.project_id,
                UiElement.name == fields["name"],
                UiElement.id != element.id,
            )
        )
        if exists is not None:
            raise AppError(409, "CONFLICT", "同名 UI 元素已存在")
        element.name = fields["name"]
    if "page" in fields:
        element.page = fields["page"]
    if "module_id" in fields:
        await _validate_module_for_project(element.project_id, fields["module_id"], db)
        element.module_id = fields["module_id"]

    new_version: UiElementVersion | None = current_version
    if "locators" in fields and fields["locators"] is not None:
        locators = [locator.model_dump() for locator in payload.locators or []]
        if locators != (current_version.locators if current_version else []):
            max_version = (
                await db.scalar(
                    select(func.max(UiElementVersion.version)).where(
                        UiElementVersion.element_id == element.id
                    )
                )
                or 0
            )
            new_version = UiElementVersion(
                element_id=element.id,
                version=max_version + 1,
                locators=locators,
                created_by=user.id,
            )
            db.add(new_version)
            await db.flush()
            element.current_version_id = new_version.id
    element.updated_by = user.id
    await db.commit()
    await db.refresh(element)
    return ok(_ui_element_out(element, new_version))


@router.delete("/ui-elements/{element_id}")
async def delete_ui_element(
    element_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    element, version = await _get_ui_element(element_id, user, db, ProjectRole.MEMBER)
    element.status = "deprecated"
    element.updated_by = user.id
    await db.commit()
    await db.refresh(element)
    return ok(_ui_element_out(element, version))


@router.get("/ui-elements/{element_id}/versions")
async def list_ui_element_versions(
    element_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    element, _ = await _get_ui_element(element_id, user, db)
    rows = list(
        (
            await db.scalars(
                select(UiElementVersion)
                .where(UiElementVersion.element_id == element.id)
                .order_by(UiElementVersion.version.desc())
            )
        ).all()
    )
    items = [
        UiElementVersionOut.model_validate(row).model_dump(mode="json") for row in rows
    ]
    return ok({"items": items, "page": 1, "page_size": len(items), "total": len(items)})
