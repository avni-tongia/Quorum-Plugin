"""Where research lives on disk.

Everything sits under one data folder, `QUORUM_DATA_DIR` or `~/QuorumResearch`,
kept apart from the plugin's code so updating or reinstalling the plugin
never touches it:

    <project>/project.json        name, what it is about, the expertise it needs
    <project>/brief.md            running notes future sessions read first
    <project>/decisions.md        every approved decision (regenerated from sessions)
    <project>/sessions/<id>.json  each session's full record, and <id>.md to read
    <project>/experiments/        coding-agent prompts written on approval
    <project>/results/            results files exactly as they were handed over
    <project>/snapshots/          research snapshots

Fields the code owns — a session's id, decisions, results and whether a
citation is verified — are never taken from what the model sends.
"""

import datetime
import json
import os
import re
import uuid
from pathlib import Path
from typing import List, Optional

from . import benchmark, citations, evidence, knowledge, levels, page, snapshot

NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
SESSION_RE = re.compile(r"^[a-z0-9]{8}$")
MAX_BRIEF_CHARS = 8000
MAX_BRIEF_TABLE_CHARS = 3500


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def data_root() -> Path:
    root = Path(os.environ.get("QUORUM_DATA_DIR") or Path.home() / "QuorumResearch").expanduser()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, ensure_ascii=False))
    tmp.replace(path)  # never leave a half-written record behind


# ------------------------------------------------------------------ projects
def project_dir(name: str, must_exist: bool = True) -> Path:
    if not NAME_RE.match(name or ""):
        raise ValueError("Project names use letters, digits, '_' or '-' only: no spaces, up to 40 characters.")
    path = data_root() / name
    if must_exist and not (path / "project.json").exists():
        raise ValueError(f"No project named '{name}'. Create it first with create_project.")
    return path


def create_project(name: str, description: str, domain_expertise: str = "") -> dict:
    path = project_dir(name, must_exist=False)
    if (path / "project.json").exists():
        raise ValueError(f"A project named '{name}' already exists.")
    project = {
        "name": name,
        "description": " ".join((description or "").split()) or "(no description yet)",
        "domain_expertise": " ".join((domain_expertise or "").split()) or "general research methodology",
        "created": _now(),
    }
    _write_json(path / "project.json", project)
    (path / "brief.md").write_text(f"# Project brief — {name}\n\n{project['description']}\n")
    return project


def load_project(name: str) -> dict:
    return json.loads((project_dir(name) / "project.json").read_text())


def list_projects() -> List[dict]:
    out = []
    for path in sorted(data_root().iterdir()):
        if (path / "project.json").exists():
            project = json.loads((path / "project.json").read_text())
            sessions = list_sessions(path.name)
            out.append({**project, "sessions": len(sessions), "decisions": sum(s["decisions"] for s in sessions)})
    return out


def append_brief(project: str, text: str) -> None:
    text = (text or "").strip()
    if not text:
        return
    with open(project_dir(project) / "brief.md", "a") as f:
        f.write(f"\n## {datetime.date.today().isoformat()}\n\n{text}\n")


def project_context(name: str) -> dict:
    """Everything a new session needs to start from what the project already knows."""
    project = load_project(name)
    brief = (project_dir(name) / "brief.md").read_text()
    if len(brief) > MAX_BRIEF_CHARS:
        brief = "(earlier entries omitted)\n" + brief[-MAX_BRIEF_CHARS:]
    decisions = []
    for s in list_sessions(name):
        record = load_session(name, s["id"])
        for d in record.get("decisions", []):
            plan, sets = d.get("plan") or {}, d.get("results") or []
            decisions.append(
                {
                    "decision_id": d["decision_id"],
                    "question": record.get("question", ""),
                    "outcome": d["outcome"],
                    "approved_at": d["approved_at"],
                    "benchmark": plan.get("objective", "") if plan.get("applicable") else "",
                    "results": benchmark.results_markdown(plan, sets[-1]["parsed"]) if sets and plan.get("applicable") else "",
                    "real_outcome": d.get("real_outcome", "pending"),
                }
            )
    return {**project, "brief": brief, "decisions": decisions, "sessions": list_sessions(name)}


