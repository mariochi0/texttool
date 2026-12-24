from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models.enums import ProjectRole
from app.models.project import Project
from app.models.user import ProjectMember, User

ROLE_RANK = {
    ProjectRole.VIEWER: 1,
    ProjectRole.MEMBER: 2,
    ProjectRole.OWNER: 3,
}


async def get_project_access(
    project_id: UUID,
    user: User,
    db: AsyncSession,
    min_role: str = ProjectRole.VIEWER,
) -> Project:
    project = await db.get(Project, project_id)
    if project is None:
        raise AppError(404, "NOT_FOUND", "项目不存在")

    if user.is_admin:
        return project

    member = await db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id,
            ProjectMember.user_id == user.id,
        )
    )
    if member is None:
        raise AppError(404, "NOT_FOUND", "项目不存在")
    if ROLE_RANK.get(member.role, 0) < ROLE_RANK.get(min_role, 1):
        raise AppError(403, "FORBIDDEN", "权限不足")
    return project
