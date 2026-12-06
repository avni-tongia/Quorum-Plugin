"""The same discussion at three reading levels.

The personas' own words are the expert level and are never overwritten. Easier
versions are written by a model, block by block; this code decides which blocks
need one, ties each version to the exact text it was made from, and refuses a
version that brings in a number the original didn't have.
"""

import hashlib
import re

LEVELS = ("newcomer", "familiar", "expert")
NAMES = {"newcomer": "New to the field", "familiar": "Some background", "expert": "Expert"}
REWRITTEN = ("newcomer", "familiar")
BATCH_CHARS = 9000

STYLE = {
    "newcomer": (
        "The reader is new to this field and may be new to research. Use short sentences and everyday words. Explain every technical "
        "term, acronym, code and method right where it appears, even common ones (for example say what a model, a benchmark, a "
        "baseline or a confidence interval is). Unpack shorthand into full ideas, one step at a time, with an everyday comparison "
        "where it genuinely helps. Say why each point matters. Expect to write two to four times the original length."
    ),
    "familiar": (
        "The reader knows machine learning in general but not this particular field. Write full sentences. Spell out each acronym "
        "the first time in the block, and add one short clause for ideas that are specific to this field. Don't explain basics."
    ),
}
RULES = (
    "Keep the speaker's voice, stance and confidence: don't soften, strengthen or add opinions. Add no facts, papers or numbers. "
    "Keep every number exactly as written, in digits. Keep '- ' bullets and line breaks where they help. Don't mention that this is a rewrite."
)


def _dicts(v) -> list:
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def text_of(value) -> str:
    """A saved value as the one block of text a reader sees."""
    if isinstance(value, list):
        return "\n".join(f"- {x}" for x in value if isinstance(x, str) and x.strip())
    return value.strip() if isinstance(value, str) else ""


def blocks(record: dict) -> dict:
    """Every piece of text that changes with the reading level: key -> original."""
    out = {}

    def add(key, value):
        if text_of(value):
            out[key] = text_of(value)

    add("summary", record.get("plain_summary"))
    rec = record.get("recommendation") if isinstance(record.get("recommendation"), dict) else {}
    for field in ("summary", "reasoning", "differentiation", "context_alignment", "disagreements", "open_questions"):
        add(f"rec.{field}", rec.get(field))
    graph = record.get("knowledge_graph") if isinstance(record.get("knowledge_graph"), dict) else {}
    for h in _dicts(graph.get("hypotheses")):
        for field in ("statement", "accept_if", "reject_if"):
            add(f"hyp.{h.get('id')}.{field}", h.get(field))
    for k, rnd in enumerate(_dicts(record.get("rounds")), start=1):
        for j, take in enumerate(_dicts(rnd.get("takes"))):
            add(f"r{k}.take{j}.position", take.get("position"))
            add(f"r{k}.take{j}.reasoning", take.get("reasoning"))
        for j, turn in enumerate(_dicts(rnd.get("discussion"))):
            add(f"r{k}.turn{j}", turn.get("text"))
    return out


def _hash(text: str) -> str:
    return hashlib.sha1(" ".join(text.split()).encode()).hexdigest()[:12]


def version(record: dict, level: str, key: str, original: str):
    """The rewrite of this exact text, or None if there isn't one (or the text has changed since)."""
    entry = ((record.get("levels") or {}).get(level) or {}).get(key)
    return entry["text"] if entry and entry.get("src") == _hash(original) else None


def missing(record: dict, level: str) -> dict:
    return {k: v for k, v in blocks(record).items() if version(record, level, k, v) is None}


def batch(record: dict, level: str) -> dict:
    """The next blocks to rewrite, as many as fit comfortably in one go."""
    todo = missing(record, level)
    texts, size = {}, 0
    for key, value in todo.items():
        if texts and size + len(value) > BATCH_CHARS:
            break
        texts[key] = value
        size += len(value)
    return {"level": level, "style": STYLE[level], "rules": RULES, "texts": texts, "left_after_this": len(todo) - len(texts)}


def numbers(text: str) -> set:
    text = re.sub(r"(?m)^\s*\d+[.)]\s+", "", text)  # list markers aren't facts
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return {format(float(n), "g") for n in re.findall(r"\d+(?:\.\d+)?", text)}


def add(record: dict, level: str, texts: dict) -> dict:
    """Stores the rewrites that pass; says why the others didn't."""
    if level not in REWRITTEN:
        raise ValueError(f"level must be one of {', '.join(REWRITTEN)}; the expert level is the personas' own words.")
    if not isinstance(texts, dict):
        raise ValueError("texts must be an object: {key: rewritten text}.")
    originals = blocks(record)
    glossary = " ".join(f"{e.get('term', '')} {e.get('meaning', '')} {' '.join(map(str, e.get('also') or []))}"
                        for e in _dicts(record.get("glossary")))
    explained = numbers(glossary)
    saved, rejected = [], {}
    for key, text in texts.items():
        original = originals.get(key)
        if original is None:
            rejected[key] = "no such block"
            continue
        if not isinstance(text, str) or not text.strip():
            rejected[key] = "empty"
            continue
        new = numbers(text) - numbers(original) - explained
        if new:
            rejected[key] = f"brings in numbers that aren't in the original: {', '.join(sorted(new))}"
            continue
        record.setdefault("levels", {}).setdefault(level, {})[key] = {"src": _hash(original), "text": text.strip()}
        saved.append(key)
    return {"level": level, "saved": len(saved), "rejected": rejected, "still_missing": len(missing(record, level))}