# ------------------------------------------------------------------ sessions
def _session_path(project: str, session_id: str) -> Path:
    if not SESSION_RE.match(session_id or ""):
        raise ValueError(f"'{session_id}' is not a session id (8 lowercase letters or digits).")
    return project_dir(project) / "sessions" / f"{session_id}.json"


def load_session(project: str, session_id: str) -> dict:
    path = _session_path(project, session_id)
    if not path.exists():
        raise ValueError(f"No session '{session_id}' in project '{project}'.")
    return json.loads(path.read_text())


def list_sessions(project: str) -> List[dict]:
    directory = project_dir(project) / "sessions"
    out = []
    for path in directory.glob("*.json") if directory.exists() else []:
        try:
            record = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        out.append(
            {"id": record.get("id"), "question": record.get("question", ""), "status": record.get("status", ""),
             "title": record.get("title", ""), "updated": record.get("updated", ""), "rounds": len(record.get("rounds", [])), "decisions": len(record.get("decisions", []))}
        )
    return sorted(out, key=lambda s: s["updated"], reverse=True)


def _status(record: dict) -> str:
    decisions = record.get("decisions", [])
    if not decisions:
        return "proposed"
    if decisions[-1].get("results"):
        return "results received"
    rounds_after = len(record.get("rounds", [])) > decisions[-1].get("approved_round", 0)
    return "follow-up proposed" if rounds_after else "approved"


def _write_session(project: str, record: dict) -> None:
    record["status"] = _status(record)
    record["reading_level"] = load_project(project).get("reading_level", "expert")
    record["updated"] = _now()
    path = _session_path(project, record["id"])
    _write_json(path, record)
    path.with_suffix(".md").write_text(snapshot.session_markdown(record))
    path.with_suffix(".html").write_text(page.session_html(record), encoding="utf-8")


def save_session(project: str, record: dict, session_id: Optional[str] = None) -> dict:
    """Saves the session the model has assembled so far. The code keeps its own fields."""
    if not isinstance(record, dict):
        raise ValueError("record must be an object.")
    project_dir(project)
    sid = session_id or record.get("id") or uuid.uuid4().hex[:8]
    path = _session_path(project, sid)
    old = json.loads(path.read_text()) if path.exists() else {}
    merged = dict(record)
    merged.update({"id": sid, "project": project, "created": old.get("created") or _now(), "decisions": old.get("decisions", []),
                   "hypothesis_calls": old.get("hypothesis_calls", {}), "levels": old.get("levels", {})})
    # A later save that leaves a part out keeps it, so one part of a session (the literature, the discussion, the plan)
    # can be run on its own and the others added afterwards without losing what is already there.
    for key in ("knowledge_graph", "glossary", "reported_results", "targets", "literature", "rounds", "prior_art", "fact_check",
                "recommendation", "plain_summary", "benchmark_plan", "notes_summary", "panel"):
        if not merged.get(key) and old.get(key):
            merged[key] = old[key]
    if not merged.get("question"):
        merged["question"] = old.get("question", "")
    if old.get("title"):  # a name the researcher gave stays
        merged["title"] = old["title"]
    apply_verification(merged)
    evidence.check_numbers(merged)
    _write_session(project, merged)
    return merged


def _trash(path: Path) -> Path:
    """Moves a project or session out of the way instead of deleting it: <data>/.trash/<time>-<name>."""
    dest = data_root() / ".trash" / f"{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}-{path.name}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    path.replace(dest)
    return dest


def rename_session(project: str, session_id: str, title: str) -> dict:
    """Sets the short name a session is listed under. The question itself is unchanged."""
    title = " ".join((title or "").split())[:80]
    if not title:
        raise ValueError("Type a name.")
    path = _session_path(project, session_id)
    record = load_session(project, session_id)
    record["title"] = title
    _write_json(path, record)  # not _write_session: renaming is not an update to the research
    return {"id": session_id, "title": title}


