#!/usr/bin/env python3
"""Quorum's MCP server: the parts of a research session that must be exact.

The personas and the Orchestrator are Claude; this server is plain code, so
storage, citation checks, benchmark plans, results parsing and snapshots
behave the same every time and no model writes a number or decides whether a
paper exists. It speaks MCP over stdio (newline-delimited JSON-RPC 2.0) using
only the Python standard library, so the plugin needs nothing installed.
"""

import json
import os
import socket
import subprocess
import sys
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from core import benchmark, citations, evidence, experiment, knowledge, levels, metrics, paper, snapshot, store  # noqa: E402

SERVER_INFO = {"name": "quorum-research", "version": "0.13.2"}
DEFAULT_PROTOCOL = "2025-06-18"
MAX_RESULTS_FILE_BYTES = 2_000_000
INSTRUCTIONS = (
    "Storage and exact checks for Quorum research sessions: projects, saved sessions, citation verification "
    "against OpenAlex and arXiv, approved decisions with benchmark plans, the coding-agent results contract, "
    "results parsing and research snapshots. Use it as the /quorum:research skill describes."
)

PROJECT = {"type": "string", "description": "Project name: letters, digits, '_' or '-'."}
SESSION = {"type": "string", "description": "8-character session id returned by save_session."}


def _tool(name, description, properties, required):
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties, "required": required, "additionalProperties": False}}


