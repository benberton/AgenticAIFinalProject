"""Collect objects for the rooms the open data does not cover, from Museum Rietberg's
online collection (rietberg.ch/sammlungen), and translate their catalogue text to English.

The open data only has the Africa rooms (Himmelheber archive). For every other room this
script searches the online collection for objects that fit the room's text (e.g. Japanese
masks for the Nō room), reads each object's page (photo, maker, place, date, type,
material, credit line) and keeps up to WANT per room. Room 8 (Chinese ink painting) uses the
Drenowatz open data and Room 16 (Cameroon) the Cameroon open data; their pages are read for
the photo.

Writes rag/data/rooms_objects.json, which rag/ingest.py loads. Pages already read are kept in
rag/data/rooms_pages.json, so re-runs only fetch what is new. robots.txt asks for 3 s
between requests.

    docker compose exec server python ../tools/fetch_rooms.py
"""

import csv
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "agent")]

DATA = os.path.join(HERE, "..", "rag", "data")
PAGES = os.path.join(DATA, "rooms_pages.json")
OUT = os.path.join(DATA, "rooms_objects.json")
BASE = "https://rietberg.ch/sammlungen"
DELAY = 3.0
WANT = 14            # candidates per room; the exhibition shows at most 10

CHINA, JAPAN = 647617, 647735
VESSEL, FIGURE, PAINTING, PRINT, MASK = 647683, 647604, 647701, 650863, 648520

UNSUITABLE = re.compile(r"erot|shunga|liebes|nackt|geschlecht|phall", re.I)


def has(field, pattern):
    return lambda o: re.search(pattern, o.get(field, ""), re.I) is not None


def both(*tests):
    return lambda o: all(t(o) for t in tests)


BC = has("date", r"v\. ?Chr")


def q(text, *filters, pages=3, **extra):
    """One search: free text plus filters (country, object type, years)."""
    return (filters, pages, {"search": text, **extra} if text else extra)


# room: (searches, test for an object page)
ROOMS = {
    1: ([q("Yangshao", CHINA), q("Majiayao", CHINA), q("Longshan", CHINA), q("Dawenkou", CHINA),
         q("Neolithikum", CHINA, VESSEL)], BC),
    2: ([q("Shang-Dynastie", CHINA), q("Zhou-Dynastie", CHINA, VESSEL)], BC),
    3: ([q("Han-Dynastie", CHINA, FIGURE), q("Han-Dynastie", CHINA, VESSEL)], has("date", r"\bHan\b|Han-")),
    4: ([q("Bodhisattva", CHINA, objectDatingYearFrom=386, objectDatingYearTo=960),
         q("Stele", CHINA, objectDatingYearFrom=386, objectDatingYearTo=960),
         q("Buddha", CHINA, objectDatingYearFrom=386, objectDatingYearTo=960)],
        both(has("place", r"China"), has("title", r"Buddha|Bodhisattva|Stele|Guanyin|Mönch|Wächter|Maitreya"))),
    5: ([q("Tang-Dynastie", CHINA, FIGURE), q("Tang-Dynastie", CHINA, VESSEL)], has("date", r"Tang")),
    6: ([q("Song-Dynastie", CHINA, VESSEL)], has("date", r"Song")),
    7: ([q("Cloisonné", CHINA)], both(has("material", r"Email|Cloisonn"), has("place", r"China"))),
    9: ([q("", JAPAN, PAINTING, pages=2)], lambda o: True),
    10: ([q("Hokusai", JAPAN, PRINT, pages=1), q("Hiroshige", JAPAN, PRINT, pages=1), q("", JAPAN, PRINT, pages=2)],
         lambda o: True),
    11: ([q("", JAPAN, MASK, pages=2)], has("title", r"Nō|No-Maske|Noh")),
    12: ([q("Buddha", JAPAN, FIGURE), q("Bodhisattva", JAPAN), q("", JAPAN, FIGURE, pages=2)],
         has("title", r"Buddha|Bodhisattva|Kannon|Amida|Jizō|Jizo|Fudō|Fudo|Shaka|Yakushi|Kongō|Wächter|Bishamon|Aizen|Dainichi")),
}

