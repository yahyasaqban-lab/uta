"""Uta — Thread-safe Playwright browser runtime backing browser-automation & computer-use."""

from __future__ import annotations

import atexit
import json
import os
import queue
import threading
import time
import urllib.parse
import weakref
from pathlib import Path
from typing import Any, Callable

DEFAULT_USER_AGENT = "Mozilla/5.0 (compatible; Uta/7.2)"
DEFAULT_VIEWPORT = {"width": 1280, "height": 800}
DEFAULT_TIMEOUT_MS = 30000

_ACTIVE_BROWSERS: "weakref.WeakSet[PlaywrightBrowser]" = weakref.WeakSet()


def _cleanup_all() -> None:
    for inst in list(_ACTIVE_BROWSERS):
        try:
            inst.close()
        except Exception:
            pass


atexit.register(_cleanup_all)


class BrowserError(RuntimeError):
    """Raised when a Playwright browser operation fails or Playwright is unavailable."""


def playwright_available() -> bool:
    try:
        import playwright.sync_api  # noqa: F401

        return True
    except ImportError:
        return False


def validate_url(url: str) -> str:
    url = str(url or "").strip()
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise BrowserError("Only http:// and https:// URLs with a valid host are allowed.")
    return url


def _clip(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n… [truncated {len(text) - limit} characters]"


_SNAPSHOT_JS = """() => {
  const clean = (s, max = 120) => (s || '').replace(/\\s+/g, ' ').trim().slice(0, max);
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const st = window.getComputedStyle(el);
    return r.width > 0 && r.height > 0 && st.visibility !== 'hidden' && st.display !== 'none';
  };
  const cssHint = (el) => {
    const tid = el.getAttribute('data-testid');
    if (tid) return `[data-testid="${tid}"]`;
    if (el.id) return `#${el.id}`;
    const name = el.getAttribute('name');
    if (name) return `${el.tagName.toLowerCase()}[name="${name}"]`;
    const aria = el.getAttribute('aria-label');
    if (aria) return `${el.tagName.toLowerCase()}[aria-label="${aria.replace(/"/g, '\\\\"')}"]`;
    return el.tagName.toLowerCase();
  };
  const items = [];
  const sel = 'a[href], button, input, textarea, select, [role="button"], [role="link"], [role="textbox"]';
  for (const el of document.querySelectorAll(sel)) {
    if (items.length >= 60) break;
    if (!visible(el)) continue;
    const tag = el.tagName.toLowerCase();
    const entry = {
      tag,
      selector: cssHint(el),
      text: clean(el.innerText || el.value || el.getAttribute('placeholder') || el.getAttribute('aria-label') || '', 80),
    };
    if (tag === 'input') entry.type = el.getAttribute('type') || 'text';
    if (tag === 'a') entry.href = clean(el.getAttribute('href') || '', 120);
    items.push(entry);
  }
  const headings = Array.from(document.querySelectorAll('h1, h2, h3'))
    .filter(visible)
    .slice(0, 20)
    .map(h => `${h.tagName.toLowerCase()}: ${clean(h.innerText, 120)}`);
  return {
    title: document.title || '',
    url: window.location.href,
    headings,
    interactive: items,
    text_excerpt: clean(document.body ? document.body.innerText : '', 2500),
  };
}"""


class PlaywrightBrowser:
    """Dedicated-thread Playwright Chromium runtime for Uta tools."""

    def __init__(self, cwd: Path, perm=None, cfg=None):
        self.cwd = Path(cwd).resolve()
        self.perm = perm
        self.cfg = cfg
        env_headless = os.environ.get("UTA_BROWSER_HEADLESS", "1").strip().lower()
        cfg_headless = cfg.get("browser_headless", None) if cfg else None
        if cfg_headless is not None:
            self.headless = bool(cfg_headless)
        else:
            self.headless = env_headless not in ("0", "false", "no")
        self.timeout_ms = max(1000, min(int(cfg.get("browser_timeout_ms", DEFAULT_TIMEOUT_MS) if cfg else DEFAULT_TIMEOUT_MS), 120000))
        self.viewport = dict(DEFAULT_VIEWPORT)

        self._lock = threading.Lock()
        self._req_q: queue.Queue | None = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._last_url = ""
        self._last_title = ""
        _ACTIVE_BROWSERS.add(self)

    @property
    def active(self) -> bool:
        return self._running and self._thread is not None and self._thread.is_alive()

    def _resolve_workspace_path(self, raw_path: str) -> Path:
        p = Path(str(raw_path)).expanduser()
        if not p.is_absolute():
            p = self.cwd / p
        p = p.resolve()
        if p != self.cwd and self.cwd not in p.parents:
            raise BrowserError(f"Path {raw_path!r} is outside the workspace ({self.cwd}).")
        return p

    def _ensure_worker(self) -> None:
        with self._lock:
            if self.active:
                return
            if not playwright_available():
                raise BrowserError(
                    "Playwright is not installed. Install it with: "
                    "pip install 'uta-ai[browser]' && playwright install chromium"
                )
            req_q: queue.Queue = queue.Queue()
            ready_ev = threading.Event()
            init_err: list[BaseException] = []

            def _worker() -> None:
                from playwright.sync_api import sync_playwright

                pw = None
                browser = None
                context = None
                page = None
                try:
                    pw = sync_playwright().start()
                    browser = pw.chromium.launch(headless=self.headless)
                    context = browser.new_context(
                        user_agent=DEFAULT_USER_AGENT,
                        viewport=self.viewport,
                    )
                    page = context.new_page()
                    page.set_default_timeout(self.timeout_ms)
                except BaseException as exc:
                    init_err.append(exc)
                    for obj in (context, browser):
                        try:
                            if obj is not None:
                                obj.close()
                        except Exception:
                            pass
                    try:
                        if pw is not None:
                            pw.stop()
                    except Exception:
                        pass
                    ready_ev.set()
                    return

                ready_ev.set()
                try:
                    while True:
                        item = req_q.get()
                        if item is None:
                            break
                        fn, res_q = item
                        try:
                            res_q.put((True, fn(page)))
                        except BaseException as exc:
                            res_q.put((False, exc))
                finally:
                    for obj in (page, context, browser):
                        try:
                            if obj is not None:
                                obj.close()
                        except Exception:
                            pass
                    try:
                        if pw is not None:
                            pw.stop()
                    except Exception:
                        pass

            th = threading.Thread(target=_worker, name="uta-playwright", daemon=True)
            th.start()
            ready_ev.wait(timeout=30.0)
            if init_err:
                raise BrowserError(
                    f"Failed to launch Playwright Chromium: {init_err[0]}. "
                    "Ensure Chromium is installed via `playwright install chromium`."
                )
            if not th.is_alive():
                raise BrowserError("Playwright browser worker exited unexpectedly during startup.")
            self._req_q = req_q
            self._thread = th
            self._running = True

    def _run_on_page(self, fn: Callable[[Any], Any]) -> Any:
        self._ensure_worker()
        assert self._req_q is not None
        res_q: queue.Queue = queue.Queue(maxsize=1)
        self._req_q.put((fn, res_q))
        ok, payload = res_q.get()
        if not ok:
            if isinstance(payload, BrowserError):
                raise payload
            raise BrowserError(f"{type(payload).__name__}: {payload}")
        return payload

    def close(self) -> str:
        with self._lock:
            req_q = self._req_q
            th = self._thread
            self._req_q = None
            self._thread = None
            self._running = False
            self._last_url = ""
            self._last_title = ""
        if req_q is not None:
            try:
                req_q.put(None)
            except Exception:
                pass
        if th is not None and th.is_alive():
            th.join(timeout=5.0)
        return "Browser session closed."

    def status(self) -> dict[str, Any]:
        return {
            "playwright_installed": playwright_available(),
            "active": self.active,
            "headless": self.headless,
            "viewport": self.viewport,
            "url": self._last_url,
            "title": self._last_title,
        }

    def action(
        self,
        action: str,
        url: str = "",
        selector: str = "",
        value: str = "",
        key: str = "",
        path: str = "",
        script: str = "",
        full_page: bool = False,
        direction: str = "down",
        amount: int = 600,
        timeout_ms: int = 15000,
        max_chars: int = 8000,
    ) -> str:
        """Drive a Playwright Chromium browser session (navigate, snapshot, click, fill, type, press, select, wait_for, scroll, screenshot, eval_js, text, back, forward, reload, status, close)."""
        try:
            return self._execute(
                action=action,
                url=url,
                selector=selector,
                value=value,
                key=key,
                path=path,
                script=script,
                full_page=full_page,
                direction=direction,
                amount=amount,
                timeout_ms=timeout_ms,
                max_chars=max_chars,
            )
        except BrowserError as e:
            return f"Browser error: {e}"
        except Exception as e:
            return f"Browser error: {type(e).__name__}: {e}"

    def screenshot(self, url: str = "", path: str = "", full_page: bool = False) -> str:
        """Capture a browser screenshot to a workspace PNG path (navigates first if url is provided)."""
        return self.action(action="screenshot", url=url, path=path, full_page=full_page)

    def _execute(
        self,
        *,
        action: str,
        url: str = "",
        selector: str = "",
        value: str = "",
        key: str = "",
        path: str = "",
        script: str = "",
        full_page: bool = False,
        direction: str = "down",
        amount: int = 600,
        timeout_ms: int = 15000,
        max_chars: int = 8000,
    ) -> str:
        act = str(action or "").strip().lower()
        if not act:
            raise BrowserError("Missing required 'action'.")
        if act == "status":
            return json.dumps(self.status(), ensure_ascii=False, indent=1)
        if act == "close":
            return self.close()

        if act == "eval_js" and self.perm is not None:
            js_src = str(script or value or "")
            if not self.perm.check(f"browser_action eval_js: {js_src[:80]}", "medium"):
                return "DENIED by permission policy"

        t_ms = max(500, min(int(timeout_ms or self.timeout_ms), 120000))
        limit = max(200, min(int(max_chars or 8000), 100000))

        if act in ("navigate", "goto", "open"):
            safe_url = validate_url(url)

            def _goto(page):
                resp = page.goto(safe_url, wait_until="domcontentloaded", timeout=t_ms)
                page.wait_for_timeout(300)
                status_code = resp.status if resp is not None else None
                title = page.title() or ""
                cur_url = page.url
                text = page.inner_text("body") if page.locator("body").count() else ""
                self._last_url = cur_url
                self._last_title = title
                header = f"# {title}\nURL: {cur_url}"
                if status_code is not None:
                    header += f" (HTTP {status_code})"
                return _clip(f"{header}\n\n{text.strip()}", limit)

            return self._run_on_page(_goto)

        if act == "snapshot":
            def _snap(page):
                data = page.evaluate(_SNAPSHOT_JS)
                self._last_url = data.get("url", "")
                self._last_title = data.get("title", "")
                return _clip(json.dumps(data, ensure_ascii=False, indent=1), limit)

            return self._run_on_page(_snap)

        if act == "text":
            sel = str(selector or "body")

            def _text(page):
                loc = page.locator(sel).first
                loc.wait_for(state="attached", timeout=t_ms)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return _clip(loc.inner_text(timeout=t_ms), limit)

            return self._run_on_page(_text)

        if act == "click":
            sel = str(selector or "").strip()
            if not sel:
                raise BrowserError("click requires 'selector'.")

            def _click(page):
                page.locator(sel).first.click(timeout=t_ms)
                page.wait_for_timeout(200)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return f"Clicked {sel!r}. Current page: {self._last_title!r} ({self._last_url})"

            return self._run_on_page(_click)

        if act == "fill":
            sel = str(selector or "").strip()
            if not sel:
                raise BrowserError("fill requires 'selector'.")

            def _fill(page):
                page.locator(sel).first.fill(str(value), timeout=t_ms)
                return f"Filled {sel!r} ({len(str(value))} chars)."

            return self._run_on_page(_fill)

        if act == "type":
            sel = str(selector or "").strip()
            if not sel:
                raise BrowserError("type requires 'selector'.")

            def _type(page):
                page.locator(sel).first.press_sequentially(str(value), timeout=t_ms)
                return f"Typed into {sel!r} ({len(str(value))} chars)."

            return self._run_on_page(_type)

        if act == "press":
            k = str(key or value or "").strip()
            sel = str(selector or "").strip()
            if not k:
                raise BrowserError("press requires 'key' (e.g. 'Enter', 'Tab', 'Escape').")

            def _press(page):
                if sel:
                    page.locator(sel).first.press(k, timeout=t_ms)
                else:
                    page.keyboard.press(k)
                page.wait_for_timeout(150)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return f"Pressed {k!r}. Current URL: {self._last_url}"

            return self._run_on_page(_press)

        if act == "select":
            sel = str(selector or "").strip()
            if not sel:
                raise BrowserError("select requires 'selector' and 'value'.")

            def _select(page):
                chosen = page.locator(sel).first.select_option(str(value), timeout=t_ms)
                return f"Selected {chosen} in {sel!r}."

            return self._run_on_page(_select)

        if act == "wait_for":
            sel = str(selector or "").strip()

            def _wait(page):
                if sel:
                    page.locator(sel).first.wait_for(state="visible", timeout=t_ms)
                    return f"Selector {sel!r} is visible."
                page.wait_for_load_state("networkidle", timeout=t_ms)
                return f"Page reached networkidle at {page.url}"

            return self._run_on_page(_wait)

        if act == "scroll":
            d = str(direction or "down").strip().lower()
            amt = max(50, min(int(amount or 600), 10000))

            def _scroll(page):
                if d == "top":
                    page.evaluate("window.scrollTo(0, 0)")
                elif d == "bottom":
                    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                elif d == "up":
                    page.evaluate(f"window.scrollBy(0, -{amt})")
                else:
                    page.evaluate(f"window.scrollBy(0, {amt})")
                pos = page.evaluate("() => ({x: window.scrollX, y: window.scrollY, h: document.body.scrollHeight})")
                return f"Scrolled {d}. Position: y={pos['y']}/{pos['h']}"

            return self._run_on_page(_scroll)

        if act == "screenshot":
            raw_path = str(path or "").strip() or f".uta/screenshots/shot-{int(time.time() * 1000)}.png"
            target = self._resolve_workspace_path(raw_path)
            if target.suffix.lower() not in (".png", ".jpg", ".jpeg"):
                target = target.with_suffix(".png")
            target.parent.mkdir(parents=True, exist_ok=True)
            nav_url = str(url or "").strip()

            def _shot(page):
                if nav_url:
                    safe_u = validate_url(nav_url)
                    page.goto(safe_u, wait_until="domcontentloaded", timeout=t_ms)
                    page.wait_for_timeout(300)
                page.screenshot(path=str(target), full_page=bool(full_page), timeout=t_ms)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return json.dumps({
                    "path": str(target),
                    "bytes": target.stat().st_size,
                    "url": self._last_url,
                    "title": self._last_title,
                    "full_page": bool(full_page),
                }, ensure_ascii=False)

            return self._run_on_page(_shot)

        if act == "eval_js":
            js_src = str(script or value or "").strip()
            if not js_src:
                raise BrowserError("eval_js requires 'script'.")

            def _eval(page):
                val = page.evaluate(js_src)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return _clip(json.dumps(val, ensure_ascii=False, default=str), limit)

            return self._run_on_page(_eval)

        if act in ("back", "forward", "reload"):
            def _nav(page):
                if act == "back":
                    page.go_back(timeout=t_ms)
                elif act == "forward":
                    page.go_forward(timeout=t_ms)
                else:
                    page.reload(timeout=t_ms)
                self._last_url = page.url
                self._last_title = page.title() or ""
                return f"{act}: {self._last_title!r} ({self._last_url})"

            return self._run_on_page(_nav)

        raise BrowserError(
            f"Unknown browser action {action!r}. Supported: navigate, snapshot, text, click, fill, "
            "type, press, select, wait_for, scroll, screenshot, eval_js, back, forward, reload, status, close."
        )
