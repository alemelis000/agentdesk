"""
Perennial project context engine.

Maintains a persistent, cross-session knowledge base about the project:
  - Codebase index (framework, stack, entry points, file tree summary)
  - Current agent goal (what needs to be accomplished)
  - Project notes (facts about the codebase the agent should remember)
  - Change log (what files the agent has modified)

All data persists in .agentdesk/context.json and survives restarts.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# Files/dirs to skip when indexing
_SKIP_DIRS = {
    ".git", ".agentdesk", "node_modules", "__pycache__", ".pytest_cache",
    "dist", "build", ".next", ".nuxt", ".svelte-kit", "venv", ".venv",
    ".ruff_cache", "coverage", ".coverage",
}
_SKIP_EXTS = {".pyc", ".pyo", ".min.js", ".min.css", ".map", ".lock"}

# Framework detection patterns for static analysis
_FRAMEWORK_FILES = {
    "next.config.js": "Next.js", "next.config.ts": "Next.js", "next.config.mjs": "Next.js",
    "vite.config.ts": "Vite", "vite.config.js": "Vite",
    "nuxt.config.ts": "Nuxt", "nuxt.config.js": "Nuxt",
    "svelte.config.js": "SvelteKit", "svelte.config.ts": "SvelteKit",
    "astro.config.mjs": "Astro", "astro.config.ts": "Astro",
    "remix.config.js": "Remix",
    "angular.json": "Angular",
    "manage.py": "Django",
    "wsgi.py": "Django/Flask",
    "asgi.py": "FastAPI/Django",
    "Cargo.toml": "Rust",
    "go.mod": "Go",
}


class ContextEngine:
    def __init__(self, workspace_dir: Path):
        self.workspace_dir = workspace_dir
        self._context_file = workspace_dir / ".agentdesk" / "context.json"
        self._data: dict[str, Any] = {}
        self._load()

    # ── Persistence ───────────────────────────────────────────────────────────

    def _load(self) -> None:
        if self._context_file.exists():
            try:
                self._data = json.loads(self._context_file.read_text(encoding="utf-8"))
            except Exception:
                self._data = {}
        else:
            self._data = {}

    def _save(self) -> None:
        self._context_file.parent.mkdir(parents=True, exist_ok=True)
        self._context_file.write_text(
            json.dumps(self._data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _now(self) -> str:
        return datetime.now(timezone.utc).isoformat()

    # ── Codebase index ────────────────────────────────────────────────────────

    async def index_codebase(self) -> dict[str, Any]:
        """
        Build a structured index of the workspace.
        Detects framework, stack, entry points, top-level structure.
        Stores result in _data["codebase"] and saves.
        """
        import asyncio
        loop = asyncio.get_event_loop()
        index = await loop.run_in_executor(None, self._index_sync)
        self._data["codebase"] = index
        self._data["codebase_indexed_at"] = self._now()
        self._save()
        return index

    def _index_sync(self) -> dict[str, Any]:
        ws = self.workspace_dir
        framework = self._detect_framework(ws)
        stack = self._detect_stack(ws)
        entry_points = self._find_entry_points(ws)
        top_files = self._top_level_structure(ws)
        git_info = self._git_info(ws)
        return {
            "framework": framework,
            "stack": stack,
            "entry_points": entry_points,
            "top_level": top_files,
            "git": git_info,
            "workspace": str(ws),
        }

    def _detect_framework(self, ws: Path) -> Optional[str]:
        for filename, name in _FRAMEWORK_FILES.items():
            if (ws / filename).exists():
                return name
        # Check package.json dependencies
        pkg = ws / "package.json"
        if pkg.exists():
            try:
                data = json.loads(pkg.read_text(encoding="utf-8"))
                deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                for dep, fw in [
                    ("next", "Next.js"), ("vite", "Vite"), ("nuxt", "Nuxt"),
                    ("@sveltejs/kit", "SvelteKit"), ("astro", "Astro"),
                    ("@remix-run/react", "Remix"), ("@angular/core", "Angular"),
                    ("react", "React"), ("vue", "Vue"),
                ]:
                    if dep in deps:
                        return fw
            except Exception:
                pass
        return None

    def _detect_stack(self, ws: Path) -> list[str]:
        stack = []
        pkg = ws / "package.json"
        if pkg.exists():
            try:
                data = json.loads(pkg.read_text(encoding="utf-8"))
                deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
                for dep, label in [
                    ("typescript", "TypeScript"), ("tailwindcss", "Tailwind CSS"),
                    ("prisma", "Prisma"), ("drizzle-orm", "Drizzle ORM"),
                    ("@tanstack/react-query", "TanStack Query"),
                    ("zustand", "Zustand"), ("zod", "Zod"),
                    ("trpc", "tRPC"), ("@trpc/client", "tRPC"),
                    ("mongoose", "MongoDB"), ("sequelize", "Sequelize"),
                    ("stripe", "Stripe"), ("@clerk/nextjs", "Clerk Auth"),
                    ("next-auth", "NextAuth"), ("lucide-react", "Lucide Icons"),
                ]:
                    if dep in deps:
                        stack.append(label)
            except Exception:
                pass
        # Python — collect from all Python dep files but deduplicate
        python_seen: set[str] = set()
        for fname in ["requirements.txt", "pyproject.toml"]:
            f = ws / fname
            if f.exists():
                content = f.read_text(encoding="utf-8", errors="ignore")
                for dep, label in [
                    ("fastapi", "FastAPI"), ("django", "Django"), ("flask", "Flask"),
                    ("sqlalchemy", "SQLAlchemy"), ("pydantic", "Pydantic"),
                    ("celery", "Celery"), ("redis", "Redis"),
                ]:
                    if dep in content.lower() and label not in python_seen:
                        python_seen.add(label)
                        stack.append(label)
        # Final dedup preserving order (in case JS labels collide too)
        seen: set[str] = set()
        deduped = []
        for item in stack:
            if item not in seen:
                seen.add(item)
                deduped.append(item)
        return deduped

    def _find_entry_points(self, ws: Path) -> list[str]:
        candidates = [
            "src/main.tsx", "src/main.ts", "src/main.jsx", "src/App.tsx", "src/App.jsx",
            "src/index.tsx", "src/index.ts",
            "src/app/page.tsx", "src/app/layout.tsx",     # Next.js App Router
            "pages/index.tsx", "pages/_app.tsx",           # Next.js Pages Router
            "app.py", "main.py", "server.py", "asgi.py",   # Python
            "index.js", "index.ts",
        ]
        found = []
        for c in candidates:
            if (ws / c).exists():
                found.append(c)
        return found[:8]  # max 8

    def _top_level_structure(self, ws: Path) -> list[str]:
        try:
            entries = []
            for entry in sorted(ws.iterdir()):
                if entry.name in _SKIP_DIRS or entry.name.startswith("."):
                    continue
                entries.append(entry.name + ("/" if entry.is_dir() else ""))
            return entries[:30]
        except Exception:
            return []

    def _git_info(self, ws: Path) -> Optional[dict]:
        """Find git root (walking up from ws) and return branch + recent commits."""
        import subprocess

        # Walk up the directory tree to find the .git folder
        git_root: Optional[Path] = None
        current = ws.resolve()
        for _ in range(10):  # max 10 levels up
            if (current / ".git").exists():
                git_root = current
                break
            parent = current.parent
            if parent == current:
                break
            current = parent

        cwd = git_root or ws
        try:
            result = subprocess.run(
                ["git", "log", "--oneline", "-5"],
                cwd=cwd, capture_output=True, text=True, timeout=3,
            )
            if result.returncode == 0 and result.stdout.strip():
                commits = [c for c in result.stdout.strip().split("\n") if c]
                branch_r = subprocess.run(
                    ["git", "branch", "--show-current"],
                    cwd=cwd, capture_output=True, text=True, timeout=3,
                )
                branch = branch_r.stdout.strip() if branch_r.returncode == 0 else None
                return {"branch": branch or None, "recent_commits": commits}
        except Exception:
            pass
        return None

    # ── Goal management ───────────────────────────────────────────────────────

    def set_goal(self, goal: str, context: str = "") -> None:
        self._data["goal"] = {
            "text": goal,
            "context": context,
            "set_at": self._now(),
        }
        self._save()

    def get_goal(self) -> Optional[dict]:
        return self._data.get("goal")

    # ── Project notes ─────────────────────────────────────────────────────────

    def add_note(self, note: str, category: str = "general") -> None:
        notes = self._data.setdefault("notes", [])
        notes.append({"text": note, "category": category, "added_at": self._now()})
        # Keep last 100 notes
        self._data["notes"] = notes[-100:]
        self._save()

    def get_notes(self, category: Optional[str] = None) -> list[dict]:
        notes = self._data.get("notes", [])
        if category:
            notes = [n for n in notes if n.get("category") == category]
        return notes

    def clear_notes(self) -> None:
        self._data["notes"] = []
        self._save()

    # ── Change log ────────────────────────────────────────────────────────────

    def record_change(self, file_path: str, action: str = "modified", summary: str = "") -> None:
        changelog = self._data.setdefault("changelog", [])
        changelog.append({
            "file": file_path,
            "action": action,
            "summary": summary,
            "at": self._now(),
        })
        # Keep last 200 changes
        self._data["changelog"] = changelog[-200:]
        self._save()

    def get_changelog(self, limit: int = 20) -> list[dict]:
        return list(reversed(self._data.get("changelog", [])))[:limit]

    # ── Summary / context injection ───────────────────────────────────────────

    def get_context_summary(self) -> str:
        """Return a compact 1-paragraph context string for injection into tool responses."""
        parts = []
        codebase = self._data.get("codebase", {})
        if codebase.get("framework"):
            stack_str = ", ".join(codebase.get("stack", [])[:5])
            parts.append(f"Stack: {codebase['framework']}" + (f" + {stack_str}" if stack_str else ""))
        goal = self._data.get("goal")
        if goal:
            parts.append(f"Current goal: {goal['text']}")
        notes = self._data.get("notes", [])
        if notes:
            parts.append(f"Project notes ({len(notes)}): " + "; ".join(n["text"] for n in notes[-3:]))
        recent = self.get_changelog(5)
        if recent:
            files = ", ".join(c["file"] for c in recent[:5])
            parts.append(f"Recent changes: {files}")
        return " | ".join(parts) if parts else "No project context yet. Call get_project_context to index."

    def get_full_context(self) -> dict[str, Any]:
        """Return the complete context dict."""
        return {
            "codebase": self._data.get("codebase"),
            "codebase_indexed_at": self._data.get("codebase_indexed_at"),
            "goal": self._data.get("goal"),
            "notes": self._data.get("notes", []),
            "changelog": self.get_changelog(20),
            "workspace": str(self.workspace_dir),
        }
