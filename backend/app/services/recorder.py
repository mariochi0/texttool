# ruff: noqa: E501
import asyncio
import base64
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.models.ui_element import UiElement, UiElementVersion
from app.services.ui_runner import _build_locator

VIEWPORT = {"width": 1280, "height": 800}
SCREENSHOT_QUALITY = 70
SESSION_TTL_SECONDS = 30 * 60
MAX_SESSIONS = 4

ElementResolver = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]

INSPECT_JS = """
({x, y}) => {
  const raw = document.elementFromPoint(x, y);
  if (!raw) return null;
  const clean = (value) => (value || '').replace(/\\s+/g, ' ').trim();
  function isGeneratedId(value) {
    return /^el-id-\\d/i.test(value) ||
      /^:r[0-9a-z]+:$/i.test(value) ||
      /^mui-\\d+$/i.test(value) ||
      /^radix-/i.test(value) ||
      /^headlessui-/i.test(value) ||
      /^ember\\d+$/i.test(value);
  }
  function isRoot(el) {
    if (!(el instanceof Element)) return true;
    const tag = el.tagName;
    if (tag === 'HTML' || tag === 'BODY') return true;
    if (['app', 'root', '__next', '__nuxt', '___gatsby'].includes(el.id || '')) return true;
    const rect = el.getBoundingClientRect();
    return rect.width * rect.height > window.innerWidth * window.innerHeight * 0.9;
  }
  function isSemantic(el) {
    if (!(el instanceof Element) || isRoot(el)) return false;
    const tag = el.tagName;
    if (['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A', 'SUMMARY', 'OPTION', 'LABEL'].includes(tag)) return true;
    const role = el.getAttribute('role') || '';
    if (['button', 'link', 'tab', 'menuitem', 'checkbox', 'radio', 'switch', 'option'].includes(role)) return true;
    return el.isContentEditable || el.hasAttribute('onclick');
  }
  function isPointer(el) {
    if (!(el instanceof Element) || isRoot(el)) return false;
    try {
      return window.getComputedStyle(el).cursor === 'pointer';
    } catch (error) {
      return false;
    }
  }
  function hasStableAttr(el) {
    if (!(el instanceof Element) || isRoot(el)) return false;
    const stableId = el.id && !isGeneratedId(el.id);
    return Boolean(
      stableId ||
      el.getAttribute('data-testid') ||
      el.getAttribute('data-test') ||
      el.getAttribute('data-cy') ||
      el.getAttribute('data-qa') ||
      el.getAttribute('data-e2e') ||
      el.getAttribute('name') ||
      el.getAttribute('aria-label') ||
      el.getAttribute('placeholder')
    );
  }
  function isValid(el) {
    return isSemantic(el) || hasStableAttr(el) || isPointer(el);
  }
  let el = raw;
  if (!isSemantic(el) && !hasStableAttr(el)) {
    el = null;
    let ancestor = raw.parentElement;
    for (let depth = 0; depth < 6 && ancestor; depth += 1) {
      if (!isRoot(ancestor) && isValid(ancestor)) {
        el = ancestor;
        break;
      }
      ancestor = ancestor.parentElement;
    }
    if (!el) {
      if (isPointer(raw) && !isRoot(raw)) {
        el = raw;
      } else {
        return null;
      }
    }
  }
  if (!el) return null;
  const tag = el.tagName.toLowerCase();
  const type = (el.getAttribute('type') || '').toLowerCase();
  const role = (el.getAttribute('role') || '').toLowerCase();
  const editable = el.isContentEditable === true;
  const isTextInput = tag === 'textarea' || editable || (
    tag === 'input' &&
    !['button', 'submit', 'reset', 'checkbox', 'radio', 'file', 'image', 'hidden'].includes(type)
  );
  const isSelect = tag === 'select';
  let text = '';
  if (
    ['button', 'a', 'summary'].includes(tag) ||
    ['button', 'link', 'tab', 'menuitem', 'checkbox', 'radio'].includes(role) ||
    (tag === 'input' && ['button', 'submit', 'reset'].includes(type))
  ) {
    text = clean(el.innerText || el.value || el.getAttribute('value'));
  }
  let label = '';
  if (el.labels && el.labels.length) {
    label = clean(el.labels[0].innerText);
  }
  if (!label) {
    const closest = el.closest('label');
    if (closest) label = clean(closest.innerText);
  }
  if (!label) {
    const labelledBy = el.getAttribute('aria-labelledby');
    if (labelledBy) {
      label = clean(
        labelledBy
          .split(/\\s+/)
          .map((id) => {
            const node = document.getElementById(id);
            return node ? node.innerText : '';
          })
          .join(' ')
      );
    }
  }
  let alt = null;
  for (const attr of ['data-test', 'data-cy', 'data-qa', 'data-qa-id', 'data-e2e']) {
    const value = el.getAttribute(attr);
    if (value) {
      alt = { attr, value };
      break;
    }
  }
  function cssPath(node) {
    if (!(node instanceof Element)) return '';
    const parts = [];
    let current = node;
    while (current && current.nodeType === 1 && parts.length < 8) {
      let part = current.tagName.toLowerCase();
      if (current.id && !isGeneratedId(current.id)) {
        part += '#' + CSS.escape(current.id);
        parts.unshift(part);
        break;
      }
      const parent = current.parentElement;
      if (parent) {
        const sameTag = Array.from(parent.children).filter((child) => child.tagName === current.tagName);
        if (sameTag.length > 1) {
          part += `:nth-of-type(${sameTag.indexOf(current) + 1})`;
        }
      }
      parts.unshift(part);
      current = current.parentElement;
    }
    return parts.join(' > ');
  }
  return {
    tag,
    type,
    role,
    id: clean(el.id),
    testid: clean(el.getAttribute('data-testid')),
    alt_testid: alt,
    name_attr: clean(el.getAttribute('name')),
    placeholder: clean(el.getAttribute('placeholder')),
    aria_label: clean(el.getAttribute('aria-label')),
    label: clean(label).slice(0, 120),
    text: clean(text).slice(0, 120),
    is_text_input: isTextInput,
    is_select: isSelect,
    contenteditable: editable,
    dom_path: cssPath(el),
    path: location.pathname || '/',
    url: location.href,
  };
}
"""


