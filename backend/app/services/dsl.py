import asyncio
import json
import re
import time
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.core.errors import AppError

HTTP_METHODS = {"GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"}
ASSERT_OPS = {
    "eq",
    "ne",
    "contains",
    "not_contains",
    "regex",
    "in",
    "not_in",
    "not_empty",
    "empty",
    "gt",
    "gte",
    "lt",
    "lte",
}
VARIABLE_PATTERN = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
SENSITIVE_HEADER_HINTS = (
    "authorization",
    "cookie",
    "token",
    "secret",
    "password",
    "api-key",
    "apikey",
)
MAX_LOG_BODY = 20000


class RunnerError(Exception):
    def __init__(self, error_type: str, message: str) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.message = message


class AssertionSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["status", "header", "json", "text", "variable"]
    path: str | None = None
    op: str
    value: Any = None

    @field_validator("op")
    @classmethod
    def _validate_op(cls, value: str) -> str:
        if value not in ASSERT_OPS:
            raise ValueError(f"不支持的断言操作符: {value}")
        return value

    @model_validator(mode="after")
    def _validate_path(self) -> "AssertionSpec":
        if self.source in ("header", "json", "variable") and not (self.path or "").strip():
            raise ValueError(f"断言来源 {self.source} 必须提供 path")
        if self.source == "variable":
            self.path = (self.path or "").strip()
        return self


