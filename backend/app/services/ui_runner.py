# ruff: noqa: E501
import asyncio
import base64
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.ui_element import UiElement, UiElementVersion
from app.services.dsl import (
    CaseContent,
    RunnerError,
    _compare,
    _mask_obj,
    _mask_text,
    _resolve_variables,
)


async def load_ui_elements(project_id: Any, db: AsyncSession) -> dict[str, list[dict]]:
    rows = (
        await db.execute(
            select(UiElement, UiElementVersion)
            .join(UiElementVersion, UiElement.current_version_id == UiElementVersion.id)
            .where(UiElement.project_id == project_id)
        )
    ).all()
    mapping: dict[str, list[dict]] = {}
    for element, version in rows:
        locators = list(version.locators or [])
        mapping[str(element.id)] = locators
        mapping[element.name] = locators
    return mapping


def _build_locator(page: Any, locator: dict) -> Any:
    locator_type = str(locator.get("type", ""))
    value = str(locator.get("value", ""))
    if locator_type == "testid":
        return page.get_by_test_id(value)
    if locator_type == "id":
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return page.locator(f'[id="{escaped}"]')
    if locator_type == "css":
        return page.locator(value)
    if locator_type == "text":
        return page.get_by_text(value)
    if locator_type == "xpath":
        return page.locator(f"xpath={value}")
    if locator_type == "placeholder":
        return page.get_by_placeholder(value)
    if locator_type == "label":
        return page.get_by_label(value)
    raise RunnerError("ui_element", f"不支持的定位器类型: {locator_type}")


async def _resolve_locator(
    page: Any, step: Any, elements: dict[str, list[dict]], timeout_ms: int
) -> Any:
    if step.selector:
        locator = page.locator(step.selector).first
        try:
            await locator.wait_for(state="visible", timeout=timeout_ms)
        except Exception as exc:  # noqa: BLE001
            raise RunnerError("ui_element", f"元素定位失败: {step.selector} ({exc})") from exc
        return locator
    key = step.element or ""
    locators = elements.get(key)
    if not locators:
        raise RunnerError("ui_element", f"元素库里不存在元素: {key}")
    wait_timeout = max(1000, min(timeout_ms, 3000))
    last_error: Exception | None = None
    for locator_def in locators:
        try:
            locator = _build_locator(page, locator_def).first
            await locator.wait_for(state="visible", timeout=wait_timeout)
            return locator
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
    raise RunnerError(
        "ui_element",
        f"元素定位失败: {key}（{len(locators)} 个定位器均未命中：{last_error}）",
    )


def _absolute_url(url: str, base_url: str) -> str:
    if url.startswith(("http://", "https://")):
        return url
    base = base_url.rstrip("/")
    if url.startswith("/"):
        return base + url
    return f"{base}/{url}"


def _mask_response(value: Any, secret_values: set[str]) -> Any:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if key in ("screenshot", "failure_screenshot"):
                result[key] = item
            else:
                result[key] = _mask_response(item, secret_values)
        return result
    if isinstance(value, list):
        return [_mask_response(item, secret_values) for item in value]
    if isinstance(value, str):
        return _mask_text(value, secret_values)
    return value


def _status_for_error(error_type: str) -> str:
    if error_type == "timeout":
        return "timeout"
    if error_type == "assertion":
        return "failed"
    return "error"


