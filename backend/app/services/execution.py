from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.services.dsl import execute_case_content
from app.services.ui_runner import execute_ui_content, load_ui_elements


def _has_ui_steps(content: dict[str, Any]) -> bool:
    steps = content.get("steps") or []
    return any(
        isinstance(step, dict) and str(step.get("type", "")).startswith("ui.")
        for step in steps
    )


async def execute_case_content_dispatch(
    content: dict[str, Any],
    *,
    project_id: UUID,
    base_url: str,
    env_headers: dict[str, Any],
    variables: dict[str, Any],
    secret_values: set[str] | None = None,
    step_index: int | None = None,
    db: AsyncSession,
) -> list[dict[str, Any]]:
    if _has_ui_steps(content):
        elements = await load_ui_elements(project_id, db)
        return await execute_ui_content(
            content,
            base_url=base_url,
            env_headers=env_headers,
            variables=variables,
            secret_values=secret_values,
            elements=elements,
            step_index=step_index,
        )
    return await execute_case_content(
        content,
        base_url=base_url,
        env_headers=env_headers,
        variables=variables,
        secret_values=secret_values,
        step_index=step_index,
    )
