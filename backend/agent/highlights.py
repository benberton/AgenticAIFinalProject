"""The objects the guide and adventure talk about.

    RECORDS      twenty featured objects with hand-written facts, clues and puzzles
                 (rag/data/highlights.json). The adventure uses only these.
    catalogue()  every object on display (189): the featured ones, plus the rest from the
                 museum database (rag/museum.py), with the facts its catalogue data gives.
                 The guide, search and photo look-up use these.
"""

import json
import re
import threading
from pathlib import Path

import exhibition
import museum

with (Path(__file__).resolve().parents[1] / "rag" / "data" / "highlights.json").open(encoding="utf-8") as f:
    RECORDS = json.load(f)

AGES = {"child", "teen", "adult"}
STOP_WORDS = set("about are can come did does for from have how into look made more object only please seen show tell than that the their them there these this want was were what when where which who why with would you your".split())
FACT_LABELS = {
    "catalogue": "Object record", "look": "Look closely", "context": "Why it matters", "detail": "A closer look",
}


def age_group(age):
    return age if isinstance(age, str) and age in AGES else "adult"


def plan():
    """Keep the same map and routing, with only the curated objects in its cases."""
    rooms = [
        room | {"cases": [case | {"objects": [i for i in case["objects"] if i in RECORDS]}
                          for case in room["cases"]]}
        for room in exhibition.PLAN["rooms"]
    ]
    return exhibition.PLAN | {"rooms": rooms,
                              "placement": {i: exhibition.PLACEMENT[i] for i in RECORDS}}


def fact(inventory, field):
    record = RECORDS[inventory]
    source = f"Museum Rietberg · {inventory}"
    url = record["url"]
    if field == "catalogue":
        text = f"{record['place']}. {record['date']}. Material: {record['material']}."
        if record["maker"] != "unknown maker":
            text += f" Maker: {record['maker']}."
        specific = {"text": text}
    else:
        specific = record["facts"][field]
    return {"kind": "fact", "source": source, "url": url, "label": FACT_LABELS[field]} | specific


def object_data(inventory):
    record = RECORDS[inventory]
    obj = {key: record[key] for key in ("name", "place", "date", "kind", "culture", "image_url", "aliases")}
    facts = [fact(inventory, field) for field in FACT_LABELS]
    return obj | {"id": inventory, "inventory": inventory, "shows": [], "url": record["url"],
                  "facts": [entry["text"] for entry in facts], "fact_details": facts,
                  "source": facts[0]["source"]}


def words(text):
    return {word.removesuffix("s") for word in re.findall(r"[^\W_]+", text.casefold())
            if len(word) >= 3 and word not in STOP_WORDS}


def relevance(inventory, topic):
    record = RECORDS[inventory]
    terms = words(topic)
    names = words(" ".join([record["name"], *record["aliases"]]))
    tags = words(" ".join(record["tags"]))
    context = words(" ".join([record["place"], record["culture"], record["material"],
                             *(f["text"] for f in record["facts"].values())]))
    return 6 * len(terms & names) + 4 * len(terms & tags) + len(terms & (context - names - tags))


def exact_match(query, inventory):
    record = RECORDS[inventory]
    return query.strip().casefold() in {
        value.casefold() for value in (inventory, record["name"], *record["aliases"])
    }


def named_object(query):
    text = query.casefold().strip()
    for inventory, record in RECORDS.items():
        names = (inventory, record["name"], *record["aliases"])
        if any(re.search(rf"(?<!\w){re.escape(name.casefold())}(?!\w)", text) for name in names):
            return inventory
    return None


def search(topic, limit=6, *, only=None, require_match=False):
    inventories = RECORDS if only is None else [i for i in only if i in RECORDS]
    ranked = sorted(inventories, key=lambda i: (exact_match(topic, i), relevance(i, topic)), reverse=True)
    if require_match:
        ranked = [i for i in ranked if exact_match(topic, i) or relevance(i, topic)]
    return [object_data(i) for i in ranked[:limit]]


# ---------------------------------------------------------------- every object on display

_catalogue = None
_lock = threading.Lock()


