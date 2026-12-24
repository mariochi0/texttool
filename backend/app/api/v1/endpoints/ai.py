import json
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, not_implemented
from app.api.permissions import get_project_access
from app.core.crypto import encrypt_value
from app.core.errors import AppError
from app.db.session import get_db
from app.models.ai import AiConfig, AiSuggestion
from app.models.api_definition import ApiDefinition
from app.models.enums import (
    AiSuggestionStatus,
    AiSuggestionType,
    CaseSource,
    CaseStatus,
    ProjectRole,
)
from app.models.execution import Execution, StepResult
from app.models.module import Module
from app.models.test_case import CaseVersion, TestCase
from app.models.user import User
from app.schemas.ai import (
    AiConfigOut,
    AiConfigUpdate,
    CaseDraftRequest,
    StepDraftRequest,
    SuggestionAccept,
    SuggestionFeedback,
    SuggestionOut,
    SuggestionReject,
    SuggestionUpdate,
    TriageRequest,
)
from app.schemas.common import ok
from app.services.ai import (
    CASE_DRAFT_PROMPT_VERSION,
    CASE_DRAFT_SYSTEM_PROMPT,
    STEP_DRAFT_PROMPT_VERSION,
    STEP_DRAFT_SYSTEM_PROMPT,
    TRIAGE_CATEGORIES,
    TRIAGE_PROMPT_VERSION,
    TRIAGE_SYSTEM_PROMPT,
    api_brief,
    call_openai_compatible,
    generate_case_drafts_internal,
    generate_step_draft_internal,
    normalize_confidence,
    triage_failure_internal,
)
from app.services.dsl import validate_case_content

router = APIRouter()


async def _get_config(project_id: UUID, db: AsyncSession) -> AiConfig | None:
    return await db.scalar(
        select(AiConfig).where(AiConfig.project_id == project_id).limit(1)
    )


def _config_out(config: AiConfig | None) -> dict:
    if config is None:
        return AiConfigOut(
            provider="internal",
            base_url="",
            model="internal-rule-v1",
            api_key_set=False,
            api_key_masked=None,
            enabled=False,
            params_json={},
            updated_at=None,
        ).model_dump(mode="json")
    key_set = bool(config.api_key_encrypted)
    return AiConfigOut(
        provider=config.provider,
        base_url=config.base_url,
        model=config.model,
        api_key_set=key_set,
        api_key_masked="******" if key_set else None,
        enabled=config.enabled,
        params_json=config.params_json or {},
        updated_at=config.updated_at,
    ).model_dump(mode="json")


async def _require_enabled_config(project_id: UUID, db: AsyncSession) -> AiConfig:
    config = await _get_config(project_id, db)
    if config is None or not config.enabled:
        raise AppError(503, "AI_DISABLED", "项目未开启 AI，请先在 AI 助手中配置并启用")
    return config


async def _get_suggestion(
    suggestion_id: UUID,
    user: User,
    db: AsyncSession,
    min_role: str = ProjectRole.VIEWER,
) -> AiSuggestion:
    suggestion = await db.get(AiSuggestion, suggestion_id)
    if suggestion is None:
        raise AppError(404, "NOT_FOUND", "AI 建议不存在")
    await get_project_access(suggestion.project_id, user, db, min_role)
    return suggestion


def _suggestion_out(suggestion: AiSuggestion) -> dict:
    return SuggestionOut.model_validate(suggestion).model_dump(mode="json")


async def _fetch_apis(
    project_id: UUID, api_ids: list[UUID], db: AsyncSession
) -> list[ApiDefinition]:
    unique_ids = list(dict.fromkeys(api_ids))
    rows = (
        await db.scalars(
            select(ApiDefinition).where(
                ApiDefinition.project_id == project_id, ApiDefinition.id.in_(unique_ids)
            )
        )
    ).all()
    by_id = {row.id: row for row in rows}
    missing = [str(api_id) for api_id in unique_ids if api_id not in by_id]
    if missing:
        raise AppError(404, "NOT_FOUND", f"接口定义不存在：{', '.join(missing)}")
    return [by_id[api_id] for api_id in unique_ids]


