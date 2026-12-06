"""Benchmark plans and experiment results — the deterministic side.

The Experiment Designer proposes a benchmark plan (what to measure, against
which baselines, how to report). Everything after that is plain code, so the
numbers a human sees are never written by a model:

- normalize_plan: cleans the model's plan into a fixed shape.
- results_contract_markdown: the exact results file a coding agent must fill,
  generated from the plan (one cell per benchmark x condition).
- parse_results: reads that file back and checks it against the plan.
- results_markdown: renders what was filled in, as tables.
"""

import json
import math
import re
from typing import List, Optional, Tuple

MAX_BENCHMARKS = 6
MAX_CONDITIONS = 16
ROLES = ("baseline", "treatment", "ablation", "reference")


# ---------------------------------------------------------------- plan shape
def _s(value, limit: int = 1500) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(v) for v in value)
    return " ".join(str(value).split())[:limit]


def _key(name) -> str:
    return re.sub(r"\s+", " ", str(name or "")).strip().lower()


def _objects(value, keys: Tuple[str, ...], text_key: str, cap: int) -> List[dict]:
    """A list of dicts with exactly `keys`; a bare string becomes {text_key: string}."""
    items = value if isinstance(value, list) else ([] if value in (None, "") else [value])
    out = []
    for item in items:
        if isinstance(item, dict):
            out.append({k: _s(item.get(k)) for k in keys})
        elif _s(item):
            out.append({**{k: "" for k in keys}, text_key: _s(item)})
    return out[:cap]


def _strings(value, cap: int = 12) -> List[str]:
    items = value if isinstance(value, list) else ([] if value in (None, "") else [value])
    return [_s(i) for i in items if _s(i)][:cap]


def _unique(items: List[dict], fallback: str) -> None:
    """Names become keys in the results file, so they must be unique and short."""
    seen = set()
    for i, item in enumerate(items, start=1):
        base = _s(item.get("name"), 60) or f"{fallback} {i}"
        name, n = base, 2
        while _key(name) in seen:
            name, n = f"{base} ({n})", n + 1
        seen.add(_key(name))
        item["name"] = name


def normalize_plan(raw: Optional[dict]) -> dict:
    """The model's plan, cleaned into a fixed shape. A plan with no benchmarks or no
    conditions is treated as 'no benchmark applies' rather than half-used."""
    raw = raw or {}
    applicable = raw.get("applicable")
    if isinstance(applicable, str):
        applicable = applicable.strip().lower() in ("true", "yes", "1")

    benchmarks = _objects(raw.get("benchmarks"), ("name", "measures", "dataset", "split_and_size", "metric"), "name", MAX_BENCHMARKS)
    conditions = _objects(raw.get("conditions"), ("name", "description", "role"), "name", MAX_CONDITIONS)
    _unique(benchmarks, "Benchmark")
    _unique(conditions, "Condition")
    for c in conditions:
        c["role"] = _s(c["role"], 20).lower() or "treatment"
    cond_by_key = {_key(c["name"]): c["name"] for c in conditions}

    comparisons = []
    for comp in _objects(raw.get("planned_comparisons"), ("treatment", "baseline", "test"), "treatment", 12):
        t, b = cond_by_key.get(_key(comp["treatment"])), cond_by_key.get(_key(comp["baseline"]))
        if t and b and t != b:
            comparisons.append({"treatment": t, "baseline": b, "test": comp["test"]})

    plan = {
        "applicable": bool(applicable),
        "why_not": _s(raw.get("why_not"), 4000),
        "objective": _s(raw.get("objective"), 4000),
        "benchmarks": benchmarks,
        "conditions": conditions,
        "literature_baselines": _objects(raw.get("literature_baselines"), ("name", "source", "reported_value"), "name", 10),
        "compute_axis": _strings(raw.get("compute_axis"), 6),
        "statistics": _s(raw.get("statistics"), 4000),
        "planned_comparisons": comparisons,
        "reporting": _objects(raw.get("reporting"), ("name", "kind", "contents"), "name", 10),
        "success_criteria": _objects(raw.get("success_criteria"), ("outcome", "criterion"), "criterion", 8),
        "validity_checks": _strings(raw.get("validity_checks")),
        "risks_to_validity": _strings(raw.get("risks_to_validity")),
        "notes": _strings(raw.get("notes"), 30),
    }
    if plan["applicable"] and not (benchmarks and conditions):
        plan["applicable"] = False
        plan["why_not"] = plan["why_not"] or "The plan named no benchmarks or no conditions to compare."
    return plan


