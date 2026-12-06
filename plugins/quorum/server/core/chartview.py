"""Dot plots of what others reported, your results, and the bars to clear."""

import math
from html import escape

from . import evidence, mapview

LEVEL_NAME = {"stop": "Stop below this", "worthwhile": "Worth pursuing", "publishable": "Proposed publishable bar"}
LEVEL_MARK = {"stop": "✕", "worthwhile": "◐", "publishable": "★"}
CHECK = {"quoted": ("good", "✓ quoted in paper"), "present": ("wait", "~ number seen, quote not matched"),
         "absent": ("bad", "✗ not found in paper"), "unchecked": ("", "not checked")}


def _axis(values: list, unit: str):
    low, high = min(values), max(values)
    pad = (high - low) * 0.12 or abs(high) * 0.2 or 1
    low, high = low - pad, high + pad
    if unit == "%":
        low, high = max(0.0, low), min(100.0, high)
    raw = (high - low) / 4
    unit_size = 10 ** math.floor(math.log10(raw))
    step = next(m * unit_size for m in (1, 2, 2.5, 5, 10) if m * unit_size >= raw)
    low, high = math.floor(low / step) * step, math.ceil(high / step) * step
    if unit == "%":
        high = min(100.0, high)
    ticks = []
    t = low
    while t <= high + step * 1e-6:
        ticks.append(round(t, 10))
        t += step
    return low, high, ticks


def _chart(g: dict, works: list) -> str:
    unit = "%" if g["unit"] == "%" else (f" {g['unit']}" if g["unit"] else "")
    bars = [t for t in g["targets"] if t["value"] is not None]
    values = [r["value"] for r in g["rows"]] + [t["value"] for t in bars]
    shown = f" ({g['unit']})" if g["unit"] else ""
    title = f'<div class="ctitle">{escape(g["benchmark"])} <span class="muted">{escape(g["metric"] + shown)}</span></div>'
    plot, table = "", ""
    if g["rows"]:  # a lone bar with nothing to compare it with is clearer as a sentence
        low, high, ticks = _axis(values, g["unit"])

        def at(v):
            return max(0.0, min(100.0, (v - low) / ((high - low) or 1) * 100))

        grid = "".join(f'<i class="grid" style="left:{at(t):.2f}%"></i>' for t in ticks)
        lines = "".join(f'<i class="bar {t["level"]}" style="left:{at(t["value"]):.2f}%" title="{escape(LEVEL_NAME.get(t["level"], t["level"]))}: {t["value"]:.4g}{escape(unit)}"></i>' for t in bars)
        rows = ""
        for r in sorted(g["rows"], key=lambda r: (r["mine"], r["value"])):
            if r["mine"]:
                who, tip, cls = f'<b>Your result</b><span>{escape(r["setting"])}</span>', "from your results file", "mine"
                span = ""
                if r.get("ci_low") is not None and r.get("ci_high") is not None:
                    scale = 100 if g["unit"] == "%" and abs(r["ci_high"]) <= 1 and r["value"] > 1 else 1
                    a, b = at(r["ci_low"] * scale), at(r["ci_high"] * scale)
                    span = f'<i class="ci" style="left:{a:.2f}%;width:{max(0, b - a):.2f}%"></i>'
            else:
                w = works[r["work"] - 1] if 0 < r["work"] <= len(works) else {}
                surname, year, _ = mapview.citation_parts(w.get("citation", "?"))
                link = f'<a href="{escape(mapview.paper_url(w)[0])}" target="_blank" rel="noopener">{escape(surname)} {year}</a>' if w else "unknown source"
                who = f'<b>{link}</b><span>{escape(" · ".join(x for x in (r["model"], r["setting"]) if x))}</span>'
                tip = f'“{r["quote"]}” — {CHECK.get(r["check"]["status"], CHECK["unchecked"])[1]}'
                cls, span = "theirs" + ("" if r["check"]["status"] == "quoted" else " hollow"), ""
            rows += (f'<div class="crow"><div class="who2">{who}</div><div class="track">{grid}{lines}{span}'
                     f'<i class="dot {cls}" style="left:{at(r["value"]):.2f}%" title="{escape(tip)}" tabindex="0"></i></div>'
                     f'<div class="num">{r["value"]:.4g}{escape(unit)}</div></div>')
        axis = "".join(f'<span style="left:{at(t):.2f}%">{t:g}</span>' for t in ticks)
        plot = f'<div class="plot">{rows}<div class="crow axis"><div></div><div class="track">{axis}</div><div></div></div></div>'
    goals = ""
    for t in sorted(g["targets"], key=lambda t: evidence.LEVELS.index(t["level"]) if t["level"] in evidence.LEVELS else 9):
        number = f'{t["value"]:.4g}{unit}' if t["value"] is not None else "set once your baseline is measured"
        if t["value"] is not None and t["direction"] == "lower":
            number = "≤ " + number
        elif t["value"] is not None:
            number = "≥ " + number if t["level"] != "stop" else number
        warn = f' <span class="pill wait">rests on unconfirmed {escape(", ".join(t["unconfirmed"]))}</span>' if t["unconfirmed"] else ""
        fixed = ' <span class="pill">fixed at approval</span>' if t.get("fixed") else ""
        goals += (f'<div class="goal {escape(t["level"])}"><div class="mark">{LEVEL_MARK.get(t["level"], "•")}</div><div>'
                  f'<b>{escape(LEVEL_NAME.get(t["level"], t["level"]))}: {escape(number)}</b>{fixed}{warn}'
                  f'<div class="muted">{escape(t["model"] + " · " if t["model"] else "")}{escape(t["formula"])}</div><div>{escape(t["why"])}</div></div></div>')
    reported = [r for r in g["rows"] if not r["mine"]]
    if reported:
        body = ""
        for r in reported:
            kind, label = CHECK.get(r["check"]["status"], CHECK["unchecked"])
            body += (f'<tr><td>{escape(r["id"])}</td><td>{r["value"]:.4g}{escape(unit)}</td><td>{escape(r["model"])}<br><span class="muted">{escape(r["setting"])}</span></td>'
                     f'<td>“{escape(r["quote"])}” <span class="muted">{escape(r["where"])}</span></td><td><span class="pill {kind}">{label}</span></td></tr>')
        table = (f'<details><summary>The quotes behind these numbers</summary><div class="scroll"><table><tr><th>Id</th><th>Value</th><th>Model and setting</th>'
                 f'<th>Quote</th><th>Checked by code</th></tr>{body}</table></div></details>')
    return f'<div class="card chart">{title}{plot}{goals}{table}</div>'


def build(record: dict) -> str:
    found = evidence.charts(record)
    if not found:
        return ""
    works = [w for w in (record.get("literature") or {}).get("works", []) if isinstance(w, dict)]
    legend = ('<div class="legend"><span class="k theirs">reported by others</span><span class="k theirs hollow">reported, not confirmed word for word</span>'
              '<span class="k mine">your results</span><span class="k line stop">stop</span><span class="k line worthwhile">worth pursuing</span>'
              '<span class="k line publishable">proposed publishable bar</span></div>')
    note = ('<p class="muted">The bars are the panel\'s proposals. No number guarantees publication: reviewers also weigh novelty, rigour and cost. '
            'Compare dots only where the model and setting match.</p>')
    return f'<h3>Where the field is, and the bar to clear</h3>{legend}{note}{"".join(_chart(g, works) for g in found)}'
