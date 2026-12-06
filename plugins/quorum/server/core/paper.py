"""A paper draft, built by code from what the session established.

The writer (Quill, a Claude subagent) writes the prose. Code does everything that
has to be exact:

- the inputs it may use: verified papers only (each with a citation key), the plan,
  the hypotheses with their code readings and your calls, and your own results;
- LaTeX: Quill writes plain text with `[@key]` for citations; code escapes it, so
  the draft compiles and nothing in it can run a command;
- the results and hypothesis tables, straight from the results file;
- the bibliography, only from verified papers;
- checks: a citation key that isn't in the bibliography, a decimal or percentage
  that doesn't appear in the results, plan, reported numbers or your notes, and an
  abstract that claims an improvement while every code reading is against it.

Nothing here compiles or runs anything. The draft is a LaTeX project and a zip, for whichever editor you use.
"""

import json
import re
import zipfile
from pathlib import Path
from typing import Dict, List, Optional

from . import benchmark, evidence, knowledge, mapview, store

SECTIONS = [("introduction", "Introduction"), ("related_work", "Related work"), ("method", "Method"),
            ("experiments", "Experimental setup"), ("results", "Results"), ("discussion", "Discussion"),
            ("limitations", "Limitations"), ("conclusion", "Conclusion")]
MIN_CHARS = 60
SPECIAL = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}",
           "~": r"\textasciitilde{}", "^": r"\textasciicircum{}"}
SYMBOLS = {"→": r"$\rightarrow$", "←": r"$\leftarrow$", "≥": r"$\geq$", "≤": r"$\leq$", "×": r"$\times$", "±": r"$\pm$",
           "≈": r"$\approx$", "−": "-", "–": "--", "—": "---", "…": r"\ldots{}", "µ": r"$\mu$", "α": r"$\alpha$", "β": r"$\beta$",
           "κ": r"$\kappa$", "σ": r"$\sigma$", "Δ": r"$\Delta$", "≠": r"$\neq$", "∈": r"$\in$", "°": r"$^\circ$"}
NUMBER = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(%?)")
NEGATION = re.compile(r"\b(no|not|never|without|fail\w*|neither|nor|none|cannot|n't)\b", re.I)
CLAIM = re.compile(r"\b(improv\w*|outperform\w*|superior|better than|significant gains?|recover\w* (?:the|most|all))\b", re.I)


def _dicts(v) -> list:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def folder(project: str, session_id: str) -> Path:
    store._session_path(project, session_id)  # checks both names
    return store.project_dir(project) / "paper" / session_id


# ----------------------------------------------------------------- what may be used
def _bibkey(work: dict, taken: set) -> str:
    surname, year, title = mapview.citation_parts(work.get("citation", ""))
    word = next((w for w in re.findall(r"[A-Za-z]{4,}", title) if w.lower() not in {"with", "from", "that", "this", "using", "towards"}), "work")
    base = re.sub(r"[^a-z]", "", surname.lower()) or "anon"
    key = f"{base}{year or 'nd'}{word.lower()}"
    unique, n = key, 1
    while unique in taken:
        n += 1
        unique = f"{key}{n}"
    taken.add(unique)
    return unique


def citable(record: dict) -> List[dict]:
    """Verified papers with the key Quill must cite them by. Unverified ones are never citable."""
    taken, out = set(), []
    for number, w in enumerate(_dicts((record.get("literature") or {}).get("works")), start=1):
        if not w.get("verified"):
            continue
        surname, year, title = mapview.citation_parts(w.get("citation", ""))
        url, how = mapview.paper_url(w)
        out.append({"key": _bibkey(w, taken), "work": number, "citation": w.get("citation", ""), "surname": surname, "year": year,
                    "title": title, "url": url if how == "open" else "", "what_it_did": w.get("what_it_did", "")})
    return out


def _measured(record: dict):
    return next((d for d in reversed(record.get("decisions", [])) if d.get("results")), None)