PLAN_KEYS = ("applicable", "why_not", "objective", "benchmarks", "conditions", "literature_baselines", "compute_axis",
             "statistics", "planned_comparisons", "reporting", "success_criteria", "validity_checks", "risks_to_validity", "notes")
ITEM_KEYS = {
    "benchmarks": ("name", "measures", "dataset", "split_and_size", "metric"),
    "conditions": ("name", "description", "role"),
    "literature_baselines": ("name", "source", "reported_value"),
    "planned_comparisons": ("treatment", "baseline", "test"),
    "reporting": ("name", "kind", "contents"),
    "success_criteria": ("outcome", "criterion"),
}
LIST_CAPS = {"benchmarks": MAX_BENCHMARKS, "conditions": MAX_CONDITIONS, "literature_baselines": 10, "compute_axis": 6,
             "planned_comparisons": 12, "reporting": 10, "success_criteria": 8, "validity_checks": 12, "risks_to_validity": 12, "notes": 30}


def plan_problems(raw: Optional[dict]) -> List[str]:
    """What normalize_plan would drop or leave empty. A plan the human approves must
    survive cleaning intact, so any problem here has to be fixed before approval."""
    if not raw or not isinstance(raw, dict) or not normalize_plan(raw)["applicable"]:
        return []
    problems = [f"'{k}' is not a plan key and would be dropped (move it into 'notes' or the key it belongs to)"
                for k, v in raw.items() if k not in PLAN_KEYS and v not in (None, "", [], {})]
    for key, cap in LIST_CAPS.items():
        items = raw.get(key)
        if not isinstance(items, list):
            continue
        if len(items) > cap:
            problems.append(f"'{key}' has {len(items)} entries; only {cap} would be kept")
        extra = sorted({k for i in items if isinstance(i, dict) and key in ITEM_KEYS for k, v in i.items()
                        if k not in ITEM_KEYS[key] and v not in (None, "", [], {})})
        if extra:
            problems.append(f"'{key}' entries have fields that would be dropped: {', '.join(extra)}")
    plan = normalize_plan(raw)
    unmeasured = [b["name"] for b in plan["benchmarks"] if not b["metric"]]
    if unmeasured:
        problems.append(f"benchmarks with no 'metric': {', '.join(unmeasured)}")
    if not plan["success_criteria"]:
        problems.append("no 'success_criteria'")
    if isinstance(raw.get("planned_comparisons"), list) and len(plan["planned_comparisons"]) < min(len(raw["planned_comparisons"]), 12):
        problems.append("some 'planned_comparisons' name a condition that is not in 'conditions'")
    return problems


def cells(plan: dict) -> List[Tuple[str, str]]:
    """Every (benchmark, condition) pair the experiment is expected to fill."""
    if not plan or not plan.get("applicable"):
        return []
    return [(b["name"], c["name"]) for b in plan["benchmarks"] for c in plan["conditions"]]


