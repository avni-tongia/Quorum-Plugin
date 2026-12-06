"""Numbers other people reported, and the bars an experiment has to clear.

The model proposes both, but never has the last word on a number:
- a reported number is looked for in the paper itself (arXiv), with its quote;
- a bar is a rule over other numbers, and the arithmetic is done here.
"""

import html as html_lib
import json
import math
import os
import re
import time
from pathlib import Path
from typing import List, Optional

from . import benchmark, citations

LEVELS = ("stop", "worthwhile", "publishable")
RULES = ("absolute", "gain", "close_gap", "beat_best")
CHECK_BUDGET_SECONDS = 90


def _dicts(v) -> list:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _s(v) -> str:
    return "" if v is None else " ".join(str(v).split())


def _n(v) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    try:
        f = float(str(v).strip().rstrip("%"))
    except ValueError:
        return None
    return f if math.isfinite(f) else None


def normalize_reported(record: dict) -> List[dict]:
    return [{"id": _s(r.get("id")), "work": int(_n(r.get("work")) or 0), "benchmark": _s(r.get("benchmark")), "metric": _s(r.get("metric")),
             "unit": _s(r.get("unit")), "model": _s(r.get("model")), "setting": _s(r.get("setting")), "value": _n(r.get("value")),
             "quote": _s(r.get("quote")), "where": _s(r.get("where")),
             "check": r.get("check") if isinstance(r.get("check"), dict) else {"status": "unchecked", "note": "not checked yet"}}
            for r in _dicts(record.get("reported_results"))]


def normalize_targets(record: dict) -> List[dict]:
    out = []
    for t in _dicts(record.get("targets")):
        over = t.get("over") if isinstance(t.get("over"), list) else []
        out.append({"id": _s(t.get("id")), "benchmark": _s(t.get("benchmark")), "metric": _s(t.get("metric")), "unit": _s(t.get("unit")),
                    "model": _s(t.get("model")), "level": _s(t.get("level")).lower(), "rule": _s(t.get("rule")).lower(),
                    "value": _n(t.get("value")), "margin": _n(t.get("margin")) or 0.0, "fraction": _n(t.get("fraction")),
                    "from": _s(t.get("from")), "to": _s(t.get("to")), "over": [_s(x) for x in over if _s(x)],
                    "direction": "lower" if _s(t.get("direction")).lower() == "lower" else "higher", "why": _s(t.get("why"))})
    return out


# ------------------------------------------------------- checking the numbers
def arxiv_id(work: dict) -> str:
    for raw in (work.get("verified_link") if work.get("verified") else "", work.get("link"), work.get("citation")):
        m = re.search(r"(?:arxiv[.:]\s*|arxiv\.org/(?:abs|html|pdf)/)(\d{4}\.\d{4,5})", str(raw or ""), re.I)
        if m:
            return m.group(1)
    return ""


def _plain(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style|annotation)\b.*?</\1>", " ", markup)
    return " ".join(html_lib.unescape(re.sub(r"<[^>]+>", " ", markup)).split())


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9.]+", "", text.lower()).strip(".")


def _has_number(text: str, value: float) -> bool:
    forms = {format(value, "g"), format(abs(value), "g")}
    return any(re.search(r"(?<![\d.])" + re.escape(f) + (r"0*" if "." in f else r"(?:\.0+)?") + r"(?!\d|\.\d)", text) for f in forms)


def judge(page: str, value: float, quote: str) -> dict:
    """How well a paper's own text backs a number."""
    if len(_squash(quote)) >= 20 and _has_number(quote, value) and _squash(quote) in _squash(page):
        return {"status": "quoted", "note": "the quoted sentence is in the paper and holds this number"}
    if _has_number(page, value):
        return {"status": "present", "note": "the number appears in the paper, but the quote was not found word for word"}
    return {"status": "absent", "note": "this number was not found in the paper text that could be read"}


def _paper_text(ident: str) -> str:
    parts, errors = [], []
    for url in (f"https://arxiv.org/abs/{ident}", f"https://arxiv.org/html/{ident}"):
        try:
            parts.append(_plain(citations._get(url).decode("utf-8", "replace")))
        except Exception as e:  # a missing HTML version or a network problem
            errors.append(e)
    if not parts:
        raise errors[0]
    return " ".join(parts)