@router.get("/projects/{project_id}/ai/config")
async def get_ai_config(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.OWNER)
    config = await _get_config(project_id, db)
    return ok(_config_out(config))


@router.put("/projects/{project_id}/ai/config")
async def update_ai_config(
    project_id: UUID,
    payload: AiConfigUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.OWNER)
    config = await _get_config(project_id, db)
    if config is None:
        config = AiConfig(project_id=project_id)
        db.add(config)
    config.provider = payload.provider
    config.base_url = payload.base_url if payload.provider == "openai_compatible" else ""
    config.model = payload.model
    config.enabled = payload.enabled
    config.params_json = payload.params_json
    config.updated_by = user.id
    if payload.api_key and payload.api_key not in {"******"}:
        config.api_key_encrypted = encrypt_value(payload.api_key.strip())
    await db.commit()
    await db.refresh(config)
    return ok(_config_out(config))


@router.post("/projects/{project_id}/ai/case-drafts")
async def generate_case_drafts(
    project_id: UUID,
    payload: CaseDraftRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.MEMBER)
    config = await _require_enabled_config(project_id, db)
    apis = await _fetch_apis(project_id, payload.api_definition_ids, db)

    if config.provider == "internal":
        drafts = generate_case_drafts_internal(
            apis, payload.count_per_api, payload.instructions
        )
        prompt_version = CASE_DRAFT_PROMPT_VERSION
    else:
        user_prompt = json.dumps(
            {
                "apis": [api_brief(api) for api in apis],
                "count_per_api": payload.count_per_api,
                "instructions": payload.instructions or "",
            },
            ensure_ascii=False,
        )
        result = await call_openai_compatible(config, CASE_DRAFT_SYSTEM_PROMPT, user_prompt)
        raw_items = result.get("suggestions")
        if not isinstance(raw_items, list) or not raw_items:
            raise AppError(503, "AI_MODEL_ERROR", "模型未返回用例草稿")
        drafts = []
        for item in raw_items:
            if not isinstance(item, dict) or not isinstance(item.get("content"), dict):
                raise AppError(503, "AI_MODEL_ERROR", "模型返回的用例草稿缺少 content")
            try:
                content = validate_case_content(item["content"])
            except Exception as exc:  # noqa: BLE001
                raise AppError(503, "AI_MODEL_ERROR", f"模型生成的 DSL 不合法：{exc}") from exc
            drafts.append(
                {
                    "name": str(item.get("name") or "AI 用例草稿")[:255],
                    "priority": str(item.get("priority") or "P2"),
                    "rationale": item.get("rationale"),
                    "confidence": item.get("confidence"),
                    "content": content,
                }
            )
        prompt_version = CASE_DRAFT_PROMPT_VERSION

    suggestions: list[AiSuggestion] = []
    for draft in drafts:
        priority = draft.get("priority")
        if priority not in {"P0", "P1", "P2", "P3"}:
            priority = "P2"
        suggestion = AiSuggestion(
            project_id=project_id,
            type=AiSuggestionType.CASE_DRAFT,
            status=AiSuggestionStatus.GENERATED,
            input_ref={
                "api_definition_ids": [str(api.id) for api in apis],
                "count_per_api": payload.count_per_api,
                "instructions": payload.instructions,
            },
            output_json={
                "name": str(draft.get("name") or "AI 用例草稿")[:255],
                "priority": priority,
                "content": draft["content"],
            },
            rationale=draft.get("rationale"),
            confidence=normalize_confidence(draft.get("confidence"), 0.7),
            model=config.model,
            model_params=config.params_json or {},
            prompt_version=prompt_version,
            created_by=user.id,
        )
        db.add(suggestion)
        suggestions.append(suggestion)
    await db.commit()
    for suggestion in suggestions:
        await db.refresh(suggestion)
    return ok({"suggestions": [_suggestion_out(item) for item in suggestions]})


