"""
TestRunner — structured test runner for pytest, jest, and vitest.

Executes tests in the workspace directory and returns machine-readable
results so agents can inspect pass/fail counts, individual test names,
and raw output without parsing terminal noise themselves.

Return schema (all frameworks):
    {
        "framework":    "pytest" | "jest" | "vitest",
        "passed":       int,
        "failed":       int,
        "errors":       int,
        "skipped":      int,
        "duration_ms":  int,
        "summary":      str,
        "tests":        [{"name": str, "status": "passed|failed|error|skipped", "output": str}],
        "raw_output":   str
    }

On startup / subprocess failure:
    {
        "framework":  str,
        "error":      str,
        "passed":     0,
        "failed":     0,
        "errors":     0,
        "skipped":    0,
        "duration_ms": 0,
        "tests":      [],
        "raw_output": ""
    }
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import sys
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── Regex patterns for pytest output parsing ──────────────────────────────────

# Summary line: "3 passed, 1 failed, 2 errors, 4 skipped in 0.42s"
_PYTEST_SUMMARY_RE = re.compile(
    r"(?:(?P<passed>\d+)\s+passed)?[,\s]*"
    r"(?:(?P<failed>\d+)\s+failed)?[,\s]*"
    r"(?:(?P<errors>\d+)\s+error(?:s)?)?[,\s]*"
    r"(?:(?P<skipped>\d+)\s+(?:skipped|warning(?:s)?))?",
    re.IGNORECASE,
)

# Individual test lines from -v output
# "PASSED tests/test_foo.py::test_bar" or "FAILED tests/test_foo.py::test_bar - AssertionError"
_PYTEST_TEST_LINE_RE = re.compile(
    r"^(?P<status>PASSED|FAILED|ERROR|SKIPPED)\s+(?P<name>\S+?)(?:\s+-\s+(?P<msg>.+))?$",
    re.MULTILINE,
)


def _empty_result(framework: str) -> dict:
    return {
        "framework": framework,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "duration_ms": 0,
        "summary": "",
        "tests": [],
        "raw_output": "",
    }


def _error_result(framework: str, error: str, raw_output: str = "") -> dict:
    return {
        "framework": framework,
        "error": error,
        "passed": 0,
        "failed": 0,
        "errors": 0,
        "skipped": 0,
        "duration_ms": 0,
        "tests": [],
        "raw_output": raw_output,
    }


class TestRunner:
    def __init__(self, workspace_dir: Path) -> None:
        self._workspace = workspace_dir

    # ── Framework detection ───────────────────────────────────────────────────

    def _detect_framework(self) -> str:
        ws = self._workspace

        # pytest detection
        if (ws / "pytest.ini").exists():
            return "pytest"
        if (ws / "setup.cfg").exists():
            content = (ws / "setup.cfg").read_text(errors="replace")
            if "[tool:pytest]" in content or "[pytest]" in content:
                return "pytest"
        if (ws / "pyproject.toml").exists():
            content = (ws / "pyproject.toml").read_text(errors="replace")
            if "[tool.pytest" in content:
                return "pytest"

        # vitest before jest (vitest config is more specific)
        for name in ("vitest.config.ts", "vitest.config.js", "vitest.config.mjs", "vitest.config.cjs"):
            if (ws / name).exists():
                return "vitest"

        for name in ("jest.config.ts", "jest.config.js", "jest.config.mjs", "jest.config.cjs", "jest.config.json"):
            if (ws / name).exists():
                return "jest"

        # Check package.json devDependencies
        pkg = ws / "package.json"
        if pkg.exists():
            try:
                data = json.loads(pkg.read_text(encoding="utf-8"))
                all_deps: dict[str, str] = {}
                all_deps.update(data.get("dependencies", {}))
                all_deps.update(data.get("devDependencies", {}))
                if "vitest" in all_deps:
                    return "vitest"
                if "jest" in all_deps:
                    return "jest"
            except Exception:
                pass

        # Fallback: any Python test files → pytest
        if list(ws.rglob("test_*.py")) or list(ws.rglob("*_test.py")):
            return "pytest"

        return "unknown"

    # ── Public entry point ────────────────────────────────────────────────────

    async def run(
        self,
        framework: str = "auto",
        pattern: str | None = None,
        timeout: int = 120,
    ) -> dict:
        """Detect (if auto) and run the test suite.  Returns structured results."""
        if framework == "auto":
            framework = self._detect_framework()
            if framework == "unknown":
                return _error_result(
                    "unknown",
                    "Could not detect test framework. Add pytest.ini, jest.config.*, "
                    "or vitest.config.* to the workspace.",
                )

        dispatch = {
            "pytest": self._run_pytest,
            "jest": self._run_jest,
            "vitest": self._run_vitest,
        }
        handler = dispatch.get(framework)
        if handler is None:
            return _error_result(framework, f"Unsupported framework: '{framework}'. Choose from: pytest, jest, vitest")

        try:
            return await handler(pattern=pattern, timeout=timeout)
        except Exception as exc:
            logger.exception("test_runner_unhandled framework=%s", framework)
            return _error_result(framework, f"Unhandled error: {exc}")

    # ── Generic subprocess helper ─────────────────────────────────────────────

    async def _run_generic(
        self, cmd: list[str], timeout: int
    ) -> tuple[str, int, float]:
        """Run a subprocess, return (combined_output, exit_code, elapsed_ms).

        Raises asyncio.TimeoutError if the process exceeds *timeout* seconds.
        """
        start = time.monotonic()
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
                cwd=str(self._workspace),
            )
        except FileNotFoundError as exc:
            elapsed = (time.monotonic() - start) * 1000
            raise RuntimeError(f"Executable not found: {cmd[0]!r} — {exc}") from exc
        except OSError as exc:
            elapsed = (time.monotonic() - start) * 1000
            raise RuntimeError(f"Failed to start process {cmd!r}: {exc}") from exc

        try:
            stdout_bytes, _ = await asyncio.wait_for(proc.communicate(), timeout=float(timeout))
        except asyncio.TimeoutError:
            proc.kill()
            await proc.communicate()
            raise

        elapsed = (time.monotonic() - start) * 1000
        output = stdout_bytes.decode("utf-8", errors="replace") if stdout_bytes else ""
        return output, proc.returncode or 0, elapsed

    # ── pytest ────────────────────────────────────────────────────────────────

    async def _run_pytest(self, pattern: str | None, timeout: int) -> dict:
        cmd = [
            sys.executable, "-m", "pytest",
            *(pattern.split() if pattern else []),
            "-v", "--tb=short", "--no-header", "-q",
        ]

        try:
            raw, exit_code, elapsed_ms = await self._run_generic(cmd, timeout)
        except asyncio.TimeoutError:
            return _error_result("pytest", f"Timed out after {timeout}s")
        except RuntimeError as exc:
            return _error_result("pytest", str(exc))

        return self._parse_pytest_output(raw, int(elapsed_ms))

    def _parse_pytest_output(self, raw: str, elapsed_ms: int) -> dict:
        result = _empty_result("pytest")
        result["raw_output"] = raw
        result["duration_ms"] = elapsed_ms

        tests: list[dict[str, str]] = []

        # Individual test status lines
        for m in _PYTEST_TEST_LINE_RE.finditer(raw):
            status_raw = m.group("status").upper()
            status_map = {"PASSED": "passed", "FAILED": "failed", "ERROR": "error", "SKIPPED": "skipped"}
            tests.append({
                "name": m.group("name"),
                "status": status_map.get(status_raw, "unknown"),
                "output": (m.group("msg") or "").strip(),
            })

        result["tests"] = tests

        # Summary line — find the LAST line that contains "passed" or "failed" or "error"
        summary_line = ""
        for line in reversed(raw.splitlines()):
            line_stripped = line.strip()
            if re.search(r"\b(passed|failed|error|skipped)\b", line_stripped, re.IGNORECASE):
                summary_line = line_stripped
                break

        if summary_line:
            result["summary"] = summary_line
            m_sum = _PYTEST_SUMMARY_RE.search(summary_line)
            if m_sum:
                result["passed"] = int(m_sum.group("passed") or 0)
                result["failed"] = int(m_sum.group("failed") or 0)
                result["errors"] = int(m_sum.group("errors") or 0)
                result["skipped"] = int(m_sum.group("skipped") or 0)

        # Fall back to counting individual test entries if summary parse yielded nothing
        if result["passed"] == 0 and result["failed"] == 0 and result["errors"] == 0 and tests:
            from collections import Counter
            counts: Counter[str] = Counter(t["status"] for t in tests)
            result["passed"] = counts["passed"]
            result["failed"] = counts["failed"]
            result["errors"] = counts["error"]
            result["skipped"] = counts["skipped"]

        return result

    # ── jest ──────────────────────────────────────────────────────────────────

    async def _run_jest(self, pattern: str | None, timeout: int) -> dict:
        cmd = [
            "npx", "jest",
            *(pattern.split() if pattern else []),
            "--json",
        ]

        try:
            raw, exit_code, elapsed_ms = await self._run_generic(cmd, timeout)
        except asyncio.TimeoutError:
            return _error_result("jest", f"Timed out after {timeout}s")
        except RuntimeError as exc:
            return _error_result("jest", str(exc))

        return self._parse_jest_output(raw, int(elapsed_ms))

    def _parse_jest_output(self, raw: str, elapsed_ms: int) -> dict:
        result = _empty_result("jest")
        result["raw_output"] = raw
        result["duration_ms"] = elapsed_ms

        # Jest --json writes JSON to stdout (stderr stripped by 2>/dev/null in original spec
        # but since we merge stdout+stderr, we need to find the JSON blob)
        json_data = self._extract_json(raw)
        if json_data is None:
            result["error"] = "Could not parse jest --json output"
            return result

        result["passed"] = json_data.get("numPassedTests", 0)
        result["failed"] = json_data.get("numFailedTests", 0)
        result["skipped"] = json_data.get("numPendingTests", 0)
        result["errors"] = json_data.get("numTodoTests", 0)

        tests: list[dict[str, str]] = []
        for suite in json_data.get("testResults", []):
            for t in suite.get("testResults", []):
                status_raw = t.get("status", "")
                status = {"passed": "passed", "failed": "failed", "pending": "skipped", "todo": "skipped"}.get(
                    status_raw, "unknown"
                )
                failure_msgs = t.get("failureMessages", [])
                tests.append({
                    "name": " > ".join(t.get("ancestorTitles", []) + [t.get("title", "")]),
                    "status": status,
                    "output": "\n".join(failure_msgs) if failure_msgs else "",
                })

        result["tests"] = tests
        result["summary"] = (
            f"{result['passed']} passed, {result['failed']} failed, "
            f"{result['skipped']} skipped"
        )
        return result

    # ── vitest ────────────────────────────────────────────────────────────────

    async def _run_vitest(self, pattern: str | None, timeout: int) -> dict:
        cmd = [
            "npx", "vitest", "run",
            *(pattern.split() if pattern else []),
            "--reporter=json",
        ]

        try:
            raw, exit_code, elapsed_ms = await self._run_generic(cmd, timeout)
        except asyncio.TimeoutError:
            return _error_result("vitest", f"Timed out after {timeout}s")
        except RuntimeError as exc:
            return _error_result("vitest", str(exc))

        return self._parse_vitest_output(raw, int(elapsed_ms))

    def _parse_vitest_output(self, raw: str, elapsed_ms: int) -> dict:
        result = _empty_result("vitest")
        result["raw_output"] = raw
        result["duration_ms"] = elapsed_ms

        json_data = self._extract_json(raw)
        if json_data is None:
            result["error"] = "Could not parse vitest --reporter=json output"
            return result

        # Vitest JSON reporter schema
        num_passed = 0
        num_failed = 0
        num_skipped = 0
        tests: list[dict[str, str]] = []

        for suite in json_data.get("testResults", []):
            for t in suite.get("assertionResults", []):
                status_raw = t.get("status", "")
                if status_raw == "passed":
                    num_passed += 1
                    status = "passed"
                elif status_raw == "failed":
                    num_failed += 1
                    status = "failed"
                else:
                    num_skipped += 1
                    status = "skipped"
                failure_msgs = t.get("failureMessages", [])
                tests.append({
                    "name": " > ".join(t.get("ancestorTitles", []) + [t.get("title", "")]),
                    "status": status,
                    "output": "\n".join(failure_msgs) if failure_msgs else "",
                })

        # Fallback to top-level counters if present
        if not tests:
            num_passed = json_data.get("numPassedTests", num_passed)
            num_failed = json_data.get("numFailedTests", num_failed)
            num_skipped = json_data.get("numPendingTests", num_skipped)

        result["passed"] = num_passed
        result["failed"] = num_failed
        result["skipped"] = num_skipped
        result["tests"] = tests
        result["summary"] = (
            f"{num_passed} passed, {num_failed} failed, {num_skipped} skipped"
        )
        return result

    # ── JSON extraction helper ────────────────────────────────────────────────

    @staticmethod
    def _extract_json(text: str) -> dict | None:
        """Extract the first top-level JSON object or array from *text*.

        Jest / vitest may print non-JSON lines before/after the JSON blob.
        """
        # Fast path: entire string is valid JSON
        stripped = text.strip()
        if stripped.startswith(("{", "[")):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                pass

        # Scan for JSON start
        for start_char, end_char in (("{", "}"), ("[", "]")):
            idx = text.find(start_char)
            if idx == -1:
                continue
            depth = 0
            in_string = False
            escape = False
            end_idx = -1
            for i, ch in enumerate(text[idx:], start=idx):
                if escape:
                    escape = False
                    continue
                if ch == "\\" and in_string:
                    escape = True
                    continue
                if ch == '"' and not escape:
                    in_string = not in_string
                    continue
                if in_string:
                    continue
                if ch == start_char:
                    depth += 1
                elif ch == end_char:
                    depth -= 1
                    if depth == 0:
                        end_idx = i
                        break
            if end_idx != -1:
                try:
                    return json.loads(text[idx: end_idx + 1])
                except json.JSONDecodeError:
                    continue

        return None
