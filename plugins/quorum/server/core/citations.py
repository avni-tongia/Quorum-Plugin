"""Checks that a cited work exists, by code — never by asking a model.

A citation counts as verified only if a free paper index (OpenAlex, then
arXiv) returns a work whose title matches: either the index's title is
almost entirely contained in the citation, or the citation's quoted title is
almost entirely contained in the index's title, and the years are within one.
"Could not verify" means no match was found (or the lookup failed), not that
the work doesn't exist. Answers are cached so each citation is looked up once.
"""

import datetime
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional

USER_AGENT = "quorum-research-plugin/0.1"
TIMEOUT = 12
_STOP = {"the", "and", "for", "with", "via", "from", "into", "that", "this", "are", "its", "not", "using", "towards", "toward"}


def _cache_path() -> Path:
    root = Path(os.environ.get("QUORUM_DATA_DIR") or Path.home() / "QuorumResearch").expanduser()
    return root / ".cache" / "citations.json"


def _load_cache() -> dict:
    try:
        return json.loads(_cache_path().read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _save_cache(cache: dict) -> None:
    path = _cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, indent=1, ensure_ascii=False))


def _key(citation: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", citation.lower()).strip()


def _tokens(text: str) -> set:
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 2 and t not in _STOP}


def _quoted_title(citation: str) -> Optional[str]:
    m = re.search(r"[\"'“‘]([^\"'”’]{8,})[\"'”’]", citation)
    return m.group(1) if m else None


def _ssl_context() -> ssl.SSLContext:
    """Verification always stays on. The python.org installer on macOS ships without root
    certificates until its "Install Certificates" step is run, so when Python's own bundle is
    missing, fall back to the system bundle (or certifi, if installed)."""
    context = ssl.create_default_context()
    paths = ssl.get_default_verify_paths()
    if not (paths.cafile or (paths.capath and Path(paths.capath).is_dir() and any(Path(paths.capath).iterdir()))):
        for bundle in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
            if Path(bundle).is_file():
                context.load_verify_locations(cafile=bundle)
                break
        else:
            try:
                import certifi

                context.load_verify_locations(cafile=certifi.where())
            except ImportError:
                pass
    return context


_SSL = _ssl_context()


_ARXIV_SPACING = 3.0  # arXiv asks API clients to wait 3 seconds between requests
_last_arxiv_call = [0.0]


def _get(url: str) -> bytes:
    """One retry on a transient network error; arXiv calls are spaced as arXiv asks."""
    for attempt in (1, 2):
        if "arxiv.org" in url:
            wait = _ARXIV_SPACING - (time.monotonic() - _last_arxiv_call[0])
            if wait > 0:
                time.sleep(wait)
            _last_arxiv_call[0] = time.monotonic()
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=TIMEOUT, context=_SSL) as response:
                return response.read()
        except (TimeoutError, ConnectionError, urllib.error.URLError) as e:
            if attempt == 2 or (isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code != 429):
                raise
            time.sleep(1.5)


def _openalex(query: str) -> List[dict]:
    data = json.loads(_get("https://api.openalex.org/works?" + urllib.parse.urlencode({"search": query, "per-page": 6})))
    out = []
    for w in data.get("results", []):
        landing = (w.get("primary_location") or {}).get("landing_page_url") or ""
        arxiv = re.search(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})", landing)
        doi = (w.get("doi") or "").replace("https://doi.org/", "")
        out.append(
            {
                "title": w.get("display_name") or w.get("title") or "",
                "year": w.get("publication_year"),
                "authors": [a["author"]["display_name"] for a in (w.get("authorships") or [])[:3] if a.get("author")],
                "more_authors": len(w.get("authorships") or []) > 3,
                "link": f"arXiv:{arxiv.group(1)}" if arxiv else (f"doi:{doi}" if doi else landing or w.get("id", "")),
                "source": "OpenAlex",
            }
        )
    return out


def _arxiv(title: str) -> List[dict]:
    phrase = " ".join(re.findall(r"[A-Za-z0-9]+", title))[:200]
    if not phrase:
        return []
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"search_query": f'ti:"{phrase}"', "max_results": 5})
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for entry in ET.fromstring(_get(url)).findall("a:entry", ns):
        ident = re.search(r"abs/(\d{4}\.\d{4,5})", entry.findtext("a:id", "", ns))
        authors = [a.findtext("a:name", "", ns) for a in entry.findall("a:author", ns)]
        published = entry.findtext("a:published", "", ns)
        out.append(
            {
                "title": " ".join(entry.findtext("a:title", "", ns).split()),
                "year": int(published[:4]) if published[:4].isdigit() else None,
                "authors": authors[:3],
                "more_authors": len(authors) > 3,
                "link": f"arXiv:{ident.group(1)}" if ident else "",
                "source": "arXiv",
            }
        )
    return out


def _match(citation: str, candidates: List[dict]) -> Optional[dict]:
    quoted = _quoted_title(citation)
    cited = _tokens(citation)
    quoted_tokens = _tokens(quoted) if quoted else set()
    year = re.search(r"\b(19|20)\d{2}\b", citation)
    for c in candidates:
        title = _tokens(c["title"])
        if len(title) < 2:
            continue
        contained = len(title) >= 3 and len(title & cited) / len(title) >= 0.8
        quoted_hit = len(quoted_tokens) >= 3 and len(quoted_tokens & title) / len(quoted_tokens) >= 0.8
        year_ok = not (year and c["year"]) or abs(int(year.group(0)) - int(c["year"])) <= 1
        if (contained or quoted_hit) and year_ok:
            return c
    return None


def _lookup(citation: str) -> dict:
    query = _quoted_title(citation) or citation
    errors = []
    for search in (lambda: _openalex(query), lambda: _arxiv(query)):
        try:
            hit = _match(citation, search())
        except Exception as e:  # a network or format problem is reported, never treated as "doesn't exist"
            errors.append(f"{type(e).__name__}: {e}"[:160])
            continue
        if hit:
            authors = ", ".join(hit["authors"]) + (" et al." if hit["more_authors"] else "")
            return {
                "verified": True,
                "checked": True,
                "verified_as": f"{authors} ({hit['year'] or 'n.d.'}). {hit['title']}".strip(),
                "verified_link": hit["link"],
                "verified_by": hit["source"],
            }
    # Only a clean search of both indexes counts as checked; a partial one is retried next time.
    return {
        "verified": False,
        "checked": not errors,
        "verified_as": "",
        "verified_link": "",
        "verified_by": "",
        "note": ("lookup incomplete: " + "; ".join(errors)) if errors else "no matching work found in OpenAlex or arXiv",
    }


def check(citation: str) -> dict:
    """The verification fields for one citation, from the cache or a fresh lookup."""
    key = _key(citation)
    if not key:
        return {"verified": False, "checked": False, "note": "empty citation"}
    cache = _load_cache()
    if key in cache:
        return cache[key]
    result = _lookup(citation)
    if result["checked"]:  # don't cache a lookup that failed for network reasons
        cache[key] = {**result, "checked_on": datetime.date.today().isoformat()}
        _save_cache(cache)
    return result


def check_many(items: List[str], limit: int = 25) -> List[dict]:
    return [{"citation": c, **check(c)} for c in items[:limit]]
