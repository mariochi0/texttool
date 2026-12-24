from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_current_user
from app.api.permissions import get_project_access
from app.core.errors import AppError
from app.db.session import get_db
from app.models.api_definition import ApiDefinition
from app.models.enums import ProjectRole, ProjectStatus
from app.models.module import Module
from app.models.project import Project
from app.models.test_case import TestCase
from app.models.user import ProjectMember, User
from app.schemas.asset import ModuleCreate, ModuleOut, ModuleUpdate
from app.schemas.common import ok
from app.schemas.project import (
    MemberAdd,
    MemberOut,
    MemberUpdate,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
)

router = APIRouter()


def _member_out(member: ProjectMember, user: User) -> dict:
    return MemberOut(
        user_id=user.id,
        username=user.username,
        display_name=user.display_name,
        role=member.role,
        created_at=member.created_at,
    ).model_dump(mode="json")


@router.get("/projects")
async def list_projects(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    keyword: str | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    stmt = select(Project)
    if not user.is_admin:
        stmt = stmt.join(ProjectMember, ProjectMember.project_id == Project.id).where(
            ProjectMember.user_id == user.id
        )
    if status_filter:
        stmt = stmt.where(Project.status == status_filter)
    if keyword:
        pattern = f"%{keyword}%"
        stmt = stmt.where(or_(Project.name.ilike(pattern), Project.key.ilike(pattern)))

    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = (
        await db.scalars(
            stmt.order_by(Project.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    items = [ProjectOut.model_validate(row).model_dump(mode="json") for row in rows]
    return ok({"items": items, "page": page, "page_size": page_size, "total": total})


@router.post("/projects", status_code=201)
async def create_project(
    payload: ProjectCreate,
    admin: Annotated[User, Depends(get_current_admin)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    exists = await db.scalar(select(Project).where(Project.key == payload.key))
    if exists is not None:
        raise AppError(409, "CONFLICT", "项目标识已存在")

    project = Project(
        key=payload.key,
        name=payload.name,
        description=payload.description,
        owner_id=admin.id,
        status=ProjectStatus.ACTIVE,
    )
    db.add(project)
    await db.flush()
    db.add(
        ProjectMember(
            project_id=project.id,
            user_id=admin.id,
            role=ProjectRole.OWNER,
        )
    )
    await db.commit()
    await db.refresh(project)
    return ok(ProjectOut.model_validate(project).model_dump(mode="json"))


@router.get("/projects/{project_id}")
async def get_project(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    project = await get_project_access(project_id, user, db)
    return ok(ProjectOut.model_validate(project).model_dump(mode="json"))


@router.patch("/projects/{project_id}")
async def update_project(
    project_id: UUID,
    payload: ProjectUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    project = await get_project_access(project_id, user, db, ProjectRole.OWNER)
    if payload.name is not None:
        project.name = payload.name
    if payload.description is not None:
        project.description = payload.description
    await db.commit()
    await db.refresh(project)
    return ok(ProjectOut.model_validate(project).model_dump(mode="json"))


@router.post("/projects/{project_id}/archive")
async def archive_project(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    project = await get_project_access(project_id, user, db, ProjectRole.OWNER)
    project.status = ProjectStatus.ARCHIVED
    await db.commit()
    await db.refresh(project)
    return ok(ProjectOut.model_validate(project).model_dump(mode="json"))


@router.get("/projects/{project_id}/members")
async def list_project_members(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db)
    stmt = (
        select(ProjectMember, User)
        .join(User, User.id == ProjectMember.user_id)
        .where(ProjectMember.project_id == project_id)
        .order_by(ProjectMember.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    items = [_member_out(member, member_user) for member, member_user in rows]
    return ok({"items": items, "page": 1, "page_size": len(items), "total": len(items)})


@router.post("/projects/{project_id}/members", status_code=201)
async def add_project_member(
    project_id: UUID,
    payload: MemberAdd,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.OWNER)
    target = await db.get(User, payload.user_id)
    if target is None:
        raise AppError(404, "NOT_FOUND", "用户不存在")
    existing = await db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == payload.user_id,
        )
    )
    if existing is not None:
        raise AppError(409, "CONFLICT", "用户已是项目成员")

    member = ProjectMember(
        project_id=project_id,
        user_id=payload.user_id,
        role=payload.role,
    )
    db.add(member)
    await db.commit()
    await db.refresh(member)
    return ok(_member_out(member, target))


@router.patch("/projects/{project_id}/members/{user_id}")
async def update_project_member(
    project_id: UUID,
    user_id: UUID,
    payload: MemberUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.OWNER)
    member = await db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
    )
    if member is None:
        raise AppError(404, "NOT_FOUND", "项目成员不存在")
    if member.role == ProjectRole.OWNER and payload.role != ProjectRole.OWNER:
        owner_count = await db.scalar(
            select(func.count())
            .select_from(ProjectMember)
            .where(
                ProjectMember.project_id == project_id,
                ProjectMember.role == ProjectRole.OWNER,
            )
        )
        if (owner_count or 0) <= 1:
            raise AppError(409, "CONFLICT", "项目至少保留一名负责人")
    member.role = payload.role
    await db.commit()
    target = await db.get(User, user_id)
    if target is None:
        raise AppError(404, "NOT_FOUND", "用户不存在")
    return ok(_member_out(member, target))


@router.delete("/projects/{project_id}/members/{user_id}")
async def remove_project_member(
    project_id: UUID,
    user_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.OWNER)
    member = await db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user_id,
        )
    )
    if member is None:
        raise AppError(404, "NOT_FOUND", "项目成员不存在")
    if member.role == ProjectRole.OWNER:
        owner_count = await db.scalar(
            select(func.count())
            .select_from(ProjectMember)
            .where(
                ProjectMember.project_id == project_id,
                ProjectMember.role == ProjectRole.OWNER,
            )
        )
        if (owner_count or 0) <= 1:
            raise AppError(409, "CONFLICT", "项目至少保留一名负责人")
    await db.delete(member)
    await db.commit()
    return ok(None)


def _module_node(module: Module) -> dict:
    return ModuleOut.model_validate(module).model_dump(mode="json") | {"children": []}


async def _validate_module_parent(
    project_id: UUID,
    parent_id: UUID | None,
    db: AsyncSession,
    self_id: UUID | None = None,
) -> None:
    if parent_id is None:
        return
    if self_id is not None and parent_id == self_id:
        raise AppError(422, "VALIDATION_ERROR", "父模块不能是自身")
    cursor = await db.get(Module, parent_id)
    if cursor is None or cursor.project_id != project_id:
        raise AppError(404, "NOT_FOUND", "父模块不存在")
    while cursor is not None:
        if self_id is not None and cursor.id == self_id:
            raise AppError(422, "VALIDATION_ERROR", "父模块不能是自身的子模块")
        cursor = await db.get(Module, cursor.parent_id) if cursor.parent_id else None


async def _ensure_module_name_unique(
    project_id: UUID,
    parent_id: UUID | None,
    name: str,
    db: AsyncSession,
    exclude_id: UUID | None = None,
) -> None:
    stmt = select(Module).where(Module.project_id == project_id, Module.name == name)
    stmt = stmt.where(
        Module.parent_id.is_(None) if parent_id is None else Module.parent_id == parent_id
    )
    if exclude_id is not None:
        stmt = stmt.where(Module.id != exclude_id)
    if await db.scalar(stmt) is not None:
        raise AppError(409, "CONFLICT", "同级下已存在同名模块")


@router.get("/projects/{project_id}/modules")
async def list_modules(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db)
    rows = (
        await db.scalars(
            select(Module)
            .where(Module.project_id == project_id)
            .order_by(Module.sort_order.asc(), Module.created_at.asc())
        )
    ).all()
    nodes = {module.id: _module_node(module) for module in rows}
    roots: list[dict] = []
    for module in rows:
        node = nodes[module.id]
        if module.parent_id and module.parent_id in nodes:
            nodes[module.parent_id]["children"].append(node)
        else:
            roots.append(node)
    return ok({"items": roots, "page": 1, "page_size": len(roots), "total": len(rows)})


@router.post("/projects/{project_id}/modules", status_code=201)
async def create_module(
    project_id: UUID,
    payload: ModuleCreate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.MEMBER)
    await _validate_module_parent(project_id, payload.parent_id, db)
    await _ensure_module_name_unique(project_id, payload.parent_id, payload.name, db)

    module = Module(
        project_id=project_id,
        parent_id=payload.parent_id,
        name=payload.name,
        sort_order=payload.sort_order,
    )
    db.add(module)
    await db.commit()
    await db.refresh(module)
    return ok(_module_node(module))


@router.patch("/modules/{module_id}")
async def update_module(
    module_id: UUID,
    payload: ModuleUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    module = await db.get(Module, module_id)
    if module is None:
        raise AppError(404, "NOT_FOUND", "模块不存在")
    await get_project_access(module.project_id, user, db, ProjectRole.MEMBER)

    fields = payload.model_dump(exclude_unset=True)
    new_parent_id = fields["parent_id"] if "parent_id" in fields else module.parent_id
    new_name = fields.get("name", module.name)
    await _validate_module_parent(module.project_id, new_parent_id, db, module.id)
    await _ensure_module_name_unique(
        module.project_id, new_parent_id, new_name, db, exclude_id=module.id
    )

    module.parent_id = new_parent_id
    module.name = new_name
    if fields.get("sort_order") is not None:
        module.sort_order = fields["sort_order"]
    await db.commit()
    await db.refresh(module)
    return ok(_module_node(module))


@router.delete("/modules/{module_id}")
async def delete_module(
    module_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    module = await db.get(Module, module_id)
    if module is None:
        raise AppError(404, "NOT_FOUND", "模块不存在")
    await get_project_access(module.project_id, user, db, ProjectRole.MEMBER)

    child_count = await db.scalar(
        select(func.count()).select_from(Module).where(Module.parent_id == module_id)
    )
    if (child_count or 0) > 0:
        raise AppError(409, "CONFLICT", "模块下存在子模块，无法删除")
    case_count = await db.scalar(
        select(func.count()).select_from(TestCase).where(TestCase.module_id == module_id)
    )
    if (case_count or 0) > 0:
        raise AppError(409, "CONFLICT", "模块下存在用例，无法删除")

    await db.execute(
        ApiDefinition.__table__.update()
        .where(ApiDefinition.module_id == module_id)
        .values(module_id=None)
    )
    await db.delete(module)
    await db.commit()
    return ok(None)
