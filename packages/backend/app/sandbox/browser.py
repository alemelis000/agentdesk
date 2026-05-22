import asyncio
import base64
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright

from app.schemas import A11yViolation, BrowserPreview, DomElement

# Minimal axe-core rules implemented in pure JS (no external CDN dependency)
_AXE_JS = """
(function() {
  const violations = [];

  // 1. Images without alt text
  document.querySelectorAll('img:not([alt])').forEach(el => {
    violations.push({id:'image-alt', impact:'serious', description:'Image missing alt attribute', selector: el.outerHTML.slice(0,80)});
  });

  // 2. Form inputs without labels
  document.querySelectorAll('input:not([type="hidden"]):not([aria-label]):not([id])').forEach(el => {
    violations.push({id:'label', impact:'critical', description:'Form input has no label', selector: el.outerHTML.slice(0,80)});
  });
  document.querySelectorAll('input[id]').forEach(el => {
    if (!document.querySelector('label[for="'+el.id+'"]') && !el.getAttribute('aria-label') && !el.getAttribute('aria-labelledby')) {
      violations.push({id:'label', impact:'critical', description:'Form input has no associated label', selector: el.id});
    }
  });

  // 3. Links without discernible text
  document.querySelectorAll('a').forEach(el => {
    const text = (el.textContent || '').trim() + (el.getAttribute('aria-label') || '');
    if (!text) violations.push({id:'link-name', impact:'serious', description:'Link has no discernible text', selector: el.outerHTML.slice(0,80)});
  });

  // 4. Buttons without accessible name
  document.querySelectorAll('button').forEach(el => {
    const text = (el.textContent || '').trim() + (el.getAttribute('aria-label') || '');
    if (!text) violations.push({id:'button-name', impact:'critical', description:'Button has no accessible name', selector: el.outerHTML.slice(0,80)});
  });

  // 5. Low contrast detection (basic: color === background on same element)
  document.querySelectorAll('[style*="color"]').forEach(el => {
    const s = el.getAttribute('style') || '';
    if (s.includes('color:white') && s.includes('background:white')) {
      violations.push({id:'color-contrast', impact:'serious', description:'Potential zero-contrast text', selector: el.outerHTML.slice(0,80)});
    }
  });

  // Deduplicate by id
  const seen = {};
  const deduped = violations.filter(v => {
    const key = v.id + ':' + v.selector;
    if (seen[key]) return false;
    seen[key] = true;
    return true;
  });

  return deduped.slice(0, 20);
})()
"""

# JS to extract structured interactive elements for semantic diff
_DOM_SNAPSHOT_JS = """
(function() {
  const TAGS = ['a', 'button', 'input', 'select', 'textarea', 'form', 'h1', 'h2', 'h3', 'nav', 'main', 'header', 'footer'];
  const elements = [];
  TAGS.forEach(tag => {
    document.querySelectorAll(tag).forEach(el => {
      const attrs = {};
      for (const attr of el.attributes) {
        if (['id','class','type','href','name','placeholder','aria-label','role'].includes(attr.name)) {
          attrs[attr.name] = attr.value.slice(0,100);
        }
      }
      elements.push({
        tag,
        text: (el.textContent || '').trim().slice(0, 80),
        attrs,
        children_count: el.children.length
      });
    });
  });
  return elements.slice(0, 100);
})()
"""

RESPONSIVE_VIEWPORTS = {
    "desktop": {"width": 1440, "height": 900},
    "tablet":  {"width": 768,  "height": 1024},
    "mobile":  {"width": 390,  "height": 844},
}

# ── Browser profiles ──────────────────────────────────────────────────────────

