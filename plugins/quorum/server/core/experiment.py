"""Turning an approved decision into runnable code. The model writes the part that
is specific to the experiment; this code supplies checkpoints and results, builds
notebooks, and checks what it was given without ever running it."""

import datetime
import json
import re
import shutil
from pathlib import Path

from . import benchmark, store

FORMATS = ("script", "notebook")
RUNTIME = Path(__file__).with_name("runtime_quorum_run.py")
RESERVED = ("quorum_run.py", "results_template.json")
NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,60}\.(py|sh|txt|md)$")
MAIN = "experiment.py"
LONG = 250

API = """quorum_run.py is written next to your code. Use it for all saving; don't write your own checkpoint or results code.
  from quorum_run import Run
  run = Run(smoke=SMOKE)                      # SMOKE: a few items only, saved apart from real results
  run.done(benchmark, condition, item_id, seed) -> bool          # check before doing any work
  run.record(benchmark, condition, item_id, score, seed=0, compute={...}, raw={...})   # right after each sample
  run.skip(condition, reason, benchmark=None) # anything in the plan you cannot run
  run.finish(deviations=[...], notes="")      # writes results/results.json with means and 95% intervals
Benchmark and condition names must be exactly the ones in `cells`."""

RULES = [
    "Write as little code as does the job: one experiment.py, standard libraries of the field, no frameworks, classes or options the plan doesn't need.",
    "Implement the approved plan exactly. If it doesn't fit the compute, don't shrink it silently: order the cheapest cells first, run what fits, call run.skip with the reason for the rest and list it in deviations.",
    "Resume after a crash: check run.done before any work, record each sample as soon as it is scored, and load each model once per condition only if something is left to do.",
    "Have a smoke mode (SMOKE = True, or --smoke for a script) that runs a few items end to end.",
    "Fixed seeds. Save raw outputs through `raw`. No silent fallbacks. No keys or passwords in code. Don't install anything or spend money without the human doing it.",
    "If unsure of a library call or a dataset or model id, look it up rather than guess; mark anything you could not confirm with a '# CHECK:' comment.",
]


def spec(project: str, session_id: str) -> dict:
    record = store.load_session(project, session_id)
    d = store._decision(record, None)
    plan = d.get("plan") or {}
    if not plan.get("applicable"):
        raise ValueError("The approved decision has no benchmark plan, so there is no experiment to code.")
    path = d.get("experiment_prompt_path")
    prompt = Path(path).read_text().split("\n## Results contract (required)")[0] if path and Path(path).is_file() else ""
    return {"decision": d["outcome"], "plan": benchmark.plan_markdown(plan), "experiment_prompt": prompt,
            "cells": [{"benchmark": b, "condition": c} for b, c in benchmark.cells(plan)], "runtime_api": API, "rules": RULES,
            "main_file": MAIN, "setup": d.get("setup") or {}}


def notebook(source: str) -> dict:
    """A notebook from plain Python with '# %%' cell markers, so no model has to hand-write notebook JSON."""
    cells, lines, kind = [], [], "code"

    def close():
        body = "\n".join(lines).strip("\n")
        if body.strip():
            if kind == "markdown":
                body = "\n".join(re.sub(r"^# ?", "", x) for x in body.splitlines())
            cell = {"cell_type": kind, "metadata": {}, "source": body.splitlines(keepends=True)}
            if kind == "code":
                cell.update(execution_count=None, outputs=[])
            cells.append(cell)

    for line in source.splitlines():
        if line.startswith("# %%"):
            close()
            lines, kind = [], "markdown" if "[markdown]" in line else "code"
        else:
            lines.append(line)
    close()
    return {"cells": cells, "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
            "nbformat": 4, "nbformat_minor": 4}


def _syntax(name: str, source: str) -> str:
    """Compiles without running. Notebook shell and magic lines are set aside first."""
    cleaned = "\n".join(re.sub(r"^(\s*)[!%].*", r"\1pass", x) for x in source.splitlines())
    try:
        compile(cleaned, name, "exec")
    except SyntaxError as e:
        return f"{name} line {e.lineno}: {e.msg}"
    return ""


