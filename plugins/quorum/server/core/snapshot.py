"""Readable views of the research, built by code from the saved records.

- session_markdown: the session as a transcript — every take and every turn.
- session_snapshot: where a session stands on one page.
- project_snapshot: every decision in a project, and a ledger of every result.

Nothing here is written by a model. Numbers in results sections come straight
from the results files (see benchmark.py), and caveats are computed from the
data rather than judged.
"""

import datetime
from typing import List

from . import benchmark, knowledge

ONE_FAMILY = "Every persona runs on a Claude model, so their views are less independent than separate researchers' would be."


def _list(value) -> List[str]:
    if isinstance(value, list):
        return [str(v) for v in value if str(v).strip()]
    return [str(value)] if value not in (None, "") else []


def _bullets(items) -> List[str]:
    return [f"- {x}" for x in _list(items)]


def _work_line(w: dict) -> str:
    base = f"{w.get('citation', '')} {w.get('link', '')}".strip()
    if w.get("verified"):
        flag = f"verified: {w.get('verified_as', '')} {w.get('verified_link', '')}".strip()
    elif w.get("checked"):
        flag = "could not verify — no matching work found"
    else:
        flag = "not checked"
    what = f" — {w['what_it_did']}" if w.get("what_it_did") else ""
    return f"- {base}{what} [{flag}]"


def session_markdown(record: dict) -> str:
    """The full session, in order, as it would read to someone who wasn't there."""
    lines = [f"# {record.get('question', '(no question)')}", "",
             f"Project `{record.get('project', '')}` · session `{record.get('id', '')}` · status: {record.get('status', '')} · updated {record.get('updated', '')}", ""]
    if record.get("notes_summary"):
        lines += ["## Key points from your notes", "", str(record["notes_summary"]), ""]
    lit = record.get("literature") or {}
    if lit:
        lines += ["## Literature (Lexi)", "", str(lit.get("landscape", "")), ""]
        lines += [_work_line(w) for w in lit.get("works", []) if isinstance(w, dict)]
        if lit.get("gaps"):
            lines += ["", "Gaps:"] + _bullets(lit.get("gaps"))
        lines.append("")
    for rnd in record.get("rounds", []):
        if not isinstance(rnd, dict):
            continue
        lines += [f"## Round {rnd.get('n', '?')}", ""]
        if rnd.get("guidance"):
            lines += [f"**Your guidance:** {rnd['guidance']}", ""]
        for t in rnd.get("takes", []):
            if not isinstance(t, dict):
                continue
            lines += [f"### {t.get('persona', '?')} — {t.get('confidence', '?')} confidence", "", str(t.get("position", "")), ""]
            if t.get("reasoning"):
                lines += [str(t["reasoning"]), ""]
            for label, key in (("Sources", "sources"), ("From your notes", "notes_used"), ("Open questions", "open_questions")):
                if t.get(key):
                    lines += [f"{label}:"] + _bullets(t[key]) + [""]
        if rnd.get("discussion"):
            lines += ["### Discussion", ""]
            for turn in rnd["discussion"]:
                if isinstance(turn, dict):
                    to = f" → {turn['to']}" if turn.get("to") else ""
                    lines += [f"**{turn.get('persona', '?')}{to}:** {turn.get('text', '')}", ""]
    hyps = knowledge.hypotheses_view(record)
    if hyps:
        lines += ["## Hypotheses", ""]
        for h in hyps:
            state = h["call"]["call"] + " by you" if h["call"] else "open"
            lines.append(f"- **{h['id']}** ({state}) {h['statement']} Accept if: {h['accept_if']} Reject if: {h['reject_if']}")
        lines.append("")
    if record.get("prior_art"):
        lines += ["## Prior-art check", ""]
        for c in record["prior_art"]:
            if isinstance(c, dict):
                lines.append(f"- **{c.get('idea', '')}** — {c.get('verdict', '?')}; closest: {c.get('closest_prior_work', '')} {c.get('link', '')}"
                             + ("" if c.get("verified") else " (citation not verified)"))
                lines.append(f"  - already does: {c.get('overlap', '')}\n  - different: {c.get('difference', '')}")
        lines.append("")
    fc = record.get("fact_check") or {}
    if fc:
        lines += ["## Fact-check (Verity)", "", "Confirmed:"] + (_bullets(fc.get("verified")) or ["- none"]) + ["", "Flagged:"] + (_bullets(fc.get("flagged")) or ["- none"]) + [""]
    rec = record.get("recommendation") or {}
    if rec:
        lines += ["## Recommendation", "", str(rec.get("summary", "")), "", str(rec.get("reasoning", "")), ""]
        for label, key in (("How it differs from prior work", "differentiation"), ("How your notes shaped it", "context_alignment")):
            if rec.get(key):
                lines += [f"**{label}:** {rec[key]}", ""]
        for label, key in (("Unresolved disagreements", "disagreements"), ("Paths dropped", "dropped"), ("Open questions", "open_questions")):
            if rec.get(key):
                lines += [f"{label}:"] + _bullets(rec[key]) + [""]
    plan = record.get("benchmark_plan")
    if isinstance(plan, dict) and plan:
        lines += ["## Benchmark plan (proposed)", "", benchmark.plan_markdown(benchmark.normalize_plan(plan)), ""]
    for d in record.get("decisions", []):
        lines += [f"## Decision {d['decision_id']} — approved {d['approved_at']}", "", d["outcome"], ""]
    return "\n".join(lines)


