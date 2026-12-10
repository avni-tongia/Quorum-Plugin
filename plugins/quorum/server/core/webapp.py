"""Quorum in a browser: a small local web app that runs a session from start to finish
and shows it happening.

It starts Claude Code headlessly (`claude -p`) with this plugin, reads the stream of
events, and turns them into a simple list the page draws: which stage, which helper is
working or done, what each said. Everything else, including every decision, is still the
plugin's own tools and your own clicks: nothing is approved unless you press the button.
Only this machine can reach it, and only with the link it prints."""

import glob
import http.server
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.parse
from pathlib import Path

from . import avatars, mapview, page, store
from . import paper as paper_core

ROOT = Path(__file__).resolve().parents[2]          # the plugin folder
WEB = Path(__file__).resolve().parents[1] / "web"
ALLOWED = "Agent,Read,WebSearch,WebFetch,mcp__plugin_quorum_research"
WHO = {"literature-reviewer": "lexi", "domain-expert": "sage", "critic": "flint", "experiment-designer": "tinker",
       "fact-checker": "verity", "explainer": "explainer", "paper-writer": "quill"}
TASKS = (("LITERATURE REVIEW", "literature"), ("INDIVIDUAL TAKE", "takes"), ("OPENING THE DISCUSSION", "discussion"),
         ("DISCUSSION TURN", "discussion"), ("PRIOR-ART CHECK", "checks"), ("BENCHMARK PLAN", "plan"),
         ("EXPERIMENT PROMPT", "approval"), ("EXPERIMENT CODE", "code"), ("PAPER DRAFT", "paper"))
PARTS = ("literature", "discuss", "checks", "benchmark")  # parts of a session that can be run on their own
RUN_ID = re.compile(r"^[a-f0-9]{10}$")
MAX_BODY = 3_000_000
SIGN_IN = ("Claude Code's command line isn't signed in. Run this once in a terminal, then try again:\n\"{binary}\" auth login")


def find_claude() -> str:
    """The Claude Code program: QUORUM_CLAUDE, then `claude` on the path, then the one inside the desktop app."""
    for candidate in (os.environ.get("QUORUM_CLAUDE"), shutil.which("claude")):
        if candidate and os.access(candidate, os.X_OK):
            return candidate
    app = Path.home() / "Library/Application Support/Claude/claude-code"
    found = sorted(glob.glob(str(app / "*/*/claude.app/Contents/MacOS/claude")))
    return found[-1] if found else ""


def _short(name: str) -> str:
    return name.split("__")[-1] if name.startswith("mcp__") else name


# What Claude Code wraps around a helper's report. None of it is for the reader.
HANDBACK = re.compile(r"\A\[Subagent hand-back\].*?The report follows:\n", re.S)
FOOTER = re.compile(r"\n?agentId: \S+ \((?:use SendMessage)[^\n]*(?:\s*<usage>.*?</usage>)?\s*\Z", re.S)


def report_text(text: str) -> str:
    """A helper's own words. "" when there are none: the receipt for a helper sent to the background."""
    text = str(text or "")
    if text.startswith("Async agent launched successfully"):
        return ""
    framed = HANDBACK.match(text)
    if framed:
        text = text[framed.end():]
    text = FOOTER.sub("", text)
    return re.sub(r"(?m)^  ", "", text) if framed else text  # the report itself arrives indented