def inputs(project: str, session_id: str) -> dict:
    """Everything Quill may use. Raises if nothing has been measured: there is nothing to write up yet."""
    record = store.load_session(project, session_id)
    d = _measured(record)
    if not d:
        raise ValueError("This session has no results yet. Bring them back with /quorum:results first: a paper needs the real numbers.")
    plan, parsed = d.get("plan") or {}, d["results"][-1]["parsed"]
    hyps = [{"id": h["id"], "statement": h["statement"], "accept_if": h["accept_if"], "reject_if": h["reject_if"],
             "code_reading": (h["reading"] or {}).get("verdict", "none"), "reading_detail": (h["reading"] or {}).get("lines", []),
             "your_call": (h["call"] or {}).get("call", "not yet")} for h in knowledge.hypotheses_view(record)]
    previous = folder(project, session_id) / "sections.json"
    return {
        "question": record.get("question", ""), "recommendation": record.get("recommendation") or {},
        "decision": d["outcome"], "plan": benchmark.plan_markdown(plan),
        "results_table": benchmark.results_markdown(plan, parsed), "coverage": benchmark.coverage_line(parsed),
        "deviations_from_plan": parsed.get("deviations", []), "run_notes": parsed.get("notes", ""),
        "researcher_notes_on_run": d["results"][-1].get("note", ""),
        "hypotheses": hyps, "papers_you_may_cite": citable(record), "prior_art": _dicts(record.get("prior_art")),
        "reported_numbers": [{"id": r["id"], "benchmark": r["benchmark"], "metric": r["metric"], "unit": r["unit"], "model": r["model"],
                              "setting": r["setting"], "value": r["value"], "work": r["work"], "checked": r["check"].get("status")}
                             for r in evidence.normalize_reported(record)],
        "notes_summary": record.get("notes_summary", ""),
        "previous_draft": json.loads(previous.read_text()) if previous.is_file() else None,
        "rules": ["Cite only papers_you_may_cite, as [@key] (several as [@a; @b]).",
                  "Every decimal or percentage must appear in results_table, reported_numbers, the plan, a hypothesis reading or notes_summary. Never compute, round or recall one.",
                  "Report what the results show. A hypothesis whose code_reading is 'against' is reported as not supported.",
                  "Claim novelty only as far as prior_art verdicts allow."],
    }


# ------------------------------------------------------------------------ LaTeX
def tex(text: str) -> str:
    """Plain text to LaTeX-safe text: every special character is escaped, nothing can start a command."""
    out = []
    for ch in str(text):
        out.append(SPECIAL.get(ch) or SYMBOLS.get(ch) or (ch if ord(ch) < 0x300 or 0x2000 <= ord(ch) <= 0x206F else "?"))
    return "".join(out)


def _inline(line: str) -> str:
    cites = []

    def hold(m):
        cites.append("\\cite{" + ",".join(k.strip().lstrip("@") for k in re.split(r"[;,]", m.group(1)) if k.strip()) + "}")
        return f"\x00{len(cites) - 1}\x00"

    line = re.sub(r"\[(@[\w:.-]+(?:\s*[;,]\s*@[\w:.-]+)*)\]", hold, line)
    codes = []
    line = re.sub(r"`([^`]+)`", lambda m: (codes.append("\\texttt{" + tex(m.group(1)) + "}") or f"\x01{len(codes) - 1}\x01"), line)
    line = tex(line)
    line = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", line)
    line = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\\emph{\1}", line)
    line = re.sub(r"\x00(\d+)\x00", lambda m: cites[int(m.group(1))], line)
    return re.sub(r"\x01(\d+)\x01", lambda m: codes[int(m.group(1))], line)


def body(text: str) -> str:
    """Paragraphs, `- ` bullets, `### ` subsection headings, **bold**, *italic*, `code` and [@key] citations."""
    out, items = [], []

    def end():
        if items:
            out.append("\\begin{itemize}\n" + "\n".join(f"\\item {i}" for i in items) + "\n\\end{itemize}")
            items.clear()

    para = []

    def flush():
        if para:
            out.append(_inline(" ".join(para)))
            para.clear()

    for line in str(text).splitlines():
        s = line.strip()
        if not s:
            flush()
            end()
        elif s.startswith(("- ", "* ")):
            flush()
            items.append(_inline(s[2:].strip()))
        elif s.startswith("#"):
            flush()
            end()
            out.append("\\subsection*{" + tex(s.lstrip("# ").strip()) + "}")
        else:
            end()
            para.append(s)
    flush()
    end()
    return "\n\n".join(out) + "\n"


def _cell(value) -> str:
    return "--" if value is None else format(value, ".4g")


