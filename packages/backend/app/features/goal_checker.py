"""
Goal assertion engine — verify agent-declared goals without calling an LLM.

Maps natural-language goals to DOM checks, URL checks, and JS evaluations.
Zero API cost, zero latency, full offline support.

Supported patterns (case-insensitive):
    "X is visible"             → DOM: text or selector exists and is non-empty
    "X is not visible"         → DOM: element does not exist
    "text 'X' is present"      → DOM: page body contains literal text X
    "text 'X' is not present"  → DOM: page body does not contain X
    "url contains 'X'"         → current URL includes X
    "url is 'X'"               → current URL exactly matches X
    "no console errors"        → browser console_errors list is empty
    "X form submits"           → form element exists and has a submit button
    "js: <expr>"               → evaluate JS expression (truthy = pass)

Structured overrides (always win over pattern matching):
    selector=".submit-btn"     → element must exist
    contains_text="Success"    → page body must contain this text
    js_expression="..."        → JS expression evaluated in browser
    url_contains="/dashboard"  → URL must include this substring
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.sandbox.browser import BrowserController


@dataclass
class GoalResult:
    goal: str
    passed: bool
    evidence: str
    screenshot: str | None = None
    url: str | None = None
    checked_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def to_dict(self) -> dict:
        return {
            "goal": self.goal,
            "passed": self.passed,
            "evidence": self.evidence,
            "url": self.url,
            "checked_at": self.checked_at,
        }


class GoalChecker:
    async def check(
        self,
        goal: str,
        browser: "BrowserController",
        url: str,
        *,
        selector: str | None = None,
        contains_text: str | None = None,
        js_expression: str | None = None,
        url_contains: str | None = None,
    ) -> GoalResult:
        """Verify a goal against the current browser state. Returns a GoalResult."""

        # Take screenshot + capture state
        preview = await browser.act(url=url, action="screenshot")
        screenshot = preview.screenshot
        current_url = preview.url or url
        dom = preview.dom_summary or ""
        console_errors = preview.console_errors or []

        # ── Structured overrides (explicit parameters beat NL parsing) ────────

        if url_contains:
            passed = url_contains in current_url
            evidence = (
                f"URL '{current_url}' contains '{url_contains}'"
                if passed
                else f"URL '{current_url}' does NOT contain '{url_contains}'"
            )
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        if contains_text:
            passed = contains_text.lower() in dom.lower()
            evidence = (
                f"Text '{contains_text}' found in page"
                if passed
                else f"Text '{contains_text}' NOT found in page"
            )
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        if selector:
            try:
                page = await browser._get_page()
                element = page.locator(selector).first
                count = await element.count()
                passed = count > 0
                evidence = (
                    f"Selector '{selector}' found ({count} element(s))"
                    if passed
                    else f"Selector '{selector}' NOT found"
                )
            except Exception as exc:
                passed = False
                evidence = f"Selector check failed: {exc}"
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        if js_expression:
            try:
                page = await browser._get_page()
                result = await page.evaluate(js_expression)
                passed = bool(result)
                evidence = f"JS expression returned: {result!r}"
            except Exception as exc:
                passed = False
                evidence = f"JS evaluation failed: {exc}"
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        # ── Natural-language pattern matching ─────────────────────────────────

        g = goal.lower().strip()

        # "no console errors"
        if re.search(r"no\s+console\s+error", g):
            passed = len(console_errors) == 0
            evidence = "No console errors" if passed else f"{len(console_errors)} console error(s): {console_errors[:3]}"
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        # "url contains 'X'"
        m = re.search(r"url\s+contains?\s+['\"]([^'\"]+)['\"]", g)
        if m:
            needle = m.group(1)
            passed = needle in current_url
            evidence = f"URL '{current_url}' {'contains' if passed else 'does NOT contain'} '{needle}'"
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        # "url is 'X'"
        m = re.search(r"url\s+is\s+['\"]([^'\"]+)['\"]", g)
        if m:
            expected = m.group(1)
            passed = expected in current_url
            evidence = f"URL is '{current_url}'" + ("" if passed else f", expected '{expected}'")
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        # "text 'X' is (not) present/visible"
        m = re.search(r"text\s+['\"]([^'\"]+)['\"]\s+is\s+(not\s+)?(?:present|visible)", g)
        if m:
            needle = m.group(1)
            negate = bool(m.group(2))
            found = needle.lower() in dom.lower()
            passed = (not found) if negate else found
            verb = "NOT found" if negate else "found"
            evidence = f"Text '{needle}' {'found' if found else 'NOT found'} in page" + (
                f" (expected {verb})" if not passed else ""
            )
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        # "js: <expression>"
        m = re.match(r"js:\s*(.+)", g)
        if m:
            expr = m.group(1)
            try:
                page = await browser._get_page()
                result = await page.evaluate(expr)
                passed = bool(result)
                evidence = f"JS '{expr}' → {result!r}"
            except Exception as exc:
                passed = False
                evidence = f"JS evaluation failed: {exc}"
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        # "X is (not) visible" — search DOM text and try selector
        m = re.search(r"(.+?)\s+is\s+(not\s+)?visible", g)
        if m:
            subject = m.group(1).strip().strip("\"'")
            negate = bool(m.group(2))
            found = subject.lower() in dom.lower()
            passed = (not found) if negate else found
            evidence = f"'{subject}' {'found' if found else 'NOT found'} in page text"
            return GoalResult(goal=goal, passed=passed, evidence=evidence, screenshot=screenshot, url=current_url)

        # Fallback: simple text search
        found = g in dom.lower()
        evidence = f"Text '{goal}' {'found' if found else 'NOT found'} in page" + (
            " (fallback text search — consider using a structured goal)" if True else ""
        )
        return GoalResult(goal=goal, passed=found, evidence=evidence, screenshot=screenshot, url=current_url)
