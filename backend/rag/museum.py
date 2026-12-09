"""Museum data access for the story server: retrieval (RAG) from the
pgvector database, and English facts built from the catalogue data.
"""

import json
import os
import random
import re
import urllib.request

import psycopg

DB_URL = os.environ.get("DATABASE_URL", "postgresql://storyagent:storyagent@localhost:5433/museum")
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("EMBED_MODEL", "bge-m3")


def embed(text, timeout=120):
    req = urllib.request.Request(
        f"{OLLAMA}/api/embed", data=json.dumps({"model": MODEL, "input": [text], "keep_alive": -1}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)["embeddings"][0]


COLUMNS = "id, inventory, title, culture, date_label, material, license, content, metadata, image_url"


def query_rows(query=None, k=5, only=None, *, timeout=120):
    """The k objects closest in meaning to `query` (random ones without a query).
    `only`: limit to these inventory numbers (e.g. the objects on display)."""
    where = "WHERE inventory = ANY(%s)" if only else ""
    extra = (list(only),) if only else ()
    with psycopg.connect(DB_URL) as conn:
        if query:
            v = str(embed(query, timeout=timeout))
            return conn.execute(
                f"SELECT {COLUMNS}, 1 - (embedding <=> %s::vector) FROM objects {where} "
                "ORDER BY embedding <=> %s::vector LIMIT %s", (v, *extra, v, k)).fetchall()
        return conn.execute(
            f"SELECT {COLUMNS}, NULL FROM objects {where} ORDER BY random() LIMIT %s", (*extra, k)).fetchall()


# ---------- turning catalogue data into English facts ----------
# The Himmelheber catalogue text was translated to English once at ingest
# (tools/translate_himmelheber.py). Facts only restate what the data gives.

# Object kind, from the catalogue keywords (first match wins).
KINDS = [("Mami Wata mask", "mask"), ("mask general", "mask"), ("spoon", "spoon"), ("doll", "doll"),
         ("figure", "figure"), ("comb", "comb"), ("stool", "stool"), ("chair", "chair"), ("drum", "drum"),
         ("bell", "bell"), ("horn (musical instrument)", "horn"), ("musical instrument", "musical instrument"),
         ("ceremonial sword", "ceremonial sword"), ("sword", "sword"), ("knife", "knife"), ("axe", "axe"),
         ("spear", "spear"), ("pipe", "pipe"), ("board game", "board game"), ("headdress", "headdress"),
         ("helmet", "helmet"), ("lamp", "lamp"), ("mortar", "mortar"), ("bowl", "bowl"), ("pot", "pot"),
         ("pottery", "pot"), ("bottle", "bottle"), ("calabash", "calabash"), ("basket", "basket"),
         ("adornment", "piece of jewellery"), ("weaving", "textile"), ("container general", "container"),
         ("sculpture", "sculpture"), ("carving", "carving")]
ANIMALS = {"bird": "a bird", "elephant": "an elephant", "chicken": "a chicken", "snake": "a snake",
           "buffalo": "a buffalo", "sheep": "a sheep", "horse": "a horse", "ape monkey": "a monkey",
           "insect": "an insect", "crocodile": "a crocodile", "dog": "a dog", "scorpion": "a scorpion",
           "walrus": "a walrus", "duck": "a duck", "goat": "a goat", "lizard": "a lizard", "mouse": "a mouse",
           "fish": "a fish", "hippo": "a hippo"}
PEOPLE = {"woman": "a woman", "man": "a man", "child": "a child", "twins": "twins", "doctor": "a doctor"}
# Kind and depicted animals from the English title (checked before the keywords).
TITLE_KINDS = [("roller holder", "weaving pulley"), ("roll holder", "weaving pulley"),
               ("pulley", "weaving pulley"), ("gold weight", "gold weight"), ("mask", "mask"), ("spoon", "spoon"), ("ladle", "spoon"),
               ("comb", "comb"), ("hairpin", "hairpin"), ("doll", "doll"), ("figure", "figure"),
               ("statue", "figure"), ("stool", "stool"), ("chair", "chair"), ("drum", "drum"), ("bell", "bell"),
               ("horn", "horn"), ("rattle", "rattle"), ("whistle", "whistle"), ("harp", "harp"), ("necklace", "necklace"), ("bracelet", "bracelet"), ("anklet", "anklet"),
               ("pendant", "pendant"), ("ring", "ring"), ("skirt", "textile"), ("cloth", "textile"),
               ("fabric", "textile"), ("bowl", "bowl"), ("pot", "pot"), ("staff", "staff"), ("pipe", "pipe"),
               ("box", "box"), ("cup", "cup"), ("sword", "sword"), ("knife", "knife"), ("headdress", "headdress"),
               ("weaving roller", "weaving pulley"), ("roll holder", "weaving pulley"), ("pulley", "weaving pulley"), ("game", "board game")]
TITLE_ANIMALS = {"bird": "a bird", "rooster": "a rooster", "hen": "a chicken", "chicken": "a chicken",
                 "antelope": "an antelope", "leopard": "a leopard", "elephant": "an elephant",
                 "snake": "a snake", "buffalo": "a buffalo", "monkey": "a monkey", "ape": "a monkey",
                 "chameleon": "a chameleon", "crocodile": "a crocodile", "turtle": "a turtle",
                 "tortoise": "a tortoise", "fish": "a fish", "ram": "a ram", "dog": "a dog",
                 "horse": "a horse", "frog": "a frog", "scorpion": "a scorpion", "lizard": "a lizard",
                 "hornbill": "a hornbill", "bush cow": "a bush cow", "owl": "an owl"}
TOPICS = ["divination", "power object", "mouse oracle", "poro", "circumcision", "twins", "rice", "cooking",
          "palmwine", "tobacco", "board game", "acrobat (snake society)", "modern clothing", "portrait"]


# Object types of the online collection, as translated, -> kind.
TYPE_KINDS = {"mask": "mask", "figure": "figure", "vessel": "vessel", "painting": "painting",
              "print": "print", "woodblock print": "print", "furniture": "piece of furniture",
              "musical instrument": "musical instrument", "textile": "textile", "headgear": "headdress",
              "pipe": "pipe", "container": "container", "relief": "relief", "sculpture": "sculpture"}
MORE_TITLE_KINDS = [("vase", "vase"), ("jar", "jar"), ("bottle", "bottle"), ("dish", "dish"), ("plate", "dish"),
                    ("stele", "stele"), ("hanging scroll", "hanging scroll"), ("handscroll", "handscroll"),
                    ("scroll", "scroll"), ("album", "album leaf"), ("tray", "tray"), ("censer", "censer"),
                    ("tripod", "tripod vessel"), ("ewer", "ewer"), ("box", "box"), ("throne", "throne")]


# ---------- places: "Shaanxi Province, China, ?, Henan Province, China, ?" -> readable text

COUNTRIES = {"China", "Japan", "Côte d'Ivoire", "Democratic Republic of the Congo", "Republic of the Congo",
             "Cameroon", "Liberia", "Mali", "Burkina Faso", "Nigeria", "Ghana", "Gabon"}


def place_parts(place):
    """A catalogue place -> (country, where in it, uncertain). The catalogue marks a doubtful place
    with "?" after it, and may list alternatives: "Shaanxi Province, China, ?, Henan Province, China, ?"
    -> ("China", "Shaanxi or Henan Province", True)."""
    tokens = [t.strip() for t in (place or "").split(",") if t.strip()]
    uncertain = "?" in tokens
    entries, entry = [], []                     # the alternatives, each ended by a "?"
    for t in tokens:
        if t == "?":
            entries, entry = entries + [entry] if entry else entries, []
        else:
            entry.append(t)
    if entry:
        entries.append(entry)
    countries = list(dict.fromkeys(t for e in entries for t in e if t in COUNTRIES))
    others = [", ".join(t for t in e if t not in COUNTRIES and t not in countries) for e in entries]
    others = list(dict.fromkeys(o for o in others if o))
    if len(others) > 1 and all(o.endswith(" Province") for o in others):   # "Shaanxi, Henan or Gansu Province"
        others = [o.removesuffix(" Province") for o in others]
        return " or ".join(countries), join(others, "or") + " Province", uncertain
    return " or ".join(countries), join(others, "or") if others else "", uncertain


def place_label(place):
    """Short, for under an object's name: "China · Shaanxi or Henan Province (uncertain)"."""
    country, where, uncertain = place_parts(place)
    label = " · ".join(x for x in (country, where) if x)
    return f"{label} (uncertain)" if uncertain and label else label


def place_sentence(place):
    """As a fact: "It probably comes from Shaanxi or Henan Province, China." """
    country, where, uncertain = place_parts(place)
    text = where if country and country in where else ", ".join(x for x in (where, country) if x)
    text = re.sub(r"(?<!the )(?<!Democratic )\b(?:Democratic )?Republic of the Congo", r"the \g<0>", text)
    return f"It {'probably ' if uncertain else ''}comes from {text}." if text else ""


def english(row):
    _id, inv, title, culture, date_label, material, license_, content, meta, image_url, score = row
    meta = meta or {}
    if meta.get("source") == "online collection":
        return english_online(inv, title, date_label, image_url, meta, score)
    keywords = meta.get("keywords") or []
    low = title.lower()
    kind = (next((en for key, en in TITLE_KINDS if re.search(rf"\b{key}s?\b", low)), None)
            or next((en for key, en in KINDS if key in keywords), "object"))
    shows = []      # from the keywords: used as a fact
    if "animal representation of" in keywords:
        shows += [ANIMALS[k] for k in keywords if k in ANIMALS]
    if "person representation of" in keywords:
        shows += [PEOPLE[k] for k in keywords if k in PEOPLE]
    looks = shows + [a for word, a in TITLE_ANIMALS.items()   # also from the title: for clues and questions
                     if re.search(rf"\b(with|form of|shape of|figure of|depicting)\b.*\b{word}s?\b", low)
                     and a not in shows]
    topics = [k for k in keywords if k in TOPICS]

    facts = []
    culture, place = meta.get("culture", ""), meta.get("place", "")
    if culture:
        uncertain = "?" in culture
        name = culture.replace("?", "").replace(", ", " or ")
        facts.append(f"The museum attributes it{', with some uncertainty,' if uncertain else ''} "
                     f"to the {name} culture.")
    if place:
        facts.append(place_sentence(place))
    if date_label:
        when = date_label[0].lower() + date_label[1:]
        if when[0].isdigit() or when[0] == "(":
            facts.append(f"It is dated {when}.")
        elif when.split()[0] in ("before", "around", "after", "probably", "circa", "c."):
            facts.append(f"It was made {when}.")
        else:
            facts.append(f"It was made in the {when}.")
    maker = meta.get("maker", "")
    if maker and "unknown" not in maker.lower():
        facts.append(f"It was made by {maker}.")
    if "craftswoman" in keywords:
        facts.append("The catalogue records it as the work of a craftswoman.")
    if shows:
        facts.append(f"It shows {join(shows)}.")
    if topics:
        facts.append(f"The catalogue links it to {join(topics)}.")
    journey = re.match(r"(\d+\w\w) journey (.+)", meta.get("journey") or "")
    if journey:
        facts.append(f"It is linked to Hans Himmelheber's {journey.group(1)} research journey, in {journey.group(2)}.")
    credit = meta.get("credit", "")
    if credit.lower().startswith("gift of"):
        facts.append(f"It came to Museum Rietberg as a gift of {credit[8:]}.")
    elif credit:
        facts.append(f"Museum Rietberg credit line: {credit}.")

    return {
        "id": inv, "inventory": inv, "name": title, "kind": kind, "shows": looks,
        "culture": culture, "place": place_label(place), "date": date_label or "",
        "facts": facts, "image_url": image_url,
        "source": f"Museum Rietberg, Hans Himmelheber archive, Inv.-Nr. {inv} "
                  f"(catalogue text translated from German)",
        "aliases": [a for a in [title, meta.get("title_de"), inv] if a],
        "score": score,
    }


def english_online(inv, title, date_label, image_url, meta, score):
    """An object from the online collection (China, Japan and Cameroon rooms)."""
    low = title.lower()
    kind = (next((en for key, en in MORE_TITLE_KINDS + TITLE_KINDS if re.search(rf"\b{key}s?\b", low)), None)
            or TYPE_KINDS.get(meta.get("type", "").lower(), meta.get("type", "").lower() or "object"))
    looks = [a for word, a in TITLE_ANIMALS.items() if re.search(rf"\b{word}s?\b", low)]
    place, culture = meta.get("place", ""), meta.get("culture", "")

    facts = []
    if culture:
        facts.append(f"The museum lists its style or culture as {culture}.")
    if place:
        facts.append(place_sentence(place))
    if date_label:
        generic = ("Around", "Before", "After", "Probably", "Circa", "Early", "Late", "Mid", "First", "Second",
                   "End", "Beginning", "Middle", "Possibly", "Perhaps")
        when = date_label[0].lower() + date_label[1:] if date_label.split()[0].strip(",") in generic else date_label
        if when[0].isdigit() and re.match(r"\d+\w*\W*(\d+\w*\s+)?(century|centuries|millennium)", when):
            facts.append(f"It was made in the {when}.")
        elif when[0].isdigit() or when[0] == "(":
            facts.append(f"It is dated {when}.")
        elif when.split()[0] in ("before", "around", "after", "probably", "circa", "c."):
            facts.append(f"It was made {when}.")
        else:
            facts.append(f"It was made in {when}." if when.startswith(("the ", "The ")) else f"It was made in the {when}.")
    maker = meta.get("maker", "")
    if maker and "unknown" not in maker.lower():
        facts.append(f"It was made by {maker}.")
    if meta.get("material"):
        facts.append(f"Material and technique: {meta['material'].rstrip('.')}.")
    credit = meta.get("credit", "")
    if credit.lower().startswith("gift of"):
        facts.append(f"It came to Museum Rietberg as a gift of {credit[8:]}.")
    elif credit:
        facts.append(f"Museum Rietberg credit line: {credit}.")
    if meta.get("sensitive_provenance"):
        facts.append("It is one of the objects from Cameroon whose history of acquisition Museum Rietberg "
                     "is researching.")

    return {
        "id": inv, "inventory": inv, "name": title, "kind": kind, "shows": looks,
        "culture": culture or place_label(place), "place": place_label(place), "date": date_label or "",
        "facts": facts, "image_url": image_url,
        "source": f"Museum Rietberg online collection, Inv.-Nr. {inv} (catalogue text translated from German)",
        "room": meta.get("room"),
        "aliases": [a for a in [title, meta.get("title_de"), inv] if a],
        "score": score,
    }


def page_url(inventory):
    """The object's page in Rietberg's online collection, e.g. rietberg.ch/sammlungen/2018-45."""
    return f"https://rietberg.ch/sammlungen/{inventory.lower().replace('.', '-').replace(' ', '-')}"


def join(items, word="and"):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + f" {word} " + items[-1]


# Words a topic stands for, e.g. the app's suggestions "Music" and "Jewellery".
TOPICS = {"music": ["horn", "bell", "rattle", "drum", "harp", "whistle", "instrument"],
          "jewellery": ["necklace", "bracelet", "pendant", "ring", "bead", "hairpin"],
          "jewelry": ["necklace", "bracelet", "pendant", "ring", "bead", "hairpin"]}


def story_objects(interest, count, only=None):
    """The objects that best fit the visitor's interest, varied in kind."""
    rows = query_rows(interest or None, k=max(count * 6, 30), only=only)
    objects = [english(r) for r in rows]
    objects = [o for o in objects if "fragment" not in o["name"].lower()] or objects
    def varied(group):
        """Different kinds of object first, e.g. not three spoons in a row."""
        first, kinds = [], set()
        for o in group:
            if o["kind"] not in kinds:
                first.append(o)
                kinds.add(o["kind"])
        return first + [o for o in group if o not in first]

    if not interest:
        random.shuffle(objects)
        return varied(objects)[:count]

    # Objects whose title, kind, culture or depicted animals literally match the interest
    # come first (all of them, even if they are the same kind: "masks" means masks),
    # then the closest matches by meaning.
    stems = [w.rstrip("s").lower() for w in re.findall(r"\w{3,}", interest)]
    stems += [w for s in stems for w in TOPICS.get(s, [])]
    animals = set(ANIMALS.values()) | set(TITLE_ANIMALS.values())
    def hit(o):
        text = " ".join([o["name"], o["kind"], o["culture"]] + o["shows"]).lower()
        if "animal" in stems and any(a in animals for a in o["shows"]):
            return True
        return any(s in text for s in stems)
    hits = [o for o in objects if hit(o)]
    rest = [o for o in objects if not hit(o)]
    return (varied(hits) + varied(rest))[:count]


def get_objects(inventories):
    """Look up objects by inventory number."""
    if not inventories:
        return []
    with psycopg.connect(DB_URL) as conn:
        rows = conn.execute(
            f"SELECT {COLUMNS}, NULL FROM objects WHERE inventory = ANY(%s)", (list(inventories),)).fetchall()
    return [english(r) for r in rows]
