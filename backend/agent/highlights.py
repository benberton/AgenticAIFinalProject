"""The small, sourced collection used by the guide and adventure."""

import json
import re
from pathlib import Path

import exhibition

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


def fact_for_visitor(inventory, field, age, interests):
    """Keep the source and use the catalogue’s age or interest wording when available."""
    guide = RECORDS[inventory]["guide"]
    if field == "origin":
        return fact(inventory, "catalogue") | {"text": guide["origin"], "label": "Where it’s from"}

    source_fact = fact(inventory, field)
    versions = guide.get(field, {})
    variants = versions.get("alternatives", [])
    if variants:
        def relevance(variant):
            return len(interests & words(" ".join(variant["topics"])))

        best = max(variants, key=relevance)
        if relevance(best):
            versions = best
    return source_fact | {"text": versions.get(age, source_fact["text"])}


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