def _caveats(record: dict) -> List[str]:
    out = [ONE_FAMILY]
    works = [w for w in (record.get("literature") or {}).get("works", []) if isinstance(w, dict)]
    unverified = [w for w in works if not w.get("verified")]
    if unverified:
        out.append(f"{len(unverified)} of {len(works)} cited work(s) could not be confirmed to exist; treat them as unverified.")
    if any(isinstance(c, dict) and not c.get("verified") for c in record.get("prior_art", [])):
        out.append("Some novelty verdicts rest on citations that could not be verified.")
    if isinstance(record.get("benchmark_plan"), dict) or any(d.get("plan") for d in record.get("decisions", [])):
        out.append("Benchmark decision thresholds are model-proposed; confirm them before relying on them.")
    for d in record.get("decisions", []):
        sets = d.get("results") or []
        if sets:
            parsed = sets[-1]["parsed"]
            if parsed["missing"] or parsed["not_run"]:
                out.append(f"Decision {d['decision_id']}: {benchmark.coverage_line(parsed)}.")
            if parsed["problems"]:
                out.append(f"Decision {d['decision_id']}: the results file had {len(parsed['problems'])} problem(s).")
            if parsed["deviations"]:
                out.append(f"Decision {d['decision_id']}: the run reports {len(parsed['deviations'])} deviation(s) from the plan.")
    return out