def save_code(project: str, session_id: str, fmt: str, files: list, compute: str) -> dict:
    record = store.load_session(project, session_id)
    d = store._decision(record, None)
    plan = d.get("plan") or {}
    if not plan.get("applicable"):
        raise ValueError("The approved decision has no benchmark plan, so there is no experiment to code.")
    if fmt not in FORMATS:
        raise ValueError(f"format must be one of {', '.join(FORMATS)}.")
    if not (compute or "").strip():
        raise ValueError("compute is required: what the human said they can run this on. Ask them; don't assume.")
    given = {}
    for f in files if isinstance(files, list) else []:
        name, content = str(f.get("name", "")), f.get("content")
        if not NAME.match(name) or name in RESERVED or not isinstance(content, str) or not content.strip():
            raise ValueError(f"'{name}' is not an allowed file: plain names ending .py .sh .txt or .md, not {' or '.join(RESERVED)}.")
        given[name] = content.rstrip() + "\n"
    if MAIN not in given:
        raise ValueError(f"The main file must be called {MAIN} (for a notebook, write it with '# %%' cell markers).")
    errors = [e for e in (_syntax(n, c) for n, c in given.items() if n.endswith(".py")) if e]
    main = given[MAIN]
    for need, why in (("quorum_run", "use quorum_run for checkpoints and results"), (".done(", "check run.done before doing work, so a restart resumes"),
                      (".record(", "record each sample with run.record"), (".finish(", "call run.finish to write the results"), ("smoke", "add a smoke mode")):
        if need not in (main.lower() if need == "smoke" else main):
            errors.append(f"{MAIN} must {why}.")
    if errors:
        raise ValueError("Nothing was saved. " + " ".join(errors))

    folder = store.project_dir(project) / "experiments" / f"{session_id}-d{d['n']}"
    old = [p for p in folder.glob("*") if p.is_file()] if folder.exists() else []
    if old:  # never overwrite code the human may have edited
        keep = folder / f"previous-{datetime.datetime.now():%Y%m%d-%H%M%S-%f}"
        keep.mkdir()
        for p in old:
            shutil.move(str(p), keep / p.name)
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(RUNTIME, folder / "quorum_run.py")
    (folder / "results_template.json").write_text(json.dumps(benchmark.results_template(plan), indent=1))
    written = []
    for name, content in given.items():
        if name == MAIN and fmt == "notebook":
            name = "experiment.ipynb"
            content = json.dumps(notebook(content), indent=1)
        (folder / name).write_text(content)
        written.append(name)
    lines = sum(c.count("\n") for n, c in given.items() if n.endswith(".py"))
    everything = "\n".join(given.values())
    warnings = []
    unnamed = [c["name"] for c in plan["conditions"] if c["name"] not in everything]
    if unnamed:
        warnings.append(f"these planned conditions are not named anywhere in the code: {', '.join(unnamed)}")
    if lines > LONG:
        warnings.append(f"{lines} lines of Python; see whether it can be shorter")
    if "# CHECK" in everything:
        warnings.append(f"{everything.count('# CHECK')} places are marked '# CHECK:' as unconfirmed")
    d["setup"] = {"format": fmt, "compute": " ".join(compute.split())[:600], "folder": str(folder), "saved_at": store._now()}
    store._write_session(project, record)
    run = ([f"python experiment.py --smoke", "python experiment.py"] if fmt == "script"
           else ["open experiment.ipynb, set SMOKE = True and run all; then set SMOKE = False and run all"])
    return {"folder": str(folder), "files": written + list(RESERVED), "python_lines": lines, "run": run,
            "results_file": str(folder / "results" / "results.json"), "warnings": warnings,
            "checked": "Syntax and structure only. The code has not been run."}