TOOLS = [
    _tool("list_projects", "List research projects with their session and decision counts.", {}, []),
    _tool("create_project", "Create a research project.",
          {"name": PROJECT, "description": {"type": "string", "description": "What the project is about."},
           "domain_expertise": {"type": "string", "description": "What the Domain Expert should specialise in."}},
          ["name", "description"]),
    _tool("get_project_context",
          "Everything a new session should start from: the project, its running brief, every approved decision with its benchmark and results, and recent sessions.",
          {"project": PROJECT}, ["project"]),
    _tool("verify_citations",
          "Check, by code, whether cited works exist, against OpenAlex and arXiv. Returns, per citation, verified / not found / lookup failed, plus the matched record.",
          {"citations": {"type": "array", "items": {"type": "string"}, "maxItems": 25,
                         "description": "Each as 'Authors (Year). \"Title\"' — a quoted title matches best."}},
          ["citations"]),
    _tool("save_session",
          "Save the session record so far (create it if session_id is omitted). Call at every checkpoint. The server re-checks citations and keeps its own fields (id, decisions, results).",
          {"project": PROJECT, "session_id": SESSION,
           "record": {"type": "object", "description": "question, notes_summary, panel, literature{landscape,works[{citation,link,what_it_did}],gaps}, "
                      "rounds[{n,guidance,takes[{persona,position,reasoning,confidence,sources,notes_used,open_questions}],discussion[{persona,to,text}]}], "
                      "prior_art[{idea,closest_prior_work,link,overlap,difference,verdict}], fact_check{verified,flagged}, "
                      "knowledge_graph{ideas,links,gaps,hypotheses}, glossary[{term,meaning,category,also}], reported_results, targets, "
                      ""
                      "recommendation{summary,reasoning,differentiation,context_alignment,disagreements,dropped,open_questions}, plain_summary, benchmark_plan"}},
          ["project", "record"]),
    _tool("get_session", "Load a saved session record, to continue it in a new conversation.", {"project": PROJECT, "session_id": SESSION}, ["project", "session_id"]),
    _tool("record_decision",
          "Record that the human approved a decision. Cleans the benchmark plan into a fixed shape and returns the exact results contract the experiment must fill.",
          {"project": PROJECT, "session_id": SESSION, "outcome": {"type": "string", "description": "The decision the human approved."},
           "benchmark_plan": {"type": "object", "description": "The plan the human saw at the checkpoint (Tinker's), unchanged."},
           "basis": {"type": "string", "enum": ["group", "persona"]}, "persona": {"type": "string"},
           "brief_update": {"type": "string", "description": "2-4 sentences of durable context for future sessions."}},
          ["project", "session_id", "outcome"]),
    _tool("save_experiment_prompt",
          "Save the coding-agent prompt for the latest decision. The server appends the exact results contract itself; do not write one.",
          {"project": PROJECT, "session_id": SESSION, "prompt_markdown": {"type": "string"}, "decision_n": {"type": "integer"}},
          ["project", "session_id", "prompt_markdown"]),
    _tool("attach_results",
          "Read an experiment's results file by code, check it against the approved plan, record it, and return the results table.",
          {"project": PROJECT, "session_id": SESSION,
           "results_path": {"type": "string", "description": "Path to results/results.json (preferred)."},
           "results_text": {"type": "string", "description": "The results JSON pasted as text, if there is no file."},
           "decision_n": {"type": "integer"},
           "note": {"type": "string", "description": "The researcher's own notes on this run (a crashed seed, a changed setting), in their words. Saved with the results."}},
          ["project", "session_id"]),
    _tool("annotate_session",
          "Add or replace a saved session's knowledge map, glossary, reported numbers and targets without touching anything else. Reported numbers are checked against the arXiv paper by code. Returns what is still loose, unexplained or unconfirmed.",
          {"project": PROJECT, "session_id": SESSION,
           "knowledge_graph": {"type": "object", "description": "ideas[{id,kind:method|finding|setting,label,detail,works:[1-based numbers into literature.works]}], "
                               "links[{from,to,relation:supports|conflicts|builds_on}], gaps[{id,label,detail,between:[idea ids]}], "
                               "hypotheses[{id:H1,gap,statement,accept_if,reject_if,treatment,baseline,benchmarks,direction:higher|lower,min_difference}]"},
           "glossary": {"type": "array", "items": {"type": "object"}, "description": "[{term, meaning (one plain line), category, also:[other spellings or codes it covers]}]. Merged into the existing glossary."},
           "reported_results": {"type": "array", "items": {"type": "object"}, "maxItems": 30, "description": "[{id:R1, work:1-based number into literature.works, benchmark, metric, unit, model, setting, value:number, quote: sentence copied verbatim from the paper that holds the number, where}]. Replaces the list."},
           "targets": {"type": "array", "items": {"type": "object"}, "description": "[{id:T1, benchmark, metric, unit, model, level:stop|worthwhile|publishable, rule:absolute|gain|close_gap|beat_best, value (for absolute), from, to, fraction, margin, over:[], direction:higher|lower, why}]. References are reported ids or own:<plan condition>; code does the arithmetic. Replaces the list."}},
          ["project", "session_id"]),
    _tool("set_hypothesis",
          "Record the human's verdict on a hypothesis. Only ever call this when the human has just said so themselves.",
          {"project": PROJECT, "session_id": SESSION, "hypothesis_id": {"type": "string"},
           "call": {"type": "string", "enum": ["accepted", "rejected", "inconclusive", "open"]},
           "reason": {"type": "string", "description": "The human's reason, in their words."}},
          ["project", "session_id", "hypothesis_id", "call"]),
    _tool("set_reading_level",
          "Save how the human wants things explained for this project; pages open at that level.",
          {"project": PROJECT, "level": {"type": "string", "enum": ["newcomer", "familiar", "expert"]}}, ["project", "level"]),
    _tool("get_level_texts",
          "The next blocks of a session that still need rewriting for a reading level, with the style to follow. Call again after saving until nothing is left.",
          {"project": PROJECT, "session_id": SESSION, "level": {"type": "string", "enum": ["newcomer", "familiar"]}}, ["project", "session_id", "level"]),
    _tool("save_level_texts",
          "Save rewritten blocks for a reading level. A rewrite that brings in a number the original didn't have is rejected.",
          {"project": PROJECT, "session_id": SESSION, "level": {"type": "string", "enum": ["newcomer", "familiar"]},
           "texts": {"type": "object", "description": "{key: rewritten text}, with the keys get_level_texts gave."}},
          ["project", "session_id", "level", "texts"]),
    _tool("metrics",
          "How Quorum is doing, counted by code: research quality per session, tokens/time/searches per helper from Claude Code's local logs, server errors, and what needs attention. Writes a page too.",
          {"project": PROJECT, "open": {"type": "boolean", "description": "Open the page in the browser. Default true."}}, []),
    _tool("get_experiment_spec",
          "What to code for the approved decision: the plan, the experiment prompt, the exact cells, the checkpoint helper's API and the coding rules.",
          {"project": PROJECT, "session_id": SESSION}, ["project", "session_id"]),
    _tool("save_experiment_code",
          "Save experiment code for the approved decision. The server adds the checkpoint-and-results helper, builds the notebook if asked, and checks syntax and structure without running anything.",
          {"project": PROJECT, "session_id": SESSION, "format": {"type": "string", "enum": ["script", "notebook"]},
           "compute": {"type": "string", "description": "What the human said they can run on, in their words."},
           "files": {"type": "array", "items": {"type": "object"}, "description": "[{name, content}]. experiment.py is required; for a notebook mark cells with '# %%' (and '# %% [markdown]'). Optionally requirements.txt, a job .sh, a README.md."}},
          ["project", "session_id", "format", "compute", "files"]),
    _tool("get_paper_inputs",
          "Everything the paper writer may use for a session that has results: the verified papers with their citation keys, the plan, the results table, the hypotheses with their code readings and the human's calls, the prior-art verdicts, and any earlier draft. Fails if nothing has been measured yet.",
          {"project": PROJECT, "session_id": SESSION}, ["project", "session_id"]),
    _tool("save_paper",
          "Build the paper draft as a LaTeX project and a zip. Sections are plain text with [@key] citations; code escapes them, builds the results and hypothesis tables and the bibliography from verified papers only, and reports any citation, number or claim it could not trace. Compiles nothing.",
          {"project": PROJECT, "session_id": SESSION, "title": {"type": "string"}, "authors": {"type": "string", "description": "As the human wants them shown; optional."},
           "sections": {"type": "object", "description": "{abstract, introduction, related_work, method, experiments, results, discussion, limitations, conclusion}: plain text, `- ` bullets, **bold**, [@key] citations."}},
          ["project", "session_id", "title", "sections"]),
    _tool("open_app",
          "Start Quorum's browser app (if it isn't running) and open it. Returns its private link.",
          {"open": {"type": "boolean", "description": "Open it in the browser. Default true."}}, []),
    _tool("show_page",
          "Open a session as an easy-to-read web page in the human's browser (the latest session if session_id is omitted). The page is built by code from the saved record.",
          {"project": PROJECT, "session_id": SESSION, "open": {"type": "boolean", "description": "Default true."}}, ["project"]),
    _tool("snapshot",
          "A research snapshot, built by code: one session if session_id is given, otherwise the whole project with its results ledger. Also saved under snapshots/.",
          {"project": PROJECT, "session_id": SESSION}, ["project"]),
]