GENERATED_ID_PATTERNS = (
    re.compile(r"^el-id-\d", re.IGNORECASE),
    re.compile(r"^:r[0-9a-z]+:$", re.IGNORECASE),
    re.compile(r"^mui-\d+$", re.IGNORECASE),
    re.compile(r"^radix-", re.IGNORECASE),
    re.compile(r"^headlessui-", re.IGNORECASE),
    re.compile(r"^ember\d+$", re.IGNORECASE),
    re.compile(r"^react-select-\d+", re.IGNORECASE),
)


def _is_generated_id(value: str) -> bool:
    return any(pattern.match(value) for pattern in GENERATED_ID_PATTERNS)


def _css_attr(name: str, value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'[{name}="{escaped}"]'


def build_locators(info: dict[str, Any]) -> list[dict[str, str]]:
    """按稳定性从高到低生成定位器：data-testid > id > name > placeholder > label > aria-label > text > CSS 路径。"""
    locators: list[dict[str, str]] = []

    def add(locator_type: str, value: Any) -> None:
        text = str(value or "").strip()
        if not text or len(text) > 512:
            return
        if any(item["type"] == locator_type and item["value"] == text for item in locators):
            return
        locators.append({"type": locator_type, "value": text})

    add("testid", info.get("testid"))
    element_id = str(info.get("id") or "")
    if element_id and not _is_generated_id(element_id):
        add("id", element_id)
    alt = info.get("alt_testid") or {}
    if alt.get("attr") and alt.get("value"):
        add("css", _css_attr(str(alt["attr"]), str(alt["value"])))
    if info.get("name_attr"):
        add("css", _css_attr("name", str(info["name_attr"])))
    add("placeholder", info.get("placeholder"))
    add("label", info.get("label"))
    if info.get("aria_label"):
        add("css", _css_attr("aria-label", str(info["aria_label"])))
    text = str(info.get("text") or "").strip()
    if text and len(text) <= 60:
        add("text", text)
    add("css", info.get("dom_path"))
    return locators[:10]


def _slug(value: str) -> str:
    slug = re.sub(r"[^\w]+", "_", value, flags=re.UNICODE).strip("_").lower()
    slug = re.sub(r"_+", "_", slug)
    if not slug:
        return ""
    if slug[0].isdigit():
        slug = f"el_{slug}"
    return slug[:64]


def suggest_element_name(info: dict[str, Any]) -> str:
    element_id = str(info.get("id") or "")
    candidates = [
        "" if _is_generated_id(element_id) else element_id,
        info.get("testid"),
        info.get("name_attr"),
        info.get("placeholder"),
        info.get("aria_label"),
        info.get("label"),
        info.get("text"),
        info.get("tag"),
    ]
    for candidate in candidates:
        slug = _slug(str(candidate or ""))
        if slug:
            return slug
    return "element"


def _label_of(info: dict[str, Any], fallback: str) -> str:
    for value in (
        info.get("label"),
        info.get("placeholder"),
        info.get("aria_label"),
        info.get("text"),
        info.get("id"),
        fallback,
    ):
        text = str(value or "").strip()
        if text:
            return text[:30]
    return fallback


async def ensure_ui_element(
    project_id: Any,
    module_id: Any,
    user_id: Any,
    info: dict[str, Any],
    db: AsyncSession,
) -> dict[str, Any]:
    locators = build_locators(info)
    if not locators:
        raise AppError(422, "VALIDATION_ERROR", "未能在该元素上提取到可用定位器")
    first = locators[0]
    page_path = str(info.get("path") or "").strip()[:128] or None

    rows = (
        await db.execute(
            select(UiElement, UiElementVersion)
            .join(UiElementVersion, UiElement.current_version_id == UiElementVersion.id)
            .where(UiElement.project_id == project_id)
        )
    ).all()
    for element, version in rows:
        existing_locators = list(version.locators or [])
        if not existing_locators or element.status != "active":
            continue
        head = existing_locators[0]
        if head.get("type") == first["type"] and head.get("value") == first["value"]:
            await db.commit()
            return {
                "id": str(element.id),
                "name": element.name,
                "locators": existing_locators,
                "page": element.page,
                "created": False,
            }
        # 新抓取的定位器命中已有元素的其他定位器时也复用，避免重复建元素
        stable_pairs = {
            (item.get("type"), item.get("value"))
            for item in locators
            if item.get("type") in ("testid", "id", "placeholder")
        }
        new_pairs = {(item.get("type"), item.get("value")) for item in locators}
        existing_pairs = {
            (item.get("type"), item.get("value")) for item in existing_locators
        }
        same_page = page_path is None or (element.page or "") == page_path
        if (stable_pairs & existing_pairs) or (same_page and new_pairs & existing_pairs):
            await db.commit()
            return {
                "id": str(element.id),
                "name": element.name,
                "locators": existing_locators,
                "page": element.page,
                "created": False,
            }

    names = {element.name for element, _ in rows}
    base_name = suggest_element_name(info)
    name = base_name
    suffix = 2
    while name in names:
        name = f"{base_name}_{suffix}"
        suffix += 1

    element = UiElement(
        project_id=project_id,
        module_id=module_id,
        name=name,
        page=page_path,
        status="active",
        created_by=user_id,
        updated_by=user_id,
    )
    db.add(element)
    await db.flush()
    version = UiElementVersion(
        element_id=element.id,
        version=1,
        locators=locators,
        created_by=user_id,
    )
    db.add(version)
    await db.flush()
    element.current_version_id = version.id
    await db.commit()
    await db.refresh(element)
    return {
        "id": str(element.id),
        "name": element.name,
        "locators": locators,
        "page": element.page,
        "created": True,
    }


def _resolve_url(url: str, base_url: str) -> str:
    value = url.strip()
    if value.startswith(("http://", "https://")):
        return value
    base = base_url.rstrip("/")
    if value.startswith("/"):
        return base + value
    return f"{base}/{value}"


def _relativize_url(url: str, base_url: str) -> str:
    base = base_url.rstrip("/")
    if url == base:
        return "{{base_url}}"
    if url.startswith(base + "/") or url.startswith(base + "?"):
        return "{{base_url}}" + url[len(base) :]
    return url


@dataclass
class RecorderSession:
    id: str
    project_id: Any
    module_id: Any
    user_id: Any
    base_url: str
    created_at: float = field(default_factory=time.time)
    last_used: float = field(default_factory=time.time)
    steps: list[dict[str, Any]] = field(default_factory=list)
    elements: list[dict[str, Any]] = field(default_factory=list)
    pending_requests: dict[str, int] = field(default_factory=dict)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    playwright: Any = None
    browser: Any = None
    context: Any = None
    page: Any = None


class RecorderManager:
    def __init__(self) -> None:
        self._sessions: dict[str, RecorderSession] = {}

    async def _close_objects(self, session: RecorderSession) -> None:
        for attr in ("context", "browser"):
            obj = getattr(session, attr)
            if obj is not None:
                try:
                    await obj.close()
                except Exception:  # noqa: BLE001
                    pass
                setattr(session, attr, None)
        if session.playwright is not None:
            try:
                await session.playwright.stop()
            except Exception:  # noqa: BLE001
                pass
            session.playwright = None

    async def _cleanup(self) -> None:
        now = time.time()
        stale = [
            sid
            for sid, item in self._sessions.items()
            if now - item.last_used > SESSION_TTL_SECONDS
        ]
        if len(self._sessions) - len(stale) >= MAX_SESSIONS:
            ordered = sorted(self._sessions.values(), key=lambda item: item.last_used)
            need = len(self._sessions) - len(stale) - MAX_SESSIONS + 1
            stale.extend(item.id for item in ordered[:need])
        for sid in stale:
            session = self._sessions.pop(sid, None)
            if session is not None:
                await self._close_objects(session)

    async def close_all(self) -> None:
        sessions = list(self._sessions.values())
        self._sessions.clear()
        for session in sessions:
            await self._close_objects(session)

    def get_session(self, session_id: str) -> RecorderSession:
        session = self._sessions.get(session_id)
        if session is None:
            raise AppError(404, "NOT_FOUND", "录制会话不存在或已结束")
        if session.page is None or session.page.is_closed():
            self._sessions.pop(session_id, None)
            raise AppError(409, "RECORDING_CLOSED", "录制页面已关闭，请重新开始录制")
        return session

    async def start(
        self,
        *,
        project_id: Any,
        module_id: Any,
        user_id: Any,
        base_url: str,
        start_url: str | None,
        env_headers: dict[str, Any],
    ) -> dict[str, Any]:
        await self._cleanup()
        try:
            from playwright.async_api import async_playwright
        except Exception as exc:  # noqa: BLE001
            raise AppError(503, "UI_BROWSER", f"Playwright 未安装：{exc}") from exc

        session = RecorderSession(
            id=str(uuid.uuid4()),
            project_id=project_id,
            module_id=module_id,
            user_id=user_id,
            base_url=base_url.rstrip("/"),
        )
        try:
            session.playwright = await async_playwright().start()
            launch_options: dict[str, Any] = {
                "headless": True,
                "args": ["--no-sandbox", "--disable-dev-shm-usage"],
            }
            executable_path = get_settings().browser_executable_path
            if executable_path:
                launch_options["executable_path"] = executable_path
            session.browser = await session.playwright.chromium.launch(**launch_options)
            session.context = await session.browser.new_context(
                viewport=VIEWPORT,
                ignore_https_errors=True,
                extra_http_headers={str(k): str(v) for k, v in (env_headers or {}).items()}
                or None,
            )
            session.page = await session.context.new_page()
            session.page.set_default_timeout(8000)

            def on_request(request: Any) -> None:
                if request.resource_type in ("eventsource", "websocket"):
                    return
                session.pending_requests[request.url] = (
                    session.pending_requests.get(request.url, 0) + 1
                )

            def on_request_done(request: Any) -> None:
                if request.resource_type in ("eventsource", "websocket"):
                    return
                count = session.pending_requests.get(request.url, 0) - 1
                if count <= 0:
                    session.pending_requests.pop(request.url, None)
                else:
                    session.pending_requests[request.url] = count

            session.context.on("request", on_request)
            session.context.on("requestfinished", on_request_done)
            session.context.on("requestfailed", on_request_done)
        except Exception as exc:  # noqa: BLE001
            await self._close_objects(session)
            raise AppError(503, "UI_BROWSER", f"Playwright 浏览器启动失败：{exc}") from exc

        target_url = _resolve_url(start_url or "/", session.base_url)
        try:
            await session.page.goto(target_url, wait_until="domcontentloaded", timeout=20000)
        except Exception as exc:  # noqa: BLE001
            await self._close_objects(session)
            raise AppError(502, "UI_NAVIGATE", f"打开页面失败：{exc}") from exc

        session.steps.append(
            {
                "type": "ui.goto",
                "name": "打开页面",
                "url": _relativize_url(target_url, session.base_url),
                "timeout_ms": 15000,
            }
        )
        self._sessions[session.id] = session
        return await self._snapshot(session, action="start")

    async def _screenshot(self, session: RecorderSession) -> str:
        try:
            png = await session.page.screenshot(type="jpeg", quality=SCREENSHOT_QUALITY)
        except Exception as exc:  # noqa: BLE001
            raise AppError(409, "RECORDING_CLOSED", f"录制页面截图失败：{exc}") from exc
        return "data:image/jpeg;base64," + base64.b64encode(png).decode("ascii")

    async def _snapshot(
        self,
        session: RecorderSession,
        *,
        action: str | None = None,
        target: dict[str, Any] | None = None,
        message: str | None = None,
    ) -> dict[str, Any]:
        session.last_used = time.time()
        title = ""
        try:
            title = await session.page.title()
        except Exception:  # noqa: BLE001
            title = ""
        payload: dict[str, Any] = {
            "session_id": session.id,
            "project_id": str(session.project_id),
            "url": session.page.url,
            "title": title,
            "viewport": VIEWPORT,
            "screenshot": await self._screenshot(session),
            "steps": list(session.steps),
            "elements": list(session.elements),
        }
        if action:
            payload["action"] = action
        if target is not None:
            payload["target"] = target
        if message:
            payload["message"] = message
        return payload

    async def get_state(self, session: RecorderSession) -> dict[str, Any]:
        async with session.lock:
            return await self._snapshot(session, action="state")

    async def _inspect(self, session: RecorderSession, x: int, y: int) -> dict[str, Any] | None:
        try:
            return await session.page.evaluate(INSPECT_JS, {"x": x, "y": y})
        except Exception as exc:  # noqa: BLE001
            raise AppError(409, "RECORDING_CLOSED", f"读取页面元素失败：{exc}") from exc

    def _remember_element(self, session: RecorderSession, element: dict[str, Any]) -> None:
        if not any(item.get("name") == element.get("name") for item in session.elements):
            session.elements.append(
                {
                    "id": element.get("id"),
                    "name": element.get("name"),
                    "page": element.get("page"),
                    "locators": element.get("locators") or [],
                    "created": bool(element.get("created")),
                }
            )

    async def _settle(self, session: RecorderSession) -> None:
        await session.page.wait_for_timeout(250)
        deadline = time.monotonic() + 2.5
        quiet_since: float | None = None
        while time.monotonic() < deadline:
            if session.pending_requests:
                quiet_since = None
            elif quiet_since is None:
                quiet_since = time.monotonic()
            elif time.monotonic() - quiet_since >= 0.3:
                break
            await session.page.wait_for_timeout(50)
        await session.page.wait_for_timeout(150)

    async def click(
        self,
        session: RecorderSession,
        x: int,
        y: int,
        resolver: ElementResolver,
    ) -> dict[str, Any]:
        async with session.lock:
            info = await self._inspect(session, x, y)
            if info is None:
                return await self._snapshot(
                    session,
                    action="noop",
                    message="该位置不是可操作的控件，请点击按钮、链接或输入框",
                )
            if info.get("is_text_input"):
                preview_locators = build_locators(info)
                return await self._snapshot(
                    session,
                    action="need_value",
                    target={
                        "name": suggest_element_name(info),
                        "label": _label_of(info, suggest_element_name(info)),
                        "locators": preview_locators,
                    },
                )
            element = await resolver(info)
            self._remember_element(session, element)
            try:
                await session.page.mouse.click(x, y)
            except Exception as exc:  # noqa: BLE001
                raise AppError(502, "UI_ACTION", f"点击失败：{exc}") from exc
            await self._settle(session)
            label = _label_of(info, element.get("name", "元素"))
            session.steps.append(
                {
                    "type": "ui.click",
                    "name": f"点击 {label}",
                    "element": element["name"],
                    "timeout_ms": 10000,
                }
            )
            return await self._snapshot(session, action="click")

    async def fill(
        self,
        session: RecorderSession,
        x: int,
        y: int,
        value: str,
        resolver: ElementResolver,
    ) -> dict[str, Any]:
        async with session.lock:
            info = await self._inspect(session, x, y)
            if info is None:
                return await self._snapshot(
                    session, action="noop", message="该位置没有可输入的元素"
                )
            element = await resolver(info)
            self._remember_element(session, element)
            locators = element.get("locators") or build_locators(info)
            filled = False
            if locators:
                try:
                    target = _build_locator(session.page, locators[0]).first
                    await target.fill(value, timeout=5000)
                    filled = True
                except Exception:  # noqa: BLE001
                    filled = False
            if not filled:
                try:
                    await session.page.mouse.click(x, y)
                    await session.page.keyboard.press("Control+A")
                    await session.page.keyboard.type(value)
                except Exception as exc:  # noqa: BLE001
                    raise AppError(502, "UI_ACTION", f"输入失败：{exc}") from exc
            label = _label_of(info, element.get("name", "输入框"))
            session.steps.append(
                {
                    "type": "ui.fill",
                    "name": f"输入 {label}",
                    "element": element["name"],
                    "value": value,
                    "timeout_ms": 10000,
                }
            )
            return await self._snapshot(session, action="fill")

    async def goto(self, session: RecorderSession, url: str) -> dict[str, Any]:
        async with session.lock:
            target_url = _resolve_url(url, session.base_url)
            try:
                await session.page.goto(target_url, wait_until="domcontentloaded", timeout=20000)
            except Exception as exc:  # noqa: BLE001
                raise AppError(502, "UI_NAVIGATE", f"打开页面失败：{exc}") from exc
            session.steps.append(
                {
                    "type": "ui.goto",
                    "name": "打开页面",
                    "url": _relativize_url(target_url, session.base_url),
                    "timeout_ms": 15000,
                }
            )
            return await self._snapshot(session, action="goto")

    async def press(self, session: RecorderSession, key: str) -> dict[str, Any]:
        async with session.lock:
            try:
                await session.page.keyboard.press(key)
            except Exception as exc:  # noqa: BLE001
                raise AppError(502, "UI_ACTION", f"按键失败：{exc}") from exc
            await session.page.wait_for_timeout(150)
            session.steps.append(
                {
                    "type": "ui.press",
                    "name": f"按键 {key}",
                    "key": key,
                    "timeout_ms": 10000,
                }
            )
            return await self._snapshot(session, action="press")

    async def undo(self, session: RecorderSession) -> dict[str, Any]:
        async with session.lock:
            if len(session.steps) > 1:
                session.steps.pop()
                action = "undo"
                message = "已撤销上一步记录（页面状态不会回退）"
            else:
                action = "undo"
                message = "至少保留初始打开页面步骤"
            return await self._snapshot(session, action=action, message=message)

    async def close(self, session: RecorderSession) -> None:
        self._sessions.pop(session.id, None)
        async with session.lock:
            await self._close_objects(session)


recorder_manager = RecorderManager()