def delete_session(project: str, session_id: str) -> Path:
    """Moves a session's files (.json, .md, .html) to the trash folder."""
    path = _session_path(project, session_id)
    load_session(project, session_id)
    folder = data_root() / ".trash" / f"{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}-{project}-{session_id}"
    folder.mkdir(parents=True, exist_ok=True)
    for f in path.parent.glob(f"{session_id}.*"):
        f.replace(folder / f.name)
    _write_decisions_log(project)
    return folder


def rename_project(old: str, new: str) -> dict:
    src = project_dir(old)
    if old == new:
        return load_project(old)
    dest = project_dir(new, must_exist=False)
    if dest.exists():
        raise ValueError(f"A project named '{new}' already exists.")
    src.replace(dest)
    project = json.loads((dest / "project.json").read_text())
    project["name"] = new
    _write_json(dest / "project.json", project)
    for path in (dest / "sessions").glob("*.json") if (dest / "sessions").exists() else []:
        try:
            record = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        record["project"] = new
        _write_json(path, record)
        path.with_suffix(".md").write_text(snapshot.session_markdown(record))
        path.with_suffix(".html").write_text(page.session_html(record), encoding="utf-8")
    return project


def delete_project(name: str) -> Path:
    return _trash(project_dir(name))


def annotate_session(project: str, session_id: str, knowledge_graph: Optional[dict] = None, glossary: Optional[list] = None,
                     reported_results: Optional[list] = None, targets: Optional[list] = None) -> dict:
    """Adds or replaces only the map, glossary, reported numbers and targets of a saved session."""
    record = load_session(project, session_id)
    if knowledge_graph:
        record["knowledge_graph"] = knowledge_graph
    if glossary:
        terms = {str(e.get("term", "")).lower(): e for e in (record.get("glossary") or []) + glossary if isinstance(e, dict)}
        record["glossary"] = list(terms.values())
    if reported_results:
        record["reported_results"] = reported_results
        evidence.check_numbers(record)
    if targets:
        record["targets"] = targets
    _write_session(project, record)
    return record


def set_hypothesis(project: str, session_id: str, hypothesis_id: str, call: str, reason: str = "") -> dict:
    """Records the human's verdict on a hypothesis."""
    record = load_session(project, session_id)
    if call not in knowledge.CALLS:
        raise ValueError(f"call must be one of {', '.join(knowledge.CALLS)}.")
    found = next((h for h in knowledge.hypotheses_view(record) if h["id"].lower() == (hypothesis_id or "").lower()), None)
    if not found:
        raise ValueError(f"No hypothesis '{hypothesis_id}' in this session.")
    entry = {"call": call, "reason": " ".join((reason or "").split()), "at": _now(), "statement": found["statement"]}
    record.setdefault("hypothesis_calls", {})[found["id"]] = entry
    _write_session(project, record)
    append_brief(project, f"Hypothesis {found['id']} ({found['statement']}) marked {call} by the human"
                          + (f": {entry['reason']}" if entry["reason"] else "") + f" [session {session_id}]")
    return {"hypothesis": found["id"], **entry}


def set_reading_level(project: str, level: str) -> dict:
    """How the human wants things explained. Pages open at this level."""
    if level not in levels.LEVELS:
        raise ValueError(f"level must be one of {', '.join(levels.LEVELS)}.")
    data = load_project(project)
    data["reading_level"] = level
    _write_json(project_dir(project) / "project.json", data)
    for s in list_sessions(project):  # reopen existing pages at it, without changing when the research changed
        record = load_session(project, s["id"])
        record["reading_level"] = level
        path = _session_path(project, s["id"])
        _write_json(path, record)
        path.with_suffix(".html").write_text(page.session_html(record), encoding="utf-8")
    return {"project": project, "reading_level": level}


