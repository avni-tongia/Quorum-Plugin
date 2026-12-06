"""The knowledge map, its hypotheses and the glossary: the model proposes them,
this code checks that they hang together and reads results against them."""

import re
from typing import List

from . import benchmark

CALLS = ("open", "accepted", "rejected", "inconclusive")
CATEGORIES = ("Core ideas", "Quantisation and precision", "Methods and techniques", "Models", "Benchmarks and datasets", "Metrics",
              "Statistics and experiment design", "Tools and hardware", "Other")
IDEA_KINDS = ("method", "finding", "setting")
RELATIONS = ("supports", "conflicts", "builds_on")


def _dicts(v) -> list:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _strs(v) -> List[str]:
    if isinstance(v, str):
        v = [v]
    return [str(x).strip() for x in v if str(x).strip()] if isinstance(v, list) else []


def _s(v) -> str:
    return "" if v is None else str(v).strip()


def _number(v):
    try:
        return None if v is None or isinstance(v, bool) or v == "" else float(v)
    except (TypeError, ValueError):
        return None


def _works(v) -> list:
    out = []
    for x in v if isinstance(v, list) else []:
        n = _number(x)
        if n is not None and n == int(n):
            out.append(int(n))
    return out


def normalize_graph(record: dict) -> dict:
    g = record.get("knowledge_graph")
    g = g if isinstance(g, dict) else {}
    return {
        "ideas": [{"id": _s(i.get("id")), "kind": _s(i.get("kind")).lower() or "method", "label": _s(i.get("label")),
                   "detail": _s(i.get("detail")), "works": _works(i.get("works"))} for i in _dicts(g.get("ideas"))],
        "links": [{"from": _s(x.get("from")), "to": _s(x.get("to")), "relation": _s(x.get("relation")).lower()} for x in _dicts(g.get("links"))],
        "gaps": [{"id": _s(x.get("id")), "label": _s(x.get("label")), "detail": _s(x.get("detail")), "between": _strs(x.get("between"))}
                 for x in _dicts(g.get("gaps"))],
        "hypotheses": [{"id": _s(h.get("id")), "gap": _s(h.get("gap")), "statement": _s(h.get("statement")),
                        "treatment": _s(h.get("treatment")), "baseline": _s(h.get("baseline")), "benchmarks": _strs(h.get("benchmarks")),
                        "direction": "lower" if _s(h.get("direction")).lower() == "lower" else "higher",
                        "min_difference": _number(h.get("min_difference")), "accept_if": _s(h.get("accept_if")),
                        "reject_if": _s(h.get("reject_if"))} for h in _dicts(g.get("hypotheses"))],
    }


def graph_problems(record: dict) -> List[str]:
    """Loose ends in the map. An empty map is one problem; so is anything that points nowhere."""
    g = normalize_graph(record)
    if not (g["ideas"] and g["gaps"]):
        return ["knowledge_graph needs 'ideas' and 'gaps'"]
    problems = []
    ids = [x["id"] for key in ("ideas", "gaps", "hypotheses") for x in g[key]]
    if "" in ids or len(ids) != len(set(ids)):
        problems.append("every idea, gap and hypothesis needs its own id")
    ideas, gaps = {i["id"] for i in g["ideas"]}, {x["id"] for x in g["gaps"]}
    count = len(_dicts((record.get("literature") or {}).get("works")))
    for i in g["ideas"]:
        if not i["works"]:
            problems.append(f"idea {i['id']} cites no work, so nothing shows it exists")
        elif any(n < 1 or n > count for n in i["works"]):
            problems.append(f"idea {i['id']} cites a work number outside 1..{count}")
    for x in g["links"]:
        if x["from"] not in ideas or x["to"] not in ideas or x["relation"] not in RELATIONS:
            problems.append(f"link {x['from']} -> {x['to']} must join two ideas with relation {', '.join(RELATIONS)}")
    for x in g["gaps"]:
        if not x["between"] or any(i not in ideas for i in x["between"]):
            problems.append(f"gap {x['id']} must list, in 'between', the ids of the ideas around it")
    raw = record.get("benchmark_plan")
    plan = benchmark.normalize_plan(raw) if isinstance(raw, dict) else {"applicable": False}
    if plan["applicable"]:
        if not g["hypotheses"]:
            problems.append("a benchmark is planned but there are no hypotheses")
        conditions = {c["name"].lower() for c in plan["conditions"]}
        benches = {b["name"].lower() for b in plan["benchmarks"]}
        for h in g["hypotheses"]:
            for role in ("treatment", "baseline"):
                if h[role] and h[role].lower() not in conditions:
                    problems.append(f"hypothesis {h['id']}: {role} '{h[role]}' is not a condition in the plan")
            if any(b.lower() not in benches for b in h["benchmarks"]):
                problems.append(f"hypothesis {h['id']}: a benchmark it names is not in the plan")
    for h in g["hypotheses"]:
        if h["gap"] not in gaps:
            problems.append(f"hypothesis {h['id']} must name a gap id")
        if not (h["statement"] and h["accept_if"] and h["reject_if"]):
            problems.append(f"hypothesis {h['id']} needs statement, accept_if and reject_if")
    return problems