@dataclass
class BrowserProfile:
    """Controls the security model and capabilities of a browser session.

    dev          — localhost-focused debug (default for Claude Code / Cursor)
    web          — real internet navigation, incognito, neutral fingerprint
    research     — read-only web: blocks all mutating requests (POST/PUT/PATCH/DELETE)
    automation   — persistent session with download handling for web automation
    """
    name: str = "dev"

    # Session isolation
    incognito: bool = False           # fresh context, nothing persisted after stop()
    persistent_session: bool = False  # save/restore cookies across restarts

    # Privacy / fingerprint
    neutral_fingerprint: bool = False # generic user-agent, UTC, en-US locale

    # Domain-level access control
    allowed_domains: list[str] = field(default_factory=list)  # empty = all allowed
    blocked_domains: list[str] = field(default_factory=list)
    readonly_domains: list[str] = field(default_factory=list) # block POST/PUT/PATCH/DELETE

    # Download handling
    safe_downloads: bool = False      # redirect downloads to session_dir/downloads/
    downloads_dir: Path | None = None

    # Dev helpers
    localhost_trusted: bool = True    # don't apply domain blocks to localhost


# Built-in presets
DEV_PROFILE = BrowserProfile(
    name="dev",
    localhost_trusted=True,
)

WEB_PROFILE = BrowserProfile(
    name="web",
    incognito=True,
    neutral_fingerprint=True,
    safe_downloads=True,
    localhost_trusted=False,
)

RESEARCH_PROFILE = BrowserProfile(
    name="research",
    incognito=True,
    neutral_fingerprint=True,
    readonly_domains=["*"],   # block all mutating requests
    localhost_trusted=False,
)

AUTOMATION_PROFILE = BrowserProfile(
    name="automation",
    persistent_session=True,
    safe_downloads=True,
    neutral_fingerprint=True,
    localhost_trusted=False,
)

PROFILES: dict[str, BrowserProfile] = {
    "dev": DEV_PROFILE,
    "web": WEB_PROFILE,
    "research": RESEARCH_PROFILE,
    "automation": AUTOMATION_PROFILE,
}

# ── Controller ────────────────────────────────────────────────────────────────

