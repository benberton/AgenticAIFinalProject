"""Translate the German text of the Himmelheber objects into English, once,
with the LLM: titles, dates, places, cultures, makers and credit lines.

The result is saved to rag/data/himmelheber_en.json, which rag/ingest.py reads:

    {"title":    {"<inventory>": "<English title>", ...},
     "date":     {"<German date>": "<English date>", ...},
     "place":    {...}, "culture": {...}, "maker": {...}, "credit": {...}}

Titles are translated per object; the other fields have few distinct values, so
each distinct value is translated once. Already translated text is kept, so it
is safe to re-run (e.g. to fill gaps).

    docker compose exec server python ../tools/translate_himmelheber.py
"""

import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "agent")]

import llm

DATA = os.path.join(HERE, "..", "rag", "data")
OUT = os.path.join(DATA, "himmelheber_en.json")
OLD_TITLES = os.path.join(DATA, "himmelheber_titles_en.json")   # from an earlier version of this script
BATCH = 60

PROMPT = """Translate these German museum catalogue entries into plain English ({what}).
Keep names of people, peoples, places and local object names exactly as written
(e.g. "wakemia", "bateba", "Sabou bi Boti", "Dan", "Baule"). Use English country names
(e.g. "Côte d'Ivoire", "Democratic Republic of the Congo"). Keep "?" marks of uncertainty.
For dates: "1. Hälfte 20. Jh." is "first half of the 20th century", "vor" is "before", "um" is "around".
Translate faithfully; do not add or interpret anything.
Reply as JSON mapping each key to its English text: {{"<key>": "<English>", ...}}

"""

# CSV column -> (section in the output, what the prompt calls it)
FIELDS = {
    "Datierung": ("date", "dates"),
    "Geografische_Referenz_ALT": ("place", "places"),
    "Stil_Kultur_NEU": ("culture", "cultures or styles"),
    "Kultur_ALT": ("culture", "cultures or styles"),
    "UrheberIn": ("maker", "makers; 'Urheber*in unbekannt' is 'unknown maker'"),
    "Creditline": ("credit", "credit lines, e.g. 'Geschenk' is 'Gift of'"),
}


def translate(section, items, what):
    """Translate {key: German} into out[section], in batches."""
    todo = {k: v for k, v in items.items() if k not in out[section] and v.strip() and v.strip() != "null"}
    print(f"{section}: {len(items) - len(todo)} done, {len(todo)} to translate")
    keys = list(todo)
    for i in range(0, len(keys), BATCH):
        batch = {k: todo[k] for k in keys[i:i + BATCH]}
        reply = llm.chat([{"role": "user", "content": PROMPT.format(what=what) + json.dumps(batch, ensure_ascii=False)}],
                         json_mode=True)
        result = llm.parse_json(reply.get("content")) or {}
        out[section].update({k: str(v).strip() for k, v in result.items() if k in batch and str(v).strip()})
        json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1, sort_keys=True)
        print(f"  {min(i + BATCH, len(keys))}/{len(keys)}")


with open(os.path.join(DATA, "mrz_himmelheber_objekte.csv"), encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))

out = json.load(open(OUT)) if os.path.exists(OUT) else {}
for section in ["title", "date", "place", "culture", "maker", "credit"]:
    out.setdefault(section, {})
if os.path.exists(OLD_TITLES):
    out["title"] = json.load(open(OLD_TITLES)) | out["title"]

translate("title", {r["Inv_Nr"].strip(): r["Titel"].strip() for r in rows}, "object titles")
for column, (section, what) in FIELDS.items():
    values = {r[column].strip(): r[column].strip() for r in rows}
    translate(section, values, what)

json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1, sort_keys=True)
print("done:", {section: len(values) for section, values in out.items()})
