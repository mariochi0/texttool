from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class StepResult:
    step_index: int
    step_type: str
    status: str
    name: str | None = None
    duration_ms: int | None = None
    request: dict[str, Any] | None = None
    response: dict[str, Any] | None = None
    assertions: list[dict[str, Any]] = field(default_factory=list)
    extracted: dict[str, Any] = field(default_factory=dict)
    error_type: str | None = None
    error_message: str | None = None


class StepExecutor(Protocol):
    async def execute(self, step: dict[str, Any], context: dict[str, Any]) -> StepResult: ...
