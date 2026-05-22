"""
AgentDesk live terminal dashboard.

Reads from .agentdesk/sessions/{latest}/ and displays a live Rich panel
that the human operator can watch while an autonomous agent is running.

Usage (run in a second terminal while the agent is active):
    python -m app.tui.dashboard [--project=/path/to/repo] [--session=abc12345]

Or via the CLI:
    agentdesk watch [--project=/path/to/repo]

The dashboard writes to stderr so it is safe to use alongside an MCP
server that uses stdout for the protocol.
"""

from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# ── Rich imports (optional dep — graceful fallback) ───────────────────────────
try:
    from rich.columns import Columns
    from rich.console import Console
    from rich.layout import Layout
    from rich.live import Live
    from rich.panel import Panel
    from rich.progress import BarColumn, Progress, TextColumn
    from rich.table import Table
    from rich.text import Text
    _RICH = True
except ImportError:
    _RICH = False


def _fmt_elapsed(seconds: float) -> str:
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h:02d}:{m:02d}:{sec:02d}"
    return f"{m:02d}:{sec:02d}"


def _read_meta(session_dir: Path) -> dict:
    meta_file = session_dir / "meta.json"
    if meta_file.exists():
        try:
            return json.loads(meta_file.read_text())
        except Exception:
            pass
    return {}


def _read_audit_tail(session_dir: Path, n: int = 12) -> list[dict]:
    audit_file = session_dir / "audit.jsonl"
    # Fall back to workspace .agentdesk/audit.jsonl
    if not audit_file.exists():
        meta = _read_meta(session_dir)
        ws = meta.get("workspace", "")
        if ws:
            audit_file = Path(ws) / ".agentdesk" / "audit.jsonl"
    if not audit_file.exists():
        return []
    try:
        lines = audit_file.read_text(encoding="utf-8").strip().splitlines()
        entries = []
        for line in lines[-n:]:
            try:
                entries.append(json.loads(line))
            except Exception:
                pass
        return list(reversed(entries))  # newest first
    except Exception:
        return []


def _find_latest_session(project_dir: Path) -> Path | None:
    sessions_root = project_dir / ".agentdesk" / "sessions"
    if not sessions_root.exists():
        return None
    dirs = sorted(
        (d for d in sessions_root.iterdir() if d.is_dir()),
        key=lambda d: d.stat().st_mtime,
        reverse=True,
    )
    return dirs[0] if dirs else None


# ── Rich rendering ────────────────────────────────────────────────────────────