def _cache_path() -> Path:
    return citations._cache_path().with_name("numbers.json")


def check_numbers(record: dict, fetch=_paper_text) -> None:
    """Writes each reported number's check into the record. Whatever the model put there is replaced."""
    entries = _dicts(record.get("reported_results"))
    works = _dicts((record.get("literature") or {}).get("works"))
    try:
        cache = json.loads(_cache_path().read_text())
    except (OSError, json.JSONDecodeError):
        cache = {}
    pages, started = {}, time.monotonic()
    for raw, r in zip(entries, normalize_reported(record)):
        ident = arxiv_id(works[r["work"] - 1]) if 0 < r["work"] <= len(works) else ""
        if r["value"] is None or not ident:
            raw["check"] = {"status": "unchecked", "note": "only arXiv papers can be checked automatically" if r["value"] is not None else "no number"}
            continue
        key = f"{ident}|{r['value']:g}|{_squash(r['quote'])}"
        if key not in cache:
            if ident not in pages:
                if time.monotonic() - started > CHECK_BUDGET_SECONDS:
                    raw["check"] = {"status": "unchecked", "note": "not reached this time; it is checked on the next save"}
                    continue
                try:
                    pages[ident] = fetch(ident)
                except Exception as e:
                    pages[ident] = e
            if isinstance(pages[ident], Exception):
                raw["check"] = {"status": "unchecked", "note": f"the paper could not be fetched ({type(pages[ident]).__name__})"}
                continue
            cache[key] = judge(pages[ident], r["value"], r["quote"])
        raw["check"] = cache[key]
    if cache:
        path = _cache_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache, indent=1))


# ------------------------------------------------------------------- the bars
def _own_cells(record: dict) -> dict:
    """(benchmark, condition) -> value from the newest results file."""
    for d in reversed(record.get("decisions", [])):
        if d.get("results"):
            return {(c["benchmark"].lower(), c["condition"].lower()): c for c in d["results"][-1]["parsed"].get("cells", []) if c.get("value") is not None}
    return {}


def targets_in_force(record: dict):
    """The bars fixed at the latest approval, otherwise the current proposals."""
    decisions = record.get("decisions", [])
    if decisions and decisions[-1].get("targets"):
        return decisions[-1]["targets"], True
    return normalize_targets(record), False


def _scaled(value: float, unit: str, own: dict, bench: str):
    """Results files may give fractions where papers give percents."""
    mine = [c["value"] for (b, _), c in own.items() if b == bench]
    return value * 100 if unit == "%" and mine and max(map(abs, mine)) <= 1.0 else value


def resolve_target(t: dict, record: dict) -> dict:
    """The bar as a number where it can be one, with the sum spelled out. `value` is None
    while it depends on a measurement that doesn't exist yet."""
    reported = {r["id"]: r for r in normalize_reported(record) if r["id"]}
    own = _own_cells(record)
    bench = t["benchmark"].lower()
    shaky = []

    def ref(key):
        if key.startswith("own:"):
            cell = own.get((bench, key[4:].strip().lower()))
            name = f"your {key[4:].strip()}"
            if not cell:
                return None, name
            v = _scaled(cell["value"], t["unit"], own, bench)
            return v, f"{name} ({v:g})"
        r = reported.get(key)
        if not r or r["value"] is None:
            return None, f"unknown number '{key}'"
        if r["check"]["status"] != "quoted":
            shaky.append(key)
        return r["value"], f"{key} ({r['value']:g})"

    sign = -1 if t["direction"] == "lower" else 1
    value, text = None, ""
    if t["rule"] == "absolute":
        value, text = t["value"], "set directly"
    elif t["rule"] == "gain":
        a, name = ref(t["from"])
        value = None if a is None else a + sign * t["margin"]
        text = f"{name} {'−' if sign < 0 else '+'} {t['margin']:g}"
    elif t["rule"] == "close_gap":
        a, low = ref(t["from"])
        b, high = ref(t["to"])
        share = t["fraction"] if t["fraction"] is not None else 0.5
        value = None if a is None or b is None else a + share * (b - a)
        text = f"{share:.0%} of the way from {low} to {high}"
    elif t["rule"] == "beat_best":
        found = [ref(k) for k in t["over"]]
        known = [v for v, _ in found if v is not None]
        if found and len(known) == len(found):
            value = (min if sign < 0 else max)(known) + sign * t["margin"]
        text = f"best of {', '.join(n for _, n in found)}" + (f" {'−' if sign < 0 else '+'} {t['margin']:g}" if t["margin"] else "")
    return {**t, "value": value, "formula": text, "unconfirmed": shaky}