def save_level_texts(project: str, session_id: str, level: str, texts: dict) -> dict:
    record = load_session(project, session_id)
    report = levels.add(record, level, texts)
    _write_session(project, record)
    return report


def session_page(project: str, session_id: Optional[str] = None) -> Path:
    """(Re)builds a session's web page, the latest session's if none is named. Changes nothing else."""
    if not session_id:
        sessions = list_sessions(project)
        if not sessions:
            raise ValueError(f"Project '{project}' has no sessions yet.")
        session_id = sessions[0]["id"]
    path = _session_path(project, session_id).with_suffix(".html")
    path.write_text(page.session_html(load_session(project, session_id)), encoding="utf-8")
    return path


def apply_verification(record: dict) -> None:
    """Whether a cited work exists is decided here, by searching paper indexes — never by the model."""
    lit = record.get("literature") or {}
    for work in lit.get("works", []) if isinstance(lit.get("works"), list) else []:
        if isinstance(work, dict) and work.get("citation"):
            work.update(citations.check(work["citation"]))
    for item in record.get("prior_art", []) if isinstance(record.get("prior_art"), list) else []:
        if isinstance(item, dict) and item.get("closest_prior_work") and "none found" not in item["closest_prior_work"].lower():
            item.update(citations.check(item["closest_prior_work"]))


# ------------------------------------------------------------------ decisions
def _write_decisions_log(project: str) -> None:
    lines = [f"# Decisions — {project}", ""]
    for s in reversed(list_sessions(project)):
        record = load_session(project, s["id"])
        for d in record.get("decisions", []):
            lines += [
                f"## {d['approved_at']} — {d['decision_id']}",
                f"**Question:** {record.get('question', '')}",
                f"**Decision:** {d['outcome']}" + ("" if d["basis"] == "group" else f" (adopting {d.get('persona')}'s view)"),
                f"**Benchmark:** {d['plan']['objective'] if (d.get('plan') or {}).get('applicable') else 'none planned'}",
                f"**Results:** {benchmark.coverage_line(d['results'][-1]['parsed']) if d.get('results') else 'not received yet'}",
                f"**Real-world outcome:** {d.get('real_outcome', 'pending')}",
                "",
            ]
    (project_dir(project) / "decisions.md").write_text("\n".join(lines))


def record_decision(project: str, session_id: str, outcome: str, benchmark_plan: Optional[dict] = None,
                    basis: str = "group", persona: str = "", brief_update: str = "") -> dict:
    """Records an approval. The benchmark plan is cleaned into a fixed shape by code, and the
    exact results contract the experiment must fill is generated from it."""
    record = load_session(project, session_id)
    if not (outcome or "").strip():
        raise ValueError("outcome is required: the decision the human approved.")
    problems = benchmark.plan_problems(benchmark_plan)
    if problems:
        raise ValueError("Approval not recorded: parts of the benchmark plan would be lost. Have Tinker restate it in the required "
                         "format, show the human the restated plan, and ask them to approve that. Problems: " + "; ".join(problems))
    plan = benchmark.normalize_plan(benchmark_plan) if benchmark_plan else None
    n = len(record.get("decisions", [])) + 1
    decision = {
        "n": n,
        "decision_id": session_id if n == 1 else f"{session_id}#{n}",
        "approved_at": _now(),
        "approved_round": len(record.get("rounds", [])) or 1,
        "outcome": " ".join(outcome.split()),
        "basis": "persona" if basis == "persona" else "group",
        "persona": persona or None,
        "plan": plan,
        "hypotheses": knowledge.normalize_graph(record)["hypotheses"],  # fixed before any result exists
        "targets": evidence.normalize_targets(record),  # likewise the bars
        "experiment_prompt_path": None,
        "results": [],
        "real_outcome": "pending",
    }
    record.setdefault("decisions", []).append(decision)
    _write_session(project, record)
    append_brief(project, brief_update)
    _write_decisions_log(project)
    contract = benchmark.results_contract_markdown(plan) if plan and plan.get("applicable") else None
    return {"decision": decision, "results_contract": contract}