def results_tex(plan: dict, parsed: dict) -> str:
    """The results tables, from the results file, formatted by code."""
    by_cell = {(benchmark._key(c["benchmark"]), benchmark._key(c["condition"])): c for c in parsed["cells"]}
    out = []
    for b in plan.get("benchmarks", []):
        rows = []
        for cond in plan["conditions"]:
            c = by_cell.get((benchmark._key(b["name"]), benchmark._key(cond["name"])))
            if c is None or c["value"] is None:
                rows.append(f"{tex(cond['name'])} & \\multicolumn{{3}}{{l}}{{not reported}} \\\\")
                continue
            ci = f"[{_cell(c['ci_low'])}, {_cell(c['ci_high'])}]" if c["ci_low"] is not None and c["ci_high"] is not None else "--"
            rows.append(f"{tex(cond['name'])} & {_cell(c['value'])} & {ci} & {c['n'] or '--'} \\\\")
        out.append("\\begin{table}[h]\n\\centering\n\\begin{tabular}{llll}\n\\toprule\nCondition & Result & CI & $n$ \\\\\n\\midrule\n"
                   + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n"
                   + f"\\caption{{{tex(b['name'])}" + (f", {tex(b['metric'])}" if b.get("metric") else "")
                   + ". Values as reported by the experiment's results file; this table is generated by code.}\n\\end{table}")
    return "\n\n".join(out) + "\n"


def hypotheses_tex(hyps: List[dict]) -> str:
    if not hyps:
        return ""
    rows = [f"{tex(h['id'])} & {tex(h['statement'])} & {tex(h['code_reading'])} & {tex(h['your_call'])} \\\\" for h in hyps]
    return ("\\begin{table}[h]\n\\centering\n\\begin{tabular}{lp{7.2cm}ll}\n\\toprule\nID & Hypothesis & Reading of the results & Researcher's call \\\\\n\\midrule\n"
            + "\n".join(rows) + "\n\\bottomrule\n\\end{tabular}\n"
            "\\caption{Hypotheses fixed before the experiment. The reading is a conservative comparison of the reported intervals, "
            "not the planned statistical test.}\n\\end{table}\n")


def _bib(text: str) -> str:
    return re.sub(r"([&%#_$])", r"\\\1", str(text)).replace("{", "").replace("}", "")


def bibtex(entries: List[dict]) -> str:
    out = []
    for e in entries:
        arx = re.search(r"arxiv\.org/abs/(\S+)", e["url"])
        out.append("@misc{" + e["key"] + ",\n  author = {" + _bib(e["surname"]) + " and others},\n  title = {" + _bib(e["title"]) + "},\n"
                   + (f"  year = {{{e['year']}}},\n" if e["year"] else "") + (f"  eprint = {{{arx.group(1)}}},\n  archivePrefix = {{arXiv}},\n  note = {{arXiv:{arx.group(1)}}},\n" if arx else "")
                   + (f"  url = {{{e['url']}}},\n" if e["url"] and not arx else "") + "}")
    return "\n\n".join(out) + "\n"


def main_tex(title: str, authors: str) -> str:
    inputs_ = "\n".join(f"\\input{{sections/{key}}}" for key, _ in SECTIONS)
    return ("% Draft written with Quorum. Prose by an AI model; tables, citations and numbers are checked by code.\n"
            "% Read every sentence, check every claim against its source and rewrite it in your own words before sharing.\n"
            "\\documentclass[11pt]{article}\n\\usepackage[T1]{fontenc}\n\\usepackage[utf8]{inputenc}\n\\usepackage{lmodern}\n"
            "\\usepackage[margin=1in]{geometry}\n\\usepackage{booktabs}\n\\usepackage{amsmath,amssymb}\n\\usepackage{hyperref}\n\n"
            f"\\title{{{tex(title)}}}\n\\author{{{tex(authors or 'Author names to be added')}}}\n\\date{{}}\n\n\\begin{{document}}\n\\maketitle\n\n"
            "\\begin{abstract}\n\\input{sections/abstract}\n\\end{abstract}\n\n" + inputs_ + "\n\n"
            "\\bibliographystyle{plain}\n\\bibliography{references}\n\n\\end{document}\n")


# ------------------------------------------------------------------------ checks
def _numbers(text: str) -> List[float]:
    return [float(m.group(1)) for m in NUMBER.finditer(str(text))]


def _traceable(prose: str, source: str) -> List[str]:
    """Decimals and percentages in the prose that appear nowhere in the source. Integers and years are not checked."""
    have = _numbers(source)
    bad = []
    for m in NUMBER.finditer(prose):
        text, pct = m.group(1), bool(m.group(2))
        if "." not in text and not pct:
            continue
        n, places = float(text), len(text.split(".")[1]) if "." in text else 0
        tol = 0.5 * 10 ** -places
        if not any(abs(h - n) <= tol + 1e-12 or (pct and abs(h - n / 100.0) <= tol / 100.0 + 1e-12) for h in have):
            bad.append(m.group(0).strip())
    return list(dict.fromkeys(bad))