def catalogue():
    """inventory -> object, for every object on display. Featured objects keep their own facts.
    Read from the database once; without it, only the featured objects."""
    global _catalogue
    with _lock:
        if _catalogue is None:
            try:
                rows = museum.get_objects(exhibition.objects())
            except Exception as e:
                print(f"museum database unavailable, the guide uses the featured objects only: {e!r}", flush=True)
                return {i: object_data(i) for i in RECORDS}
            _catalogue = {o["id"]: from_database(o) for o in rows if o["id"] not in RECORDS}
            _catalogue |= {i: object_data(i) for i in RECORDS}
        return _catalogue


def from_database(o):
    """A database object in the shape of a featured one, its catalogue facts as one record."""
    inv = o["id"]
    url = f"https://rietberg.ch/sammlungen/{inv.lower().replace('.', '-').replace(' ', '-')}"
    details = [{"kind": "fact", "source": f"Museum Rietberg · {inv}", "url": url, "label": FACT_LABELS["catalogue"],
                "text": text} for text in o["facts"]]
    return o | {"url": url, "fact_details": details}


def known(inventory):
    return inventory in catalogue()


def get(inventory):
    return catalogue()[inventory]


def featured(inventory):
    return inventory in RECORDS


def score(o, topic):
    """How well an object fits a topic, by the words they share."""
    if o["id"] in RECORDS:
        return relevance(o["id"], topic)
    terms = words(topic)
    names = words(" ".join([o["name"], *o.get("aliases", [])]))
    tags = words(" ".join([o.get("kind", ""), *o.get("shows", [])]))
    context = words(" ".join([o.get("place", ""), o.get("culture", ""), o.get("date", ""), *o["facts"]]))
    return 6 * len(terms & names) + 4 * len(terms & tags) + len(terms & (context - names - tags))


def is_named(query, o):
    return query.strip().casefold() in {v.casefold() for v in (o["id"], o["name"], *o.get("aliases", []))}


def named_on_display(text):
    """The object a visitor's sentence names, e.g. "tell me about the jade turtle pendant".
    One-word titles ("Horse") only count when they are the whole query."""
    found = named_object(text)
    if found:
        return found
    low = text.casefold().strip()
    for inv, o in catalogue().items():
        names = [n for n in (o["name"], *o.get("aliases", [])) if " " in n.strip() or n.strip().casefold() == low]
        if any(re.search(rf"(?<!\w){re.escape(n.casefold())}(?!\w)", low) for n in names):
            return inv
    return None


def find_objects(topic, limit=6, *, require_match=False, exclude=()):
    """Objects on display for a topic: the ones that share its words first (featured ones first
    among equals), then, unless require_match, the closest by meaning from the database."""
    objects = [o for i, o in catalogue().items() if i not in exclude]
    ranked = sorted(objects, key=lambda o: (is_named(topic, o), score(o, topic), featured(o["id"])), reverse=True)
    hits = [o for o in ranked if is_named(topic, o) or score(o, topic)]
    if require_match or len(hits) >= limit or not topic.strip():
        return (hits if require_match else ranked)[:limit]
    try:
        rows = museum.query_rows(topic, k=limit * 2, only=[o["id"] for o in objects])
    except Exception as e:
        print(f"meaning search failed: {e!r}", flush=True)
        rows = []
    ids = {o["id"] for o in hits}
    close = [get(r[1]) for r in rows if r[1] not in ids and known(r[1])]
    return (hits + close)[:limit]


def clue(inventory):
    """Why to go and see it, for a suggestion card when the model doesn't write one."""
    if inventory in RECORDS:
        return RECORDS[inventory]["clue"]
    o = get(inventory)
    kind = o.get("kind") or "object"
    where = o.get("culture") or o.get("place")
    shows = f", showing {o['shows'][0]}" if o.get("shows") else ""
    a = "An" if kind[0] in "aeiou" else "A"
    return f"{a} {kind} from {where}{shows}." if where else f"{a} {kind}{shows}."


def material(o):
    if o["id"] in RECORDS:
        return RECORDS[o["id"]]["material"]
    return next((f.split(":", 1)[1].strip().rstrip(".") for f in o["facts"]
                 if f.startswith("Material and technique:")), "")
