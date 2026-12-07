"""Load Museum Rietberg open data into the pgvector database.

Each museum object becomes one row: a readable text (`content`) that is
embedded with bge-m3 through Ollama, plus structured columns for filtering.
Safe to re-run: rows are upserted, and only changed texts are re-embedded.
"""

import csv
import json
import os
import re
import sys
import time
import urllib.request

import psycopg

import guide_text

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
DB_URL = os.environ.get("DATABASE_URL", "postgresql://storyagent:storyagent@localhost:5433/museum")
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("EMBED_MODEL", "bge-m3")
MAX_CHARS = 3000
BATCH = 16


# ---------- helpers ----------

def clean(value):
    """Collapse whitespace and drop the 'null' placeholders the exports use."""
    if value is None:
        return ""
    text = str(value)
    parts = [p.strip() for p in re.split(r"[;\n]", text)]
    parts = [p for p in parts if p and p.lower() != "null"]
    return re.sub(r"\s+", " ", "; ".join(parts)).strip()


def field(pattern, text):
    """Pull every value of `Key: value` out of the flattened Kamerun columns."""
    return [m.strip() for m in re.findall(pattern, text or "") if m.strip() and m.strip().lower() != "null"]


def build_content(o):
    lines = [o["title"]]
    for label, key in [
        ("Objekttyp", "object_type"),
        ("Herkunft", "culture"),
        ("Datierung", "date_label"),
        ("Material/Technik", "material"),
        ("Urheber*in", "artist"),
        ("Schlagworte", "keywords"),
        ("Beschreibung", "description"),
        ("Inschriften", "inscriptions"),
        ("Provenienz", "provenance"),
        ("Sammlung", "collection_label"),
    ]:
        value = o.get(key)
        if value:
            lines.append(f"{label}: {value}")
    return "\n".join(lines)[:MAX_CHARS]


def row(collection, inventory, **o):
    o["collection"] = collection
    o["inventory"] = inventory
    o["id"] = f"{collection}:{inventory}"
    o["content"] = build_content(o)
    return o


# ---------- one reader per dataset ----------

