"""
Session report generator — produces a self-contained HTML + JSON summary
of a completed agent run. No external dependencies.

Reads from:
  .agentdesk/sessions/{id}/meta.json
  .agentdesk/sessions/{id}/audit.jsonl
  .agentdesk/sessions/{id}/checkpoints/

And the workspace observation log:
  .agentdesk/observations.jsonl

Output:
  .agentdesk/sessions/{id}/report.html   (self-contained HTML, embeds screenshots)
  .agentdesk/sessions/{id}/report.json   (machine-readable summary)
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path


def _fmt_ms(ms: float | None) -> str:
    if ms is None:
        return "—"
    if ms < 1000:
        return f"{ms:.0f}ms"
    return f"{ms/1000:.1f}s"


def _fmt_elapsed(seconds: float) -> str:
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}h {m}m {sec}s"
    if m:
        return f"{m}m {sec}s"
    return f"{sec}s"


def _read_jsonl(path: Path, limit: int = 500) -> list[dict]:
    if not path.exists():
        return []
    try:
        lines = path.read_text(encoding="utf-8").strip().splitlines()
        result = []
        for line in lines[-limit:]:
            try:
                result.append(json.loads(line))
            except Exception:
                pass
        return result
    except Exception:
        return []


def generate(session_dir: Path, workspace_dir: Path | None = None) -> dict:
    """Generate HTML + JSON report for a session. Returns the summary dict."""

    # ── Read session data ─────────────────────────────────────────────────────
    meta_file = session_dir / "meta.json"
    meta: dict = {}
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text())
        except Exception:
            pass

    audit = _read_jsonl(session_dir / "audit.jsonl")
    ws = workspace_dir or (Path(meta["workspace"]) if meta.get("workspace") else None)
    observations = _read_jsonl(ws / ".agentdesk" / "observations.jsonl") if ws else []

    session_id = meta.get("session_id", session_dir.name)
    started_at = meta.get("started_at", "")
    isolated = meta.get("isolated", False)
    max_calls = meta.get("max_tool_calls")
    max_dur = meta.get("max_duration_seconds")
    tool_calls_total = len(audit)

    # Compute elapsed
    elapsed_s: float = 0
    if started_at:
        try:
            dt = datetime.fromisoformat(started_at)
            elapsed_s = (datetime.now(UTC) - dt).total_seconds()
        except Exception:
            pass

    # ── Aggregations ──────────────────────────────────────────────────────────
    tool_counts: dict[str, int] = {}
    total_dur: float = 0
    errors: list[dict] = []
    goals: list[dict] = []

    for entry in audit:
        tool = entry.get("tool", "unknown")
        tool_counts[tool] = tool_counts.get(tool, 0) + 1
        dur = entry.get("duration_ms") or 0
        total_dur += dur
        if entry.get("error"):
            errors.append(entry)
        if tool == "assert_goal":
            inp = entry.get("input", {})
            out = entry.get("output", "")
            try:
                out_data = json.loads(out) if isinstance(out, str) else {}
            except Exception:
                out_data = {}
            goals.append({
                "goal": inp.get("goal", ""),
                "passed": out_data.get("passed"),
                "evidence": out_data.get("evidence", ""),
            })

    # Observations summary
    obs_errors = [o for o in observations if o.get("console_errors") or o.get("error_stacks")]
    obs_regressions = [o for o in observations if o.get("regression")]

    # ── Summary dict ─────────────────────────────────────────────────────────
    summary = {
        "session_id": session_id,
        "started_at": started_at,
        "elapsed_seconds": round(elapsed_s, 1),
        "elapsed_human": _fmt_elapsed(elapsed_s),
        "isolated": isolated,
        "tool_calls": tool_calls_total,
        "max_tool_calls": max_calls,
        "total_duration_ms": round(total_dur),
        "tool_breakdown": tool_counts,
        "errors": len(errors),
        "goals": goals,
        "goals_passed": sum(1 for g in goals if g.get("passed")),
        "goals_failed": sum(1 for g in goals if g.get("passed") is False),
        "observations": len(observations),
        "obs_with_errors": len(obs_errors),
        "obs_with_regressions": len(obs_regressions),
        "checkpoints": [
            p.name for p in sorted((session_dir / "checkpoints").iterdir())
            if (session_dir / "checkpoints").exists() and p.is_dir()
        ],
        "report_generated_at": datetime.now(UTC).isoformat(),
    }

    # ── Build HTML ────────────────────────────────────────────────────────────
    html = _build_html(summary, audit, observations, goals)

    # ── Write files ───────────────────────────────────────────────────────────
    (session_dir / "report.html").write_text(html, encoding="utf-8")
    (session_dir / "report.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    return summary


def _build_html(summary: dict, audit: list[dict], observations: list[dict], goals: list[dict]) -> str:
    sid = summary["session_id"]
    started = summary["started_at"][:19].replace("T", " ") if summary.get("started_at") else "—"
    elapsed = summary.get("elapsed_human", "—")
    calls = summary["tool_calls"]
    max_calls = summary.get("max_tool_calls") or "∞"
    errors = summary["errors"]
    isolated = "✔ Yes" if summary.get("isolated") else "No"

    # Tool breakdown rows
    breakdown_rows = ""
    for tool, count in sorted(summary.get("tool_breakdown", {}).items(), key=lambda x: -x[1]):
        breakdown_rows += f"<tr><td>{tool}</td><td class='num'>{count}</td></tr>\n"

    # Goal rows
    goal_rows = ""
    for g in goals:
        icon = "✔" if g.get("passed") else ("✘" if g.get("passed") is False else "?")
        cls = "pass" if g.get("passed") else ("fail" if g.get("passed") is False else "unknown")
        goal_rows += (
            f"<tr class='{cls}'>"
            f"<td class='icon'>{icon}</td>"
            f"<td>{g.get('goal','')}</td>"
            f"<td class='evidence'>{g.get('evidence','')}</td>"
            f"</tr>\n"
        )

    # Audit timeline (last 50)
    timeline_rows = ""
    for entry in audit[-50:]:
        ts = entry.get("ts", "")[:19].replace("T", " ")
        tool = entry.get("tool", "")
        inp = entry.get("input", {})
        detail = ""
        if isinstance(inp, dict):
            if "command" in inp:
                detail = f"$ {str(inp['command'])[:80]}"
            elif "action" in inp and "url" in inp:
                detail = f"{inp['action']} → {str(inp.get('url',''))[:60]}"
            elif "action" in inp and "path" in inp:
                detail = f"{inp['action']} → {str(inp.get('path',''))[:60]}"
            elif "action" in inp:
                detail = str(inp["action"])[:80]
        dur = _fmt_ms(entry.get("duration_ms"))
        err_class = " error-row" if entry.get("error") else ""
        timeline_rows += (
            f"<tr class='{err_class}'>"
            f"<td class='ts'>{ts}</td>"
            f"<td class='tool'>{tool}</td>"
            f"<td>{detail}</td>"
            f"<td class='num'>{dur}</td>"
            f"<td>{'✘ ' + str(entry.get('error',''))[:60] if entry.get('error') else '✔'}</td>"
            f"</tr>\n"
        )

    goals_section = ""
    if goals:
        passed = summary.get("goals_passed", 0)
        failed = summary.get("goals_failed", 0)
        goals_section = f"""