def literature_map(text: str) -> dict:
    """Lexi's review -> the drawn map. Her WORKS lines and her MAP (a JSON object) become the same
    graph the session page draws. Returns {} when the MAP isn't usable, so the page just skips it."""
    parts, key = {}, ""
    for line in str(text).split("\n"):
        m = re.match(r"^(LANDSCAPE|WORKS|GAPS|MAP|REPORTED NUMBERS)\s*:\s*(.*)$", line)
        if m:
            key = m.group(1)
            parts[key] = m.group(2)
        elif key:
            parts[key] += "\n" + line
    raw = parts.get("MAP", "")
    try:
        graph = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
    except ValueError:
        return {}
    works = []
    for line in parts.get("WORKS", "").split("\n"):
        cells = [c.strip() for c in line.strip().lstrip("-*0123456789. ").split("|")]
        if len(cells) >= 2 and cells[0]:
            works.append({"citation": cells[0], "link": cells[1], "what_it_did": cells[2] if len(cells) > 2 else "",
                          "verified": len(cells) > 3 and cells[3].lower().startswith("verified")})
    record = {"literature": {"works": works}, "knowledge_graph": graph}
    html = mapview.build(record, lambda h: ("", ""))
    return {"html": html, "papers": len(works), "topics": len(record["knowledge_graph"].get("ideas") or [])} if html else {}


class Translator:
    """Claude Code's stream, turned into the few events the page needs."""

    def __init__(self):
        self.agents, self.tools, self.live, self.last_text, self.saved_code = {}, {}, "", "", False
        self.inputs = {}  # what the model passed to the tools whose input the page shows
        self.saved_paper = False
        self.pending = False  # a session is saved and you have not decided yet

    def feed(self, o: dict) -> list:
        kind, out = o.get("type"), []
        if kind == "system" and o.get("subtype") == "init":
            out.append({"k": "session", "claude": o.get("session_id", "")})
            for err in o.get("plugin_errors") or []:
                out.append({"k": "error", "text": f"Plugin problem: {err.get('message', err)}"})
        elif kind == "stream_event" and o.get("parent_tool_use_id") is None:
            delta = (o.get("event") or {}).get("delta") or {}
            if delta.get("type") == "text_delta":
                self.live += delta.get("text", "")
        elif kind == "assistant":
            parent = o.get("parent_tool_use_id")
            for b in (o.get("message") or {}).get("content") or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and parent is None and b.get("text", "").strip():
                    self.live, self.last_text = "", b["text"]
                    out.append({"k": "say", "who": "orchestrator", "text": b["text"]})
                elif b.get("type") == "tool_use":
                    out += self._tool_use(b, parent)
        elif kind == "user":
            content = (o.get("message") or {}).get("content")
            for b in content if isinstance(content, list) else []:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    out += self._tool_result(b, o.get("parent_tool_use_id"))
        elif kind == "result":
            self.live = ""
            out.append({"k": "turn_end", "ok": not o.get("is_error"), "text": str(o.get("result") or ""),
                        "cost": o.get("total_cost_usd")})
        return out

    def _tool_use(self, b: dict, parent) -> list:
        name, data, ident = b.get("name", ""), b.get("input") or {}, b.get("id")
        self.tools[ident] = name
        if _short(name) == "save_paper":
            self.inputs[ident] = data
        if parent is None and name in ("Agent", "Task"):
            role = str(data.get("subagent_type", "")).split(":")[-1]
            prompt = str(data.get("prompt", ""))
            task = next(((t, s) for t, s in TASKS if t in prompt), ("", "work"))
            if role == "explainer":
                task = ("EASIER VERSIONS", "levels")
            elif role == "fact-checker":
                task = ("FACT CHECK", "checks")
            elif role == "paper-writer":
                task = ("PAPER DRAFT", "paper")
            who = WHO.get(role, role or "helper")
            self.agents[ident] = {"who": who, "task": task[0], "stage": task[1]}
            return [{"k": "agent", "state": "start", "id": ident, "who": who, "task": task[0], "stage": task[1],
                     "about": str(data.get("description", ""))[:120]}]
        if parent in self.agents:
            who = self.agents[parent]["who"]
            if name == "WebSearch":
                return [{"k": "activity", "who": who, "text": f"searching: {str(data.get('query', ''))[:90]}"}]
            if name == "WebFetch":
                host = urllib.parse.urlparse(str(data.get("url", ""))).netloc
                return [{"k": "activity", "who": who, "text": f"reading {host or 'a page'}"}]
            if name.startswith("mcp__"):
                return [{"k": "activity", "who": who, "text": {"verify_citations": "checking citations"}.get(_short(name), _short(name))}]
            return []
        if parent is None and name.startswith("mcp__"):
            label = {"save_session": "saving the session", "record_decision": "recording your decision",
                     "save_experiment_prompt": "saving the coding-agent prompt", "save_experiment_code": "saving the code",
                     "show_page": "opening the session page", "save_paper": "saving the paper draft", "get_project_context": "reading the project"}.get(_short(name))
            return [{"k": "activity", "who": "orchestrator", "text": label}] if label else []
        return []

    def _tool_result(self, b: dict, parent) -> list:
        ident, content = b.get("tool_use_id"), b.get("content")
        text = "\n".join(x.get("text", "") for x in content if isinstance(x, dict)) if isinstance(content, list) else str(content or "")
        if ident in self.agents and parent is None:
            a = self.agents[ident]
            text = report_text(text)
            done = [{"k": "agent", "state": "done", "id": ident, "who": a["who"], "task": a["task"], "stage": a["stage"],
                     "text": text, "failed": bool(b.get("is_error"))}]
            if a["stage"] == "literature" and not b.get("is_error"):
                try:
                    drawn = literature_map(text)
                except Exception:  # a bad map must never stop the run
                    drawn = {}
                if drawn:
                    done.append({"k": "map", **drawn})
            return done
        name = _short(self.tools.get(ident, ""))
        try:
            data = json.loads(text)
        except ValueError:
            data = {}
        if name == "save_session" and isinstance(data, dict) and data.get("session_id"):
            self.pending, self.saved_code = True, False
            return [{"k": "saved", "session": data["session_id"], "citations": data.get("citations"), "problems":
                     len(data.get("plan_problems") or []) + len(data.get("graph_problems") or [])}]
        if name == "save_experiment_code" and isinstance(data, dict) and data.get("folder"):
            self.saved_code = True
            return [{"k": "code", "folder": data["folder"], "files": data.get("files"), "run": data.get("run"), "warnings": data.get("warnings")}]
        if name == "attach_results" and isinstance(data, dict) and data.get("matched"):
            self.saved_paper = False
            return [{"k": "results_in", "coverage": data.get("coverage", ""), "readings": data.get("hypothesis_readings", "")}]
        if name == "save_paper" and isinstance(data, dict) and data.get("zip"):
            self.saved_paper = True
            given = self.inputs.get(ident) or {}
            sections = {k: str(v)[:12000] for k, v in (given.get("sections") or {}).items() if isinstance(v, str)}
            return [{"k": "paper", "version": data.get("version"), "folder": data.get("folder"), "files": data.get("files"),
                     "problems": data.get("paper_problems") or [], "title": str(given.get("title", ""))[:200], "sections": sections}]
        if name == "record_decision" and not b.get("is_error"):
            self.pending = False
            return [{"k": "approved"}]
        if name == "record_decision" and b.get("is_error"):
            return [{"k": "error", "text": text[:400]}]
        return []


