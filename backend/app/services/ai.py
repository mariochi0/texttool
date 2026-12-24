# ruff: noqa: E501
import json
import re
from typing import Any

import httpx

from app.core.errors import AppError
from app.services.dsl import validate_case_content

CASE_DRAFT_PROMPT_VERSION = "case_draft_v1"
STEP_DRAFT_PROMPT_VERSION = "step_draft_v1"
TRIAGE_PROMPT_VERSION = "triage_v1"

TRIAGE_CATEGORIES = {"product_defect", "script_issue", "env_issue", "data_issue", "unknown"}

CASE_DRAFT_SYSTEM_PROMPT = """你是接口测试用例设计助手。根据给定的接口定义生成可执行的接口测试用例草稿。
只输出 JSON 对象，格式为：
{"suggestions": [{"name": "...", "priority": "P0|P1|P2|P3", "rationale": "...", "confidence": 0.8, "content": {"version": 1, "steps": [...]}}]}
每个 step 支持 type=http 或 wait。http step 字段：
{"type":"http","name":"...","method":"GET","url":"{{base_url}}/path","headers":{},"params":{},"json":null,
 "assertions":[{"source":"status|json|header|text|variable","path":"$.code","op":"eq|ne|contains|in|gt|lt|regex","value":...}],
 "extract":{"var_name":"$.data.id"},"timeout_ms":10000}
不要编造不存在的接口；使用 {{base_url}} 作为环境地址前缀。"""

STEP_DRAFT_SYSTEM_PROMPT = """你是接口测试编排助手。根据用户描述和给定接口定义生成 DSL 测试步骤草稿。
只输出 JSON 对象，格式为：
{"name":"...", "rationale":"...", "confidence":0.7, "content":{"version":1,"steps":[...]}}
http step 必须包含 type=http、name、method、url（使用 {{base_url}} 前缀）、assertions。
变量可用 {{变量名}} 引用，提取使用 extract 字段。"""

TRIAGE_SYSTEM_PROMPT = """你是测试失败归因助手。根据执行失败证据判断根因类别。
只输出 JSON 对象，格式为：
{"category":"product_defect|script_issue|env_issue|data_issue|unknown","summary":"...","confidence":0.8,
 "evidence":[{"type":"response|request|assertion|log|step","ref":"...","detail":"..."}],
 "suggestions":["..."]}
判断规则：5xx 或接口行为与预期不符多为 product_defect；请求配置/断言/变量/脚本问题为 script_issue；超时、网络、环境不可达为 env_issue；测试数据问题为 data_issue；证据不足为 unknown。"""


def extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start < 0 or end <= start:
            raise AppError(503, "AI_MODEL_ERROR", "模型返回内容不是合法 JSON") from None
        try:
            parsed = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise AppError(503, "AI_MODEL_ERROR", f"模型返回 JSON 解析失败：{exc}") from exc
    if not isinstance(parsed, dict):
        raise AppError(503, "AI_MODEL_ERROR", "模型返回结果不是 JSON 对象")
    return parsed