async def execute_ui_content(
    content: dict[str, Any],
    *,
    base_url: str,
    env_headers: dict[str, Any],
    variables: dict[str, Any],
    secret_values: set[str] | None = None,
    elements: dict[str, list[dict]] | None = None,
    step_index: int | None = None,
) -> list[dict[str, Any]]:
    parsed = CaseContent.model_validate(content)
    secrets = secret_values or set()
    run_variables = dict(variables)
    if "base_url" not in run_variables:
        run_variables["base_url"] = base_url.rstrip("/")
    element_map = elements or {}

    try:
        from playwright.async_api import (
            TimeoutError as PlaywrightTimeoutError,
        )
        from playwright.async_api import (
            async_playwright,
        )
    except Exception as exc:  # noqa: BLE001
        return [
            {
                "step_index": 0,
                "step_type": "ui.browser",
                "name": "浏览器启动",
                "status": "error",
                "duration_ms": 0,
                "error_type": "ui_browser",
                "error_message": f"Playwright 未安装：{exc}",
            }
        ]

    results: list[dict[str, Any]] = []
    steps = parsed.steps
    last_index = len(steps) - 1
    if step_index is not None:
        last_index = min(step_index, last_index)

    playwright = None
    browser = None
    context = None
    try:
        playwright = await async_playwright().start()
        launch_options: dict[str, Any] = {
            "headless": True,
            "args": ["--no-sandbox", "--disable-dev-shm-usage"],
        }
        executable_path = get_settings().browser_executable_path
        if executable_path:
            launch_options["executable_path"] = executable_path
        browser = await playwright.chromium.launch(**launch_options)
        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            ignore_https_errors=True,
            extra_http_headers={str(k): str(v) for k, v in (env_headers or {}).items()} or None,
        )
        page = await context.new_page()
    except Exception as exc:  # noqa: BLE001
        if browser is not None:
            try:
                await browser.close()
            except Exception:  # noqa: BLE001
                pass
        if playwright is not None:
            try:
                await playwright.stop()
            except Exception:  # noqa: BLE001
                pass
        return [
            {
                "step_index": 0,
                "step_type": "ui.browser",
                "name": "浏览器启动",
                "status": "error",
                "duration_ms": 0,
                "error_type": "ui_browser",
                "error_message": f"Playwright 浏览器启动失败：{exc}",
            }
        ]

    failed = False
    try:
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
            request_json: dict[str, Any] = {"action": step.type}
            response_json: dict[str, Any] = {}
            assertions_json: list[dict[str, Any]] = []
            status = "success"
            error_type: str | None = None
            error_message: str | None = None
            try:
                if step.type == "ui.goto":
                    url = str(_resolve_variables(step.url or "", run_variables))
                    url = _absolute_url(url, base_url)
                    request_json.update({"url": url})
                    response = await page.goto(
                        url, wait_until="domcontentloaded", timeout=step.timeout_ms
                    )
                    response_json = {
                        "url": page.url,
                        "status": response.status if response else None,
                        "title": await page.title(),
                    }
                elif step.type in ("ui.fill", "ui.click", "ui.assert_visible", "ui.assert_text"):
                    request_json.update(
                        {
                            "element": step.element,
                            "selector": step.selector,
                            "value": _resolve_variables(step.value, run_variables),
                        }
                    )
                    locator = await _resolve_locator(page, step, element_map, step.timeout_ms)
                    if step.type == "ui.fill":
                        value = _resolve_variables(step.value, run_variables)
                        await locator.fill(str(value), timeout=step.timeout_ms)
                        response_json = {
                            "element": step.element or step.selector,
                            "filled": True,
                            "url": page.url,
                        }
                    elif step.type == "ui.click":
                        await locator.click(timeout=step.timeout_ms)
                        response_json = {
                            "element": step.element or step.selector,
                            "clicked": True,
                            "url": page.url,
                        }
                    elif step.type == "ui.assert_visible":
                        await locator.wait_for(state="visible", timeout=step.timeout_ms)
                        assertions_json = [
                            {
                                "source": "element",
                                "path": step.element or step.selector,
                                "op": "visible",
                                "expected": True,
                                "actual": True,
                                "passed": True,
                            }
                        ]
                        response_json = {
                            "element": step.element or step.selector,
                            "visible": True,
                            "url": page.url,
                        }
                    else:
                        actual = await locator.inner_text(timeout=step.timeout_ms)
                        expected = _resolve_variables(step.value, run_variables)
                        passed = _compare(actual, step.op or "contains", expected)
                        assertions_json = [
                            {
                                "source": "element_text",
                                "path": step.element or step.selector,
                                "op": step.op or "contains",
                                "expected": expected,
                                "actual": actual,
                                "passed": passed,
                            }
                        ]
                        response_json = {
                            "element": step.element or step.selector,
                            "text": actual,
                            "url": page.url,
                        }
                        if not passed:
                            raise RunnerError(
                                "assertion",
                                f"文本断言失败：期望 {step.op or 'contains'} {expected!r}，实际 {actual!r}",
                            )
                elif step.type == "ui.press":
                    key = str(_resolve_variables(step.key or "", run_variables))
                    request_json.update(
                        {
                            "key": key,
                            "element": step.element,
                            "selector": step.selector,
                        }
                    )
                    if step.element or step.selector:
                        locator = await _resolve_locator(
                            page, step, element_map, step.timeout_ms
                        )
                        await locator.press(key, timeout=step.timeout_ms)
                    else:
                        await page.keyboard.press(key)
                    response_json = {
                        "element": step.element or step.selector,
                        "key": key,
                        "url": page.url,
                    }
                elif step.type in ("wait", "ui.wait"):
                    duration = int(step.duration_ms or 0)
                    await asyncio.sleep(duration / 1000)
                    response_json = {"duration_ms": duration}
                elif step.type == "ui.assert_url":
                    actual = page.url
                    expected = _resolve_variables(step.value, run_variables)
                    passed = _compare(actual, step.op or "contains", expected)
                    assertions_json = [
                        {
                            "source": "url",
                            "op": step.op or "contains",
                            "expected": expected,
                            "actual": actual,
                            "passed": passed,
                        }
                    ]
                    response_json = {"url": actual}
                    if not passed:
                        raise RunnerError(
                            "assertion",
                            f"URL 断言失败：期望 {step.op or 'contains'} {expected!r}，实际 {actual!r}",
                        )
                elif step.type == "ui.screenshot":
                    png = await page.screenshot(type="png", full_page=True)
                    response_json = {
                        "url": page.url,
                        "title": await page.title(),
                        "name": step.name or "screenshot",
                        "screenshot": "data:image/png;base64," + base64.b64encode(png).decode("ascii"),
                    }
                else:
                    raise RunnerError("ui_step", f"不支持的 UI 步骤类型: {step.type}")
            except PlaywrightTimeoutError as exc:
                status = "timeout"
                error_type = "timeout"
                error_message = f"步骤超时：{exc}"
            except RunnerError as exc:
                status = _status_for_error(exc.error_type)
                error_type = exc.error_type
                error_message = exc.message
            except Exception as exc:  # noqa: BLE001
                status = "error"
                error_type = "ui_error"
                error_message = str(exc)

            duration_ms = int((time.perf_counter() - started) * 1000)
            if status != "success":
                try:
                    png = await page.screenshot(type="png", full_page=False)
                    response_json = dict(response_json or {})
                    response_json["failure_screenshot"] = (
                        "data:image/png;base64," + base64.b64encode(png).decode("ascii")
                    )
                except Exception:  # noqa: BLE001
                    pass
            results.append(
                {
                    "step_index": index,
                    "step_type": step.type,
                    "name": step.name,
                    "status": status,
                    "duration_ms": duration_ms,
                    "request_json": _mask_obj(request_json, secrets),
                    "response_json": _mask_response(response_json, secrets),
                    "assertions_json": _mask_response(assertions_json, secrets),
                    "extracted_json": None,
                    "error_type": error_type,
                    "error_message": _mask_text(error_message, secrets) if error_message else None,
                    "log_text": (
                        f"{step.type} {error_type}: {error_message}"
                        if error_message
                        else None
                    ),
                }
            )
            if status in ("failed", "error", "timeout"):
                failed = True
    finally:
        if context is not None:
            try:
                await context.close()
            except Exception:  # noqa: BLE001
                pass
        if browser is not None:
            try:
                await browser.close()
            except Exception:  # noqa: BLE001
                pass
        if playwright is not None:
            try:
                await playwright.stop()
            except Exception:  # noqa: BLE001
                pass
    return results