def waiting_kind(last_text: str, saved_code: bool, pending: bool = False, saved_paper: bool = False, scope: str = "all") -> str:
    """What the human is being asked for. A saved session nobody has decided on is always a
    checkpoint, whatever words the Orchestrator used to say so."""
    if "Before I write the code" in last_text:
        return "code_questions"
    if saved_paper:
        return "paper"
    if "Your call" in last_text or (pending and not saved_code and scope in ("all", "benchmark")):
        return "checkpoint"
    if saved_code:
        return "results"
    return "part_done" if scope in ("literature", "discuss", "checks") else "message"


LEAD = re.compile(r"^(how (do|can|should|would|does|is|are) (you|we|i|one|an?|the)?\s*|what (is|are) (the )?(most|best)?\s*|which |when (does|do|is|should) |why (does|do|is) |can (we|you|an?) |is (it|there) |should (we|i) |does |do )", re.I)
TITLE_ASK = ("Give each research question below a short sidebar title: 2 to 5 words, Title Case, naming its core topic "
             "and approach, no punctuation at the end, no quotes. Answer with only a JSON array of strings, one per question, "
             "in the same order.\n\n")


def short_title(question: str) -> str:
    """A quick title while the real one is being written: the question without its opening words, cut to six words."""
    words = LEAD.sub("", " ".join(str(question or "").split()).rstrip("?")).split()
    if not words:
        return "Untitled question"
    text = " ".join(words[:6]) + ("…" if len(words) > 6 else "")
    return text[0].upper() + text[1:]


