"""How the plugin is doing, counted by code from three places:

- the saved sessions: how well backed the research is;
- the server's own call log: what failed or was refused, and how slow it was;
- Claude Code's local logs of Quorum's subagents: tokens, time and searches.
  Only counts are taken from those logs, never their text.
"""

import datetime
import json
import os
import re
from collections import Counter
from html import escape
from pathlib import Path

from . import benchmark, evidence, knowledge, levels, store

NAMES = {"literature-reviewer": "Lexi", "domain-expert": "Sage", "critic": "Flint", "experiment-designer": "Tinker",
         "fact-checker": "Verity", "explainer": "Explainer"}
COUNTS = ("input", "cache_write", "cache_read", "output")


def _folder() -> Path:
    return store.data_root() / ".metrics"


def _read_lines(path: Path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue
    except OSError:
        return


# ------------------------------------------------------------- the call log
def log_call(tool: str, args: dict, ok: bool, ms: float, note: str = "") -> None:
    """One line per tool call: which tool, where, whether it worked, how long. No research content."""
    try:
        path = _folder() / "calls.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"at": datetime.datetime.now().isoformat(timespec="seconds"), "tool": tool, "project": str(args.get("project") or ""),
                 "session": str(args.get("session_id") or ""), "ok": ok, "ms": round(ms), "note": note[:200]}
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass  # measuring must never break the thing measured