def check(sections: dict, material: dict, keys: set) -> List[str]:
    problems = []
    source = " ".join([material["results_table"], material["plan"], material["notes_summary"], material["run_notes"], material["researcher_notes_on_run"], json.dumps(material["hypotheses"]),
                       json.dumps(material["reported_numbers"]), json.dumps(material["recommendation"]), " ".join(material["deviations_from_plan"])])
    for key, label in [("abstract", "Abstract")] + SECTIONS:
        text = str(sections.get(key) or "")
        if len(text.strip()) < MIN_CHARS:
            problems.append(f"{label} is missing or too short.")
            continue
        for ck in re.findall(r"@([\w:.-]+)", " ".join(re.findall(r"\[(@[^\]]+)\]", text))):
            if ck not in keys:
                problems.append(f"{label} cites [@{ck}], which is not a verified paper you were given.")
        stray = _traceable(re.sub(r"\[@[^\]]+\]", "", text), source)
        if stray:
            problems.append(f"{label} has numbers that appear nowhere in the results, plan or reported numbers: {', '.join(stray[:6])}.")
    readings = [h["code_reading"] for h in material["hypotheses"] if h["code_reading"] != "none"]
    if readings and all(r == "against" for r in readings):
        for key in ("abstract", "conclusion"):
            text = str(sections.get(key) or "")
            for m in CLAIM.finditer(text):
                if not NEGATION.search(text[max(0, m.start() - 30):m.start()]):
                    problems.append(f"The {key} says '{m.group(0)}', but every code reading is against the hypotheses. Report a negative result as one.")
                    break
    return problems


# ------------------------------------------------------------------------- save
def save(project: str, session_id: str, title: str, sections: dict, authors: str = "") -> dict:
    material = inputs(project, session_id)
    if not isinstance(sections, dict):
        raise ValueError("sections must be an object: {abstract, introduction, related_work, method, experiments, results, discussion, limitations, conclusion}.")
    entries = material["papers_you_may_cite"]
    problems = check(sections, material, {e["key"] for e in entries})
    record = store.load_session(project, session_id)
    d = _measured(record)
    out = folder(project, session_id)
    for sub in ("sections", "tables"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    cited = set(re.findall(r"@([\w:.-]+)", " ".join(re.findall(r"\[(@[^\]]+)\]", " ".join(str(v) for v in sections.values())))))
    known = {e["key"] for e in entries}
    files = {"main.tex": main_tex(str(title or material["question"])[:200], authors),
             "references.bib": bibtex([e for e in entries if e["key"] in cited]) or "% no citations used\n",
             "tables/results.tex": results_tex(d["plan"], d["results"][-1]["parsed"]),
             "tables/hypotheses.tex": hypotheses_tex(material["hypotheses"])}
    def safe(text: str) -> str:
        """Only verified papers stay as citations; anything else is marked, never silently kept."""
        return re.sub(r"\\cite\{([^}]*)\}", lambda m: "\\cite{" + ",".join(k for k in m.group(1).split(",") if k in known) + "}"
                      if any(k in known for k in m.group(1).split(",")) else "[citation needed]", body(text))

    files["sections/abstract.tex"] = safe(sections.get("abstract", ""))
    for key, label in SECTIONS:
        text = safe(sections.get(key, ""))
        extra = "\n\\input{tables/results}\n\n\\input{tables/hypotheses}\n" if key == "results" else ""
        files[f"sections/{key}.tex"] = f"\\section{{{label}}}\n\n{text}{extra}"
    files["README.txt"] = ("Open main.tex in any LaTeX editor (for example, in Overleaf: New Project -> Upload Project, then choose the zip). It is written for pdfLaTeX.\n"
                          "main.tex is the entry point; sections/ holds the text, tables/ the code-generated tables, references.bib the verified papers cited.\n"
                          "This is a draft: read every sentence and check every claim before sharing it.\n")
    for name, content in files.items():
        (out / name).write_text(content)
    meta_path = out / "paper.json"
    version = (json.loads(meta_path.read_text()).get("version", 0) if meta_path.is_file() else 0) + 1
    (out / "sections.json").write_text(json.dumps({"title": title, **{k: sections.get(k, "") for k, _ in [("abstract", "")] + SECTIONS}}, indent=1, ensure_ascii=False))
    meta_path.write_text(json.dumps({"version": version, "problems": problems}, indent=1))
    archive = out / "paper.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.write(out / name, name)
    return {"folder": str(out), "zip": str(archive), "version": version, "files": sorted(files), "paper_problems": problems,
            "cited": sorted(cited & known), "compiled": False,
            "next": "Open main.tex, or the zip, in your LaTeX editor. It was not compiled here."}