class Titles:
    """Short, readable names for questions, written once by a small model and kept in <data>/.web/titles.json."""

    def __init__(self, path: Path, binary: str):
        self.path, self.binary, self.lock, self.busy = path, binary, threading.Lock(), False
        try:
            self.cache = json.loads(path.read_text())
        except (OSError, ValueError):
            self.cache = {}

    def get(self, question: str) -> str:
        return self.cache.get(question) or short_title(question)

    def want(self, questions) -> bool:
        """Starts writing titles for questions that have none; true while that is under way."""
        missing = sorted({q for q in questions if q and q != "(continuing)" and q not in self.cache})
        with self.lock:
            if missing and not self.busy and self.binary:
                self.busy = True
                threading.Thread(target=self._work, args=(missing[:30],), daemon=True).start()
            return self.busy

    def _work(self, questions):
        names = []
        try:
            ask = TITLE_ASK + "\n".join(f"{i + 1}. {q[:600]}" for i, q in enumerate(questions))
            env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
            out = subprocess.run([self.binary, "-p", ask, "--model", "haiku", "--tools", "", "--strict-mcp-config", "--no-session-persistence"],
                                 capture_output=True, text=True, timeout=90, env=env, stdin=subprocess.DEVNULL, cwd=str(self.path.parent)).stdout
            found = re.search(r"\[.*\]", out, re.S)
            names = json.loads(found.group(0)) if found else []
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        with self.lock:
            for i, q in enumerate(questions):  # a question the model didn't name keeps the quick title, so this never loops
                name = " ".join(str(names[i]).split()).strip("\"'.")[:60] if i < len(names) and isinstance(names[i], str) else ""
                self.cache[q] = name or short_title(q)
            self.path.write_text(json.dumps(self.cache, indent=1, ensure_ascii=False))
            self.busy = False