class BrowserController:
    def __init__(
        self,
        localhost_host: str = "localhost",
        mocking_engine=None,
        profile: BrowserProfile | None = None,
        storage_state_path: Path | None = None,
    ) -> None:
        self.localhost_host = localhost_host
        self.mocking_engine = mocking_engine
        self.profile: BrowserProfile = profile or DEV_PROFILE
        self._storage_state_path = storage_state_path

        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._console_errors: list[str] = []
        self._error_stacks: list[str] = []
        self._network_blocked: list[str] = []
        # Per-request mock rules: list of {"pattern": str, "status": int, "body": dict}
        self._mock_rules: list[dict] = []

    async def start(self) -> None:
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=True)
        self._context = await self._make_context()

    async def stop(self) -> None:
        if self._context:
            # Persist session state if configured
            if self.profile.persistent_session and self._storage_state_path:
                try:
                    await self._context.storage_state(path=str(self._storage_state_path))
                except Exception:
                    pass
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()
        self._browser = None
        self._context = None
        self._playwright = None
        self._page = None

    async def _make_context(self) -> BrowserContext:
        """Create a Playwright BrowserContext configured for this profile."""
        if not self._browser:
            raise RuntimeError("Browser not started")

        ctx_opts: dict = {}

        if self.profile.neutral_fingerprint:
            ctx_opts["user_agent"] = (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            )
            ctx_opts["locale"] = "en-US"
            ctx_opts["timezone_id"] = "UTC"

        if self.profile.safe_downloads and self.profile.downloads_dir:
            self.profile.downloads_dir.mkdir(parents=True, exist_ok=True)
            ctx_opts["accept_downloads"] = True

        if (
            self.profile.persistent_session
            and self._storage_state_path
            and self._storage_state_path.exists()
        ):
            ctx_opts["storage_state"] = str(self._storage_state_path)

        context = await self._browser.new_context(**ctx_opts)

        if self.profile.safe_downloads and self.profile.downloads_dir:
            dl_dir = self.profile.downloads_dir

            async def _handle_download(download) -> None:
                name = download.suggested_filename or "download"
                await download.save_as(str(dl_dir / name))

            context.on("download", lambda dl: asyncio.create_task(_handle_download(dl)))

        return context

    # ── Mock rules ────────────────────────────────────────────────────────────

    def add_mock_rule(self, pattern: str, status: int = 200, body: dict | None = None) -> None:
        self._mock_rules.append({"pattern": pattern, "status": status, "body": body or {}})

    def clear_mock_rules(self) -> None:
        self._mock_rules.clear()

    def list_mock_rules(self) -> list[dict]:
        return list(self._mock_rules)

    # ── Public action dispatcher ──────────────────────────────────────────────

    async def act(
        self,
        url: str,
        action: str = "screenshot",
        selector: str | None = None,
        text: str | None = None,
        key: str | None = None,
        value: str | None = None,
        x: float | None = None,
        y: float | None = None,
        scroll_y: int = 600,
        timeout_ms: int = 10_000,
        full_page: bool = True,
    ) -> BrowserPreview:
        if action == "screenshot_responsive":
            return await self._screenshot_responsive(url)

        if action == "watch":
            return await self._watch(url, timeout_ms=timeout_ms)

        page = await self._get_page()
        browser_url = self._browser_reachable_url(url)
        if action in {"navigate", "screenshot", "screenshot_element", "screenshot_a11y", "dom_snapshot"} or page.url == "about:blank":
            await page.goto(browser_url, wait_until="domcontentloaded", timeout=30_000)
        elif browser_url and page.url != browser_url:
            await page.goto(browser_url, wait_until="domcontentloaded", timeout=30_000)

        if action == "click":
            if not selector:
                raise ValueError("selector is required for click")
            await page.click(selector, timeout=timeout_ms)
        elif action == "click_xy":
            if x is None or y is None:
                raise ValueError("x and y are required for click_xy")
            await page.mouse.click(x, y)
        elif action == "type":
            if not selector or text is None:
                raise ValueError("selector and text are required for type")
            await page.fill(selector, text, timeout=timeout_ms)
        elif action == "scroll":
            await page.mouse.wheel(0, scroll_y)
        elif action == "hover":
            if not selector:
                raise ValueError("selector is required for hover")
            await page.hover(selector, timeout=timeout_ms)
        elif action == "keypress":
            if not key:
                raise ValueError("key is required for keypress")
            await page.keyboard.press(key)
        elif action == "select":
            if not selector or value is None:
                raise ValueError("selector and value are required for select")
            await page.select_option(selector, value=value, timeout=timeout_ms)
        elif action == "wait":
            if selector:
                await page.wait_for_selector(selector, timeout=timeout_ms)
            else:
                await page.wait_for_timeout(min(timeout_ms, 5_000))
        elif action == "reload":
            await page.reload(wait_until="domcontentloaded", timeout=30_000)
        elif action == "screenshot_element":
            if not selector:
                raise ValueError("selector is required for screenshot_element")
            return await self._screenshot_element(page, url, selector)
        elif action == "screenshot_a11y":
            return await self._capture(page, public_url=url, full_page=full_page, run_a11y=True)
        elif action == "dom_snapshot":
            return await self._capture(page, public_url=url, full_page=False, run_dom_snapshot=True)

        return await self._capture(page, public_url=url, full_page=full_page)

    async def screenshot(self, url: str) -> BrowserPreview:
        return await self.act(url=url, action="screenshot")

    # ── Multi-viewport ────────────────────────────────────────────────────────

    async def _screenshot_responsive(self, url: str) -> BrowserPreview:
        if not self._browser:
            await self.start()
        if not self._context:
            self._context = await self._make_context()
        browser_url = self._browser_reachable_url(url)

        async def _capture_viewport(name: str, vp: dict) -> tuple[str, str]:
            page = await self._context.new_page()  # type: ignore[union-attr]
            await page.set_viewport_size(vp)
            try:
                await page.goto(browser_url, wait_until="domcontentloaded", timeout=30_000)
                raw = await page.screenshot(type="png", full_page=True)
                return name, f"data:image/png;base64,{base64.b64encode(raw).decode('ascii')}"
            finally:
                await page.close()

        results = await asyncio.gather(*[
            _capture_viewport(name, vp) for name, vp in RESPONSIVE_VIEWPORTS.items()
        ])
        viewports = dict(results)
        now = datetime.now(UTC).isoformat()
        return BrowserPreview(
            url=url,
            screenshot=viewports.get("desktop"),
            updatedAt=now,
            status="live",
            title="",
            viewports=viewports,
            console_errors=self._console_errors[-20:],
            error_stacks=self._error_stacks[-10:],
            network_blocked=self._network_blocked[-20:],
        )

    # ── Watch mode ────────────────────────────────────────────────────────────

    async def _watch(self, url: str, timeout_ms: int = 3000, interval_ms: int = 500) -> BrowserPreview:
        page = await self._get_page()
        browser_url = self._browser_reachable_url(url)
        await page.goto(browser_url, wait_until="domcontentloaded", timeout=30_000)

        frames: list[str] = []
        prev_dom: str = ""
        end_time = asyncio.get_event_loop().time() + (timeout_ms / 1000)
        while asyncio.get_event_loop().time() < end_time:
            try:
                current_dom = await page.locator("body").inner_text(timeout=2_000)
            except Exception:
                current_dom = ""
            if current_dom != prev_dom:
                raw = await page.screenshot(type="png", full_page=False)
                frames.append(f"data:image/png;base64,{base64.b64encode(raw).decode('ascii')}")
                prev_dom = current_dom
            await asyncio.sleep(interval_ms / 1000)

        now = datetime.now(UTC).isoformat()
        frame_map = {f"frame_{i}": f for i, f in enumerate(frames)}
        return BrowserPreview(
            url=url,
            screenshot=frames[-1] if frames else None,
            updatedAt=now,
            status="live",
            dom_summary=f"{len(frames)} DOM change(s) detected over {timeout_ms}ms",
            viewports=frame_map if frame_map else None,
            console_errors=self._console_errors[-20:],
            error_stacks=self._error_stacks[-10:],
            network_blocked=self._network_blocked[-20:],
        )

    # ── Element screenshot ────────────────────────────────────────────────────

    async def _screenshot_element(self, page: Page, public_url: str, selector: str) -> BrowserPreview:
        now = datetime.now(UTC).isoformat()
        locator = page.locator(selector).first
        raw = await locator.screenshot(type="png")
        try:
            text = await locator.inner_text(timeout=3_000)
        except Exception:
            text = ""
        return BrowserPreview(
            url=public_url,
            screenshot=f"data:image/png;base64,{base64.b64encode(raw).decode('ascii')}",
            updatedAt=now,
            status="live",
            dom_summary=f"Element: {selector}\n{text[:500]}",
            console_errors=self._console_errors[-20:],
            error_stacks=self._error_stacks[-10:],
            network_blocked=self._network_blocked[-20:],
        )

    # ── Capture helper ────────────────────────────────────────────────────────

    async def _capture(
        self,
        page: Page,
        public_url: str,
        full_page: bool = True,
        run_a11y: bool = False,
        run_dom_snapshot: bool = False,
    ) -> BrowserPreview:
        now = datetime.now(UTC).isoformat()
        screenshot = await page.screenshot(type="png", full_page=full_page)
        title = await page.title()
        try:
            dom_summary = await page.locator("body").inner_text(timeout=5_000)
        except Exception:
            dom_summary = ""

        a11y_violations: list[A11yViolation] | None = None
        if run_a11y:
            try:
                raw_violations = await page.evaluate(_AXE_JS)
                grouped: dict[str, A11yViolation] = {}
                for v in (raw_violations or []):
                    vid = v.get("id", "unknown")
                    if vid not in grouped:
                        grouped[vid] = A11yViolation(
                            id=vid,
                            impact=v.get("impact", "unknown"),
                            description=v.get("description", ""),
                            nodes=0,
                        )
                    grouped[vid] = A11yViolation(
                        id=grouped[vid].id,
                        impact=grouped[vid].impact,
                        description=grouped[vid].description,
                        nodes=grouped[vid].nodes + 1,
                    )
                a11y_violations = list(grouped.values())
            except Exception:
                a11y_violations = []

        interactive_elements: list[DomElement] | None = None
        if run_dom_snapshot:
            try:
                raw_els = await page.evaluate(_DOM_SNAPSHOT_JS)
                interactive_elements = [
                    DomElement(
                        tag=e.get("tag", ""),
                        text=e.get("text", ""),
                        attrs=e.get("attrs", {}),
                        children_count=e.get("children_count", 0),
                    )
                    for e in (raw_els or [])
                ]
            except Exception:
                interactive_elements = []

        return BrowserPreview(
            url=public_url,
            screenshot=f"data:image/png;base64,{base64.b64encode(screenshot).decode('ascii')}",
            updatedAt=now,
            status="live",
            title=title,
            dom_summary=dom_summary[:4000],
            console_errors=self._console_errors[-20:],
            error_stacks=self._error_stacks[-10:],
            network_blocked=self._network_blocked[-20:],
            a11y_violations=a11y_violations,
            interactive_elements=interactive_elements,
        )

    # ── Page / routing setup ──────────────────────────────────────────────────

    def _browser_reachable_url(self, url: str) -> str:
        parsed = urlsplit(url)
        if parsed.hostname not in {"localhost", "127.0.0.1"} or self.localhost_host in {"localhost", "127.0.0.1"}:
            return url
        netloc = self.localhost_host
        if parsed.port:
            netloc = f"{netloc}:{parsed.port}"
        return urlunsplit((parsed.scheme, netloc, parsed.path, parsed.query, parsed.fragment))

    async def _get_page(self) -> Page:
        if not self._browser:
            await self.start()
        if not self._context:
            self._context = await self._make_context()
        if self._page and not self._page.is_closed():
            return self._page

        self._page = await self._context.new_page()
        await self._page.set_viewport_size({"width": 1280, "height": 800})
        self._page.on("console", self._on_console)
        self._page.on("pageerror", self._on_page_error)
        self._page.on("requestfailed", self._on_request_failed)
        await self._page.route("**/*", self._route_handler)
        return self._page

    async def _route_handler(self, route) -> None:
        request = route.request
        url = request.url
        profile = self.profile

        # Skip domain checks for localhost when localhost_trusted is set
        parsed = urlsplit(url)
        hostname = parsed.hostname or ""
        is_local = hostname in {"localhost", "127.0.0.1", "0.0.0.0"} or hostname.startswith("192.168.")

        if not (is_local and profile.localhost_trusted):
            # 1. Blocked domains
            if profile.blocked_domains and any(b in hostname for b in profile.blocked_domains):
                await route.abort("blockedbyclient")
                self._network_blocked.append(f"[blocked] {url}")
                return

            # 2. Allowlist (if set)
            if profile.allowed_domains and not any(a in hostname for a in profile.allowed_domains):
                await route.abort("blockedbyclient")
                self._network_blocked.append(f"[not-allowed] {url}")
                return

            # 3. Readonly domains — block mutating methods
            method = request.method.upper()
            if profile.readonly_domains and method in {"POST", "PUT", "PATCH", "DELETE"}:
                if profile.readonly_domains == ["*"] or any(r in hostname for r in profile.readonly_domains):
                    await route.abort("blockedbyclient")
                    self._network_blocked.append(f"[readonly-block {method}] {url}")
                    return

        # 4. Agent-configured mock rules
        for rule in self._mock_rules:
            if rule["pattern"] in url:
                await route.fulfill(
                    status=rule.get("status", 200),
                    content_type="application/json",
                    json=rule.get("body", {}),
                )
                return

        # 5. Mocking engine — uses scenario-aware resolve()
        try:
            if self.mocking_engine and self.mocking_engine.state.enabled:
                import asyncio as _asyncio
                mock_resp = self.mocking_engine.resolve(
                    domain=hostname,
                    path=parsed.path,
                    method=request.method.upper(),
                )
                if mock_resp is not None:
                    if mock_resp.get("body") == "__timeout__":
                        raise _asyncio.TimeoutError("Mocked network timeout")
                    body = mock_resp.get("body")
                    status = mock_resp.get("status", 200)
                    if body is None:
                        await route.fulfill(status=status)
                    else:
                        await route.fulfill(
                            status=status,
                            content_type="application/json",
                            json=body,
                        )
                    return
        except Exception:
            pass

        await route.continue_()

    def _on_console(self, message) -> None:
        if message.type == "error":
            self._console_errors.append(message.text)

    def _on_page_error(self, error) -> None:
        stack = getattr(error, "stack", str(error))
        self._error_stacks.append(stack[:1000] if stack else str(error))

    def _on_request_failed(self, request) -> None:
        self._network_blocked.append(request.url)
