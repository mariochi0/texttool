from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.permissions import get_project_access
from app.core.errors import AppError
from app.db.session import get_db
from app.models.enums import CaseStatus, ProjectRole
from app.models.environment import Environment
from app.models.module import Module
from app.models.test_case import CaseVersion, TestCase
from app.models.user import User
from app.schemas.common import ok
from app.schemas.recorder import (
    RecordingClickRequest,
    RecordingFillRequest,
    RecordingGotoRequest,
    RecordingPressRequest,
    RecordingStartRequest,
    RecordingStopRequest,
)
from app.services.dsl import validate_case_content
from app.services.recorder import RecorderSession, ensure_ui_element, recorder_manager

router = APIRouter()


async def _get_session_for_write(
    session_id: UUID,
    user: User,
    db: AsyncSession,
) -> RecorderSession:
    session = recorder_manager.get_session(str(session_id))
    await get_project_access(session.project_id, user, db, ProjectRole.MEMBER)
    # 结束只读事务，避免录制页面访问同一 SQLite 后端时被事务阻塞
    await db.commit()
    return session


async def _validate_module(project_id: UUID, module_id: UUID | None, db: AsyncSession) -> None:
    if module_id is None:
        return
    module = await db.get(Module, module_id)
    if module is None or module.project_id != project_id:
        raise AppError(404, "NOT_FOUND", "模块不存在")


@router.post("/projects/{project_id}/recordings", status_code=201)
async def start_recording(
    project_id: UUID,
    payload: RecordingStartRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.MEMBER)
    await _validate_module(project_id, payload.module_id, db)

    environment: Environment | None = None
    if payload.env_id is not None:
        environment = await db.get(Environment, payload.env_id)
        if environment is None or environment.project_id != project_id:
            raise AppError(404, "NOT_FOUND", "环境不存在")
    else:
        environment = await db.scalar(
            select(Environment)
            .where(Environment.project_id == project_id)
            .order_by(Environment.is_default.desc(), Environment.created_at.asc())
            .limit(1)
        )

    base_url = (payload.base_url or (environment.base_url if environment else "")).strip()
    if not base_url:
        raise AppError(422, "VALIDATION_ERROR", "缺少目标地址，请先配置环境或填写起始 URL")
    if not base_url.startswith(("http://", "https://")):
        raise AppError(422, "VALIDATION_ERROR", "目标地址必须以 http:// 或 https:// 开头")

    state = await recorder_manager.start(
        project_id=project_id,
        module_id=payload.module_id,
        user_id=user.id,
        base_url=base_url.rstrip("/"),
        start_url=payload.url,
        env_headers=(environment.headers_json if environment else {}) or {},
    )
    return ok(state)


@router.get("/recordings/{session_id}")
async def get_recording(
    session_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    session = await _get_session_for_write(session_id, user, db)
    return ok(await recorder_manager.get_state(session))


@router.post("/recordings/{session_id}/click")
async def record_click(
    session_id: UUID,
    payload: RecordingClickRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    session = await _get_session_for_write(session_id, user, db)

    async def resolver(info: dict[str, Any]) -> dict[str, Any]:
        return await ensure_ui_element(
            session.project_id, session.module_id, user.id, info, db
        )

    return ok(await recorder_manager.click(session, payload.x, payload.y, resolver))


@router.post("/recordings/{session_id}/fill")
async def record_fill(
    session_id: UUID,
    payload: RecordingFillRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    session = await _get_session_for_write(session_id, user, db)

    async def resolver(info: dict[str, Any]) -> dict[str, Any]:
        return await ensure_ui_element(
            session.project_id, session.module_id, user.id, info, db
        )

    return ok(
        await recorder_manager.fill(session, payload.x, payload.y, payload.value, resolver)
    )


@router.post("/recordings/{session_id}/goto")
async def record_goto(
    session_id: UUID,
    payload: RecordingGotoRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    session = await _get_session_for_write(session_id, user, db)
    return ok(await recorder_manager.goto(session, payload.url))


@router.post("/recordings/{session_id}/press")
async def record_press(
    session_id: UUID,
    payload: RecordingPressRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    session = await _get_session_for_write(session_id, user, db)
    return ok(await recorder_manager.press(session, payload.key))


@router.post("/recordings/{session_id}/undo")
async def undo_recording(
    session_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    session = await _get_session_for_write(session_id, user, db)
    return ok(await recorder_manager.undo(session))


@router.post("/recordings/{session_id}/stop")
async def stop_recording(
    session_id: UUID,
    payload: RecordingStopRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    session = await _get_session_for_write(session_id, user, db)
    steps = list(session.steps)
    elements = list(session.elements)
    project_id = session.project_id

    if payload.create_case:
        await _validate_module(project_id, payload.module_id, db)
        case_name = (payload.case_name or "").strip() or (
            f"录制用例 {datetime.now(UTC).strftime('%m-%d %H:%M')}"
        )
        content = validate_case_content({"version": 1, "steps": steps})

    await recorder_manager.close(session)

    if not payload.create_case:
        return ok({"case": None, "steps": steps, "elements": elements})

    case = TestCase(
        project_id=project_id,
        module_id=payload.module_id,
        type="ui",
        name=case_name,
        description=(payload.description or "").strip() or None,
        priority=payload.priority,
        tags=["recorded"],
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
        change_note="录制生成",
        created_by=user.id,
    )
    db.add(version)
    await db.flush()
    case.current_version_id = version.id
    await db.commit()
    await db.refresh(case)
    return ok(
        {
            "case": {
                "id": str(case.id),
                "name": case.name,
                "status": case.status,
                "module_id": str(case.module_id) if case.module_id else None,
                "version": 1,
                "step_count": len(steps),
            },
            "steps": steps,
            "elements": elements,
        }
    )