def _build_layout(session_dir: Path, start_wall: float) -> Layout | str:
    meta = _read_meta(session_dir)
    audit = _read_audit_tail(session_dir)

    session_id = meta.get("session_id", session_dir.name)
    tool_calls = meta.get("tool_calls") or (len(audit))
    max_calls = meta.get("max_tool_calls")
    max_dur = meta.get("max_duration_seconds")
    isolated = meta.get("isolated", False)
    workspace = meta.get("workspace", str(session_dir))
    started_at = meta.get("started_at", "")

    # Compute elapsed from started_at if available, else from our own start
    if started_at:
        try:
            dt = datetime.fromisoformat(started_at)
            elapsed = (datetime.now(timezone.utc) - dt).total_seconds()
        except Exception:
            elapsed = time.time() - start_wall
    else:
        elapsed = time.time() - start_wall

    # ── Header panel ──────────────────────────────────────────────────────────
    header_parts = [
        f"[bold cyan]Session[/] [yellow]{session_id}[/]",
        f"[bold cyan]Elapsed[/] [white]{_fmt_elapsed(elapsed)}[/]",
        f"[bold cyan]Tools[/] [{'red' if max_calls and tool_calls >= max_calls else 'green'}]{tool_calls}"
        + (f"[dim]/{max_calls}[/]" if max_calls else "[/]"),
        f"[bold cyan]Isolated[/] {'[green]yes[/]' if isolated else '[dim]no[/]'}",
    ]
    if max_dur:
        pct = min(elapsed / max_dur, 1.0)
        bar = "█" * int(pct * 20) + "░" * (20 - int(pct * 20))
        header_parts.append(f"[bold cyan]Time[/] [{'red' if pct > 0.8 else 'yellow'}]{bar}[/]")

    header = Panel(
        "  │  ".join(header_parts),
        title="[bold]AgentDesk Agent Monitor[/]",
        border_style="blue",
    )

    # ── Activity table ────────────────────────────────────────────────────────
    table = Table(
        show_header=True,
        header_style="bold magenta",
        border_style="dim",
        expand=True,
        show_lines=False,
    )
    table.add_column("#", style="dim", width=5, justify="right")
    table.add_column("Tool", style="cyan", width=22)
    table.add_column("Detail", style="white")
    table.add_column("ms", style="dim", width=8, justify="right")
    table.add_column("", width=3)  # status icon

    for entry in audit:
        seq = str(entry.get("seq", ""))
        tool = entry.get("tool", "")[:22]
        inp = entry.get("input", {})
        # Build a readable summary from the input dict
        detail = ""
        if isinstance(inp, dict):
            if "command" in inp:
                detail = f"$ {inp['command'][:60]}"
            elif "action" in inp and "url" in inp:
                detail = f"{inp['action']} → {str(inp['url'])[:50]}"
            elif "action" in inp and "path" in inp:
                detail = f"{inp['action']} → {str(inp['path'])[:50]}"
            elif "action" in inp:
                detail = str(inp["action"])[:60]
            else:
                detail = str(inp)[:60]
        dur = str(entry.get("duration_ms", ""))
        err = entry.get("error")
        icon = "[red]✘[/]" if err else "[green]✔[/]"
        table.add_row(seq, tool, detail, dur, icon)

    activity_panel = Panel(table, title="[bold]Tool Activity[/]", border_style="dim blue")

    # ── Workspace path ────────────────────────────────────────────────────────
    footer = Panel(
        f"[dim]Workspace:[/] [white]{workspace}[/]",
        border_style="dim",
        height=3,
    )

    layout = Layout()
    layout.split_column(
        Layout(header, name="header", size=3),
        Layout(activity_panel, name="main"),
        Layout(footer, name="footer", size=3),
    )
    return layout


# ── Fallback plain-text rendering ─────────────────────────────────────────────

def _plain_render(session_dir: Path, start_wall: float) -> None:
    meta = _read_meta(session_dir)
    audit = _read_audit_tail(session_dir, n=8)
    session_id = meta.get("session_id", session_dir.name)
    tool_calls = meta.get("tool_calls") or len(audit)
    elapsed = time.time() - start_wall
    sys.stderr.write(f"\r[AgentDesk] session={session_id}  elapsed={_fmt_elapsed(elapsed)}  tools={tool_calls}  ")
    if audit:
        last = audit[0]
        sys.stderr.write(f"last={last.get('tool','?')} ({last.get('duration_ms','?')}ms)")
    sys.stderr.flush()


# ── Main entrypoint ───────────────────────────────────────────────────────────

def run(project_dir: Path, session_id: str | None = None) -> None:
    """Start the live dashboard. Blocks until Ctrl-C."""
    if session_id:
        session_dir = project_dir / ".agentdesk" / "sessions" / session_id
    else:
        session_dir = _find_latest_session(project_dir)

    if not session_dir or not session_dir.exists():
        sys.stderr.write(
            "[AgentDesk] No active session found. "
            "Start an agent first with: agentdesk agent --isolated\n"
        )
        return

    start_wall = time.time()

    if _RICH:
        console = Console(stderr=True)
        with Live(
            _build_layout(session_dir, start_wall),
            console=console,
            refresh_per_second=1,
            screen=False,
        ) as live:
            try:
                while True:
                    time.sleep(1)
                    live.update(_build_layout(session_dir, start_wall))
            except KeyboardInterrupt:
                pass
    else:
        # Fallback: single-line status in stderr
        sys.stderr.write("[AgentDesk] Install 'rich' for a full dashboard (pip install rich)\n")
        try:
            while True:
                time.sleep(1)
                _plain_render(session_dir, start_wall)
        except KeyboardInterrupt:
            sys.stderr.write("\n")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="AgentDesk live terminal dashboard")
    parser.add_argument("--project", default=None, help="Project directory (default: cwd)")
    parser.add_argument("--session", default=None, help="Session ID (default: latest)")
    args = parser.parse_args()

    _project = Path(args.project) if args.project else Path.cwd()
    run(_project, session_id=args.session)