def plan_markdown(plan: Optional[dict]) -> str:
    """The plan as plain text, for prompts, the brief and the exported snapshot."""
    if not plan:
        return ""
    if not plan.get("applicable"):
        return f"No benchmark applies: {plan.get('why_not') or 'not stated'}"
    lines = [f"Objective: {plan['objective']}", "", "Benchmarks:"]
    for b in plan["benchmarks"]:
        lines.append(f"- {b['name']}: {b['measures']} | dataset: {b['dataset']} | split/size: {b['split_and_size']} | metric: {b['metric']}")
    lines += ["", "Conditions:"]
    for c in plan["conditions"]:
        lines.append(f"- {c['name']} ({c['role']}): {c['description']}")
    if plan["literature_baselines"]:
        lines += ["", "Baselines from the literature:"]
        for b in plan["literature_baselines"]:
            lines.append(f"- {b['name']} ({b['source'] or 'no source'}): reported value {b['reported_value'] or 'not stated in the sources found'}")
    if plan["compute_axis"]:
        lines += ["", "Compute / memory axis to report alongside accuracy: " + "; ".join(plan["compute_axis"])]
    if plan["statistics"]:
        lines += ["", f"Statistics: {plan['statistics']}"]
    if plan["planned_comparisons"]:
        lines += ["", "Planned comparisons: " + "; ".join(f"{c['treatment']} vs {c['baseline']} ({c['test'] or 'test unspecified'})" for c in plan["planned_comparisons"])]
    if plan.get("notes"):
        lines += ["", "Notes:"] + [f"- {n}" for n in plan["notes"]]
    if plan["reporting"]:
        lines += ["", "To report:"]
        lines += [f"- {r['name']} ({r['kind'] or 'table'}): {r['contents']}" for r in plan["reporting"]]
    if plan["success_criteria"]:
        lines += ["", "Decision criteria (proposed — confirm before relying on them):"]
        lines += [f"- {c['outcome'] or 'outcome'}: {c['criterion']}" for c in plan["success_criteria"]]
    if plan["validity_checks"]:
        lines += ["", "Validity checks before trusting any result:"] + [f"- {v}" for v in plan["validity_checks"]]
    if plan["risks_to_validity"]:
        lines += ["", "Risks to validity:"] + [f"- {v}" for v in plan["risks_to_validity"]]
    return "\n".join(lines)


# ----------------------------------------------------------- results contract
def results_template(plan: dict) -> dict:
    metric = {b["name"]: b["metric"] for b in plan["benchmarks"]}
    return {
        "cells": [
            {
                "benchmark": b,
                "condition": c,
                "metric": metric.get(b, ""),
                "value": None,
                "ci_low": None,
                "ci_high": None,
                "n": None,
                "seeds": [],
                "compute": {k: None for k in plan["compute_axis"]},
                "not_run_reason": None,
            }
            for b, c in cells(plan)
        ],
        "comparisons": [
            {
                "benchmark": b["name"],
                "a": comp["treatment"],
                "b": comp["baseline"],
                "test": comp["test"],
                "statistic": None,
                "p_value": None,
                "effect": None,
                "ci_low": None,
                "ci_high": None,
            }
            for b in plan["benchmarks"]
            for comp in plan["planned_comparisons"]
        ],
        "deviations_from_plan": [],
        "environment": {"hardware": "", "software": "", "date": "", "git_commit": ""},
        "notes": "",
    }


def _compact_json(template: dict) -> str:
    """One cell per line: readable, and short enough to sit in a prompt."""
    def line(item) -> str:
        return "  " + json.dumps(item, ensure_ascii=False)

    parts = []
    for key, value in template.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            parts.append(f' "{key}": [\n' + ",\n".join(line(i) for i in value) + "\n ]")
        else:
            parts.append(f' "{key}": {json.dumps(value, ensure_ascii=False)}')
    return "{\n" + ",\n".join(parts) + "\n}"


