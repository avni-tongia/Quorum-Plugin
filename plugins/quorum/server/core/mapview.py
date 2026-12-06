"""The literature map as a node-and-line graph. Code lays it out, so it looks the
same every time and works even where scripts don't run.

Centre: the research topic. Around it: topics (the methods, findings and settings
that exist). Attached to each topic: the papers about it, each a link. Gaps hang
between topics; hypotheses hang off gaps.
"""

import math
import re
from html import escape
from urllib.parse import quote, quote_plus

from . import knowledge

RADIUS = {"root": 74, "topic": 62, "gap": 54, "hyp": 27, "paper": 31}
LINE_CHARS = {"root": 17, "topic": 15, "gap": 14}
LENGTH = {"root": 270, "paper": 128, "gap": 200, "hyp": 100, "link": 280}


def _dicts(v) -> list:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def paper_url(work: dict):
    """(url, how). Every paper gets a link: its own if usable, otherwise a search for it."""
    for raw in ([work.get("verified_link")] if work.get("verified") else []) + [work.get("link"), work.get("citation")]:
        raw = str(raw or "")
        m = re.search(r"arXiv:\s*(\d{4}\.\d{4,5})", raw, re.I) or re.fullmatch(r"\s*(\d{4}\.\d{4,5})(?:v\d+)?\s*", raw)
        if m:
            return f"https://arxiv.org/abs/{m.group(1)}", "open"
        m = re.search(r"\bdoi:\s*(10\.\S+?)[.,;)\]]*(?:\s|$)", raw, re.I) or re.fullmatch(r"\s*(10\.\d{4,}/\S+)\s*", raw)
        if m:
            return "https://doi.org/" + quote(m.group(1), safe="/():;.-_"), "open"
        m = re.search(r"https?://[^\s\"'<>]+", raw)
        if m:
            return m.group(0).rstrip(".,;)]"), "open"
    return "https://scholar.google.com/scholar?q=" + quote_plus(str(work.get("citation", ""))[:200]), "search"


def citation_parts(citation) -> tuple:
    """(surname of the first author, year, title) from a free-form citation."""
    text = str(citation)
    year = re.search(r"(?:19|20)\d\d(?!\.\d)", text)
    first = re.split(r",| et al| &| and |\(|\s(?=(?:19|20)\d\d)", text)[0].strip(" .")
    surname = first.split()[-1] if first.split() else "?"
    title = re.search(r"[\"“](.+?)[\"”]", text)
    if title:
        title = title.group(1)
    else:
        title = text[year.end():] if year else text
        title = re.sub(r"\s*(?:arXiv:|doi:|https?://)\S+", "", title).strip(' ).:"')
    return surname, year.group(0) if year else "", title or text


def _wrap(text: str, width: int, most: int) -> list:
    lines, line = [], ""
    for word in str(text).split():
        while len(word) > width:
            word, rest = word[:width - 1] + "-", word[width - 1:]
            lines, line = lines + ([line] if line else []) + [word], ""
            word = rest
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    if len(lines) > most:
        lines = lines[:most]
        lines[-1] = lines[-1][:width - 1].rstrip() + "…"
    return lines