def hypotheses_view(record: dict) -> List[dict]:
    """Every hypothesis with where it stands. Ones fixed at the latest approval keep that
    wording; calls are the human's; readings come from the results file."""
    current = {h["id"]: h for h in normalize_graph(record)["hypotheses"]}
    decisions = record.get("decisions", [])
    latest = decisions[-1] if decisions else {}
    fixed = {h["id"]: h for h in latest.get("hypotheses") or []}
    measured = next((d for d in reversed(decisions) if d.get("results")), None)
    out = []
    for hid in list(dict.fromkeys(list(fixed) + list(current))):
        h = dict(fixed.get(hid) or current[hid])
        h["fixed"] = hid in fixed
        call = (record.get("hypothesis_calls") or {}).get(hid)
        h["call"] = call if call and call.get("statement") == h["statement"] else None
        h["reading"] = None
        if measured:
            then = next((x for x in measured.get("hypotheses") or [] if x["id"] == hid and x["statement"] == h["statement"]), None)
            if then:
                h["reading"] = read_hypothesis(then, measured.get("plan") or {}, measured["results"][-1]["parsed"])
        out.append(h)
    return out


def read_hypothesis(h: dict, plan: dict, parsed: dict) -> dict:
    """A deliberately conservative comparison of the two reported intervals. It is a
    reading to help the human decide, not the plan's statistical test."""
    if not (plan.get("applicable") and h.get("treatment") and h.get("baseline")):
        return {"verdict": "judge by hand", "lines": ["This hypothesis is not a single treatment-against-baseline comparison."]}
    cells = {(c["benchmark"].lower(), c["condition"].lower()): c for c in parsed.get("cells", [])}
    names = h.get("benchmarks") or [b["name"] for b in plan["benchmarks"]]
    sign = -1 if h.get("direction") == "lower" else 1
    need = h.get("min_difference") or 0.0
    verdicts, lines = [], []
    for name in names:
        t = cells.get((name.lower(), h["treatment"].lower())) or {}
        b = cells.get((name.lower(), h["baseline"].lower())) or {}
        if t.get("value") is None or b.get("value") is None:
            verdicts.append("no data")
            lines.append(f"{name}: no data")
            continue
        gain = sign * (t["value"] - b["value"])
        note = ""
        if 0 < need < 1 and max(abs(t["value"]), abs(b["value"])) > 1.5:
            verdict, note = "unclear", "threshold and results may be in different units"
        elif any(x.get(k) is None for x in (t, b) for k in ("ci_low", "ci_high")):
            verdict, note = "unclear", "no confidence intervals"
        else:
            ends = sorted((sign * (t["ci_low"] - b["ci_high"]), sign * (t["ci_high"] - b["ci_low"])))
            if ends[0] > 0 and gain >= need:
                verdict = "supports"
            elif ends[1] < need or ends[1] <= 0:
                verdict = "against"
            else:
                verdict, note = "unclear", "intervals too wide to tell"
        verdicts.append(verdict)
        lines.append(f"{name}: {h['treatment']} {t['value']:.4g} vs {h['baseline']} {b['value']:.4g}, gain {gain:+.4g} (needs {need:g}) → {verdict}"
                     + (f" ({note})" if note else ""))
    kinds = set(verdicts)
    overall = verdicts[0] if len(kinds) == 1 else "mixed or unclear"
    return {"verdict": overall, "lines": lines}