class StepSpec(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    type: Literal[
        "http",
        "wait",
        "ui.goto",
        "ui.fill",
        "ui.click",
        "ui.press",
        "ui.wait",
        "ui.assert_visible",
        "ui.assert_text",
        "ui.assert_url",
        "ui.screenshot",
    ]
    name: str | None = Field(default=None, max_length=255)
    method: str | None = None
    url: str | None = None
    headers: dict[str, Any] = Field(default_factory=dict)
    params: dict[str, Any] = Field(default_factory=dict)
    json_body: Any | None = Field(default=None, alias="json")
    data: Any | None = None
    timeout_ms: int = Field(default=10000, ge=100, le=60000)
    follow_redirects: bool = True
    verify: bool = True
    duration_ms: int | None = Field(default=None, ge=0, le=60000)
    extract: dict[str, str] = Field(default_factory=dict)
    assertions: list[AssertionSpec] = Field(default_factory=list)
    element: str | None = Field(default=None, max_length=255)
    selector: str | None = Field(default=None, max_length=512)
    value: Any | None = None
    op: str | None = None
    key: str | None = Field(default=None, max_length=64)

    @field_validator("element", "selector")
    @classmethod
    def _strip_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None

    @model_validator(mode="after")
    def _validate_step(self) -> "StepSpec":
        if self.type == "http":
            method = (self.method or "").upper()
            if method not in HTTP_METHODS:
                raise ValueError(f"不支持的 HTTP 方法: {self.method}")
            self.method = method
            if not (self.url or "").strip():
                raise ValueError("http 步骤必须提供 url")
        elif self.type in ("wait", "ui.wait"):
            if self.duration_ms is None:
                raise ValueError("wait 步骤必须提供 duration_ms")
        elif self.type == "ui.goto":
            if not (self.url or "").strip():
                raise ValueError("ui.goto 步骤必须提供 url")
        elif self.type in ("ui.fill", "ui.click", "ui.assert_visible", "ui.assert_text"):
            if not (self.element or self.selector):
                raise ValueError(f"{self.type} 步骤必须提供 element 或 selector")
            if self.type == "ui.fill" and self.value is None:
                raise ValueError("ui.fill 步骤必须提供 value")
            if self.type == "ui.assert_text":
                if self.value is None:
                    raise ValueError("ui.assert_text 步骤必须提供 value")
                self.op = self.op or "contains"
                if self.op not in ASSERT_OPS:
                    raise ValueError(f"不支持的断言操作符: {self.op}")
        elif self.type == "ui.press":
            if not self.key:
                raise ValueError("ui.press 步骤必须提供 key")
        elif self.type == "ui.assert_url":
            if self.value is None:
                raise ValueError("ui.assert_url 步骤必须提供 value")
            self.op = self.op or "contains"
            if self.op not in ASSERT_OPS:
                raise ValueError(f"不支持的断言操作符: {self.op}")
        return self


class CaseContent(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    version: int = Field(default=1, ge=1, le=100)
    steps: list[StepSpec] = Field(default_factory=list, max_length=100)
    variables: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_mixed_steps(self) -> "CaseContent":
        has_ui = any(step.type.startswith("ui.") for step in self.steps)
        has_http = any(step.type == "http" for step in self.steps)
        if has_ui and has_http:
            raise ValueError("同一用例暂不支持混合接口步骤和 UI 步骤")
        return self


def validate_case_content(content: Any) -> dict[str, Any]:
    if not isinstance(content, dict):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "用例 DSL 必须是 JSON 对象",
            details={"errors": [{"loc": "", "msg": "content 必须是对象"}]},
        )
    try:
        parsed = CaseContent.model_validate(content)
    except ValidationError as exc:
        errors = [
            {
                "loc": ".".join(str(part) for part in item.get("loc", ())),
                "msg": str(item.get("msg", "")),
                "type": str(item.get("type", "")),
            }
            for item in exc.errors(include_url=False)
        ]
        first = errors[0] if errors else {"loc": "", "msg": "DSL 校验失败"}
        location = f" ({first['loc']})" if first.get("loc") else ""
        raise AppError(
            422,
            "VALIDATION_ERROR",
            f"用例 DSL 校验失败{location}: {first['msg']}",
            details={"errors": errors},
        ) from exc
    return parsed.model_dump(mode="json", by_alias=True, exclude_none=True)


def _resolve_variables(value: Any, variables: dict[str, Any]) -> Any:
    if isinstance(value, str):
        full_match = VARIABLE_PATTERN.fullmatch(value.strip())
        if full_match:
            key = full_match.group(1)
            if key not in variables:
                raise RunnerError("variables", f"未定义变量: {key}")
            return variables[key]

        def replace(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in variables:
                raise RunnerError("variables", f"未定义变量: {key}")
            resolved = variables[key]
            if isinstance(resolved, (dict, list)):
                return json.dumps(resolved, ensure_ascii=False)
            return "" if resolved is None else str(resolved)

        return VARIABLE_PATTERN.sub(replace, value)
    if isinstance(value, dict):
        return {str(k): _resolve_variables(v, variables) for k, v in value.items()}
    if isinstance(value, list):
        return [_resolve_variables(item, variables) for item in value]
    return value


def _mask_text(text: str, secret_values: set[str]) -> str:
    masked = text
    for secret in secret_values:
        if secret:
            masked = masked.replace(secret, "******")
    return masked


def _mask_obj(value: Any, secret_values: set[str]) -> Any:
    if isinstance(value, str):
        return _mask_text(value, secret_values)
    if isinstance(value, dict):
        return {key: _mask_obj(item, secret_values) for key, item in value.items()}
    if isinstance(value, list):
        return [_mask_obj(item, secret_values) for item in value]
    return value


def _mask_headers(headers: dict[str, str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for key, value in headers.items():
        lower = key.lower()
        if any(hint in lower for hint in SENSITIVE_HEADER_HINTS):
            result[key] = "******"
        else:
            result[key] = value
    return result


def _extract_json_path(data: Any, path: str) -> Any:
    raw = path.strip()
    if raw in ("", "$"):
        return data
    if not raw.startswith("$"):
        raw = "$." + raw
    current = data
    index = 1
    length = len(raw)
    while index < length:
        char = raw[index]
        if char == ".":
            index += 1
            match = re.match(r"[^.[\]]+", raw[index:])
            if match is None:
                raise RunnerError("extract", f"无效的 JSON 路径: {path}")
            key = match.group(0)
            index += len(key)
            if isinstance(current, dict) and key in current:
                current = current[key]
            elif isinstance(current, list) and key.isdigit() and int(key) < len(current):
                current = current[int(key)]
            else:
                raise RunnerError("extract", f"JSON 路径不存在: {path}")
        elif char == "[":
            end = raw.find("]", index)
            if end == -1:
                raise RunnerError("extract", f"无效的 JSON 路径: {path}")
            token = raw[index + 1 : end].strip().strip("'\"")
            index = end + 1
            if token.isdigit():
                pos = int(token)
                if not isinstance(current, list) or pos >= len(current):
                    raise RunnerError("extract", f"JSON 路径不存在: {path}")
                current = current[pos]
            elif isinstance(current, dict) and token in current:
                current = current[token]
            else:
                raise RunnerError("extract", f"JSON 路径不存在: {path}")
        else:
            raise RunnerError("extract", f"无效的 JSON 路径: {path}")
    return current


def _read_source(
    source: str,
    path: str | None,
    *,
    status_code: int,
    headers: httpx.Headers,
    json_data: Any,
    has_json: bool,
    text: str,
    variables: dict[str, Any],
) -> tuple[bool, Any]:
    if source == "status":
        return True, status_code
    if source == "text":
        return True, text
    if source == "header":
        name = (path or "").strip()
        if name in headers:
            return True, headers[name]
        for key, value in headers.items():
            if key.lower() == name.lower():
                return True, value
        return False, None
    if source == "variable":
        key = (path or "").strip()
        return (True, variables[key]) if key in variables else (False, None)
    if source == "json":
        if not has_json:
            return False, None
        try:
            return True, _extract_json_path(json_data, path or "$")
        except RunnerError:
            return False, None
    return False, None


def _compare(actual: Any, op: str, expected: Any) -> bool:
    if op == "eq":
        if actual == expected:
            return True
        return str(actual) == str(expected)
    if op == "ne":
        return not _compare(actual, "eq", expected)
    if op == "not_empty":
        return actual not in (None, "", [], {})
    if op == "empty":
        return actual in (None, "", [], {})
    if op == "contains":
        if isinstance(actual, (str, list, dict)):
            try:
                return expected in actual
            except TypeError:
                return str(expected) in str(actual)
        return False
    if op == "not_contains":
        return not _compare(actual, "contains", expected)
    if op == "regex":
        try:
            return re.search(str(expected), str(actual)) is not None
        except re.error:
            return False
    if op == "in":
        try:
            return actual in expected
        except TypeError:
            return False
    if op == "not_in":
        return not _compare(actual, "in", expected)
    if op in ("gt", "gte", "lt", "lte"):
        try:
            left = float(actual)
            right = float(expected)
        except (TypeError, ValueError):
            return False
        if op == "gt":
            return left > right
        if op == "gte":
            return left >= right
        if op == "lt":
            return left < right
        return left <= right
    return False


def _resolve_extract_path(expression: str, variables: dict[str, Any]) -> str:
    resolved = _resolve_variables(expression, variables)
    return str(resolved)


def _extract_value(
    expression: str,
    *,
    status_code: int,
    headers: httpx.Headers,
    json_data: Any,
    has_json: bool,
    text: str,
) -> Any:
    raw = expression.strip()
    if raw.startswith("header:"):
        name = raw[len("header:") :].strip()
        if name in headers:
            return headers[name]
        for key, value in headers.items():
            if key.lower() == name.lower():
                return value
        raise RunnerError("extract", f"响应头不存在: {name}")
    if raw == "status":
        return status_code
    if raw in ("text", "body"):
        return text
    if raw.startswith("json:"):
        raw = raw[len("json:") :]
    if not has_json:
        raise RunnerError("extract", "响应不是 JSON，无法提取")
    try:
        return _extract_json_path(json_data, raw)
    except RunnerError as exc:
        raise RunnerError("extract", f"提取失败: {exc.message}") from exc


def _step_request_preview(
    method: str,
    url: str,
    headers: dict[str, str],
    params: dict[str, Any],
    body: Any,
) -> dict[str, Any]:
    preview: dict[str, Any] = {
        "method": method,
        "url": url,
        "headers": _mask_headers(headers),
    }
    if params:
        preview["params"] = params
    if body is not None:
        serialized = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
        preview["body"] = serialized[:MAX_LOG_BODY]
    return preview


async def execute_case_content(
    content: dict[str, Any],
    *,
    base_url: str,
    env_headers: dict[str, Any],
    variables: dict[str, Any],
    secret_values: set[str] | None = None,
    step_index: int | None = None,
) -> list[dict[str, Any]]:
    parsed = CaseContent.model_validate(content)
    secrets = secret_values or set()
    run_variables: dict[str, Any] = dict(variables)
    if "base_url" not in run_variables:
        run_variables["base_url"] = base_url.rstrip("/")

    results: list[dict[str, Any]] = []
    failed = False
    steps = parsed.steps
    last_index = len(steps) - 1
    if step_index is not None:
        last_index = min(step_index, last_index)

    async with httpx.AsyncClient() as client:
        for index, step in enumerate(steps):
            if failed or index > last_index:
                results.append(
                    {
                        "step_index": index,
                        "step_type": step.type,
                        "name": step.name,
                        "status": "skipped",
                        "duration_ms": 0,
                        "error_type": None,
                        "error_message": "前序步骤失败或未选中该步骤，已跳过",
                    }
                )
                continue

            started = time.perf_counter()
            result: dict[str, Any] = {
                "step_index": index,
                "step_type": step.type,
                "name": step.name or f"{index + 1}. {step.type}",
                "status": "success",
                "duration_ms": 0,
                "request_json": None,
                "response_json": None,
                "assertions_json": [],
                "extracted_json": {},
                "error_type": None,
                "error_message": None,
                "log_text": None,
            }

            if step.type == "wait":
                await asyncio.sleep((step.duration_ms or 0) / 1000)
                result["duration_ms"] = int((time.perf_counter() - started) * 1000)
                results.append(result)
                continue

            try:
                url = str(_resolve_variables(step.url or "", run_variables))
                if not url.startswith(("http://", "https://")):
                    raise RunnerError("script", f"请求地址必须以 http:// 或 https:// 开头: {url}")
                method = (step.method or "GET").upper()
                headers_raw: dict[str, Any] = {}
                headers_raw.update(env_headers or {})
                headers_raw.update(step.headers or {})
                headers = {
                    str(key): str(_resolve_variables(value, run_variables))
                    for key, value in headers_raw.items()
                }
                params = _resolve_variables(step.params or {}, run_variables)
                body = (
                    _resolve_variables(step.json_body, run_variables)
                    if step.json_body is not None
                    else _resolve_variables(step.data, run_variables)
                    if step.data is not None
                    else None
                )
                result["request_json"] = _mask_obj(
                    _step_request_preview(method, url, headers, params, body),
                    secrets,
                )
                request_kwargs: dict[str, Any] = {
                    "method": method,
                    "url": url,
                    "headers": headers,
                    "params": params,
                    "timeout": step.timeout_ms / 1000,
                    "follow_redirects": step.follow_redirects,
                }
                if step.json_body is not None:
                    request_kwargs["json"] = body
                elif step.data is not None:
                    request_kwargs["data"] = body
                if step.verify:
                    response = await client.request(**request_kwargs)
                else:
                    async with httpx.AsyncClient(verify=False) as insecure_client:
                        response = await insecure_client.request(**request_kwargs)

                text = response.text
                json_data: Any = None
                has_json = False
                try:
                    json_data = response.json()
                    has_json = True
                except ValueError:
                    has_json = False
                response_preview: dict[str, Any] = {
                    "status": response.status_code,
                    "headers": dict(response.headers),
                    "body": text[:MAX_LOG_BODY],
                    "truncated": len(text) > MAX_LOG_BODY,
                }
                if has_json:
                    response_preview["json"] = _mask_obj(json_data, secrets)
                result["response_json"] = response_preview
                result["log_text"] = _mask_text(
                    f"{method} {url} -> {response.status_code} ({len(text)} bytes)",
                    secrets,
                )

                assertion_results: list[dict[str, Any]] = []
                all_passed = True
                for assertion in step.assertions:
                    found, actual = _read_source(
                        assertion.source,
                        assertion.path,
                        status_code=response.status_code,
                        headers=response.headers,
                        json_data=json_data,
                        has_json=has_json,
                        text=text,
                        variables=run_variables,
                    )
                    expected = _resolve_variables(assertion.value, run_variables)
                    passed = found and _compare(actual, assertion.op, expected)
                    assertion_results.append(
                        {
                            "source": assertion.source,
                            "path": assertion.path,
                            "op": assertion.op,
                            "expected": expected,
                            "actual": actual if found else "<缺失>",
                            "passed": passed,
                        }
                    )
                    if not passed:
                        all_passed = False
                result["assertions_json"] = assertion_results

                extracted: dict[str, Any] = {}
                for key, expression in (step.extract or {}).items():
                    expr = _resolve_extract_path(expression, run_variables)
                    value = _extract_value(
                        expr,
                        status_code=response.status_code,
                        headers=response.headers,
                        json_data=json_data,
                        has_json=has_json,
                        text=text,
                    )
                    extracted[key] = value
                    run_variables[key] = value
                result["extracted_json"] = _mask_obj(extracted, secrets)

                if not all_passed:
                    failed_assertion = next(
                        item for item in assertion_results if not item["passed"]
                    )
                    result["status"] = "failed"
                    result["error_type"] = "assertion"
                    result["error_message"] = (
                        f"断言失败: {failed_assertion['source']} "
                        f"{failed_assertion['path'] or ''} "
                        f"{failed_assertion['op']} {failed_assertion['expected']} "
                        f"(实际: {failed_assertion['actual']})"
                    )
                    failed = True
            except httpx.TimeoutException:
                result["status"] = "timeout"
                result["error_type"] = "timeout"
                result["error_message"] = f"请求超时（{step.timeout_ms}ms）"
                failed = True
            except httpx.HTTPError as exc:
                result["status"] = "error"
                result["error_type"] = "network"
                result["error_message"] = _mask_text(f"请求异常: {exc}", secrets)
                failed = True
            except RunnerError as exc:
                result["status"] = "error"
                result["error_type"] = exc.error_type
                result["error_message"] = _mask_text(exc.message, secrets)
                failed = True
            except Exception as exc:  # noqa: BLE001
                result["status"] = "error"
                result["error_type"] = "internal"
                result["error_message"] = _mask_text(f"执行异常: {exc}", secrets)
                failed = True

            result["duration_ms"] = int((time.perf_counter() - started) * 1000)
            results.append(result)

    return results