def results_contract_markdown(plan: dict) -> str:
    """Appended to the coding-agent prompt by code, so the template is exact."""
    reporting = "\n".join(f"- {r['name']} ({r['kind'] or 'table'}): {r['contents']}" for r in plan["reporting"]) or "- One table per benchmark with every condition."
    return f"""## Results contract (required)

Quorum reads your results back automatically. When you finish, write them to `results/results.json` in exactly this shape: one object per planned cell, with the `benchmark` and `condition` strings copied unchanged. Fill `value` with the number you measured, in the metric's own units (say in `notes` whether accuracies are fractions or percents).

```json
{_compact_json(results_template(plan))}
```

Rules:
- Never invent, estimate or round up a result. A cell you could not run keeps `"value": null` and gets a `not_run_reason`.
- Give `n`, the `seeds` you used, and a confidence interval (`ci_low`/`ci_high`) wherever the plan's statistics call for one.
- Record every departure from the plan in `deviations_from_plan` instead of quietly changing the design.
- Fill `compute` with measured values, not guesses.
- Save raw per-sample outputs before grading, so `results.json` can be regenerated from them.

Also write `results/REPORT.md` containing:
{reporting}

When you are done, bring `results/results.json` (and `REPORT.md`) back to Quorum: open this session and use **Continue session**."""


# ------------------------------------------------------------- reading results
def extract_json(text: str) -> Optional[Tuple[dict, int, int]]:
    """The first JSON object in `text` that looks like a results file, with its span."""
    if not text or '"cells"' not in text:
        return None
    decoder = json.JSONDecoder()
    candidates = [0] + [m.start() for m in re.finditer(r"\{", text)][:400]
    for start in candidates:
        if start and start >= len(text):
            continue
        try:
            obj, end = decoder.raw_decode(text[start:])
        except ValueError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("cells"), list):
            return obj, start, start + end
    return None


def _num(value, label: str, problems: List[str]) -> Optional[float]:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        problems.append(f"{label}: expected a number, got {value!r}")
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, str):
        try:
            number = float(value.strip().rstrip("%"))
            problems.append(f"{label}: was written as text {value!r}; read as {number:g}")
            return number if math.isfinite(number) else None
        except ValueError:
            pass
    problems.append(f"{label}: expected a number, got {value!r}")
    return None