def readings_markdown(record: dict) -> str:
    out = []
    for h in hypotheses_view(record):
        if h["reading"]:
            out.append(f"- **{h['id']}** {h['statement']} — code reading: **{h['reading']['verdict']}**")
            out += [f"  - {x}" for x in h["reading"]["lines"]]
    if out:
        out.append("\nA code reading compares the two reported intervals conservatively. It is not the plan's statistical test; you make the call.")
    return "\n".join(out)


# ------------------------------------------------------------------ glossary
def normalize_glossary(record: dict) -> List[dict]:
    out, seen = [], set()
    for e in _dicts(record.get("glossary")):
        term, meaning = _s(e.get("term")), " ".join(_s(e.get("meaning")).split())
        if term and meaning and term.lower() not in seen:
            seen.add(term.lower())
            category = _s(e.get("category")) or "Other"
            category = next((c for c in CATEGORIES if c.lower() == category.lower()), category)
            out.append({"term": term, "meaning": meaning, "also": _strs(e.get("also")), "category": category})
    return sorted(out, key=lambda e: e["term"].lower())


_TOKEN = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:(?:[-@]|\.(?=\d))[A-Za-z0-9]+)*")
_PLAIN = {"NOT", "AND", "OR", "OK", "NO", "YES", "CONTINUE", "STOP", "CHANGE", "DIRECTION", "UNVERIFIED", "VERIFIED", "TODO"}


def _text_of(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for k, x in v.items():
            if k not in ("works", "sources", "link", "id", "between", "gap"):
                yield from _text_of(x)
    elif isinstance(v, list):
        for x in v:
            yield from _text_of(x)


def glossary_groups(entries: list) -> list:
    """[(category, [(index in the glossary, entry)])], known categories first and 'Other' last."""
    groups = {}
    for n, e in enumerate(entries):
        groups.setdefault(e["category"], []).append((n, e))
    order = {c: i for i, c in enumerate(CATEGORIES)}
    return sorted(groups.items(), key=lambda kv: (kv[0] == "Other", order.get(kv[0], len(order)), kv[0]))


def undefined_terms(record: dict, limit: int = 60) -> List[str]:
    """Acronyms and codes used in the discussion that the glossary doesn't explain.
    Code can only spot the ones that look like jargon; plain-word jargon is the model's job."""
    known = set()
    for e in normalize_glossary(record):
        for t in [e["term"]] + e["also"]:
            known.add(t.lower())
            known.update(w.lower() for w in _TOKEN.findall(t))
    lit = record.get("literature") or {}
    scope = [record.get(k) for k in ("plain_summary", "recommendation", "rounds", "benchmark_plan", "knowledge_graph")] + [lit.get("landscape"), lit.get("gaps")]
    counts = {}
    for text in _text_of(scope):
        text = re.sub(r"https?://\S+|arXiv:\S+|doi:\S+", " ", text)
        for token in _TOKEN.findall(text):
            caps, digit = sum(c.isupper() for c in token), any(c.isdigit() for c in token)
            if not (caps >= 2 or (caps and digit) or "@" in token) or token.upper() in _PLAIN or re.fullmatch(r"[HGIR]\d+", token):
                continue
            parts = [token.lower()] + token.lower().split("-")[:1]
            if not any(p in known or p.rstrip("s") in known for p in parts):
                counts[token] = counts.get(token, 0) + 1
    return sorted(counts, key=lambda t: (-counts[t], t.lower()))[:limit]