<section>
  <h2>Goal Assertions &nbsp;
    <span class='badge pass'>{passed} passed</span>
    <span class='badge fail'>{failed} failed</span>
  </h2>
  <table>
    <thead><tr><th></th><th>Goal</th><th>Evidence</th></tr></thead>
    <tbody>{goal_rows}</tbody>
  </table>
</section>"""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>AgentDesk Report · {sid}</title>
<style>
  :root {{--bg:#0f1117;--surface:#1a1d27;--border:#2d3148;--text:#e2e8f0;--dim:#7c85a2;
    --green:#4ade80;--red:#f87171;--blue:#60a5fa;--yellow:#fbbf24;}}
  *{{box-sizing:border-box;margin:0;padding:0}}
  body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:var(--bg);
    color:var(--text);padding:2rem;font-size:14px;line-height:1.6}}
  h1{{font-size:1.5rem;margin-bottom:.5rem;color:var(--blue)}}
  h2{{font-size:1rem;margin:2rem 0 .75rem;color:var(--dim);text-transform:uppercase;letter-spacing:.08em}}
  section{{margin-bottom:2.5rem}}
  .meta-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:.75rem;margin:1rem 0}}
  .meta-card{{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:.75rem 1rem}}
  .meta-card .label{{font-size:.75rem;color:var(--dim);text-transform:uppercase;letter-spacing:.06em}}
  .meta-card .value{{font-size:1.1rem;font-weight:600;margin-top:.2rem}}
  table{{width:100%;border-collapse:collapse;background:var(--surface);border-radius:8px;overflow:hidden}}
  th{{text-align:left;padding:.5rem .75rem;background:var(--border);font-size:.75rem;
    text-transform:uppercase;letter-spacing:.06em;color:var(--dim)}}
  td{{padding:.45rem .75rem;border-bottom:1px solid var(--border)}}
  tr:last-child td{{border-bottom:none}}
  tr:hover td{{background:rgba(255,255,255,.02)}}
  .num{{text-align:right;font-variant-numeric:tabular-nums;color:var(--dim)}}
  .ts{{color:var(--dim);font-size:.8rem;white-space:nowrap}}
  .tool{{color:var(--blue)}}
  .evidence{{color:var(--dim);font-size:.85rem}}
  .icon{{text-align:center;width:2rem}}
  .pass td{{color:var(--green)}}
  .fail td{{color:var(--red)}}
  .error-row td{{color:var(--red)}}
  .badge{{display:inline-block;padding:.15rem .5rem;border-radius:4px;font-size:.75rem;font-weight:600;margin-left:.4rem}}
  .badge.pass{{background:rgba(74,222,128,.15);color:var(--green)}}
  .badge.fail{{background:rgba(248,113,113,.15);color:var(--red)}}
  .subtitle{{color:var(--dim);font-size:.875rem;margin-bottom:.25rem}}
</style>
</head>
<body>
<h1>AgentDesk Session Report</h1>
<p class="subtitle">Session <code>{sid}</code> · Generated {datetime.now(UTC).strftime('%Y-%m-%d %H:%M')} UTC</p>

<section>
  <h2>Session Overview</h2>
  <div class="meta-grid">
    <div class="meta-card"><div class="label">Started</div><div class="value">{started}</div></div>
    <div class="meta-card"><div class="label">Duration</div><div class="value">{elapsed}</div></div>
    <div class="meta-card"><div class="label">Tool Calls</div><div class="value">{calls} / {max_calls}</div></div>
    <div class="meta-card"><div class="label">Errors</div><div class="value" style="color:{'var(--red)' if errors else 'var(--green)'}">{errors}</div></div>
    <div class="meta-card"><div class="label">Isolated</div><div class="value">{isolated}</div></div>
    <div class="meta-card"><div class="label">Observations</div><div class="value">{summary.get('observations',0)}</div></div>
  </div>
</section>

{goals_section}

<section>
  <h2>Tool Breakdown</h2>
  <table>
    <thead><tr><th>Tool</th><th>Calls</th></tr></thead>
    <tbody>{breakdown_rows}</tbody>
  </table>
</section>

<section>
  <h2>Activity Timeline</h2>
  <table>
    <thead><tr><th>Time</th><th>Tool</th><th>Detail</th><th>Duration</th><th>Status</th></tr></thead>
    <tbody>{timeline_rows}</tbody>
  </table>
</section>
</body>
</html>"""
