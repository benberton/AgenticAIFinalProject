"""The objects on display, as the guide knows them: all from the museum database.

Each object is its catalogue record (rag/museum.py turns it into English facts) plus its guide
text (rag/guide_text.py, written by tools/build_facts.py):

    facts         look / context / detail: what to notice, why it matters, a closer look
    tags          interest words, for matching the visitor's interests
    aliases       other names a visitor might use
    visual_hint   how to recognise it in the room (the "where to go next" clue)
    guide_status  curated: written by a person | synthetic: written by a model, not checked
    priority      the must-see objects, 1 first; suggested first when nothing else decides

Read from the database once, the first time the guide needs it.
"""

import functools
import re
import threading

import psycopg

import exhibition
import guide_text
import museum

FIELDS = tuple(guide_text.LABELS)                   # look, context, detail
LABELS = guide_text.LABELS | {"catalogue": "Object record"}
STOP_WORDS = set("about are can come did does for from have how into look made more object only please seen show "
                 "tell than that the their them there these this want was were what when where which who why with "
                 "would you your".split())

_objects = None
_lock = threading.Lock()


# ---------------------------------------------------------------- loading

def objects():
    """inventory -> object, for every object on display."""
    global _objects
    with _lock:
        if _objects is None:
            loaded = load()
            if not loaded:
                raise RuntimeError("No objects in the museum database: run `docker compose run --rm ingest` "
                                   "and tools/build_facts.py first.")
            _objects = loaded
        return _objects


def load():
    with psycopg.connect(museum.DB_URL) as conn:
        rows = conn.execute(
            f"SELECT {museum.COLUMNS}, NULL, facts, tags, aliases, visual_hint, guide_status, priority, profile "
            "FROM objects WHERE inventory = ANY(%s)", (exhibition.objects(),)).fetchall()
    return {o["id"]: o for o in (record(r[:11], *r[11:]) for r in rows)}


def record(row, facts, tags, aliases, hint, status, priority, profile=None):
    o = museum.english(row)
    inv = o["id"]
    url = museum.page_url(inv)
    source = f"Museum Rietberg · {inv}"         # curated and synthetic text alike: guide_status keeps them apart

    def entry(field, text, given=None):
        given = given or {}
        return {"kind": "fact", "label": LABELS[field], "text": text,
                "source": given.get("source") or source,
                "url": given.get("url") or url}

    guide = {f: entry(f, facts[f]["text"], facts[f]) for f in FIELDS if (facts or {}).get(f, {}).get("text")}
    catalogue = [entry("catalogue", text) for text in o["facts"]]
    details = list(guide.values()) + catalogue          # numbered facts: guide text first, then the record
    return o | {
        "url": url, "guide": guide, "catalogue": catalogue,
        "facts": [d["text"] for d in details], "fact_details": details,
        "aliases": list(dict.fromkeys(o["aliases"] + list(aliases or []))),
        "tags": list(tags or []), "hint": hint or "", "status": status, "priority": priority,
        # What it shows, its uses and everyday themes (tools/build_profiles.py): for search only.
        "profile": profile or {},
    }


# ---------------------------------------------------------------- looking up

def known(inventory):
    return inventory in objects()


def get(inventory):
    return objects()[inventory]


def fact(o, field):
    """The guide text for one question, e.g. "context"; the catalogue record for "catalogue"."""
    if field in o["guide"]:
        return [o["guide"][field]]
    return o["catalogue"]


def clue(o):
    """How to recognise it, for a suggestion card when the model doesn't write a reason."""
    if o["hint"]:
        return o["hint"]
    kind, where = o.get("kind") or "object", o.get("culture") or o.get("place")
    a = "An" if kind[0] in "aeiou" else "A"
    return f"{a} {kind} from {where}." if where else f"{a} {kind}."


def material(o):
    return next((f.split(":", 1)[1].strip().rstrip(".") for f in o["facts"]
                 if f.startswith("Material and technique:")), "")


def rank(o):
    """Must-see objects first, in the museum's order; then the rest."""
    return (o["priority"] is None, o["priority"] or 0)


DYNASTIES = {"shang": -1600, "zhou": -1046, "han": -206, "wei": 386, "qi": 550, "sui": 581, "tang": 618,
             "song": 960, "yuan": 1271, "ming": 1368, "qing": 1644, "heian": 794, "kamakura": 1185,
             "muromachi": 1336, "momoyama": 1573, "edo": 1603, "meiji": 1868}