# ------------------------------------------------------------ subagent runs
def _usage(path: Path) -> dict:
    """Token and tool counts from one Claude Code log."""
    messages, tools, stamps, model = {}, {}, [], ""
    for row in _read_lines(path):
        if row.get("timestamp"):
            stamps.append(row["timestamp"])
        message = row.get("message")
        if row.get("type") != "assistant" or not isinstance(message, dict):
            continue
        if isinstance(message.get("usage"), dict):
            messages[message.get("id")] = message["usage"]  # repeated per block: the last one counts once
            model = message.get("model") or model
        for block in message.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                tools[block.get("id")] = block.get("name", "")
    total = {k: 0 for k in COUNTS}
    for u in messages.values():
        for key, field in zip(COUNTS, ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")):
            total[key] += int(u.get(field) or 0)
    seconds = 0
    if len(stamps) > 1:
        try:
            first, last = (datetime.datetime.fromisoformat(s.replace("Z", "+00:00")) for s in (min(stamps), max(stamps)))
            seconds = round((last - first).total_seconds())
        except ValueError:
            pass
    names = Counter(tools.values())
    return {**total, "model": model, "seconds": seconds, "started": min(stamps) if stamps else "",
            "searches": names.get("WebSearch", 0), "fetches": names.get("WebFetch", 0)}


def claude_root() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "projects"


def runs(session_ids=(), keep: bool = True) -> list:
    """Every Quorum subagent run known: those in Claude Code's logs now, plus any
    remembered from before those logs were cleared away."""
    known = {r["id"]: r for r in _read_lines(_folder() / "runs.jsonl") if r.get("id")}
    chats = {}
    for meta in claude_root().glob("*/*/subagents/agent-*.meta.json"):
        try:
            kind = json.loads(meta.read_text()).get("agentType", "")
        except (OSError, json.JSONDecodeError, AttributeError):
            continue
        if not kind.startswith("quorum:"):
            continue
        log = meta.with_name(meta.name.replace(".meta.json", ".jsonl"))
        if not log.is_file():
            continue
        chat = meta.parent.parent
        if chat not in chats:
            main = chat.with_name(chat.name + ".jsonl")
            try:
                text = main.read_text(errors="replace")
            except OSError:
                text = ""
            chats[chat] = [s for s in session_ids if s in text]
        found = chats[chat]
        known[log.stem] = {"id": log.stem, "agent": kind.split(":", 1)[1], "chat": chat.name,
                           "session": found[0] if len(found) == 1 else ("several" if found else known.get(log.stem, {}).get("session", "")),
                           **_usage(log)}
    out = sorted(known.values(), key=lambda r: r.get("started", ""))
    if keep and out:
        try:
            path = _folder() / "runs.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(json.dumps(r) + "\n" for r in out))
        except OSError:
            pass
    return out


def main_chats(found: list) -> dict:
    """What the chats that ran Quorum used themselves (all of each chat, whatever else it held)."""
    total = {k: 0 for k in COUNTS}
    seen = set()
    for chat in {r["chat"] for r in found}:
        for main in claude_root().glob(f"*/{chat}.jsonl"):
            use = _usage(main)
            seen.add(chat)
            for k in COUNTS:
                total[k] += use[k]
    return {**total, "chats": len(seen)}


# ------------------------------------------------------------- the research
def _dicts(v) -> list:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def session_metrics(record: dict) -> dict:
    works = _dicts((record.get("literature") or {}).get("works"))
    numbers = evidence.normalize_reported(record)
    facts = record.get("fact_check") or {}
    decisions = record.get("decisions", [])
    plan = record.get("benchmark_plan")
    graph = knowledge.normalize_graph(record)
    blocks = levels.blocks(record)
    hyps = knowledge.hypotheses_view(record)
    measured = next((d for d in reversed(decisions) if d.get("results")), None)
    return {
        "project": record.get("project", ""), "session": record.get("id", ""), "status": record.get("status", ""),
        "rounds": len(record.get("rounds", [])),
        "papers": len(works), "papers_found": sum(1 for w in works if w.get("verified")),
        "papers_unchecked": sum(1 for w in works if not w.get("checked")),
        "numbers": len(numbers), "numbers_quoted": sum(1 for n in numbers if n["check"]["status"] == "quoted"),
        "numbers_absent": sum(1 for n in numbers if n["check"]["status"] == "absent"),
        "claims_confirmed": len(facts.get("verified") or []), "claims_flagged": len(facts.get("flagged") or []),
        "plan_problems": len(benchmark.plan_problems(plan)) if isinstance(plan, dict) else 0,
        "has_map": bool(graph["ideas"]), "map_problems": len(knowledge.graph_problems(record)) if graph["ideas"] else 0,
        "unexplained_terms": len(knowledge.undefined_terms(record, 500)),
        "easier_levels": round(100 * sum(len(blocks) - len(levels.missing(record, x)) for x in levels.REWRITTEN) / (2 * len(blocks))) if blocks else 0,
        "hypotheses": len(hyps), "hypotheses_settled": sum(1 for h in hyps if h["call"] and h["call"]["call"] in ("accepted", "rejected")),
        "approved": len(decisions), "rounds_to_first_approval": decisions[0].get("approved_round") if decisions else None,
        "results": benchmark.coverage_line(measured["results"][-1]["parsed"]) if measured else "",
    }


def _share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({round(100 * part / whole)}%)" if whole else "none yet"


def warnings(sessions: list, calls: list) -> list:
    out = []
    for s in sessions:
        ref = f"{s['project']} {s['session']}"
        if s["plan_problems"] and not s["approved"]:
            out.append(f"{ref}: the plan can't be approved as it stands ({s['plan_problems']} problems). Continue the session and have Tinker restate it.")
        if s["papers"] and s["papers_found"] / s["papers"] < 0.8:
            out.append(f"{ref}: only {_share(s['papers_found'], s['papers'])} papers were found in a paper index.")
        if s["numbers_absent"]:
            out.append(f"{ref}: {s['numbers_absent']} reported numbers were not found in their paper.")
        if s["claims_flagged"] > s["claims_confirmed"]:
            out.append(f"{ref}: the fact-checker flagged more claims ({s['claims_flagged']}) than it confirmed ({s['claims_confirmed']}).")
        if not s["has_map"]:
            out.append(f"{ref}: no literature map yet. Run /quorum:map {ref}.")
    failed = [c for c in calls if not c.get("ok")]
    if failed:
        out.append(f"{len(failed)} of {len(calls)} server calls failed or were refused. Latest: {failed[-1]['tool']}: {failed[-1]['note']}")
    return out


def collect(project: str = "", keep: bool = True) -> dict:
    names = [p["name"] for p in store.list_projects()]
    if project and project not in names:
        raise ValueError(f"No project '{project}'.")
    records = [store.load_session(n, s["id"]) for n in names if not project or n == project for s in store.list_sessions(n)]
    sessions = [session_metrics(r) for r in records]
    every = [s["id"] for n in names for s in store.list_sessions(n)]
    found = runs(every, keep)
    if project:
        found = [r for r in found if r.get("session") in {s["session"] for s in sessions}]
    calls = [c for c in _read_lines(_folder() / "calls.jsonl") if not project or c.get("project") == project]
    agents = {}
    for r in found:
        a = agents.setdefault(r["agent"], {"agent": r["agent"], "model": r.get("model", ""), "runs": 0, "seconds": 0, "searches": 0, "fetches": 0, **{k: 0 for k in COUNTS}})
        a["runs"] += 1
        for k in ("seconds", "searches", "fetches") + COUNTS:
            a[k] += r.get(k, 0)
    tools = {}
    for c in calls:
        t = tools.setdefault(c["tool"], {"tool": c["tool"], "calls": 0, "failed": 0, "ms": []})
        t["calls"] += 1
        t["failed"] += 0 if c.get("ok") else 1
        t["ms"].append(c.get("ms", 0))
    for t in tools.values():
        times = sorted(t.pop("ms"))
        t["typical_ms"], t["slowest_ms"] = times[len(times) // 2], times[-1]
    return {"project": project, "sessions": sessions, "runs": found,
            "agents": sorted(agents.values(), key=lambda a: -(a["output"] + a["input"] + a["cache_write"])),
            "chats": main_chats(found), "tools": sorted(tools.values(), key=lambda t: -t["calls"]), "warnings": warnings(sessions, calls)}


# ------------------------------------------------------------------ reading
def _k(n: int) -> str:
    return f"{n / 1e6:.2f}M" if n >= 1e6 else f"{n / 1e3:.1f}k" if n >= 1000 else str(n)


def tables(m: dict) -> list:
    """(title, note, header, rows) for every table, shared by the chat and the page."""
    out = []
    s = m["sessions"]
    total = lambda key: sum(x[key] for x in s)
    out.append(("At a glance", "", ["Measure", "Value"], [
        ["Sessions", str(len(s))],
        ["Papers found by code in a paper index", _share(total("papers_found"), total("papers"))],
        ["Reported numbers quoted word for word in their paper", _share(total("numbers_quoted"), total("numbers"))],
        ["Claims confirmed rather than flagged", _share(total("claims_confirmed"), total("claims_confirmed") + total("claims_flagged"))],
        ["Sessions you approved", _share(sum(1 for x in s if x["approved"]), len(s))],
        ["Hypotheses you settled", _share(total("hypotheses_settled"), total("hypotheses"))],
        ["Experiments with results back", str(sum(1 for x in s if x["results"]))]]))
    out.append(("Research quality, by session", "", ["Session", "Status", "Rounds", "Papers found", "Numbers quoted", "Claims confirmed / flagged",
                "Plan problems", "Unexplained terms", "Easier levels"], [
        [f"{x['project']} {x['session']}", x["status"], str(x["rounds"]), f"{x['papers_found']}/{x['papers']}", f"{x['numbers_quoted']}/{x['numbers']}",
         f"{x['claims_confirmed']} / {x['claims_flagged']}", str(x["plan_problems"]), str(x["unexplained_terms"]), f"{x['easier_levels']}%"] for x in s]))
    if m["agents"]:
        out.append(("Usage by helper", "From Claude Code's local logs. 'Re-read' is input served from cache, which counts far less than new input.",
                    ["Helper", "Model", "Runs", "New input", "Re-read", "Output", "Minutes", "Web searches", "Pages read"], [
            [NAMES.get(a["agent"], a["agent"]), a["model"], str(a["runs"]), _k(a["input"] + a["cache_write"]), _k(a["cache_read"]), _k(a["output"]),
             f"{a['seconds'] / 60:.1f}", str(a["searches"]), str(a["fetches"])] for a in m["agents"]]))
        c = m["chats"]
        out.append(("The chats that ran Quorum", "Each whole chat, including anything else said in it.", ["Chats", "New input", "Re-read", "Output"],
                    [[str(c["chats"]), _k(c["input"] + c["cache_write"]), _k(c["cache_read"]), _k(c["output"])]]))
    if m["tools"]:
        out.append(("Server health", "Counted from the call log, which starts with version 0.9.0.", ["Tool", "Calls", "Failed or refused", "Typical ms", "Slowest ms"],
                    [[t["tool"], str(t["calls"]), str(t["failed"]), str(t["typical_ms"]), str(t["slowest_ms"])] for t in m["tools"]]))
    return out


def markdown(m: dict) -> str:
    lines = [f"# Quorum metrics{' — ' + m['project'] if m['project'] else ''}", ""]
    lines += ["## Needs attention", ""] + ([f"- {w}" for w in m["warnings"]] or ["- Nothing flagged."])
    for title, note, head, rows in tables(m):
        lines += ["", f"## {title}", ""] + ([note, ""] if note else [])
        lines += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        lines += ["| " + " | ".join(str(c).replace("|", "\\|") for c in row) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def html(m: dict) -> str:
    def table(head, rows):
        return ('<div class="scroll"><table><tr>' + "".join(f"<th>{escape(h)}</th>" for h in head) + "</tr>"
                + "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in row) + "</tr>" for row in rows) + "</table></div>")

    parts = ['<section class="warn"><h2>Needs attention</h2><ul>'
             + "".join(f"<li>{escape(w)}</li>" for w in m["warnings"] or ["Nothing flagged."]) + "</ul></section>"]
    if m["agents"]:
        top = max(a["output"] for a in m["agents"]) or 1
        bars = "".join(f'<div class="row"><span>{escape(NAMES.get(a["agent"], a["agent"]))}</span><div><i style="width:{max(1, 100 * a["output"] / top):.1f}%" '
                       f'title="{a["runs"]} runs"></i></div><b>{_k(a["output"])}</b></div>' for a in sorted(m["agents"], key=lambda a: -a["output"]))
        parts.append(f"<section><h2>Output tokens by helper</h2>{bars}</section>")
    for title, note, head, rows in tables(m):
        parts.append(f'<section><h2>{escape(title)}</h2>{f"<p>{escape(note)}</p>" if note else ""}{table(head, rows)}</section>')
    css = ("body{margin:0 auto;max-width:1040px;padding:30px 18px 70px;background:#fff;color:#111;font:15px/1.6 -apple-system,BlinkMacSystemFont,sans-serif}"
           "h1{letter-spacing:-.02em}h2{font-size:13px;text-transform:uppercase;letter-spacing:.08em;color:#6b7280;margin:38px 0 10px}p{color:#6b7280;font-size:13.5px}"
           ".scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13.5px}th,td{text-align:left;vertical-align:top;padding:8px 10px;border-bottom:1px solid #eee}"
           "th{font-size:11.5px;text-transform:uppercase;color:#6b7280}td{font-variant-numeric:tabular-nums}"
           ".warn{border:1px solid #fde68a;background:#fffbeb;border-radius:14px;padding:2px 18px 8px}"
           ".row{display:grid;grid-template-columns:90px 1fr 64px;gap:12px;align-items:center;padding:5px 0}.row i{display:block;height:14px;border-radius:0 4px 4px 0;background:#2a78d6}.row b{text-align:right}")
    return ("<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            "<meta http-equiv=Content-Security-Policy content=\"default-src 'none'; style-src 'unsafe-inline'\">"
            f"<title>Quorum metrics</title><style>{css}</style></head><body><h1>Quorum metrics</h1>"
            f"<p>{escape(m['project'] or 'all projects')} · {datetime.datetime.now():%Y-%m-%d %H:%M} · counted by code</p>{''.join(parts)}</body></html>")