@router.post("/projects/{project_id}/ai/step-drafts")
async def generate_step_drafts(
    project_id: UUID,
    payload: StepDraftRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await get_project_access(project_id, user, db, ProjectRole.MEMBER)
    config = await _require_enabled_config(project_id, db)
    apis = (
        await _fetch_apis(project_id, payload.api_definition_ids, db)
        if payload.api_definition_ids
        else []
    )

    if config.provider == "internal":
        draft = generate_step_draft_internal(payload.description, apis)
        prompt_version = STEP_DRAFT_PROMPT_VERSION
    else:
        user_prompt = json.dumps(
            {
                "description": payload.description,
                "apis": [api_brief(api) for api in apis],
            },
            ensure_ascii=False,
        )
        result = await call_openai_compatible(config, STEP_DRAFT_SYSTEM_PROMPT, user_prompt)
        if not isinstance(result.get("content"), dict):
            raise AppError(503, "AI_MODEL_ERROR", "模型未返回合法步骤草稿")
        try:
            content = validate_case_content(result["content"])
        except Exception as exc:  # noqa: BLE001
            raise AppError(503, "AI_MODEL_ERROR", f"模型生成的 DSL 不合法：{exc}") from exc
        draft = {
            "name": str(result.get("name") or "步骤草稿")[:255],
            "rationale": result.get("rationale"),
            "confidence": result.get("confidence"),
            "content": content,
        }
        prompt_version = STEP_DRAFT_PROMPT_VERSION

    suggestion = AiSuggestion(
        project_id=project_id,
        type=AiSuggestionType.STEP_DRAFT,
        status=AiSuggestionStatus.GENERATED,
        input_ref={
            "description": payload.description,
            "api_definition_ids": [str(api.id) for api in apis],
        },
        output_json={
            "name": str(draft.get("name") or "步骤草稿")[:255],
            "priority": "P2",
            "content": draft["content"],
        },
        rationale=draft.get("rationale"),
        confidence=normalize_confidence(draft.get("confidence"), 0.6),
        model=config.model,
        model_params=config.params_json or {},
        prompt_version=prompt_version,
        created_by=user.id,
    )
    db.add(suggestion)
    await db.commit()
    await db.refresh(suggestion)
    return ok({"suggestion": _suggestion_out(suggestion)})


@router.post("/projects/{project_id}/ai/test-points")
async def generate_test_points(project_id: UUID):
    not_implemented("generate test points")


@router.post("/executions/{execution_id}/ai/triage")
async def triage_execution_failure(
    execution_id: UUID,
    payload: TriageRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    execution = await db.get(Execution, execution_id)
    if execution is None:
        raise AppError(404, "NOT_FOUND", "执行记录不存在")
    await get_project_access(execution.project_id, user, db, ProjectRole.MEMBER)
    config = await _require_enabled_config(execution.project_id, db)

    steps = list(
        (
            await db.scalars(
                select(StepResult)
                .where(StepResult.execution_id == execution_id)
                .order_by(StepResult.step_index.asc())
            )
        ).all()
    )
    failing_step: StepResult | None = None
    if payload.step_result_id is not None:
        failing_step = next((step for step in steps if step.id == payload.step_result_id), None)
        if failing_step is None:
            raise AppError(404, "NOT_FOUND", "步骤结果不存在")
    else:
        failing_step = next(
            (step for step in steps if step.status not in {"success", "skipped"}), None
        )
        if failing_step is None:
            raise AppError(422, "VALIDATION_ERROR", "该执行没有失败步骤，无需归因")

    if config.provider == "internal":
        triage = triage_failure_internal(execution, steps, failing_step)
        prompt_version = TRIAGE_PROMPT_VERSION
    else:
        step_briefs = [
            {
                "step_result_id": str(step.id),
                "step_index": step.step_index,
                "name": step.name,
                "type": step.step_type,
                "status": step.status,
                "error_type": step.error_type,
                "error_message": step.error_message,
                "assertions": step.assertions_json,
                "request": step.request_json,
                "response": step.response_json,
                "extracted": step.extracted_json,
            }
            for step in steps
        ]
        user_prompt = json.dumps(
            {
                "execution_status": execution.status,
                "error_message": execution.error_message,
                "failing_step_result_id": str(failing_step.id),
                "steps": step_briefs,
            },
            ensure_ascii=False,
            default=str,
        )[:12000]
        result = await call_openai_compatible(config, TRIAGE_SYSTEM_PROMPT, user_prompt)
        category = result.get("category")
        if category not in TRIAGE_CATEGORIES:
            category = "unknown"
        triage = {
            "category": category,
            "summary": str(result.get("summary") or "模型未提供摘要")[:1000],
            "confidence": result.get("confidence"),
            "evidence": result.get("evidence") if isinstance(result.get("evidence"), list) else [],
            "suggestions": result.get("suggestions")
            if isinstance(result.get("suggestions"), list)
            else [],
        }
        prompt_version = TRIAGE_PROMPT_VERSION

    suggestion = AiSuggestion(
        project_id=execution.project_id,
        case_id=execution.case_id,
        type=AiSuggestionType.TRIAGE,
        status=AiSuggestionStatus.GENERATED,
        input_ref={
            "execution_id": str(execution.id),
            "step_result_id": str(failing_step.id),
        },
        output_json={
            "category": triage["category"],
            "summary": triage["summary"],
            "evidence": triage.get("evidence") or [],
            "suggestions": triage.get("suggestions") or [],
        },
        rationale=triage["summary"],
        confidence=normalize_confidence(triage.get("confidence"), 0.6),
        model=config.model,
        model_params=config.params_json or {},
        prompt_version=prompt_version,
        created_by=user.id,
    )
    db.add(suggestion)
    await db.commit()
    await db.refresh(suggestion)
    return ok({"suggestion": _suggestion_out(suggestion)})


@router.get("/projects/{project_id}/ai/suggestions")
async def list_ai_suggestions(
    project_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    type: str | None = None,
    status: str | None = None,
    case_id: UUID | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
):
    await get_project_access(project_id, user, db)
    stmt = select(AiSuggestion).where(AiSuggestion.project_id == project_id)
    if type:
        stmt = stmt.where(AiSuggestion.type == type)
    if status:
        stmt = stmt.where(AiSuggestion.status == status)
    if case_id is not None:
        stmt = stmt.where(AiSuggestion.case_id == case_id)
    total = await db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = list(
        (
            await db.scalars(
                stmt.order_by(AiSuggestion.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).all()
    )
    items = [_suggestion_out(row) for row in rows]
    return ok({"items": items, "page": page, "page_size": page_size, "total": total})


@router.get("/ai/suggestions/{suggestion_id}")
async def get_ai_suggestion(
    suggestion_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    suggestion = await _get_suggestion(suggestion_id, user, db)
    return ok(_suggestion_out(suggestion))


@router.patch("/ai/suggestions/{suggestion_id}")
async def update_ai_suggestion(
    suggestion_id: UUID,
    payload: SuggestionUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    suggestion = await _get_suggestion(suggestion_id, user, db, ProjectRole.MEMBER)
    if suggestion.status in {AiSuggestionStatus.ACCEPTED, AiSuggestionStatus.REJECTED}:
        raise AppError(409, "CONFLICT", "已处理的建议不能修改")
    if payload.output_json is not None:
        suggestion.output_json = payload.output_json
    if payload.rationale is not None:
        suggestion.rationale = payload.rationale
    if suggestion.status == AiSuggestionStatus.GENERATED:
        suggestion.status = AiSuggestionStatus.EDITED
    await db.commit()
    await db.refresh(suggestion)
    return ok(_suggestion_out(suggestion))


async def _validate_module(project_id: UUID, module_id: UUID | None, db: AsyncSession) -> None:
    if module_id is None:
        return
    module = await db.get(Module, module_id)
    if module is None or module.project_id != project_id:
        raise AppError(404, "NOT_FOUND", "模块不存在")


@router.post("/ai/suggestions/{suggestion_id}/accept")
async def accept_ai_suggestion(
    suggestion_id: UUID,
    payload: SuggestionAccept,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    suggestion = await _get_suggestion(suggestion_id, user, db, ProjectRole.MEMBER)
    if suggestion.status in {AiSuggestionStatus.ACCEPTED, AiSuggestionStatus.REJECTED}:
        raise AppError(409, "CONFLICT", "该建议已处理")
    output = suggestion.output_json or {}
    content_raw = output.get("content")
    if not isinstance(content_raw, dict):
        raise AppError(422, "VALIDATION_ERROR", "该建议没有可采纳的用例内容")
    try:
        content = validate_case_content(content_raw)
    except Exception as exc:  # noqa: BLE001
        raise AppError(422, "VALIDATION_ERROR", f"草稿 DSL 不合法：{exc}") from exc

    meta = payload.case_meta
    priority = meta.priority if meta and meta.priority else output.get("priority", "P2")
    if priority not in {"P0", "P1", "P2", "P3"}:
        priority = "P2"
    name = (meta.name if meta and meta.name else None) or output.get("name") or "AI 用例草稿"
    name = str(name)[:255]
    raw_tags = meta.tags if meta and meta.tags is not None else output.get("tags") or ["ai"]
    tags: list[str] = []
    for item in raw_tags:
        tag = str(item).strip()[:32]
        if tag and tag not in tags:
            tags.append(tag)
        if len(tags) >= 10:
            break
    module_id = meta.module_id if meta else None
    if module_id is None and isinstance(output.get("module_id"), str):
        module_id = UUID(output["module_id"])
    await _validate_module(suggestion.project_id, module_id, db)

    now = datetime.now(UTC)
    if payload.case_id is not None:
        case = await db.get(TestCase, payload.case_id)
        if case is None or case.project_id != suggestion.project_id:
            raise AppError(404, "NOT_FOUND", "用例不存在")
        max_version = (
            await db.scalar(
                select(func.max(CaseVersion.version)).where(CaseVersion.case_id == case.id)
            )
            or 0
        )
        version = CaseVersion(
            case_id=case.id,
            version=max_version + 1,
            content_json=content,
            change_note="AI 建议采纳",
            created_by=user.id,
        )
        db.add(version)
        await db.flush()
        case.current_version_id = version.id
        case.status = CaseStatus.DRAFT
        case.source = CaseSource.AI
        case.name = name
        case.priority = priority
        case.tags = tags
        if module_id is not None:
            case.module_id = module_id
        case.updated_by = user.id
    else:
        case = TestCase(
            project_id=suggestion.project_id,
            module_id=module_id,
            type="api",
            name=name,
            priority=priority,
            tags=tags,
            status=CaseStatus.DRAFT,
            source=CaseSource.AI,
            created_by=user.id,
            updated_by=user.id,
        )
        db.add(case)
        await db.flush()
        version = CaseVersion(
            case_id=case.id,
            version=1,
            content_json=content,
            change_note="AI 建议采纳",
            created_by=user.id,
        )
        db.add(version)
        await db.flush()
        case.current_version_id = version.id

    suggestion.status = AiSuggestionStatus.ACCEPTED
    suggestion.case_id = case.id
    suggestion.reviewer_id = user.id
    suggestion.reviewed_at = now
    await db.commit()
    return ok(
        {
            "suggestion_id": str(suggestion.id),
            "status": suggestion.status,
            "case_id": str(case.id),
            "version_id": str(version.id),
        }
    )


@router.post("/ai/suggestions/{suggestion_id}/reject")
async def reject_ai_suggestion(
    suggestion_id: UUID,
    payload: SuggestionReject,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    suggestion = await _get_suggestion(suggestion_id, user, db, ProjectRole.MEMBER)
    if suggestion.status == AiSuggestionStatus.ACCEPTED:
        raise AppError(409, "CONFLICT", "已采纳的建议不能拒绝")
    suggestion.status = AiSuggestionStatus.REJECTED
    suggestion.reviewer_id = user.id
    suggestion.reviewed_at = datetime.now(UTC)
    if payload.reason:
        existing = suggestion.rationale or ""
        suggestion.rationale = f"{existing}\n拒绝原因：{payload.reason}".strip()
    await db.commit()
    await db.refresh(suggestion)
    return ok(_suggestion_out(suggestion))


@router.post("/ai/suggestions/{suggestion_id}/feedback")
async def feedback_ai_suggestion(
    suggestion_id: UUID,
    payload: SuggestionFeedback,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await _get_suggestion(suggestion_id, user, db, ProjectRole.MEMBER)
    return ok(
        {
            "recorded": True,
            "helpful": payload.helpful,
            "rating": payload.rating,
            "comment": payload.comment,
        }
    )
