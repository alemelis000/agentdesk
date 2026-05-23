import re
from fnmatch import fnmatch
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover
    import tomli as tomllib

from app.schemas import GuardrailResult

DEFAULT_BLOCKED = [
    r"rm\s+-rf\s+/",
    r"rm\s+-rf\s+/\*",
    r":\(\)\{\s*:\|:&\s*\};:",
    r"\bmkfs\b",
    r"\bdd\s+if=",
    r"\bwipefs\b",
    r">\s*/dev/sda",
    r"chmod\s+-R\s+777\s+/",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\binit\s+0\b",
    r"curl\b.*\|\s*sh",
    r"wget\b.*\|\s*sh",
]
DEFAULT_PROTECTED_PATHS = [".env", ".env.*", "*.pem", "*.key", ".ssh/*"]


class GuardrailsEngine:
    def __init__(self, project_dir: Path) -> None:
        self.project_dir = project_dir
        self._policy_path = project_dir / "agentdesk.toml"
        self._policy_mtime: float = 0.0
        self._project_policy: dict = {}
        self._runtime_blocked: list[str] = []  # mutable at runtime via MCP
        self._refresh_policy()

    @property
    def project_policy(self) -> dict:
        self._refresh_policy()
        return self._project_policy

    def _refresh_policy(self) -> None:
        if not self._policy_path.exists():
            self._project_policy = {}
            self._policy_mtime = 0.0
            return
        mtime = self._policy_path.stat().st_mtime
        if mtime != self._policy_mtime:
            self._project_policy = self._load_project_policy()
            self._policy_mtime = mtime

    # ── Runtime rule management ────────────────────────────────────────────────

    def get_policy(self) -> dict:
        """Return full policy snapshot for the guardrail_policy MCP tool."""
        return {
            "builtin_blocked": DEFAULT_BLOCKED,
            "project_blocked": self.project_policy.get("security", {}).get("blocked_commands", []),
            "runtime_blocked": list(self._runtime_blocked),
            "protected_paths": self.project_policy.get("security", {}).get("protected_files", DEFAULT_PROTECTED_PATHS),
            "policy_file": str(self._policy_path),
            "policy_file_exists": self._policy_path.exists(),
        }

    def add_runtime_rule(self, pattern: str) -> bool:
        """Add a temporary blocked-command regex rule (survives only until restart)."""
        if pattern not in self._runtime_blocked:
            re.compile(pattern)  # raises re.error if invalid
            self._runtime_blocked.append(pattern)
            return True
        return False

    def remove_runtime_rule(self, pattern: str) -> bool:
        """Remove a previously added runtime rule."""
        if pattern in self._runtime_blocked:
            self._runtime_blocked.remove(pattern)
            return True
        return False

    def check(self, command: str) -> GuardrailResult:
        for pattern in DEFAULT_BLOCKED:
            if re.search(pattern, command, re.IGNORECASE):
                return GuardrailResult(blocked=True, reason=f"Matches built-in blocked pattern: {pattern}", policy_source="builtin")

        for pattern in self._runtime_blocked:
            if re.search(pattern, command, re.IGNORECASE):
                return GuardrailResult(blocked=True, reason=f"Blocked by runtime rule: {pattern}", policy_source="runtime")

        project_blocked = self.project_policy.get("security", {}).get("blocked_commands", [])
        for pattern in project_blocked:
            if re.search(pattern, command, re.IGNORECASE):
                return GuardrailResult(blocked=True, reason=f"Blocked by project policy: {pattern}", policy_source="project")

        protected = self.project_policy.get("security", {}).get("protected_files", DEFAULT_PROTECTED_PATHS)
        for pattern in protected:
            regex = re.escape(pattern).replace(r"\*", ".*")
            if re.search(regex, command, re.IGNORECASE):
                return GuardrailResult(blocked=True, reason=f"Attempted access to protected file: {pattern}", policy_source="project")

        return GuardrailResult(blocked=False)

    def check_file_access(self, virtual_path: str, write: bool = False) -> str | None:
        normalized = virtual_path.removeprefix("/workspace").lstrip("/\\")
        protected = self.project_policy.get("security", {}).get("protected_files", DEFAULT_PROTECTED_PATHS)
        for pattern in protected:
            if fnmatch(normalized, pattern) or fnmatch(Path(normalized).name, pattern):
                action = "write" if write else "read"
                return f"Blocked {action} access to protected file: {pattern}"
        return None

    def _load_project_policy(self) -> dict:
        if not self._policy_path.exists():
            return {}
        with self._policy_path.open("rb") as file:
            return tomllib.load(file)
