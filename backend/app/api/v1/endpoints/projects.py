from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_admin, get_current_user, not_implemented
from app.api.permissions import get_project_access
from app.core.errors import AppError
from app.db.session import get_db
from app.models.enums import ProjectRole, ProjectStatus
from app.models.project import Project
from app.models.user import ProjectMember, User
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


@router.get("/projects/{project_id}/modules")
async def list_modules(project_id: UUID):
    not_implemented("list modules")


@router.post("/projects/{project_id}/modules")
async def create_module(project_id: UUID):
    not_implemented("create module")


@router.patch("/modules/{module_id}")
async def update_module(module_id: UUID):
    not_implemented("update module")


@router.delete("/modules/{module_id}")
async def delete_module(module_id: UUID):
    not_implemented("delete module")