def read_patolu():
    with open(os.path.join(DATA, "mrz_patolu.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            inv = r["inventar_nummer"].strip()
            license_ = "CC BY-SA 4.0" if "by-sa/4.0" in (r.get("credits") or "") else None
            yield row(
                "patolu", inv,
                title=clean(r["bezeichnung"]),
                object_type="Textil (Patolu, Doppel-Ikat)",
                culture=clean(r["geo"]),
                date_label=clean(r["datum"]),
                material=clean(r["material_technik"]),
                artist=clean(r["urheber"]),
                description=clean(r["kurzbeschreibung"]),
                provenance=clean(r["provenienz"])[:600],
                collection_label=clean(r["sammlung"]),
                license=license_,
                metadata={
                    "dimensions": clean(r["masse"]),
                    "creditline": clean(r["creditline"]),
                    "literature": clean(r["literatur"]),
                    "photo_credit": clean(r["bildnachweis"]),
                    "image_file": clean(r["dateiname"]),
                },
            )


def read_drenowatz():
    with open(os.path.join(DATA, "drenowatz.json"), encoding="utf-8") as f:
        records = json.load(f)
    for r in records:
        inv = r["Inventarnummer"].replace("CH-001319-0.Obj.", "").replace("_", " ")
        titles = r.get("Titel_Bezeichnungen") or []
        de = [t["Titel"] for t in titles if t.get("Titel_Typ") == "Titel/Untertitel DE"]
        en = [t["Titel"] for t in titles if t.get("Titel_Typ") == "Titel/Untertitel EN"]
        original = [t["Titel"] for t in titles if t.get("Titel_Typ", "").startswith("Originalbegriff")]
        title = clean(de[0] if de else (en[0] if en else inv))
        artists = [a["UrheberIn_Label"] for a in r.get("Urheber*innen") or []
                   if a.get("UrheberIn_von") != "Provenienzmerkmal"]
        seals = [a["UrheberIn_Label"] for a in r.get("Urheber*innen") or []
                 if a.get("UrheberIn_von") == "Provenienzmerkmal"]
        dates = [d.get("Date_Label") for d in r.get("Datierung") or [] if d.get("Date_Label")]
        inscriptions = [clean(i.get("Inschrift_Eintrag")) for i in r.get("Inschriften") or []]
        provenance = [
            f'{p.get("Provenienz_Pers_Label", "")} ({p.get("ProvenienzDetails_Rolle", "")})'.strip()
            for p in r.get("Provenienz_Details") or [] if p.get("Provenienz_Pers_Label")
        ]
        yield row(
            "drenowatz", inv,
            title=title,
            object_type=clean(r.get("Objekttyp")),
            culture=clean(r.get("Herstellungsort")),
            date_label="; ".join(dates),
            material=clean(r.get("Material_Technik")),
            artist=", ".join(artists),
            description="; ".join(
                ([f"Englischer Titel: {clean(en[0])}"] if en else [])
                + ([f"Originaltitel: {clean(original[0])}"] if original else [])
            ),
            inscriptions=" / ".join(i for i in inscriptions if i)[:1200],
            provenance="; ".join(provenance)[:600],
            collection_label="Sammlung Charles A. Drenowatz",
            metadata={
                "title_en": clean(en[0]) if en else None,
                "title_original": clean(original[0]) if original else None,
                "collector_seals": seals,
                "dimensions": r.get("Masse"),
                "literature": r.get("Literatur"),
            },
        )


def read_himmelheber():
    """The Himmelheber objects, in English. The German catalogue text is translated
    once by tools/translate_himmelheber.py into data/himmelheber_en.json."""
    path = os.path.join(DATA, "himmelheber_en.json")
    en = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}

    def english(section, german):
        german = clean(german)
        return en.get(section, {}).get(german, german)

    with open(os.path.join(DATA, "mrz_himmelheber_objekte.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            inv = r["Inv_Nr"].strip()
            keywords = [k.strip() for k in r["Schlagworte"].split(",") if k.strip()]
            journey = next((k for k in keywords if "journey" in k), None)
            o = {
                "title": en.get("title", {}).get(inv) or clean(r["Titel"]),
                "culture": english("culture", r["Stil_Kultur_NEU"] or r["Kultur_ALT"]),
                "place": english("place", r["Geografische_Referenz_ALT"]),
                "date_label": english("date", r["Datierung"]),
                "maker": english("maker", r["UrheberIn"]),
                "credit": english("credit", r["Creditline"]),
                "keywords": [k for k in keywords if k != journey],
                "journey": journey,
            }
            content = "\n".join(line for line in [
                o["title"],
                f"Culture: {o['culture']}" if o["culture"] else "",
                f"Place: {o['place']}" if o["place"] else "",
                f"Date: {o['date_label']}" if o["date_label"] else "",
                f"Maker: {o['maker']}" if o["maker"] else "",
                f"Keywords: {', '.join(o['keywords'])}" if o["keywords"] else "",
                f"Hans Himmelheber's {journey}" if journey else "",
                "Collection: Hans Himmelheber archive, Museum Rietberg",
            ] if line)
            yield {
                "collection": "himmelheber", "inventory": inv, "id": f"himmelheber:{inv}",
                "title": o["title"],
                "culture": ", ".join(x for x in [o["culture"], o["place"]] if x),
                "date_label": o["date_label"],
                "image_url": clean(r["Link_to_Foto"]) or None,
                "content": content,
                "metadata": o | {"title_de": clean(r["Titel"]),
                                 "linked_objects": clean(r["Linked_Objects"])},
            }


def read_kamerun():
    with open(os.path.join(DATA, "kamerun_objekte.csv"), encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            inv = r["Inventarnummer"].strip()
            titles = field(r"Titel:\s*(.*?)\s*Titel_Typ:", r["Titel_Bezeichnungen"])
            places = field(r"Herstellungsort:\s*([^\n]*)", r["Geographischer_Bezug"])
            provenance = field(r"Provenienz_Output:\s*(.*?)\s*Provenienz_ID:", r["Provenienz_Details"])
            inscriptions = field(r"Inschrift_Eintrag:\s*(.*?)\s*Inschrift_Typ:", r["Inschriften"])
            yield row(
                "kamerun", inv,
                title=titles[0] if titles else clean(r["Objekttyp"]),
                object_type=clean(r["Objekttyp"]),
                culture="; ".join(places) or "Kamerun",
                date_label=clean(r["Date_Label"]),
                material=clean(r["Material_Technik"]),
                artist=clean(r["UrheberIn_Label"]),
                inscriptions=" / ".join(inscriptions)[:800],
                provenance=" → ".join(provenance)[:1200],
                collection_label="Objekte aus Kamerun",
                url=clean(r["URL_SammlungenOnline"]) or None,
                metadata={
                    # Part of Rietberg's provenance research on colonial-era
                    # acquisitions. The story agent should not turn these into
                    # treasure-hunt props without care.
                    "sensitive_provenance": True,
                    "wikidata": clean(r["Wikidata-ID"]),
                    "literature": clean(r["Literatur"]),
                },
            )


def read_rooms():
    """Objects for the rooms the open data does not cover (China, Japan, Cameroon), collected
    from Museum Rietberg's online collection by tools/fetch_rooms.py, with English text."""
    path = os.path.join(DATA, "rooms_objects.json")
    if not os.path.exists(path):
        return
    for room, objects in json.load(open(path, encoding="utf-8")).items():
        for o in objects:
            en = o.get("en") or {}
            inv = o.get("inventory") or o["slug"]
            place = en.get("place", o.get("place", "")).replace(", Asia", "").replace(", Africa", "")
            o_en = {"title": en.get("title") or o["title"], "place": place,
                    "culture": en.get("culture", ""), "date_label": en.get("date", o.get("date", "")),
                    "maker": en.get("maker", ""), "material": en.get("material", ""),
                    "type": en.get("type", ""), "credit": en.get("credit", "")}
            content = "\n".join(line for line in [
                o_en["title"],
                f"Type: {o_en['type']}" if o_en["type"] else "",
                f"Place: {place}" if place else "",
                f"Culture: {o_en['culture']}" if o_en["culture"] else "",
                f"Date: {o_en['date_label']}" if o_en["date_label"] else "",
                f"Maker: {o_en['maker']}" if o_en["maker"] else "",
                f"Material: {o_en['material']}" if o_en["material"] else "",
                "Collection: Museum Rietberg",
            ] if line)
            yield {
                "collection": "rietberg", "inventory": inv, "id": f"rietberg:{inv}",
                "title": o_en["title"], "culture": ", ".join(x for x in [o_en["culture"], place] if x),
                "date_label": o_en["date_label"], "material": o_en["material"],
                "url": o["url"], "image_url": o["image_url"], "content": content,
                "metadata": o_en | {"source": "online collection", "room": int(room),
                                    "title_de": o["title"], "sensitive_provenance": int(room) == 16},
            }


# ---------- embedding + storage ----------

def ollama(path, payload, timeout=600):
    req = urllib.request.Request(
        f"{OLLAMA}{path}", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def ensure_model():
    for attempt in range(30):
        try:
            tags = json.load(urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=5))
            break
        except OSError:
            time.sleep(2)
    else:
        sys.exit(f"Ollama is not reachable at {OLLAMA}")
    if not any(m["name"].split(":")[0] == MODEL for m in tags.get("models", [])):
        print(f"Downloading embedding model {MODEL} (one time)…")
        ollama("/api/pull", {"model": MODEL, "stream": False}, timeout=3600)


def embed(texts):
    return ollama("/api/embed", {"model": MODEL, "input": texts})["embeddings"]


def main():
    # The Africa rooms use the Himmelheber collection (varied objects, each with a photo);
    # the other rooms use objects collected from the online collection (tools/fetch_rooms.py).
    # The other readers stay here so other collections can be switched on later.
    objects = [o for o in list(read_himmelheber()) + list(read_rooms()) if o.get("image_url")]
    # Only the objects on the exhibition floor: a visitor can only see those. Objects that
    # are no longer on the floor are removed below. `--all` loads the whole catalogue.
    if "--all" not in sys.argv:
        with open(os.path.join(DATA, "exhibition.json"), encoding="utf-8") as f:
            on_floor = set(json.load(f)["placement"])
        objects = [o for o in objects if o["inventory"] in on_floor]
    counts = {}
    for o in objects:
        counts[o["collection"]] = counts.get(o["collection"], 0) + 1
    print("Read", len(objects), "objects:", counts)

    ensure_model()
    with psycopg.connect(DB_URL) as conn:
        guide_text.ensure_columns(conn)
        # Keep the guide text (tools/build_facts.py) in each object's searchable content.
        guides = {r[0]: r[1:] for r in conn.execute(
            "SELECT id, facts, tags, aliases, visual_hint FROM objects WHERE facts IS NOT NULL")}
        for o in objects:
            if o["id"] in guides:
                o["content"] = guide_text.combine(o["content"], *guides[o["id"]])
        removed = conn.execute(
            "DELETE FROM objects WHERE NOT (id = ANY(%s))", ([o["id"] for o in objects],)).rowcount
        if removed:
            print(f"Removed {removed} objects that are no longer included")
        existing = dict(conn.execute(
            "SELECT id, content FROM objects WHERE embedding IS NOT NULL").fetchall())
        todo = [o for o in objects if existing.get(o["id"]) != o["content"]]
        print(f"{len(objects) - len(todo)} unchanged, {len(todo)} to embed")

        started = time.time()
        for i in range(0, len(todo), BATCH):
            batch = todo[i:i + BATCH]
            vectors = embed([o["content"] for o in batch])
            with conn.cursor() as cur:
                for o, v in zip(batch, vectors):
                    cur.execute(
                        """
                        INSERT INTO objects (id, collection, inventory, title, object_type, culture,
                            date_label, material, url, image_url, license, content, metadata, embedding)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)
                        ON CONFLICT (id) DO UPDATE SET
                            collection=EXCLUDED.collection, inventory=EXCLUDED.inventory,
                            title=EXCLUDED.title, object_type=EXCLUDED.object_type,
                            culture=EXCLUDED.culture, date_label=EXCLUDED.date_label,
                            material=EXCLUDED.material, url=EXCLUDED.url,
                            image_url=EXCLUDED.image_url, license=EXCLUDED.license,
                            content=EXCLUDED.content, metadata=EXCLUDED.metadata,
                            embedding=EXCLUDED.embedding
                        """,
                        (o["id"], o["collection"], o["inventory"], o["title"] or o["inventory"],
                         o.get("object_type"), o.get("culture"), o.get("date_label"),
                         o.get("material"), o.get("url"), o.get("image_url"), o.get("license"),
                         o["content"], json.dumps(o.get("metadata", {}), ensure_ascii=False),
                         str(v)),
                    )
            conn.commit()
            done = i + len(batch)
            rate = done / (time.time() - started)
            print(f"  {done}/{len(todo)}  ({rate:.1f}/s, ~{(len(todo) - done) / rate:.0f}s left)")

        total = conn.execute("SELECT collection, count(*) FROM objects GROUP BY 1 ORDER BY 1").fetchall()
        print("In database:", dict(total))


if __name__ == "__main__":
    main()