def _layout(nodes: dict, edges: list, rounds: int = 500) -> None:
    """A small deterministic force layout: lines pull, circles push apart, nothing overlaps."""
    keys = list(nodes)
    for step in range(rounds + 120):
        settling = step >= rounds  # the last rounds only remove overlaps
        push = {k: [0.0, 0.0] for k in keys}
        for i, a in enumerate(keys):
            for b in keys[i + 1:]:
                p, q = nodes[a], nodes[b]
                dx, dy = p["x"] - q["x"], p["y"] - q["y"]
                d = math.hypot(dx, dy) or 0.01
                if dx == dy == 0:
                    dx, d = 0.01, 0.01
                room = p["r"] + q["r"] + 16
                force = (room - d) * 0.5 if d < room else 0.0
                if not settling and d < 520:
                    force += 24000.0 / (d * d + 400)
                if force:
                    fx, fy = dx / d * force, dy / d * force
                    push[a][0] += fx
                    push[a][1] += fy
                    push[b][0] -= fx
                    push[b][1] -= fy
        if not settling:
            for a, b, kind, strength in edges:
                p, q = nodes[a], nodes[b]
                dx, dy = q["x"] - p["x"], q["y"] - p["y"]
                d = math.hypot(dx, dy) or 0.01
                force = strength * (d - LENGTH[kind])
                fx, fy = dx / d * force, dy / d * force
                push[a][0] += fx
                push[a][1] += fy
                push[b][0] -= fx
                push[b][1] -= fy
            for k in keys:  # a landscape shape: pulled to the middle harder top-to-bottom
                push[k][0] -= nodes[k]["x"] * 0.002
                push[k][1] -= nodes[k]["y"] * 0.006
        limit = 4.0 if settling else 2 + 36 * (1 - step / rounds)
        for k in keys:
            if k == "root":
                continue
            fx, fy = push[k]
            size = math.hypot(fx, fy)
            scale = min(1.0, limit / size) if size else 0
            nodes[k]["x"] += fx * scale
            nodes[k]["y"] += fy * scale