def parse_results(text: str, plan: dict) -> dict:
    """Checks a results file against the plan. Never raises: problems are listed.

    `parsed` is True only if the file held a results-shaped JSON object and at least
    one of its cells matched a planned (benchmark, condition) pair.
    """
    out = {
        "parsed": False, "problems": [], "cells": [], "comparisons": [], "filled": 0, "total": len(cells(plan)),
        "missing": [], "not_run": [], "deviations": [], "environment": {}, "notes": "", "unplanned_comparisons": 0,
    }
    problems = out["problems"]
    found = extract_json(text)
    if not found:
        problems.append(
            "A 'cells' list was mentioned but the JSON around it could not be read (cut off or malformed?)."
            if '"cells"' in (text or "")
            else "No results JSON with a 'cells' list was found in this file."
        )
        return out
    data = found[0]

    planned = {(_key(b), _key(c)): (b, c) for b, c in cells(plan)}
    metric = {_key(b["name"]): b["metric"] for b in plan.get("benchmarks", [])}
    seen = set()
    for raw in data["cells"]:
        if not isinstance(raw, dict):
            problems.append("a cell was not an object")
            continue
        k = (_key(raw.get("benchmark")), _key(raw.get("condition")))
        label = f"{raw.get('benchmark')!r} x {raw.get('condition')!r}"
        if k not in planned:
            problems.append(f"cell not in the plan: {label}")
            continue
        if k in seen:
            problems.append(f"duplicate cell: {label}")
            continue
        seen.add(k)
        benchmark, condition = planned[k]
        value = _num(raw.get("value"), f"{label} value", problems)
        lo = _num(raw.get("ci_low"), f"{label} ci_low", problems)
        hi = _num(raw.get("ci_high"), f"{label} ci_high", problems)
        if value is not None and lo is not None and hi is not None and not (lo <= value <= hi):
            problems.append(f"{label}: the confidence interval [{lo:g}, {hi:g}] does not contain the value {value:g}")
        n = _num(raw.get("n"), f"{label} n", problems)
        if n is not None and (n <= 0 or n != int(n)):
            problems.append(f"{label}: n should be a positive whole number, got {raw.get('n')!r}")
            n = None
        seeds = raw.get("seeds") if isinstance(raw.get("seeds"), list) else []
        compute = {}
        if isinstance(raw.get("compute"), dict):
            for ck, cv in raw["compute"].items():
                num = _num(cv, f"{label} compute '{ck}'", problems)
                compute[str(ck)] = num
        reason = _s(raw.get("not_run_reason"), 300)
        out["cells"].append(
            {"benchmark": benchmark, "condition": condition, "metric": metric.get(k[0], ""), "value": value,
             "ci_low": lo, "ci_high": hi, "n": int(n) if n is not None else None, "seeds": seeds[:20],
             "compute": compute, "not_run_reason": reason}
        )

    for (bk, ck), (benchmark, condition) in planned.items():
        match = next((c for c in out["cells"] if (_key(c["benchmark"]), _key(c["condition"])) == (bk, ck)), None)
        if match is None or (match["value"] is None and not match["not_run_reason"]):
            out["missing"].append(f"{benchmark} x {condition}")
        elif match["value"] is None:
            out["not_run"].append(f"{benchmark} x {condition}: {match['not_run_reason']}")
    out["filled"] = sum(1 for c in out["cells"] if c["value"] is not None)

    planned_comps = {(_key(b["name"]), _key(c["treatment"]), _key(c["baseline"])) for b in plan.get("benchmarks", []) for c in plan.get("planned_comparisons", [])}
    canonical = {_key(c["name"]): c["name"] for c in plan.get("conditions", [])}
    bench_names = {_key(b["name"]): b["name"] for b in plan.get("benchmarks", [])}
    for raw in data.get("comparisons") or []:
        if not isinstance(raw, dict):
            continue
        ks = (_key(raw.get("benchmark")), _key(raw.get("a")), _key(raw.get("b")))
        statistic = _num(raw.get("statistic"), "comparison statistic", problems)
        p = _num(raw.get("p_value"), "comparison p_value", problems)
        if p is not None and not (0 <= p <= 1):
            problems.append(f"comparison {raw.get('a')!r} vs {raw.get('b')!r}: p_value {p:g} is outside 0 to 1")
            p = None
        effect = _num(raw.get("effect"), "comparison effect", problems)
        if statistic is None and p is None and effect is None:
            continue  # an unfilled template row
        is_planned = ks in planned_comps
        if not is_planned:
            out["unplanned_comparisons"] += 1
        out["comparisons"].append(
            {"benchmark": bench_names.get(ks[0], _s(raw.get("benchmark"), 60)), "a": canonical.get(ks[1], _s(raw.get("a"), 60)),
             "b": canonical.get(ks[2], _s(raw.get("b"), 60)), "test": _s(raw.get("test"), 80), "statistic": statistic,
             "p_value": p, "effect": effect, "ci_low": _num(raw.get("ci_low"), "comparison ci_low", problems),
             "ci_high": _num(raw.get("ci_high"), "comparison ci_high", problems), "planned": is_planned}
        )

    out["deviations"] = _strings(data.get("deviations_from_plan"), 20)
    if isinstance(data.get("environment"), dict):
        out["environment"] = {str(k): _s(v, 200) for k, v in data["environment"].items() if _s(v, 200)}
    out["notes"] = _s(data.get("notes"), 1200)
    out["parsed"] = bool(out["cells"])
    if not out["parsed"]:
        problems.append("None of the cells in this file match this experiment's plan.")
    return out


def coverage_line(parsed: dict) -> str:
    return f"{parsed['filled']} of {parsed['total']} planned cells filled"


# ----------------------------------------------------------------- rendering
def _fmt(value, places: int = 4) -> str:
    return "—" if value is None else format(value, f".{places}g")