def evidence_problems(record: dict) -> List[str]:
    reported, targets = normalize_reported(record), normalize_targets(record)
    problems = []
    works = len(_dicts((record.get("literature") or {}).get("works")))
    ids = [x["id"] for x in reported + targets]
    if "" in ids or len(ids) != len(set(ids)):
        problems.append("every reported result and target needs its own id (R1…, T1…)")
    for r in reported:
        missing = [k for k in ("benchmark", "metric", "quote") if not r[k]] + (["value"] if r["value"] is None else [])
        if missing:
            problems.append(f"reported {r['id']}: missing {', '.join(missing)}")
        if not 0 < r["work"] <= works:
            problems.append(f"reported {r['id']}: 'work' must be a number from literature.works")
        if r["check"]["status"] == "absent":
            problems.append(f"reported {r['id']}: {r['value']:g} was not found in that paper; fix the number or quote, or remove it")
    raw = record.get("benchmark_plan")
    plan = benchmark.normalize_plan(raw) if isinstance(raw, dict) else {"applicable": False}
    conditions = {c["name"].lower() for c in plan.get("conditions", [])}
    by_id = {r["id"]: r for r in reported}
    if plan["applicable"] and not targets:
        problems.append("a benchmark is planned but there are no targets to clear")
    for t in targets:
        if t["level"] not in LEVELS or t["rule"] not in RULES or not (t["benchmark"] and t["metric"] and t["why"]):
            problems.append(f"target {t['id']}: needs benchmark, metric, why, level ({', '.join(LEVELS)}) and rule ({', '.join(RULES)})")
            continue
        refs = {"absolute": [], "gain": [t["from"]], "close_gap": [t["from"], t["to"]], "beat_best": t["over"]}[t["rule"]]
        if (t["rule"] == "absolute" and t["value"] is None) or (t["rule"] == "beat_best" and not refs):
            problems.append(f"target {t['id']}: rule '{t['rule']}' is missing its number or references")
        for key in refs:
            if key.startswith("own:"):
                if key[4:].strip().lower() not in conditions:
                    problems.append(f"target {t['id']}: '{key}' is not a condition in the plan")
            elif key not in by_id:
                problems.append(f"target {t['id']}: unknown reference '{key}'")
            elif by_id[key]["benchmark"].lower() != t["benchmark"].lower():
                problems.append(f"target {t['id']}: {key} was measured on {by_id[key]['benchmark']}, not {t['benchmark']}")
    return problems


def charts(record: dict) -> List[dict]:
    """One chart per benchmark and metric: reported numbers, your results, and the bars."""
    groups = {}

    def group(bench, metric, unit):
        key = (bench.lower(), metric.lower(), unit)
        if key not in groups:
            groups[key] = {"benchmark": bench, "metric": metric, "unit": unit, "rows": [], "targets": []}
        return groups[key]

    for r in normalize_reported(record):
        if r["value"] is not None and r["benchmark"]:
            group(r["benchmark"], r["metric"], r["unit"])["rows"].append({**r, "mine": False})
    in_force, fixed = targets_in_force(record)
    for t in in_force:
        if t["benchmark"]:
            group(t["benchmark"], t["metric"], t["unit"])["targets"].append({**resolve_target(t, record), "fixed": fixed})
    own = _own_cells(record)
    for g in groups.values():
        bench = g["benchmark"].lower()
        for (b, _), c in own.items():
            if b == bench and c.get("metric", "").lower() in ("", g["metric"].lower()):
                g["rows"].append({"mine": True, "setting": c["condition"], "value": _scaled(c["value"], g["unit"], own, bench),
                                  "ci_low": c.get("ci_low"), "ci_high": c.get("ci_high")})
    return list(groups.values())