last = 0.0


def get(url):
    global last
    wait = DELAY - (time.time() - last)
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (museum story prototype)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read().decode("utf-8", "replace")
    except Exception as e:
        print("   failed:", url, e)
        return ""
    finally:
        last = time.time()


def search(filters, page, extra=None):
    query = [("vocabulary[]", f) for f in filters] + list((extra or {}).items())
    path = f"{BASE}/sammlung-entdecken" + (f"/p{page}" if page > 1 else "")
    text = get(path + "?" + urllib.parse.urlencode(query))
    slugs = re.findall(r'href="https://rietberg\.ch/sammlungen/([a-z]*-?[0-9][a-z0-9-]*)"', text)
    return list(dict.fromkeys(slugs))


LABELS = {"Urheber*in": "maker", "Herstellungsort": "place", "Datierung": "date", "Objekttyp": "type",
          "Objektbeschreibung (Material/Technik)": "material", "Inventarnummer": "inventory",
          "Masse": "size", "Creditline": "credit", "Stil/Kultur": "culture"}


def read_page(slug):
    """An object page as {title, image_url, maker, place, date, type, material, inventory, ...}."""
    if slug in pages:
        return pages[slug]
    text = get(f"{BASE}/{slug}")
    if not text:
        return {"slug": slug}           # not cached: try again on the next run
    o = {"slug": slug, "url": f"{BASE}/{slug}"}
    m = re.search(r'<meta property="og:image" content="([^"]+)"', text)
    o["image_url"] = html.unescape(m.group(1)) if m else None
    m = re.search(r"<title>(.*?) - Museum Rietberg</title>", text, re.S)
    o["title"] = html.unescape(m.group(1)).strip() if m else ""
    body = re.sub(r"<script.*?</script>|<style.*?</style>", "", text, flags=re.S)
    lines = [l.strip() for l in html.unescape(re.sub(r"<[^>]+>", "\n", body)).split("\n")]
    lines = [l for l in lines if l and l != ","]
    keys = set(LABELS)
    for i, line in enumerate(lines):
        if line in keys and LABELS[line] not in o:
            value = []
            for nxt in lines[i + 1:]:
                if nxt in keys or nxt in ("Material", "Zur Merkliste hinzufügen", "Provenienz", "Ausstellungen", "Literatur"):
                    break
                value.append(nxt)
            o[LABELS[line]] = ", ".join(value).replace(" ,", ",")
    if o.get("maker"):
        # Collectors' seals are listed as makers too: "Name (dates), (Provenienzmerkmal)".
        makers = re.findall(r"\s*([^,()]+(?:\([^)]*\))?)(,\s*\(Provenienzmerkmal\))?,?", o["maker"])
        o["maker"] = ", ".join(name.strip() for name, seal in makers if name.strip() and not seal)
    pages[slug] = o
    if len(pages) % 10 == 0:
        save_pages()
    return o


def save_pages():
    json.dump(pages, open(PAGES, "w"), ensure_ascii=False, indent=1)


def usable(o):
    return o.get("image_url") and o.get("title") and not UNSUITABLE.search(o["title"] + " " + o.get("type", ""))


def similar(a, b):
    return a["title"] == b["title"]


def collect(room, searches, test):
    chosen = []
    for search_spec in searches:
        filters, max_pages, extra = search_spec
        for page in range(1, max_pages + 1):
            slugs = search(filters, page, extra)
            if not slugs:
                break
            for slug in slugs:
                if slug in used:
                    continue
                o = read_page(slug)
                if usable(o) and test(o) and not any(similar(o, c) for c in chosen):
                    chosen.append(o)
                    used.add(slug)
                    print(f"   room {room}: {o.get('inventory')}  {o['title']}  ({o.get('date')})")
                if len(chosen) >= WANT:
                    return chosen
    return chosen