def build(record: dict, hypothesis_state) -> str:
    """The map as HTML: the graph, a drop-down card per node, and the same topics as a list."""
    g = knowledge.normalize_graph(record)
    if not g["ideas"]:
        return ""
    lit = record.get("literature") or {}
    works = _dicts(lit.get("works"))
    nodes, edges, cards = {}, [], {}

    def add(key, kind, x, y, **extra):
        nodes[key] = {"kind": kind, "r": RADIUS[kind], "x": x, "y": y, **extra}

    def join(a, b, length, strength, style):
        edges.append((a, b, length, strength, style))

    add("root", "root", 0.0, 0.0, label=str(record.get("project") or "Research topic").replace("_", " ").replace("-", " ").capitalize())
    ideas, angle = [], {}
    for n, i in enumerate(g["ideas"]):
        angle[i["id"]] = a = 2 * math.pi * n / len(g["ideas"])
        key = "t-" + i["id"]
        add(key, "topic", 270 * math.cos(a), 270 * math.sin(a), label=i["label"], sub=i["kind"])
        join("root", key, "root", 0.012, "trunk")
        ideas.append((key, i))
    topic_of = {i["id"]: key for key, i in ideas}

    homes = {}
    for key, i in ideas:
        for n in i["works"]:
            if 0 < n <= len(works):
                homes.setdefault(n, []).append((key, i["id"]))
    seeded = {}
    for n, w in enumerate(works, start=1):
        key, around = f"p{n}", homes.get(n)
        base = angle[around[0][1]] if around else 2 * math.pi * n / len(works) + 0.3
        seeded[base] = seeded.get(base, 0) + 1
        spread = base + (seeded[base] % 7 - 3) * 0.13
        add(key, "paper", 440 * math.cos(spread), 440 * math.sin(spread), work=w)
        if around:
            for k, (topic, _) in enumerate(around):
                join(topic, key, "paper", 0.07 if k == 0 else 0.012, "cites" if k == 0 else "cites also")
        else:  # a paper no topic claims still belongs to the research topic
            join("root", key, "root", 0.02, "cites loose")

    for x in g["links"]:
        if x["from"] in topic_of and x["to"] in topic_of and x["relation"] in knowledge.RELATIONS:
            join(topic_of[x["from"]], topic_of[x["to"]], "link", 0.004, x["relation"])
    gap_of = {}
    for n, gap in enumerate(g["gaps"]):
        around = [angle[i] for i in gap["between"] if i in angle]
        a = math.atan2(sum(map(math.sin, around)), sum(map(math.cos, around))) if around else 2 * math.pi * n / max(1, len(g["gaps"]))
        a += 0.11 * (n + 1)
        key = gap_of[gap["id"]] = "g-" + gap["id"]
        add(key, "gap", 170 * math.cos(a), 170 * math.sin(a), label=gap["label"])
        for i in gap["between"]:
            if i in topic_of:
                join(topic_of[i], key, "gap", 0.012, "gap")
    hyps = knowledge.hypotheses_view(record)
    for n, h in enumerate(hyps):
        if h["gap"] in gap_of:
            home, key = nodes[gap_of[h["gap"]]], "h-" + h["id"]
            add(key, "hyp", home["x"] * 1.5 + 12 * n, home["y"] * 1.5 + 9 * n, label=h["id"], state=hypothesis_state(h)[0])
            join(gap_of[h["gap"]], key, "hyp", 0.09, "tests")

    _layout(nodes, [e[:4] for e in edges])

    # ------------------------------------------------------------ drop-down cards
    def paper_item(n):
        w = works[n - 1]
        url, how = paper_url(w)
        surname, year, title = citation_parts(w.get("citation", ""))
        mark = '<span class="pill good">✓ found</span>' if w.get("verified") else '<span class="pill wait">not verified</span>'
        did = f'<div class="muted">{escape(str(w.get("what_it_did", "")))}</div>' if w.get("what_it_did") else ""
        return (f'<li><a href="{escape(url)}" target="_blank" rel="noopener">{escape(title)}</a> '
                f'<span class="muted">{escape(surname)} {year}{" · search link" if how == "search" else ""}</span> {mark}{did}</li>')

    def papers_list(numbers):
        return f'<ul>{"".join(paper_item(n) for n in numbers)}</ul>' if numbers else '<p class="muted">No paper attached.</p>'

    loose = [n for n in range(1, len(works) + 1) if n not in homes]
    cards["root"] = ("Research topic", str(record.get("question", "")),
                     f'<p>{escape(str(lit.get("landscape", "")))}</p>' + (f"<h4>Papers not yet under a topic</h4>{papers_list(loose)}" if loose else ""))
    names = {i["id"]: i["label"] for i in g["ideas"]}
    for key, i in ideas:
        mine = [n for n in i["works"] if 0 < n <= len(works)]
        near = [f'<li>{escape(x["relation"].replace("_", " "))}: {escape(names.get(x["to"] if x["from"] == i["id"] else x["from"], "?"))}</li>'
                for x in g["links"] if i["id"] in (x["from"], x["to"])]
        open_here = [f"<li>{escape(x['label'])}</li>" for x in g["gaps"] if i["id"] in x["between"]]
        body = f"<h4>Papers ({len(mine)})</h4>{papers_list(mine)}"
        body += f"<h4>Connected topics</h4><ul>{''.join(near)}</ul>" if near else ""
        body += f"<h4>Open gaps here</h4><ul>{''.join(open_here)}</ul>" if open_here else ""
        cards[key] = (i["label"], i["detail"], body)
    for gap in g["gaps"]:
        tests = [f"<li><b>{escape(h['id'])}</b> {escape(h['statement'])}</li>" for h in hyps if h["gap"] == gap["id"]]
        around = [f"<li>{escape(names.get(i, i))}</li>" for i in gap["between"]]
        cards[gap_of[gap["id"]]] = (gap["label"], gap["detail"], f"<h4>Between</h4><ul>{''.join(around)}</ul>"
                                    + (f"<h4>Hypotheses testing it</h4><ul>{''.join(tests)}</ul>" if tests else ""))
    for h in hyps:
        if "h-" + h["id"] in nodes:
            cards["h-" + h["id"]] = (f"Hypothesis {h['id']}", h["statement"],
                                     f"<p>{hypothesis_state(h)[1]}</p><h4>Accept if</h4><p>{escape(h['accept_if'])}</p>"
                                     f"<h4>Reject if</h4><p>{escape(h['reject_if'])}</p>")

    # ------------------------------------------------------------ drawing
    left = min(n["x"] - n["r"] for n in nodes.values()) - 20
    top = min(n["y"] - n["r"] for n in nodes.values()) - 20
    width = max(n["x"] + n["r"] for n in nodes.values()) + 20 - left
    height = max(n["y"] + n["r"] for n in nodes.values()) + 20 - top

    lines = "".join(
        f'<line class="e {style}" data-a="{escape(a)}" data-b="{escape(b)}" x1="{nodes[a]["x"]:.0f}" y1="{nodes[a]["y"]:.0f}" '
        f'x2="{nodes[b]["x"]:.0f}" y2="{nodes[b]["y"]:.0f}"/>' for a, b, _, _, style in edges)

    circles = []
    for key, n in nodes.items():
        x, y, r, kind = n["x"], n["y"], n["r"], n["kind"]
        if kind == "paper":
            w = n["work"]
            url = paper_url(w)[0]
            surname, year, title = citation_parts(w.get("citation", ""))
            text = [surname if len(surname) <= 10 else surname[:9] + "…", year]
            cls = "n paper" + ("" if w.get("verified") else " unverified")
        elif kind == "hyp":
            text, cls = [n["label"]], f"n hyp {n['state']}"
        else:
            text = _wrap(n["label"], LINE_CHARS[kind], 4)
            cls = f"n {kind} {n.get('sub', '') if n.get('sub') in knowledge.IDEA_KINDS else ''}"
        step = 12 if kind == "paper" else 15
        start = y - step * (len(text) - 1) / 2 + 4 - (7 if kind in ("root", "topic", "gap") else 0)
        label = "".join(f'<text x="{x:.0f}" y="{start + step * k:.0f}">{escape(t)}</text>' for k, t in enumerate(text))
        arrow = ""
        if kind in ("root", "topic", "gap"):
            ay = y + r - 15
            arrow = f'<path class="arrow" d="M{x - 6:.0f} {ay - 3:.0f}L{x:.0f} {ay + 4:.0f}L{x + 6:.0f} {ay - 3:.0f}"/>'
        shape = f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r}"/>{label}{arrow}'
        if kind == "paper":
            circles.append(f'<a href="{escape(url)}" target="_blank" rel="noopener"><g class="{cls}" data-n="{escape(key)}">'
                           f"<title>{escape(title)} — open the paper</title>{shape}</g></a>")
        else:
            circles.append(f'<g class="{cls}" data-n="{escape(key)}" tabindex="0" role="button" aria-label="{escape(cards[key][0])}">{shape}</g>')

    pops = "".join(f'<div class="pop" data-for="{escape(k)}" hidden><button type="button" class="close" aria-label="Close">×</button>'
                   f'<b>{escape(t)}</b><p>{escape(d)}</p>{body}</div>' for k, (t, d, body) in cards.items())
    listing = "".join(f'<details class="entry"><summary>{escape(cards[k][0])}</summary><p>{escape(cards[k][1])}</p>{cards[k][2]}</details>'
                      for k in ["root"] + [k for k, _ in ideas] + list(gap_of.values()))
    legend = ('<div class="legend"><span class="key topic">topic</span><span class="key paper">paper (click to open)</span>'
              '<span class="key unverified">paper not verified</span><span class="key gap">gap</span><span class="key hyp">hypothesis</span>'
              '<span class="key supports">supports</span><span class="key conflicts">conflicts</span></div>')
    tools = ('<div class="tools"><button type="button" data-zoom="0.8" aria-label="Zoom in">+</button>'
             '<button type="button" data-zoom="1.25" aria-label="Zoom out">−</button><button type="button" data-zoom="0">Fit</button></div>')
    return (f'<div class="map">{legend}<p class="muted">Click a circle with ▾ for its description and papers. Drag to move, use + and − to zoom.</p>'
            f'<div class="graph">{tools}<svg viewBox="{left:.0f} {top:.0f} {width:.0f} {height:.0f}" role="img" aria-label="Literature map">'
            f'{lines}{"".join(circles)}</svg>{pops}</div>'
            f'<details class="aslist"><summary>The same topics as a list</summary>{listing}</details></div>')