def session_snapshot(record: dict) -> str:
    decisions = record.get("decisions", [])
    lines = [f"# Research snapshot — {record.get('question', '')[:160]}", "",
             f"Status: **{record.get('status', '')}** · project `{record.get('project', '')}` · {len(record.get('rounds', []))} round(s) · {len(decisions)} decision(s)",
             f"Session `{record.get('id', '')}` · built {datetime.datetime.now().isoformat(timespec='seconds')}", ""]
    rec = record.get("recommendation") or {}
    if decisions:
        lines += ["## Approved decision", "", decisions[-1]["outcome"], ""]
    if not decisions or record.get("status") == "follow-up proposed":
        lines += ["## Proposed — not yet approved", "", str(rec.get("summary", "(no recommendation yet)")), ""]
    if rec.get("reasoning"):
        lines += ["## Why", "", str(rec["reasoning"]), ""]
    if rec.get("differentiation"):
        lines += [f"**How it differs from prior work:** {rec['differentiation']}", ""]

    lit = record.get("literature") or {}
    works = [w for w in lit.get("works", []) if isinstance(w, dict)]
    if works or record.get("prior_art"):
        lines += ["## Evidence and prior work", ""]
        lines += [_work_line(w) for w in works]
        for c in record.get("prior_art", []):
            if isinstance(c, dict):
                lines.append(f"- Novelty of **{c.get('idea', '')}**: {c.get('verdict', '?')} — closest {c.get('closest_prior_work', '')}"
                             + ("" if c.get("verified") else " (citation not verified)"))
        lines.append("")
    flagged = _list((record.get("fact_check") or {}).get("flagged"))
    if flagged:
        lines += ["Flagged by the fact-check:"] + _bullets(flagged) + [""]

    plan = record.get("benchmark_plan")
    if isinstance(plan, dict) and plan and (not decisions or record.get("status") == "follow-up proposed"):
        lines += ["## Benchmark plan (proposed)", "", benchmark.plan_markdown(benchmark.normalize_plan(plan)), ""]
    for d in decisions:
        lines += [f"## Experiment for decision {d['decision_id']}", "", f"Decision: {d['outcome']}", ""]
        d_plan = d.get("plan") or {}
        if d_plan:
            lines += [benchmark.plan_markdown(d_plan), ""]
        if d.get("experiment_prompt_path"):
            lines += [f"Coding-agent prompt: `{d['experiment_prompt_path']}`", ""]
        if d_plan.get("applicable"):
            if d.get("results"):
                for r in d["results"]:
                    lines += [f"### Results received {r['received_at']} (`{r['filename']}`)", "", benchmark.results_markdown(d_plan, r["parsed"]), ""]
                crit = benchmark.criteria_text(d_plan)
                if crit:
                    lines += ["Decision criteria set before the run:", crit, ""]
            else:
                lines += ["### Results", "", "Not received yet. Run the experiment, then hand `results/results.json` back with /quorum:results.", ""]
    if rec.get("open_questions"):
        lines += ["## Open questions", ""] + _bullets(rec["open_questions"]) + [""]
    history = [f"- round {r.get('n', '?')}: " + (f"your guidance — {r['guidance']}" if r.get("guidance") else "first round")
               for r in record.get("rounds", []) if isinstance(r, dict)]
    history += [f"- approved {d['decision_id']} ({d['approved_at']})" for d in decisions]
    history += [f"- results for {d['decision_id']} received {r['received_at']}" for d in decisions for r in d.get("results", [])]
    lines += ["## History", ""] + history + ["", "## Read this with these caveats", ""] + _bullets(_caveats(record)) + [""]
    lines += ["_Built by code from the saved session. Results numbers come straight from results files; no model wrote them._", ""]
    return "\n".join(lines)


def project_snapshot(project: dict, records: List[dict], brief: str) -> str:
    decisions, ledger = [], []
    for r in records:
        for d in r.get("decisions", []):
            plan, sets = d.get("plan") or {}, d.get("results") or []
            decisions.append((r, d))
            if sets and plan.get("applicable"):
                for c in sets[-1]["parsed"]["cells"]:
                    if c["value"] is not None:
                        ci = f"[{benchmark._fmt(c['ci_low'])}, {benchmark._fmt(c['ci_high'])}]" if c["ci_low"] is not None and c["ci_high"] is not None else ""
                        ledger.append((d["decision_id"], c["benchmark"], c["condition"], benchmark._fmt(c["value"]), ci, str(c["n"] or "")))
    lines = [f"# Project snapshot — {project['name']}", "", project.get("description", ""), "",
             f"{len(records)} session(s) · {len(decisions)} approved decision(s) · {len(ledger)} result(s) recorded · built {datetime.datetime.now().isoformat(timespec='seconds')}", ""]
    if decisions:
        lines += ["## Approved decisions", ""]
        for r, d in decisions:
            plan = d.get("plan") or {}
            status = benchmark.coverage_line(d["results"][-1]["parsed"]) if d.get("results") else ("experiment planned, no results yet" if plan.get("applicable") else "no experiment planned")
            lines += [f"- **{d['decision_id']}** ({d['approved_at'][:10]}) — {d['outcome'][:260]}", f"  - question: {r.get('question', '')[:160]}", f"  - results: {status}"]
        lines.append("")
    lines += ["## Results ledger", ""]
    if ledger:
        lines += ["| Decision | Benchmark | Condition | Result | CI | n |", "|---|---|---|---|---|---|"]
        lines += ["| " + " | ".join(benchmark._esc(x) for x in row) + " |" for row in ledger]
    else:
        lines.append("No experiment results recorded yet.")
    lines += ["", "## Sessions", ""] + [f"- `{r.get('id')}` {r.get('status', '')} — {r.get('question', '')[:140]}" for r in records]
    lines += ["", "## Running brief (latest)", "", brief[-3000:], "", "_Built by code from the saved records; numbers come from results files._", ""]
    return "\n".join(lines)