class Run:
    def __init__(self, folder: Path, meta: dict):
        self.folder, self.meta = folder, meta
        self.events, self.lock, self.proc = [], threading.Lock(), None
        self.tr = Translator()
        path = folder / "events.jsonl"
        if path.exists():
            for line in path.read_text().splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("k") == "agent" and event.get("state") == "done":  # logs saved before this was cleaned
                    event["text"] = report_text(event.get("text"))
                self.events.append(event)

    @property
    def id(self) -> str:
        return self.meta["id"]

    def _save_meta(self):
        (self.folder / "meta.json").write_text(json.dumps(self.meta, indent=1))

    def _add(self, event: dict):
        event["t"] = round(time.time(), 1)
        with self.lock:
            self.events.append(event)
            with open(self.folder / "events.jsonl", "a") as f:
                f.write(json.dumps(event) + "\n")

    def send(self, prompt: str, binary: str, data_root: Path):
        if self.meta["status"] == "running":
            raise ValueError("This session is still working.")
        self._add({"k": "you", "text": prompt})
        self.meta.update(status="running", waiting="", updated=time.time())
        self._save_meta()
        threading.Thread(target=self._work, args=(prompt, binary, data_root), daemon=True).start()

    def _work(self, prompt: str, binary: str, data_root: Path):
        cmd = [binary, "-p", prompt, "--output-format", "stream-json", "--verbose", "--include-partial-messages", "--forward-subagent-text",
               "--plugin-dir", str(ROOT), "--allowedTools", ALLOWED]
        if self.meta.get("claude"):
            cmd += ["--resume", self.meta["claude"]]
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}  # use your plan, not an API key
        # helpers must answer in place: a background one returns only a launch receipt
        env["CLAUDE_CODE_DISABLE_BACKGROUND_TASKS"] = "1"
        env["QUORUM_NO_OPEN"] = "1"  # this app shows the report; don't open a second copy that can't take an answer
        ended, failed = False, ""
        try:
            self.proc = subprocess.Popen(cmd, cwd=str(data_root), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=True, bufsize=1)
            stderr = []
            threading.Thread(target=lambda: stderr.extend(self.proc.stderr.readlines()[-20:]), daemon=True).start()
            for line in self.proc.stdout:
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                for event in self.tr.feed(obj):
                    if event["k"] == "session":
                        self.meta["claude"] = event["claude"] or self.meta.get("claude", "")
                    if event["k"] == "saved":
                        self.meta["session"] = event["session"]
                    if event["k"] == "turn_end":
                        ended = True
                        if not event["ok"]:
                            failed = event["text"]
                    self._add(event)
            self.proc.wait()
            if not ended:
                failed = failed or ("".join(stderr).strip()[-400:] or "Claude Code stopped without finishing.")
        except OSError as e:
            failed = f"Could not start Claude Code: {e}"
        finally:
            for pipe in (getattr(self.proc, "stdout", None), getattr(self.proc, "stderr", None)):
                if pipe:
                    pipe.close()
        if failed:
            self._add({"k": "error", "text": SIGN_IN.format(binary=binary) if "authenticate" in failed.lower() or "login" in failed.lower() else failed[:600]})
        self.meta.update(status="error" if failed else "waiting", updated=time.time(),
                         waiting="" if failed else waiting_kind(self.tr.last_text, self.tr.saved_code, self.tr.pending, self.tr.saved_paper, self.meta.get("scope", "all")))
        self._save_meta()

    def cancel(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def view(self, after: int) -> dict:
        with self.lock:
            return {"events": self.events[after:], "next": len(self.events), "live": self.tr.live, "meta": self.meta}


class App:
    def __init__(self, binary: str = ""):
        self.binary = binary or find_claude()
        self.token = secrets.token_urlsafe(18)
        self.runs, self.lock = {}, threading.Lock()
        self.folder = store.data_root() / ".web" / "runs"
        self.folder.mkdir(parents=True, exist_ok=True)
        for meta in sorted(self.folder.glob("*/meta.json")):
            try:
                data = json.loads(meta.read_text())
            except ValueError:
                continue
            if data.get("status") == "running":  # the server stopped mid-run
                data.update(status="error", waiting="")
            self.runs[data["id"]] = Run(meta.parent, data)
        self.titles = Titles(self.folder.parent / "titles.json", self.binary)

    # ---- actions
    def home(self) -> dict:
        projects = []
        for p in store.list_projects():
            sessions = store.list_sessions(p["name"])
            projects.append({"name": p["name"], "description": p.get("description", ""), "level": store.load_project(p["name"]).get("reading_level", ""),
                             "sessions": [{**{k: s.get(k) for k in ("id", "question", "status", "updated", "rounds")},
                                           "title": s.get("title") or self.titles.get(s.get("question", ""))} for s in sessions]})
        runs = sorted((r.meta for r in self.runs.values()), key=lambda m: -m.get("updated", 0))[:40]
        runs = [{**m, "title": m.get("title") or self.titles.get(m.get("question", ""))} for m in runs]
        titling = self.titles.want([s["question"] for p in projects for s in p["sessions"]] + [m.get("question", "") for m in runs])
        return {"projects": projects, "runs": runs, "titling": titling, "claude": {"found": bool(self.binary), "path": self.binary}}

    def _busy(self, project: str, sid: str = ""):
        for r in self.runs.values():
            if r.meta.get("project") == project and (not sid or r.meta.get("session") == sid) and r.meta.get("status") == "running":
                raise ValueError("The panel is still working on this. Wait for it to finish, or stop it first.")

    def rename(self, body: dict) -> dict:
        """Renames a project (its folder) or gives a session a new short name."""
        project, sid, name = str(body.get("project", "")), str(body.get("session", "")), str(body.get("name", "")).strip()
        if sid:
            return store.rename_session(project, sid, name)
        if body.get("run") and not sid:  # a run with nothing saved yet: only the app knows it
            run = self.run(str(body["run"]))
            run.meta["title"] = " ".join(name.split())[:80] or run.meta.get("title", "")
            run._save_meta()
            return {"ok": True}
        name = re.sub(r"\s+", "_", name)
        if not store.NAME_RE.match(name):
            raise ValueError("Project names use letters, digits, '_' or '-', up to 40 characters.")
        self._busy(project)
        result = store.rename_project(project, name)
        for r in self.runs.values():
            if r.meta.get("project") == project:
                r.meta["project"] = name
                r._save_meta()
        return result

    def delete(self, body: dict) -> dict:
        """Moves a project or a session to <data>/.trash; the runs that showed it leave the list."""
        project, sid, rid = str(body.get("project", "")), str(body.get("session", "")), str(body.get("run", ""))
        if rid and not sid:
            run = self.run(rid)
            if run.meta.get("status") == "running":
                raise ValueError("The panel is still working on this. Stop it first.")
            gone = [rid]
        else:
            self._busy(project, sid)
            store.delete_session(project, sid) if sid else store.trash(store.project_dir(project), name=project)
            gone = [k for k, r in self.runs.items() if r.meta.get("project") == project and (not sid or r.meta.get("session") == sid)]
        with self.lock:
            for k in gone:
                store.trash(self.runs.pop(k).folder, name=f"run-{k}")
        return {"ok": True}

    def start(self, body: dict) -> dict:
        if not self.binary:
            raise ValueError("Claude Code wasn't found. Install it (https://claude.ai/install.sh) or set QUORUM_CLAUDE to its path.")
        project = str(body.get("project", "")).strip()
        if not store.NAME_RE.match(project):
            raise ValueError("Project names use letters, digits, '_' or '-', up to 40 characters.")
        if project not in [p["name"] for p in store.list_projects()]:
            about = " ".join(str(body.get("description", "")).split())
            if not about:
                raise ValueError("Say in a sentence what this new project is about.")
            store.create_project(project, about, " ".join(str(body.get("expertise", "")).split()))
        level = body.get("level")
        if level in ("newcomer", "familiar", "expert"):
            store.set_reading_level(project, level)
        elif not store.load_project(project).get("reading_level"):
            store.set_reading_level(project, "familiar")
        go = str(body.get("continue", "")).strip()
        scope = str(body.get("stage") or "all")
        if scope != "all" and scope not in PARTS:
            raise ValueError("Pick which part to run.")
        if scope == "checks" and not go:
            raise ValueError("The checks need a discussion to check. Start with the whole session or the discussion, then add the checks.")
        question = " ".join(str(body.get("question", "")).split())[:2000]
        command = "research" if scope == "all" else scope
        if go:
            store.load_session(project, go)
            question = "(continuing)"
            prompt = f"/quorum:research {project} continue {go}" if scope == "all" else f"/quorum:{scope} {project} {go}"
        else:
            if not question:
                raise ValueError("Type your question.")
            prompt = f"/quorum:{command} {project} {question}"
            notes = str(body.get("notes", ""))[:MAX_BODY]
            if notes.strip():
                path = store.project_dir(project) / "notes" / f"{time.strftime('%Y%m%d-%H%M%S')}-notes.md"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(notes)
                prompt += f" My notes are in {path}."
        rid = secrets.token_hex(5)
        folder = self.folder / rid
        folder.mkdir(parents=True)
        run = Run(folder, {"id": rid, "project": project, "question": question, "status": "waiting", "waiting": "", "claude": "",
                           "session": go, "scope": scope, "created": time.time(), "updated": time.time()})
        run._save_meta()
        with self.lock:
            self.runs[rid] = run
        run.send(prompt, self.binary, store.data_root())
        return {"run": rid}

    def run(self, rid: str) -> Run:
        if not RUN_ID.match(rid or "") or rid not in self.runs:
            raise ValueError("No such run.")
        return self.runs[rid]

    def reply(self, body: dict) -> dict:
        run, text = self.run(str(body.get("run", ""))), " ".join(str(body.get("text", "")).split())[:4000]
        if not text:
            raise ValueError("Type a reply.")
        run.send(text, self.binary, store.data_root())
        return {"ok": True}

    def results(self, body: dict) -> dict:
        run, text = self.run(str(body.get("run", ""))), str(body.get("text", ""))
        if not text.strip() or len(text) > 2_000_000:
            raise ValueError("The results file is empty or over 2 MB.")
        sid = run.meta.get("session")
        if not sid:
            raise ValueError("This run has no saved session yet.")
        name = re.sub(r"[^A-Za-z0-9._-]", "_", str(body.get("filename") or "results.json"))[:60]
        path = store.project_dir(run.meta["project"]) / "results-inbox" / f"{time.strftime('%Y%m%d-%H%M%S')}-{name}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        note = " ".join(str(body.get("note", "")).split())[:3000]
        run.send(f"/quorum:results {run.meta['project']} {sid} {path} {note}".strip(), self.binary, store.data_root())
        return {"ok": True}

    def stage(self, body: dict) -> dict:
        """Add one more part (the discussion, the checks, the plan...) to this run's session."""
        run, part = self.run(str(body.get("run", ""))), str(body.get("part", ""))
        guidance = " ".join(str(body.get("text", "")).split())[:3000]
        if part not in PARTS:
            raise ValueError("Pick which part to add.")
        sid = run.meta.get("session")
        if not sid:
            raise ValueError("This run has no saved session yet.")
        run.tr.saved_code = run.tr.saved_paper = False
        run.meta["scope"] = part
        run.send(f"/quorum:{part} {run.meta['project']} {sid} {guidance}".strip(), self.binary, store.data_root())
        return {"ok": True}

    def paper(self, body: dict) -> dict:
        """Ask for the paper (or a revision) for this run's session."""
        run, notes = self.run(str(body.get("run", ""))), " ".join(str(body.get("text", "")).split())[:2000]
        sid = run.meta.get("session")
        if not sid:
            raise ValueError("This run has no saved session yet.")
        run.send(f"/quorum:paper {run.meta['project']} {sid} {notes}".strip(), self.binary, store.data_root())
        return {"ok": True}

    def paper_zip(self, project: str, sid: str) -> bytes:
        path = paper_core.folder(project, sid) / "paper.zip"
        if not path.is_file():
            raise ValueError("No paper has been drafted for this session yet.")
        return path.read_bytes()

    def session_page(self, project: str, sid: str) -> bytes:
        path = store.session_page(project, sid)
        html = path.read_bytes()
        runs = [r.meta for r in self.runs.values() if r.meta.get("project") == project and r.meta.get("session") == sid]
        if runs:  # shown, not saved: this copy has the answer box, which only works through this app
            rid = max(runs, key=lambda m: m.get("updated", 0))["id"]
            html = page.session_html(store.load_session(project, sid), rid).encode()
        return html.replace(b"<nav><b>Quorum</b>", b'<nav><b><a href="/" style="color:inherit;text-decoration:none">\xe2\x86\x90 Quorum</a></b>', 1)


def handler(app: App, port_of):
    class H(http.server.BaseHTTPRequestHandler):
        server_version = "Quorum"

        def log_message(self, *a):
            pass

        def _host_ok(self) -> bool:
            return self.headers.get("Host", "") in (f"127.0.0.1:{port_of()}", f"localhost:{port_of()}")

        def _authed(self) -> bool:
            cookie = self.headers.get("Cookie", "")
            return f"qt={app.token}" in [c.strip() for c in cookie.split(";")]

        def _send(self, code: int, body: bytes, kind: str = "text/html; charset=utf-8", extra=None, csp: bool = True):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if csp:  # saved session pages carry their own, stricter policy
                self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the browser went away

        def _json(self, code: int, value):
            self._send(code, json.dumps(value).encode(), "application/json")

        def _gate(self, post: bool) -> bool:
            if not self._host_ok():
                self._json(403, {"error": "wrong host"})
                return False
            if post and self.headers.get("Origin", f"http://127.0.0.1:{port_of()}") not in (f"http://127.0.0.1:{port_of()}", f"http://localhost:{port_of()}"):
                self._json(403, {"error": "wrong origin"})
                return False
            return True

        def do_GET(self):
            if not self._gate(False):
                return
            url = urllib.parse.urlparse(self.path)
            query = urllib.parse.parse_qs(url.query)
            if query.get("t") == [app.token]:  # the private link sets a cookie, then goes to the app
                return self._send(302, b"", extra={"Location": "/", "Set-Cookie": f"qt={app.token}; HttpOnly; SameSite=Strict; Path=/"})
            if not self._authed():
                return self._send(401, b"Open the link Quorum printed when it started (it ends with ?t=...).", "text/plain")
            parts = [urllib.parse.unquote(x) for x in url.path.strip("/").split("/")]
            try:
                if url.path == "/":
                    return self._send(200, (WEB / "app.html").read_bytes())
                if url.path in ("/app.js", "/app.css", "/answer.css"):
                    return self._send(200, (WEB / url.path[1:]).read_bytes(), "text/javascript" if url.path.endswith("js") else "text/css")
                if url.path == "/map.css":
                    return self._send(200, page.MAP_CSS.encode(), "text/css")
                if url.path == "/avatars.svg":
                    return self._send(200, avatars.sprite_file().encode(), "image/svg+xml")
                if url.path == "/api/home":
                    return self._json(200, app.home())
                if parts[:2] == ["api", "run"] and len(parts) == 3:
                    return self._json(200, app.run(parts[2]).view(int((query.get("after") or ["0"])[0])))
                if parts[0] == "p" and len(parts) == 4 and parts[3] == "paper.zip":
                    return self._send(200, app.paper_zip(parts[1], parts[2]), "application/zip",
                                      extra={"Content-Disposition": f'attachment; filename="{parts[1]}-{parts[2]}-paper.zip"'})
                if parts[0] == "s" and len(parts) == 3:
                    # its own policy is in the page; the header only stops another page framing its Approve button
                    return self._send(200, app.session_page(parts[1], parts[2]), csp=False, extra={"Content-Security-Policy": "frame-ancestors 'none'"})
            except (ValueError, KeyError, OSError) as e:
                return self._json(400, {"error": str(e)})
            self._json(404, {"error": "not found"})

        def do_POST(self):
            if not self._gate(True) or not self._authed():
                return self._json(401, {"error": "not signed in"})
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length > MAX_BODY:
                    return self._json(413, {"error": "too large"})
                body = json.loads(self.rfile.read(length) or b"{}")
                route = {"/api/start": app.start, "/api/reply": app.reply, "/api/results": app.results, "/api/paper": app.paper, "/api/stage": app.stage,
                         "/api/rename": app.rename, "/api/delete": app.delete}.get(self.path)
                if self.path == "/api/cancel":
                    app.run(str(body.get("run", ""))).cancel()
                    return self._json(200, {"ok": True})
                if not route:
                    return self._json(404, {"error": "not found"})
                self._json(200, route(body))
            except (ValueError, KeyError, OSError) as e:
                self._json(400, {"error": str(e)})

    return H


def serve(app: App, port: int = 8765):
    """Starts the server on the first free port from `port`; returns (server, port)."""
    for candidate in range(port, port + 20):
        try:
            server = http.server.ThreadingHTTPServer(("127.0.0.1", candidate), handler(app, lambda: server.server_address[1]))
            return server, candidate
        except OSError:
            continue
    raise OSError("No free port between 8765 and 8784.")