def from_open_data(inventories, test=lambda o: True):
    chosen = []
    for inv in inventories:
        slug = re.sub(r"[^a-z0-9]+", "-", inv.lower()).strip("-")
        o = read_page(slug)
        if usable(o) and test(o) and not any(similar(o, c) for c in chosen):
            chosen.append(o)
            used.add(slug)
            print(f"   {o.get('inventory')}  {o['title']}")
        if len(chosen) >= WANT:
            break
    return chosen


# ---------- translation ----------

PROMPT = """Translate these German museum catalogue fields into plain English. Keep names of people,
peoples, places, periods and local object names as written, in their usual English form
(e.g. "Tang-Dynastie (618–907)" is "Tang dynasty (618–907)", "Nō-Maske" is "Nō mask",
"Urheber*in unbekannt" is "unknown maker", "Geschenk" is "Gift of", "Dauerleihgabe" is "Long-term loan",
"v. Chr." is "BC", "Jh." is "century"). Translate faithfully; do not add or interpret anything.
Reply as JSON with the same keys and the English text: {{"<key>": {{"title": "...", ...}}, ...}}

"""
FIELDS = ("title", "maker", "place", "date", "type", "material", "credit", "culture")


def translate(objects):
    import llm
    todo = [o for o in objects if "en" not in o]
    for i in range(0, len(todo), 15):
        batch = {o["slug"]: {k: o[k] for k in FIELDS if o.get(k)} for o in todo[i:i + 15]}
        reply = llm.chat([{"role": "user", "content": PROMPT + json.dumps(batch, ensure_ascii=False)}], json_mode=True)
        result = llm.parse_json(reply.get("content")) or {}
        for o in todo[i:i + 15]:
            if isinstance(result.get(o["slug"]), dict):
                o["en"] = {k: str(v).strip() for k, v in result[o["slug"]].items() if k in FIELDS and str(v).strip()}
        print(f"  translated {min(i + 15, len(todo))}/{len(todo)}")


if __name__ == "__main__":
    pages = json.load(open(PAGES)) if os.path.exists(PAGES) else {}
    old = {o["slug"]: o for room in (json.load(open(OUT)) if os.path.exists(OUT) else {}).values() for o in room}
    used = set()
    out = {}
    for room, (searches, test) in ROOMS.items():
        print(f"Room {room}")
        out[room] = collect(room, searches, test)

    print("Room 8 (Drenowatz open data)")
    records = json.load(open(os.path.join(DATA, "drenowatz.json"), encoding="utf-8"))
    paintings = [r["Inventarnummer"].replace("CH-001319-0.Obj.", "").replace("_", " ") for r in records
                 if r.get("Objekttyp") == "Malerei"]
    out[8] = from_open_data(paintings)

    print("Room 16 (Cameroon open data)")
    with open(os.path.join(DATA, "kamerun_objekte.csv"), encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    # Grassland court art first, as in the room text.
    grass = re.compile(r"Bamum|Bamileke|Bamenda|Kom|Grasland|Babungo|Bangwa|Bali|Oku|Tikar", re.I)
    rows.sort(key=lambda r: not grass.search(r["Geographischer_Bezug"] + r["Titel_Bezeichnungen"]))
    out[16] = from_open_data([r["Inventarnummer"].strip() for r in rows[:120]],
                             lambda o: o.get("type") in ("Figur", "Maske", "Möbel", "Gefäss", "Musikinstrument",
                                                         "Kopfbedeckung", "Behälter / Behältnis", "Pfeife"))
    save_pages()

    for objects in out.values():
        for o in objects:
            if o["slug"] in old and "en" in old[o["slug"]]:
                o["en"] = old[o["slug"]]["en"]
    translate([o for objects in out.values() for o in objects])
    json.dump({str(k): v for k, v in sorted(out.items())}, open(OUT, "w"), ensure_ascii=False, indent=1)
    print("wrote", OUT, {k: len(v) for k, v in sorted(out.items())})