def _decision(record: dict, decision_n: Optional[int]) -> dict:
    decisions = record.get("decisions", [])
    if not decisions:
        raise ValueError("This session has no approved decision yet.")
    if decision_n is None:
        return decisions[-1]
    for d in decisions:
        if d["n"] == decision_n:
            return d
    raise ValueError(f"No decision {decision_n} in this session.")


def save_experiment_prompt(project: str, session_id: str, prompt_markdown: str, decision_n: Optional[int] = None) -> dict:
    """Saves the coding-agent prompt. The results contract is appended here, by code, so the
    template matches the approved plan exactly no matter what the model wrote."""
    record = load_session(project, session_id)
    d = _decision(record, decision_n)
    text = (prompt_markdown or "").rstrip()
    if not text:
        raise ValueError("prompt_markdown is empty.")
    plan = d.get("plan") or {}
    if plan.get("applicable"):
        text = re.split(r"\n#+ Results contract \(required\)", text)[0].rstrip()  # drop any copy the model wrote
        text += "\n\n" + benchmark.results_contract_markdown(plan)
    path = project_dir(project) / "experiments" / f"{session_id}-d{d['n']}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text + "\n")
    d["experiment_prompt_path"] = str(path)
    _write_session(project, record)
    return {"path": str(path), "prompt": text}


def attach_results(project: str, session_id: str, results_text: str, filename: str = "results.json",
                   decision_n: Optional[int] = None, note: str = "") -> dict:
    """Reads a results file back by code and checks it against the approved plan."""
    record = load_session(project, session_id)
    decisions = record.get("decisions", [])
    if decision_n is not None:
        d = _decision(record, decision_n)
        plan = d.get("plan") or {}
        if not plan.get("applicable"):
            raise ValueError(f"Decision {decision_n} has no benchmark plan to check results against.")
        parsed = benchmark.parse_results(results_text, plan)
    else:
        index, parsed = benchmark.best_decision_for(results_text, decisions)
        if index is None:
            latest = next((x for x in reversed(decisions) if (x.get("plan") or {}).get("applicable")), None)
            problems = benchmark.parse_results(results_text, latest["plan"])["problems"] if latest else ["No decision in this session has a benchmark plan."]
            return {"matched": False, "problems": problems}
        d = decisions[index]
        plan = d["plan"]
    if not parsed["parsed"]:
        return {"matched": False, "problems": parsed["problems"]}

    safe = re.sub(r"[^A-Za-z0-9._-]", "_", filename)[:80] or "results.json"
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    raw_path = project_dir(project) / "results" / f"{session_id}-d{d['n']}-{stamp}-{safe}"
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    raw_path.write_text(results_text)
    d.setdefault("results", []).append(
        {"received_at": _now(), "received_after_round": len(record.get("rounds", [])), "filename": filename, "path": str(raw_path), "parsed": parsed,
         "note": str(note or "").strip()[:3000]}
    )
    _write_session(project, record)
    _write_decisions_log(project)

    table = benchmark.results_markdown(plan, parsed)
    brief_table = table if len(table) <= MAX_BRIEF_TABLE_CHARS else table[:MAX_BRIEF_TABLE_CHARS] + "\n(truncated — the full table is in the session snapshot)"
    append_brief(project, f"Experiment results received for decision {d['decision_id']} ({benchmark.coverage_line(parsed)}):\n\n{brief_table}")
    return {
        "matched": True,
        "decision_id": d["decision_id"],
        "decision": d["outcome"],
        "coverage": benchmark.coverage_line(parsed),
        "results_table": table,
        "decision_criteria": benchmark.criteria_text(plan),
        "problems": parsed["problems"],
        "note_from_researcher": str(note or "").strip()[:3000],
        "hypothesis_readings": knowledge.readings_markdown(record),
    }