def year(o):
    """About when it was made, as a year (BC negative), from the record's date; None if unknown.
    Rough: "5th millennium BC" -> -5000, "12th/11th century BC" -> -1200, "early 6th century" -> 500."""
    date = (o.get("date") or "").casefold()
    found = []
    for n, unit, bc in re.findall(r"(\d+)(?:st|nd|rd|th)\s+(millennium|century)(\s+bc)?", date):
        span = 1000 if unit == "millennium" else 100
        found.append(-int(n) * span if bc else (int(n) - 1) * span)
    found += [int(y) for y in re.findall(r"(?<![\d.])(\d{3,4})(?![\d.])", date)]
    if not found:
        found = [y for name, y in DYNASTIES.items() if re.search(rf"\b{name}\b", date)]
    return min(found) if found else None


# ---------------------------------------------------------------- searching

def words(text):
    return {word.removesuffix("s") for word in re.findall(r"[^\W_]+", text.casefold())
            if len(word) >= 3 and word not in STOP_WORDS}


def score(o, topic):
    """How well an object fits a topic, by the words they share: names count most, then tags."""
    terms = words(topic)
    names = words(" ".join([o["name"], *o["aliases"]]))
    profile = o.get("profile") or {}
    tags = words(" ".join([*o["tags"], o.get("kind", ""), *o.get("shows", []),
                           *profile.get("shows", []), *profile.get("uses", []), *profile.get("themes", [])]))
    context = words(" ".join([o.get("place", ""), o.get("culture", ""), o.get("date", ""), o["hint"], *o["facts"]]))
    return 6 * len(terms & names) + 4 * len(terms & tags) + len(terms & (context - names - tags))


@functools.lru_cache(maxsize=512)
def closeness(topic, *, timeout=120):
    """inventory -> how close an object is in meaning to a topic (cosine similarity, about 0.3-0.6),
    from the embeddings in the database. Objects far from it are left out."""
    if not topic.strip():
        return {}
    try:
        rows = museum.query_rows(topic, k=len(objects()), only=list(objects()), timeout=timeout)
    except Exception as e:
        print(f"meaning search failed: {e!r}", flush=True)
        return {}
    return {r[1]: r[10] for r in rows}


def profile_closeness(topic, *, timeout=120):
    """inventory -> how close an object's story profile (what it shows, its uses and themes) is
    in meaning to a topic. Sharper than closeness() for everyday interests; {} without profiles."""
    if not topic.strip():
        return {}
    try:
        vector = str(museum.embed(topic, timeout=timeout))
        with psycopg.connect(museum.DB_URL) as conn:
            rows = conn.execute("SELECT inventory, 1 - (profile_embedding <=> %s::vector) FROM objects "
                                "WHERE profile_embedding IS NOT NULL AND inventory = ANY(%s)",
                                (vector, list(objects()))).fetchall()
    except Exception as e:
        print(f"profile search failed: {e!r}", flush=True)
        return {}
    return dict(rows)


def fit(o, topic):
    """How well an object fits a visitor's interest: closeness in meaning, plus the words it shares
    with the topic (an object called a mask beats one that only mentions masks)."""
    return 20 * closeness(topic).get(o["id"], 0) + score(o, topic)


def is_named(query, o):
    return query.strip().casefold() in {v.casefold() for v in (o["id"], o["name"], *o["aliases"])}


def named_in(text):
    """The object a visitor's sentence names, e.g. "tell me about the jade turtle pendant".
    One-word names ("Horse", "Rojo") only count when they are the whole query."""
    low = text.casefold().strip()
    for inv, o in sorted(objects().items(), key=lambda item: rank(item[1])):
        names = [n for n in (inv, o["name"], *o["aliases"]) if " " in n.strip() or n.strip().casefold() == low]
        if any(re.search(rf"(?<!\w){re.escape(n.casefold())}(?!\w)", low) for n in names):
            return inv
    return None


def find(topic, limit=6, *, require_match=False, exclude=()):
    """Objects for a topic: those that share its words first (must-see first among equals), then,
    unless require_match, the closest by meaning (embedding search in the database)."""
    pool = [o for i, o in objects().items() if i not in exclude]
    ranked = sorted(pool, key=lambda o: (not is_named(topic, o), -score(o, topic), rank(o)))
    hits = [o for o in ranked if is_named(topic, o) or score(o, topic)]
    if require_match or len(hits) >= limit or not topic.strip():
        return (hits if require_match else ranked)[:limit]
    try:
        rows = museum.query_rows(topic, k=limit * 2, only=[o["id"] for o in pool])
    except Exception as e:
        print(f"meaning search failed: {e!r}", flush=True)
        rows = []
    ids = {o["id"] for o in hits}
    return (hits + [get(r[1]) for r in rows if r[1] not in ids and known(r[1])])[:limit]