def _esc(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def results_markdown(plan: dict, parsed: dict) -> str:
    """The results as markdown tables, straight from the file: no model wrote a number."""
    by_cell = {(_key(c["benchmark"]), _key(c["condition"])): c for c in parsed["cells"]}
    compute_cols = plan.get("compute_axis", [])
    blocks = []
    for b in plan.get("benchmarks", []):
        head = ["Condition", "Result", "CI", "n", "Seeds"] + [_esc(c) for c in compute_cols]
        rows = [f"### {_esc(b['name'])} — {_esc(b['metric'] or 'metric not stated')}", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for cond in plan["conditions"]:
            c = by_cell.get((_key(b["name"]), _key(cond["name"])))
            if c is None:
                cols = ["not reported", "", "", ""]
            elif c["value"] is None:
                cols = [f"not run: {c['not_run_reason']}" if c["not_run_reason"] else "not reported", "", "", ""]
            else:
                ci = f"[{_fmt(c['ci_low'])}, {_fmt(c['ci_high'])}]" if c["ci_low"] is not None and c["ci_high"] is not None else ""
                cols = [_fmt(c["value"]), ci, str(c["n"] or ""), str(len(c["seeds"]) or "")]
            extra = [_fmt((c or {}).get("compute", {}).get(k)) if c else "" for k in compute_cols]
            rows.append("| " + " | ".join([_esc(f"{cond['name']} ({cond['role']})")] + [_esc(x) for x in cols + extra]) + " |")
        blocks.append("\n".join(rows))
    if parsed["comparisons"]:
        value = {(_key(c["benchmark"]), _key(c["condition"])): c["value"] for c in parsed["cells"]}
        head = ["Comparison", "Benchmark", "Test", "Statistic", "p", "Effect", "Difference in reported values"]
        rows = ["### Comparisons", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
        for comp in parsed["comparisons"]:
            a, b = value.get((_key(comp["benchmark"]), _key(comp["a"]))), value.get((_key(comp["benchmark"]), _key(comp["b"])))
            diff = _fmt(a - b) if a is not None and b is not None else "—"
            tag = "" if comp["planned"] else " (not planned)"
            rows.append("| " + " | ".join(_esc(x) for x in (f"{comp['a']} vs {comp['b']}{tag}", comp["benchmark"], comp["test"] or "—", _fmt(comp["statistic"]), _fmt(comp["p_value"]), _fmt(comp["effect"]), diff)) + " |")
        rows.append("")
        rows.append("The last column is a plain subtraction of the reported values, not a significance test.")
        blocks.append("\n".join(rows))
    tail = [f"Coverage: {coverage_line(parsed)}."]
    if parsed["not_run"]:
        tail += ["Not run:"] + [f"- {x}" for x in parsed["not_run"]]
    if parsed["missing"]:
        tail += ["Missing (neither a value nor a reason):"] + [f"- {x}" for x in parsed["missing"]]
    if parsed["deviations"]:
        tail += ["Deviations from the plan, as reported:"] + [f"- {x}" for x in parsed["deviations"]]
    if parsed["problems"]:
        tail += ["Problems found in the file:"] + [f"- {x}" for x in parsed["problems"][:15]]
    if parsed["notes"]:
        tail.append(f"Notes from the run: {parsed['notes']}")
    return "\n\n".join(blocks + ["\n".join(tail)])


def criteria_text(plan: dict) -> str:
    items = plan.get("success_criteria") or []
    return "\n".join(f"- {c['outcome'] or 'outcome'}: {c['criterion']}" for c in items)


def best_decision_for(text: str, decisions: List[dict]) -> Tuple[Optional[int], Optional[dict]]:
    """Which approved experiment a results file belongs to: the one whose plan it fills best (latest wins ties)."""
    best_index, best_parsed, best_score = None, None, 0
    for index in range(len(decisions) - 1, -1, -1):
        plan = decisions[index].get("plan") or {}
        if not plan.get("applicable"):
            continue
        parsed = parse_results(text, plan)
        if parsed["parsed"] and parsed["filled"] + len(parsed["not_run"]) > best_score:
            best_index, best_parsed, best_score = index, parsed, parsed["filled"] + len(parsed["not_run"])
    return best_index, best_parsed