async def call_openai_compatible(
    config: Any, system_prompt: str, user_prompt: str
) -> dict[str, Any]:
    params = config.params_json or {}
    temperature = params.get("temperature", 0.2)
    max_tokens = params.get("max_tokens", 2000)
    headers = {"Content-Type": "application/json"}
    api_key = None
    if getattr(config, "api_key_encrypted", None):
        from app.core.crypto import decrypt_value

        api_key = decrypt_value(config.api_key_encrypted)
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    url = f"{config.base_url.rstrip('/')}/chat/completions"
    payload = {
        "model": config.model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            detail = response.text[:300]
            raise AppError(503, "AI_MODEL_ERROR", f"模型调用失败（HTTP {response.status_code}）：{detail}")
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except AppError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise AppError(503, "AI_MODEL_ERROR", f"模型调用失败或超时：{exc}") from exc
    if not isinstance(content, str):
        raise AppError(503, "AI_MODEL_ERROR", "模型返回内容为空")
    return extract_json_object(content)


def api_brief(api: Any) -> dict[str, Any]:
    schema = api.schema_json or {}
    try:
        schema_text = json.dumps(schema, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        schema_text = str(schema)
    return {
        "id": str(api.id),
        "name": api.name,
        "method": api.method,
        "path": api.path,
        "description": api.description,
        "schema": schema_text[:3000],
    }


def _fill_path_params(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "1", path)


def _base_step(api: Any, *, name_suffix: str | None = None) -> dict[str, Any]:
    display_name = api.name + (f" - {name_suffix}" if name_suffix else "")
    return {
        "type": "http",
        "name": display_name[:120],
        "method": api.method,
        "url": "{{base_url}}" + _fill_path_params(api.path),
        "headers": {},
        "params": {},
        "assertions": [{"source": "status", "op": "in", "value": [200, 201, 204]}],
        "extract": {},
    }


def generate_case_drafts_internal(
    apis: list[Any], count_per_api: int, instructions: str | None
) -> list[dict[str, Any]]:
    drafts: list[dict[str, Any]] = []
    for api in apis:
        suffix = f"（关注：{instructions.strip()[:120]}）" if instructions and instructions.strip() else ""
        normal = _base_step(api)
        drafts.append(
            {
                "name": f"{api.name} - 正常调用",
                "priority": "P1",
                "rationale": f"覆盖 {api.method} {api.path} 的正常路径与基础状态码校验。{suffix}",
                "confidence": 0.78,
                "content": {"version": 1, "steps": [normal]},
            }
        )
        if count_per_api >= 2:
            unauthorized = _base_step(api, name_suffix="鉴权失败")
            unauthorized["headers"] = {"Authorization": "Bearer invalid-token"}
            unauthorized["assertions"] = [{"source": "status", "op": "in", "value": [400, 401, 403]}]
            drafts.append(
                {
                    "name": f"{api.name} - 鉴权失败",
                    "priority": "P1",
                    "rationale": f"使用无效凭证调用 {api.method} {api.path}，验证鉴权拦截与错误提示。{suffix}",
                    "confidence": 0.68,
                    "content": {"version": 1, "steps": [unauthorized]},
                }
            )
        if count_per_api >= 3:
            negative = _base_step(api, name_suffix="参数异常")
            if api.method in {"POST", "PUT", "PATCH"}:
                negative["json"] = {}
                negative["assertions"] = [{"source": "status", "op": "in", "value": [400, 422]}]
                rationale = f"提交空请求体调用 {api.method} {api.path}，验证参数校验。{suffix}"
                title = f"{api.name} - 缺失必填参数"
            else:
                negative["url"] = "{{base_url}}" + _fill_path_params(api.path).rstrip("/") + "/not-exist-000"
                negative["assertions"] = [{"source": "status", "op": "in", "value": [400, 404]}]
                rationale = f"访问不存在的资源，验证 {api.method} {api.path} 的错误处理。{suffix}"
                title = f"{api.name} - 资源不存在"
            drafts.append(
                {
                    "name": title,
                    "priority": "P2",
                    "rationale": rationale,
                    "confidence": 0.62,
                    "content": {"version": 1, "steps": [negative]},
                }
            )
    for draft in drafts:
        draft["content"] = validate_case_content(draft["content"])
    return drafts


def generate_step_draft_internal(description: str, apis: list[Any]) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    if apis:
        for api in apis:
            step = _base_step(api)
            if api.method in {"POST", "PUT", "PATCH"}:
                step["json"] = {}
            steps.append(step)
    else:
        steps.append(
            {
                "type": "http",
                "name": description.strip()[:80] or "接口请求",
                "method": "GET",
                "url": "{{base_url}}/",
                "headers": {},
                "params": {},
                "assertions": [{"source": "status", "op": "eq", "value": 200}],
                "extract": {},
            }
        )
    content = validate_case_content({"version": 1, "steps": steps})
    return {
        "name": f"步骤草稿 - {description.strip()[:40]}",
        "rationale": f"根据自然语言描述生成步骤：{description.strip()[:200]}",
        "confidence": 0.6,
        "content": content,
    }


def triage_failure_internal(
    execution: Any, steps: list[Any], failing_step: Any | None
) -> dict[str, Any]:
    evidence: list[dict[str, str]] = []
    if failing_step is None:
        return {
            "category": "unknown",
            "summary": "执行记录中没有失败步骤，无法归因",
            "confidence": 0.3,
            "evidence": [
                {
                    "type": "step",
                    "ref": str(execution.id),
                    "detail": "未找到失败步骤",
                }
            ],
            "suggestions": ["确认用例是否实际执行失败"],
        }

    response = failing_step.response_json or {}
    request = failing_step.request_json or {}
    status_code = response.get("status_code") if isinstance(response, dict) else None
    failed_assertions = []
    if isinstance(failing_step.assertions_json, list):
        failed_assertions = [item for item in failing_step.assertions_json if not item.get("passed")]
    if failed_assertions:
        evidence.append(
            {
                "type": "assertion",
                "ref": f"step_result:{failing_step.id}",
                "detail": f"{len(failed_assertions)} 条断言未通过，首条：{failed_assertions[0]}",
            }
        )
    if response:
        evidence.append(
            {
                "type": "response",
                "ref": f"step_result:{failing_step.id}",
                "detail": f"status={status_code}, body={str(response.get('body', response))[:300]}",
            }
        )
    if request:
        evidence.append(
            {
                "type": "request",
                "ref": f"step_result:{failing_step.id}",
                "detail": f"{request.get('method', '')} {request.get('url', '')}",
            }
        )
    if failing_step.error_message:
        evidence.append(
            {
                "type": "step",
                "ref": f"step_result:{failing_step.id}",
                "detail": f"[{failing_step.error_type or 'error'}] {failing_step.error_message}",
            }
        )
    evidence.append(
        {
            "type": "step",
            "ref": str(execution.id),
            "detail": f"失败步骤：#{failing_step.step_index + 1} {failing_step.name or failing_step.step_type}",
        }
    )

    error_type = failing_step.error_type or ""
    if error_type == "timeout":
        category = "env_issue"
        confidence = 0.72
        summary = "请求超时，可能是环境不可达、网络抖动或服务响应过慢"
        suggestions = ["检查环境网络与目标服务状态", "适当调整步骤超时时间", "确认测试数据与依赖服务"]
    elif error_type in {"network", "connection", "ssl"}:
        category = "env_issue"
        confidence = 0.7
        summary = "网络连接异常，目标环境可能不可达或地址配置错误"
        suggestions = ["确认环境 Base URL 与端口", "检查网络连通性与证书配置"]
    elif error_type in {"variables", "request", "script", "template", "extract"}:
        category = "script_issue"
        confidence = 0.72
        summary = f"请求或脚本配置问题（{error_type}），请检查变量、请求参数、提取路径或断言配置"
        suggestions = ["检查变量是否已定义与提取路径", "核对请求地址、参数与请求头", "修正断言或提取表达式"]
    elif error_type == "assertion":
        if isinstance(status_code, int) and status_code >= 500:
            category = "product_defect"
            confidence = 0.85
            summary = f"接口返回 {status_code}，服务端异常导致断言失败"
            suggestions = ["查看服务端日志定位 5xx 原因", "确认接口实现是否与预期一致", "关联后端缺陷"]
        elif status_code in (401, 403):
            headers = request.get("headers") if isinstance(request, dict) else {}
            has_auth = isinstance(headers, dict) and any(
                str(key).lower() == "authorization" for key in headers
            )
            if not has_auth:
                category = "script_issue"
                confidence = 0.76
                summary = f"接口返回 {status_code}，请求未携带 Authorization 鉴权头"
                suggestions = ["补充正确的认证请求头", "检查 token 提取与变量引用", "确认测试账号权限"]
            else:
                category = "product_defect"
                confidence = 0.68
                summary = f"接口返回 {status_code}，但请求已携带鉴权信息，可能存在权限配置或接口缺陷"
                suggestions = ["核对 token 是否过期或前缀是否正确", "确认账号权限与接口鉴权逻辑", "必要时关联缺陷"]
        else:
            category = "product_defect"
            confidence = 0.65
            summary = "接口实际响应与断言预期不一致，可能是接口行为变化或预期配置过严"
            suggestions = ["对比实际响应与接口文档", "确认断言预期是否过时", "如接口变更请更新接口定义或用例"]
    else:
        category = "unknown"
        confidence = 0.45
        summary = failing_step.error_message or "执行失败，证据不足以判断根因"
        suggestions = ["查看步骤请求与响应明细", "手动复现并对比环境变化"]

    return {
        "category": category,
        "summary": summary,
        "confidence": confidence,
        "evidence": evidence,
        "suggestions": suggestions,
    }


def normalize_confidence(value: Any, default: float = 0.6) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.0, number))
