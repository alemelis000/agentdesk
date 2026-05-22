"""Test flow recorder and replay.

Records sequences of browser actions as JSON in .agentdesk/flows/.
Replay re-executes the sequence and captures a screenshot after each step.
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from app.sandbox.browser import BrowserController


class FlowManager:
    def __init__(self, workspace_dir: Path) -> None:
        self._flows_dir = workspace_dir / ".agentdesk" / "flows"
        self._flows_dir.mkdir(parents=True, exist_ok=True)
        self._recording: dict | None = None  # active recording state

    def _flow_path(self, name: str) -> Path:
        safe = re.sub(r"[^a-zA-Z0-9_-]", "_", name)[:60]
        return self._flows_dir / f"{safe}.json"

    # ── Recording ──────────────────────────────────────────────────────────────

    def start_recording(self, name: str, base_url: str = "") -> dict:
        self._recording = {
            "name": name,
            "base_url": base_url,
            "steps": [],
            "started_at": time.time(),
        }
        return {"recording": True, "name": name}

    def record_step(self, action: str, **kwargs) -> dict:
        if self._recording is None:
            return {"error": "No active recording. Call start_recording first."}
        step = {"action": action, "ts": time.time(), **{k: v for k, v in kwargs.items() if v is not None}}
        self._recording["steps"].append(step)
        return {"step_index": len(self._recording["steps"]) - 1, "step": step}

    def stop_recording(self) -> dict:
        if self._recording is None:
            return {"error": "No active recording."}
        flow = {**self._recording, "stopped_at": time.time()}
        self._flow_path(flow["name"]).write_text(json.dumps(flow, indent=2), encoding="utf-8")
        self._recording = None
        logger.info("flow_saved", extra={"name": flow["name"], "steps": len(flow["steps"])})
        return {"saved": True, "name": flow["name"], "steps": len(flow["steps"])}

    # ── Listing / loading ──────────────────────────────────────────────────────

    def list_flows(self) -> list[dict]:
        flows = []
        for p in sorted(self._flows_dir.glob("*.json")):
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                flows.append({
                    "name": data.get("name", p.stem),
                    "steps": len(data.get("steps", [])),
                    "base_url": data.get("base_url", ""),
                    "saved_at": data.get("stopped_at", ""),
                })
            except Exception:
                pass
        return flows

    def load_flow(self, name: str) -> dict | None:
        path = self._flow_path(name)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None

    def delete_flow(self, name: str) -> bool:
        path = self._flow_path(name)
        if path.exists():
            path.unlink()
            return True
        return False

    # ── Replay ─────────────────────────────────────────────────────────────────

    async def replay(self, name: str, browser: "BrowserController", base_url: str = "") -> dict:
        flow = self.load_flow(name)
        if not flow:
            return {"error": f"Flow '{name}' not found."}

        url = base_url or flow.get("base_url", "")
        if not url:
            return {"error": "No base_url configured for replay. Pass base_url or save it in the flow."}

        step_results = []
        for i, step in enumerate(flow.get("steps", [])):
            action = step.get("action", "screenshot")
            try:
                preview = await browser.act(
                    url=url,
                    action=action,
                    selector=step.get("selector"),
                    text=step.get("text"),
                    key=step.get("key"),
                    value=step.get("value"),
                    x=step.get("x"),
                    y=step.get("y"),
                    scroll_y=step.get("scroll_y", 600),
                    timeout_ms=step.get("timeout_ms", 10_000),
                    full_page=step.get("full_page", True),
                )
                errors = preview.console_errors + preview.error_stacks
                step_results.append({
                    "step": i,
                    "action": action,
                    "status": "fail" if errors else "pass",
                    "screenshot": preview.screenshot,
                    "errors": errors[:3],
                    "dom_summary": preview.dom_summary[:200],
                })
                # Update URL if navigate
                if action == "navigate" and step.get("url"):
                    url = step["url"]
            except Exception as e:
                step_results.append({
                    "step": i,
                    "action": action,
                    "status": "error",
                    "screenshot": None,
                    "errors": [str(e)],
                })

        passed = sum(1 for s in step_results if s["status"] == "pass")
        failed = len(step_results) - passed
        return {
            "name": name,
            "total": len(step_results),
            "passed": passed,
            "failed": failed,
            "steps": step_results,
        }

    # ── Playwright export ──────────────────────────────────────────────────────

    def export_playwright(self, name: str, output_dir: Path | None = None) -> dict:
        """
        Generate a Playwright TypeScript test file from a saved flow.
        Writes to {output_dir}/{name}.spec.ts (default: workspace/tests/agentdesk/).
        Returns the path and the generated source code.
        """
        flow = self.load_flow(name)
        if not flow:
            return {"error": f"Flow '{name}' not found."}

        steps = flow.get("steps", [])
        base_url = flow.get("base_url", "")
        lines: list[str] = []

        lines.append("import { test, expect } from '@playwright/test';")
        lines.append("")
        func_name = re.sub(r"[^a-zA-Z0-9 ]", " ", name).strip()
        lines.append(f"test('{func_name}', async ({{ page }}) => {{")

        if base_url:
            lines.append(f"  await page.goto('{base_url}');")

        for i, step in enumerate(steps):
            action = step.get("action", "screenshot")
            selector = step.get("selector", "")
            text = step.get("text", "")
            key = step.get("key", "")
            value = step.get("value", "")
            url = step.get("url", "")
            x = step.get("x")
            y = step.get("y")
            scroll_y = step.get("scroll_y", 600)
            timeout = step.get("timeout_ms", 10_000)

            comment = f"  // step {i + 1}: {action}"
            if selector:
                comment += f" — {selector}"
            lines.append(comment)

            if action == "navigate" and url:
                lines.append(f"  await page.goto('{url}');")
            elif action == "click" and selector:
                lines.append(f"  await page.click('{_esc(selector)}');")
            elif action == "click_xy" and x is not None and y is not None:
                lines.append(f"  await page.mouse.click({x}, {y});")
            elif action == "type" and selector and text:
                lines.append(f"  await page.fill('{_esc(selector)}', '{_esc(text)}');")
            elif action == "keypress" and key:
                lines.append(f"  await page.keyboard.press('{key}');")
            elif action == "hover" and selector:
                lines.append(f"  await page.hover('{_esc(selector)}');")
            elif action == "select" and selector and value:
                lines.append(f"  await page.selectOption('{_esc(selector)}', '{_esc(value)}');")
            elif action == "scroll":
                lines.append(f"  await page.mouse.wheel(0, {scroll_y});")
            elif action == "wait" and selector:
                lines.append(f"  await page.waitForSelector('{_esc(selector)}', {{ timeout: {timeout} }});")
            elif action == "wait":
                wait_ms = min(timeout, 5_000)
                lines.append(f"  await page.waitForTimeout({wait_ms});")
            elif action == "reload":
                lines.append("  await page.reload();")
            elif action == "screenshot":
                lines.append(f"  await page.screenshot({{ path: 'screenshots/step-{i + 1}.png' }});")
            else:
                lines.append(f"  // (skipped unsupported action: {action})")

        lines.append("")
        lines.append("  // Assert no console errors")
        lines.append("  const errors: string[] = [];")
        lines.append("  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });")
        lines.append("  expect(errors, 'Console errors detected').toHaveLength(0);")
        lines.append("});")
        lines.append("")

        source = "\n".join(lines)

        # Determine output path
        if output_dir is None:
            output_dir = self._flows_dir.parent.parent / "tests" / "agentdesk"
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        safe_name = re.sub(r"[^a-zA-Z0-9_-]", "_", name)[:60]
        out_path = output_dir / f"{safe_name}.spec.ts"
        out_path.write_text(source, encoding="utf-8")

        logger.info("playwright_test_exported", extra={"name": name, "path": str(out_path)})
        return {
            "success": True,
            "name": name,
            "path": str(out_path),
            "source": source,
            "steps_exported": len(steps),
        }


def _esc(s: str) -> str:
    """Escape single quotes for TypeScript string literals."""
    return s.replace("\\", "\\\\").replace("'", "\\'")
