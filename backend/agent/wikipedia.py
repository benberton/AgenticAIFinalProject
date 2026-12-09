"""Background from Wikipedia, for questions the museum's records don't answer ("why did the
dynasty end?"). The guide's agent calls it as a tool; its answer cites the page, and code checks
that every number in that answer is in the passages it read (checks.check_background).

    search(query) -> {"title", "url", "passages": [...]} or {"error": ...}

One search request, then Wikipedia's top hits in order until a page is really about the query.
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
HITS = 3                # search hits tried, in Wikipedia's order, until one is about the query
MIN_SHARED = 2          # words of the query (4+ letters) a page's best paragraph must share


def _get(params, tries=2):
    url = f"{API}?{urllib.parse.urlencode(params | {'format': 'json', 'formatversion': 2})}"
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=4) as r:
                return json.load(r)
        except Exception:
            if attempt == tries - 1:
                raise
            time.sleep(1)           # Wikipedia limits quick repeats


def _words(text):
    return {w.removesuffix("s") for w in re.findall(r"[a-z]{4,}", text.casefold())}


def _paragraphs(page):
    return [p.strip() for p in page.get("extract", "").split("\n") if len(p.strip()) > 80 and not p.startswith("==")]


@functools.lru_cache(maxsize=256)
def search(query):
    """The first of Wikipedia's top hits whose text is really about the query, with its
    paragraphs that share most words with it. Usually the first hit: then it costs one search
    and one page request; a page that isn't about it ("blacksmiths income" -> a town in Kansas)
    costs one more request per hit tried."""
    query = " ".join(str(query).split())[:200]
    if not query:
        return {"error": "Give a query."}
    terms = _words(query)
    need = min(MIN_SHARED, len(terms))          # words of the query one paragraph must share
    try:
        hits = _get({"action": "query", "list": "search", "srsearch": query, "srlimit": HITS})["query"]["search"]
        for hit in hits:
            page = _get({"action": "query", "prop": "extracts", "explaintext": 1, "titles": hit["title"],
                         "redirects": 1})["query"]["pages"][0]
            paragraphs = _paragraphs(page)
            shared = [len(terms & _words(p)) for p in paragraphs]
            if shared and max(shared) >= need:
                break
        else:
            return {"error": f"No Wikipedia page is about {query!r}. Answer from the museum's records."}
    except Exception as e:
        return {"error": f"Wikipedia didn't answer ({type(e).__name__}). Answer from the museum's records."}
    best = sorted(range(len(paragraphs)), key=lambda i: (-shared[i], i))
    chosen, size = [], 0
    for i in [0] + best:                             # the page's opening paragraph, then the closest
        if i in chosen or size + len(paragraphs[i]) > MAX_CHARS:
            continue
        chosen.append(i)
        size += len(paragraphs[i])
    return {"title": page["title"],
            "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_")),
            "passages": [paragraphs[i] for i in sorted(chosen)]}
