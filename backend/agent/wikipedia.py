"""Background from Wikipedia, for questions the museum's records don't answer ("why did the
dynasty end?"). The guide's agent calls it as a tool; its answer cites the page, and code checks
that every number in that answer is in the passages it read (checks.check_background).

    search(query) -> {"title", "url", "passages": [...]} or {"error": ...}
"""

import functools
import json
import re
import time
import urllib.parse
import urllib.request

API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "MuseumGuidePrototype/0.1 (ETH Zurich student project)"}
MAX_CHARS = 2500        # passages sent to the model, about 400 words


def _get(params, tries=2):
    url = f"{API}?{urllib.parse.urlencode(params | {'format': 'json', 'formatversion': 2})}"
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=8) as r:
                return json.load(r)
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(1)           # Wikipedia limits quick repeats


def _words(text):
    return {w for w in re.findall(r"[a-z]{4,}", text.casefold())}


@functools.lru_cache(maxsize=256)
def search(query):
    """The best Wikipedia page for a query, with its paragraphs that share most words with it."""
    query = " ".join(str(query).split())[:200]
    if not query:
        return {"error": "Give a query."}
    try:
        hits = _get({"action": "query", "list": "search", "srsearch": query, "srlimit": 1})["query"]["search"]
        if not hits:
            return {"error": f"No Wikipedia page found for {query!r}."}
        title = hits[0]["title"]
        page = _get({"action": "query", "prop": "extracts", "explaintext": 1, "titles": title,
                     "redirects": 1})["query"]["pages"][0]
    except Exception as e:
        return {"error": f"Wikipedia didn't answer ({type(e).__name__}). Answer from the museum's records."}
    paragraphs = [p.strip() for p in page.get("extract", "").split("\n")
                  if len(p.strip()) > 80 and not p.startswith("==")]
    terms = _words(query)
    best = sorted(range(len(paragraphs)), key=lambda i: (-len(terms & _words(paragraphs[i])), i))
    chosen, size = [], 0
    for i in [0] + best:                             # the page's opening paragraph, then the closest
        if i in chosen or i >= len(paragraphs) or size + len(paragraphs[i]) > MAX_CHARS:
            continue
        chosen.append(i)
        size += len(paragraphs[i])
    return {"title": page["title"],
            "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_")),
            "passages": [paragraphs[i] for i in sorted(chosen)]}