def _evidence(record: dict) -> dict:
    """What the human should hear about the numbers: problems, each check, and each bar as computed."""
    return {"evidence_problems": evidence.evidence_problems(record),
            "numbers": [{"id": r["id"], "value": r["value"], "check": r["check"]["status"]} for r in evidence.normalize_reported(record)],
            "targets": [{"id": t["id"], "benchmark": t["benchmark"], "level": t["level"], "value": t["value"], "formula": t["formula"]}
                        for g in evidence.charts(record) for t in g["targets"]],
            "uncategorised_terms": [e["term"] for e in knowledge.normalize_glossary(record) if e["category"] == "Other"]}


def _start_app() -> str:
    """Runs the browser app in the background (once) and returns its link."""
    info = store.data_root() / ".web" / "server.json"

    def running():
        try:
            data = json.loads(info.read_text())
            os.kill(data["pid"], 0)
            socket.create_connection(("127.0.0.1", data["port"]), timeout=1).close()  # a stopped server can linger as a zombie pid
            return data["link"]
        except (OSError, ValueError, KeyError):
            return ""

    if not running():
        subprocess.Popen([sys.executable, str(Path(__file__).with_name("quorum_web.py")), "--no-open"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        for _ in range(50):
            time.sleep(0.1)
            if running():
                break
    link = running()
    if not link:
        raise ValueError("The browser app didn't start. Try: python3 " + str(Path(__file__).with_name("quorum_web.py")))
    return link


def _open_in_browser(path) -> bool:
    """Opens a local page or link. Its output is discarded: stdout belongs to the MCP protocol."""
    if os.environ.get("QUORUM_NO_OPEN"):
        return False
    command = {"darwin": ["open"], "linux": ["xdg-open"]}.get(sys.platform)
    try:
        if command:
            return subprocess.run(command + [str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.DEVNULL, timeout=15).returncode == 0
        if sys.platform == "win32":
            os.startfile(str(path))
            return True
    except (OSError, subprocess.TimeoutExpired):
        pass
    return False


def _call(name: str, args: dict):
    if name == "list_projects":
        return store.list_projects()
    if name == "create_project":
        return store.create_project(args["name"], args.get("description", ""), args.get("domain_expertise", ""))
    if name == "get_project_context":
        return store.project_context(args["project"])
    if name == "verify_citations":
        return citations.check_many([str(c) for c in args.get("citations", [])])
    if name == "save_session":
        record = store.save_session(args["project"], args["record"], args.get("session_id"))
        lit = record.get("literature") or {}
        works = [w for w in lit.get("works", []) if isinstance(w, dict)]
        return {"session_id": record["id"], "status": record["status"],
                "citations": {"verified": sum(1 for w in works if w.get("verified")), "total": len(works)},
                "transcript": str(store._session_path(args["project"], record["id"]).with_suffix(".md")),
                "page": str(store._session_path(args["project"], record["id"]).with_suffix(".html")),
                "plan_problems": benchmark.plan_problems(record.get("benchmark_plan")),
                "graph_problems": knowledge.graph_problems(record), "undefined_terms": knowledge.undefined_terms(record), **_evidence(record)}
    if name == "get_session":
        return store.load_session(args["project"], args["session_id"])
    if name == "record_decision":
        return store.record_decision(args["project"], args["session_id"], args["outcome"], args.get("benchmark_plan"),
                                     args.get("basis", "group"), args.get("persona", ""), args.get("brief_update", ""))
    if name == "save_experiment_prompt":
        return store.save_experiment_prompt(args["project"], args["session_id"], args["prompt_markdown"], args.get("decision_n"))
    if name == "attach_results":
        text = args.get("results_text") or ""
        if args.get("results_path"):
            path = Path(args["results_path"]).expanduser()
            if not path.is_file():
                raise ValueError(f"No file at {path}.")
            if path.stat().st_size > MAX_RESULTS_FILE_BYTES:
                raise ValueError("The results file is larger than 2 MB; results.json should be a summary, not raw outputs.")
            text = path.read_text()
        if not text.strip():
            raise ValueError("Give results_path (preferred) or results_text.")
        name_ = Path(args["results_path"]).name if args.get("results_path") else "pasted-results.json"
        return store.attach_results(args["project"], args["session_id"], text, name_, args.get("decision_n"), args.get("note", ""))
    if name == "annotate_session":
        record = store.annotate_session(args["project"], args["session_id"], args.get("knowledge_graph"), args.get("glossary"),
                                        args.get("reported_results"), args.get("targets"))
        return {"graph_problems": knowledge.graph_problems(record), "undefined_terms": knowledge.undefined_terms(record), **_evidence(record)}
    if name == "set_hypothesis":
        return store.set_hypothesis(args["project"], args["session_id"], args["hypothesis_id"], args["call"], args.get("reason", ""))
    if name == "set_reading_level":
        return store.set_reading_level(args["project"], args["level"])
    if name == "get_level_texts":
        record = store.load_session(args["project"], args["session_id"])
        if args["level"] not in levels.REWRITTEN:
            raise ValueError("level must be newcomer or familiar.")
        return {**levels.batch(record, args["level"]), "glossary": knowledge.normalize_glossary(record)}
    if name == "save_level_texts":
        return store.save_level_texts(args["project"], args["session_id"], args["level"], args["texts"])
    if name == "metrics":
        found = metrics.collect(args.get("project") or "")
        path = store.data_root() / "metrics.html"
        path.write_text(metrics.html(found), encoding="utf-8")
        opened = args.get("open", True) is not False and _open_in_browser(path)
        return f"{metrics.markdown(found)}\n(Page: {path}{', opened' if opened else ''})"
    if name == "get_paper_inputs":
        return paper.inputs(args["project"], args["session_id"])
    if name == "save_paper":
        return paper.save(args["project"], args["session_id"], args.get("title", ""), args.get("sections"), args.get("authors", ""))
    if name == "get_experiment_spec":
        return experiment.spec(args["project"], args["session_id"])
    if name == "save_experiment_code":
        return experiment.save_code(args["project"], args["session_id"], args["format"], args["files"], args.get("compute", ""))
    if name == "open_app":
        link = _start_app()
        opened = args.get("open", True) is not False and _open_in_browser(link)
        return {"link": link, "opened": opened, "needs": "Claude Code's command line must be signed in: run `claude auth login` once in a terminal."}
    if name == "show_page":
        path = store.session_page(args["project"], args.get("session_id"))
        opened = args.get("open", True) is not False and _open_in_browser(path)
        return {"path": str(path), "opened": opened}
    if name == "snapshot":
        project = args["project"]
        if args.get("session_id"):
            text = snapshot.session_snapshot(store.load_session(project, args["session_id"]))
            out = store.project_dir(project) / "snapshots" / f"{args['session_id']}.md"
        else:
            records = [store.load_session(project, s["id"]) for s in store.list_sessions(project)]
            brief = (store.project_dir(project) / "brief.md").read_text()
            text = snapshot.project_snapshot(store.load_project(project), records, brief)
            out = store.project_dir(project) / "snapshots" / "PROJECT.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
        return f"{text}\n\n(Saved to {out})"
    raise KeyError(name)


def _result(id_, result):
    return {"jsonrpc": "2.0", "id": id_, "result": result}


def _error(id_, code, message):
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": code, "message": message}}


def handle(msg):
    """One JSON-RPC message in, one response out (None for notifications)."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
        return _error(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid request")
    method, id_, params = msg.get("method"), msg.get("id"), msg.get("params") or {}
    is_notification = "id" not in msg
    if method == "initialize":
        return _result(id_, {"protocolVersion": params.get("protocolVersion") or DEFAULT_PROTOCOL,
                             "capabilities": {"tools": {"listChanged": False}}, "serverInfo": SERVER_INFO, "instructions": INSTRUCTIONS})
    if method == "ping":
        return None if is_notification else _result(id_, {})
    if method == "tools/list":
        return _result(id_, {"tools": TOOLS})
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments") or {}
        if name not in {t["name"] for t in TOOLS}:
            return _error(id_, -32602, f"Unknown tool: {name}")
        started, ok, note = time.monotonic(), True, ""
        try:
            value = _call(name, args)
            text = value if isinstance(value, str) else json.dumps(value, indent=1, ensure_ascii=False)
            if isinstance(value, dict) and value.get("rejected"):
                note = f"rejected: {len(value['rejected'])} blocks"
        except (ValueError, KeyError, TypeError) as e:  # bad input: tell the model what to fix
            ok, note, text = False, str(e), f"Error: {e}"
        except Exception as e:  # anything else is a bug: report it and keep serving
            traceback.print_exc(file=sys.stderr)
            ok, note = False, f"{type(e).__name__}: {e}"
            text = f"Internal error: {note}"
        metrics.log_call(name, args if isinstance(args, dict) else {}, ok, (time.monotonic() - started) * 1000, note)
        if name == "save_session" and ok:
            try:  # remember helper usage before Claude Code clears its logs
                metrics.collect()
            except Exception:
                traceback.print_exc(file=sys.stderr)
        return _result(id_, {"content": [{"type": "text", "text": text}], "isError": not ok})
    if is_notification:
        return None  # notifications/initialized, notifications/cancelled, ...
    return _error(id_, -32601, f"Method not found: {method}")


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            responses = [_error(None, -32700, "Parse error")]
        else:
            responses = [handle(m) for m in msg] if isinstance(msg, list) else [handle(msg)]
        for response in responses:
            if response is not None:
                sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
                sys.stdout.flush()


if __name__ == "__main__":
    main()
