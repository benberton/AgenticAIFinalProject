"""Build the exhibition from Museum Rietberg's real floor plan: the collection
floor of the Smaragd (level -1), rooms 1-21, as drawn in the museum's room-text
booklet ("Saaltexte Sammlung", rietberg.ch > Medien > Downloads, file from 2014).
Writes rag/data/exhibition.json, which the story server reads.

    docker compose exec server python ../tools/build_exhibition.py

What is real: the rooms, their numbers and outlines, the doors, the stairs from
the Smaragd entrance hall, and each room's theme (China 1-8, Japan 9-12,
Africa 13-21). The room introductions summarise the museum's room texts.
What is simulated: which objects stand in which room and case. The museum publishes
no object locations. Himmelheber objects are placed by culture and country into the
matching Africa room; the China, Japan and Cameroon rooms get the objects that
tools/fetch_rooms.py found for their room text. At most 10 objects per room.
The plan may have changed since 2014.

Floor plan (north is up; units are 1/10 of the drawing, roughly metres):

    +------+------+-----+=====+------+------+
    |  6   |  8   |  7  |stair|  10  |  12  |
    |      |      |     |     |  9   |  11  |
    +------+------+-----+-----+--+---+-+----+
    |      5      |              |13  |    |
    |             |   Special    |15  | 14 |
    +-------------+  exhibition  +--+-+-+--+
    |      4      |  (Novartis)  |17|16|18 |
    +----+--------+--------------+--+--+---+
    | 3  |   2    |   1   stair  |21| 19   |
    |    |        |      (in)    |  | 20   |
    +----+--------+--------------+--+------+
"""

import json
import math
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", d) for d in ("agent", "rag")]

import museum

OUT = os.path.join(HERE, "..", "rag", "data", "exhibition.json")


def culture(o):
    return o["culture"].split(",")[0].strip("? ")


def has_maker(o):
    return any(f.startswith("It was made by") for f in o["facts"])


CONGO = ("Kuba", "Songye", "Pende", "East Pende", "Central Pende", "West Pende", "Yaka", "Suku",
         "Chokwe", "Lulua", "Binji", "Kete", "Kalebwe", "Luba", "Kongo")
INSTRUMENTS = ("horn", "bell", "rattle", "drum", "harp", "whistle", "musical instrument")

# The rooms of the Smaragd collection floor. x, y, w, h in plan units.
# "picks": which archive objects this prototype places in the room (simulated), as
# (test, how many, evidence, why). TEXT: the museum's room text names or describes this kind of
# object, so it is likely shown here. GUESS: placed only by country or region.
TEXT, GUESS = "room text", "guess"
MAX_PER_ROOM = 10
ONLINE = "online"     # objects tools/fetch_rooms.py collected for this room; placed as TEXT
ROOMS = [
    # China and Japan: objects collected from the online collection by tools/fetch_rooms.py,
    # chosen to fit each room's text ("online": the room the fetcher searched for).
    {"id": 1, "x": 42.5, "y": 107.5, "w": 16.6, "h": 16.0, "name": "China: the first potters", "short": "First potters",
     "intro": "More than six thousand years ago, potters in China were already making fired clay vessels. "
              "Along the Yellow River, potters of the Majiayao culture painted their pots with spirals, zigzags, "
              "checks and sometimes figures of people or animals. In eastern China, a fast potter's wheel let "
              "potters make vessels with extremely thin walls.",
     "picks": [(ONLINE, "The room text is about the first pottery of China.")]},
    {"id": 2, "x": 31.0, "y": 107.5, "w": 11.5, "h": 16.0, "name": "China: the Bronze Age", "short": "Bronze Age",
     "intro": "Bronze was so precious that it was used only for ritual vessels. In richly decorated vessels, "
              "people offered food and drink to their ancestors to keep them well disposed. Most bronze vessels "
              "come from tombs. Later, rulers gave bronze vessels as rewards to loyal followers and as gifts in "
              "diplomacy.",
     "picks": [(ONLINE, "The room text is about the vessels of China's Bronze Age.")]},
    {"id": 3, "x": 26.0, "y": 107.5, "w": 5.0, "h": 16.0, "name": "China: the first emperors and the Han", "short": "Han",
     "intro": "The first emperor of China unified writing, weights, measures and money. Families furnished the tombs "
              "of the rich as homes for the dead, with small clay models of stoves, wells, granaries and stables. "
              "Clay figures of servants, musicians, dancers and acrobats were to give the dead a pleasant life, "
              "and fearsome guardian figures protected the tombs from evil spirits. The finest vessels had a "
              "poisonous lead glaze and were made only for tombs.",
     "picks": [(ONLINE, "The room text is about tomb art of the Han dynasty.")]},
    {"id": 4, "x": 26.0, "y": 91.5, "w": 16.5, "h": 16.0, "name": "China: Buddhism", "short": "Buddhism",
     "intro": "Merchants and monks brought Buddhist ideas to China from India and Central Asia. Believers hoped to "
              "improve their next rebirth by paying for temples and works of art such as steles; people who could "
              "not afford a large gift joined together to pay for one. The Buddha is always in the centre and "
              "larger than all other figures, usually with two bodhisattvas beside him. Two fierce, muscular "
              "guardians protect the Buddha's teaching from bad influences.",
     "picks": [(ONLINE, "The room text is about Buddhist art in China.")]},
    {"id": 5, "x": 26.0, "y": 75.0, "w": 16.5, "h": 16.5, "name": "China: the Tang dynasty", "short": "Tang",
     "intro": "Under the Tang dynasty, trade along the Silk Roads brought foreign goods and people from all over Asia "
              "to the capital, Chang'an, a city of more than a million people. The rich loved foreign spices, "
              "grape wine, western fashion, foreign music and dancers. Small clay figures in tombs show horses, "
              "camels with foreign riders, merchants and dancers. Many are covered in a three-colour glaze, "
              "sancai, whose colours run into each other in the kiln.",
     "picks": [(ONLINE, "The room text is about Tang dynasty tomb figures and vessels.")]},
    {"id": 6, "x": 26.0, "y": 58.8, "w": 7.0, "h": 16.2, "name": "China: Song ceramics", "short": "Song ceramics",
     "intro": "When expensive tomb furnishings were banned, the kilns turned to fine ceramics for daily use, and "
              "pottery became a luxury that collectors treasured. Song potters made objects of great elegance, "
              "with harmonious shapes, simple decoration and subtle glazes. Each kiln had its own type: green "
              "Ru and Yaozhou wares, blue Jun ware, white Ding ware and black Jian ware.",
     "picks": [(ONLINE, "The room text is about Song dynasty ceramics.")]},
    {"id": 8, "x": 33.0, "y": 58.8, "w": 9.5, "h": 16.2, "name": "China: ink painting", "short": "Ink painting",
     "intro": "China was run for centuries by scholar-officials who had to know literature, calligraphy, painting "
              "and music. The great masters of Chinese painting came from this class. They did not try to copy "
              "reality but to show the essence of things, with simple materials: paper, black ink and a little "
              "colour. The favourite subject is landscape, shanshui, \"mountains and water\": the viewer is meant "
              "to wander through the painted scenery with their eyes.",
     "picks": [(ONLINE, "The room text is about Chinese ink painting; the museum's Drenowatz collection.")]},
    {"id": 7, "x": 42.5, "y": 58.8, "w": 5.8, "h": 16.2, "name": "China: cloisonné", "short": "Cloisonné",
     "intro": "Cloisonné is an enamel technique: thin wires are fixed to a metal base to form cells, which are "
              "filled with coloured glass paste. The wires stop the colours from running into each other when "
              "the paste is fired, and filling and firing are repeated several times. The technique reached China "
              "through trade with the Arab world and became fashionable in the 15th century.",
     "picks": [(ONLINE, "The room text is about Chinese cloisonné.")]},
    {"id": 10, "x": 53.3, "y": 58.8, "w": 11.2, "h": 8.2, "name": "Japan: woodblock prints", "short": "Prints",
     "intro": "In the early 19th century, a woodblock print in Japan cost about as much as a bowl of noodle soup. "
              "Prints advertised the popular kabuki theatre and showed the faces of actors and geishas. The "
              "landscape series of Hokusai and Hiroshige allowed imaginary journeys to the most beautiful places "
              "in Japan. Surimono were luxurious private prints of a poem and a picture, often given as New "
              "Year's gifts.",
     "picks": [(ONLINE, "The room text is about Japanese woodblock prints.")]},
    {"id": 12, "x": 64.5, "y": 58.8, "w": 10.8, "h": 8.2, "name": "Japan: Buddhist art", "short": "Buddhist art",
     "intro": "Buddhism reached Japan from Korea in the 6th century, and many monasteries were built across the "
              "country. Their first figures followed Chinese and Korean models. In the Fujiwara period, Japanese "
              "art found its own style, known for elegance, grace and the finest carving. A Japanese speciality "
              "is kirikane: hair-thin strips of gold leaf used to show the folds of robes and patterns.",
     "picks": [(ONLINE, "The room text is about Buddhist sculpture in Japan.")]},
    {"id": 9, "x": 53.3, "y": 67.0, "w": 11.2, "h": 8.0, "name": "Japan: painting", "short": "Painting",
     "intro": "In Japan, paintings are usually shown only for a short time and on special occasions, because they "
              "are sensitive to light and should be looked at with attention. People choose pictures that suit "
              "the season or the occasion. Hanging scrolls and handscrolls can be rolled up and kept in a narrow "
              "wooden box, and folding screens can be moved or put away.",
     "picks": [(ONLINE, "The room text is about Japanese painting.")]},
    {"id": 11, "x": 64.5, "y": 67.0, "w": 10.8, "h": 8.0, "name": "Japan: Nō masks", "short": "Nō masks",
     "intro": "Nō theatre makes hidden feelings visible: despair, jealousy and obsessive passion. The masks are "
              "carved so cleverly that one mask can show different feelings: depending on the angle at which "
              "the actor turns to the audience, a faint smile or quiet sadness. There are masks of humans, "
              "ghosts and demons. The end of a play is often about calming a ghost who found no rest in life.",
     "picks": [(ONLINE, "The room text is about Nō masks.")]},

    # Africa: the rooms the story uses.
    {"id": 13, "x": 59.1, "y": 75.0, "w": 7.9, "h": 8.0, "name": "Kongo: art for the courts", "short": "Kongo courts",
     "intro": "In the kingdoms of Central Africa, carvers made objects of rank for rulers and their courts: "
              "thrones, headrests, staffs of office and finely worked cups and boxes. In the Luba kingdom, "
              "women held important roles at court, and many sculptures show women.",
     "picks": [(lambda o: culture(o) == "Luba", 3, TEXT, "The room text is about Luba court art."),
               (lambda o: culture(o) == "Kuba" and o["kind"] in ("cup", "box", "textile"), 6, GUESS,
                "Placed by region: Kuba court art from the Congo."),
               (lambda o: culture(o) in ("Kete", "Binji", "Kongo"), 2, GUESS, "Placed by region: the Congo.")]},
    {"id": 15, "x": 59.1, "y": 83.0, "w": 7.9, "h": 7.9, "name": "Gabon: Fang sculpture", "short": "Gabon",
     "intro": "Fang carvers made figures that watched over containers holding the relics of ancestors. "
              "They spent their greatest care on the faces.",
     "picks": [(lambda o: culture(o) == "Fang", 2, TEXT, "The room text is about Fang art."),
               (lambda o: culture(o) in ("Kota", "Kele"), 2, GUESS, "Placed by country: Gabon.")]},
    {"id": 14, "x": 67.0, "y": 75.0, "w": 8.3, "h": 15.9, "name": "Kongo: Songye and neighbours", "short": "Songye",
     "intro": "Songye figures belong to nkisi, powers used for healing, foretelling and protection. "
              "Next to them: masks and figures by Pende, Yaka and other artists of the Congo region.",
     "picks": [(lambda o: culture(o) == "Songye" and "nkisi" in o["name"].lower(), 4, TEXT,
                "The room text is about Songye nkisi figures."),
               (lambda o: culture(o) == "Songye", 1, TEXT, "The room text is about Songye sculpture."),
               (lambda o: culture(o) in CONGO and culture(o) not in ("Kuba", "Songye")
                and o["kind"] in ("mask", "figure"), 6, GUESS, "Placed by region: the Congo.")]},
    {"id": 16, "x": 64.2, "y": 90.9, "w": 5.5, "h": 16.2, "name": "Cameroon: art at the royal courts", "short": "Cameroon",
     "intro": "The palaces of the Cameroon Grassland kingdoms are decorated with carved figures. "
              "Court workshops made portraits of royal ancestors and masks that show the dignity of rulers.",
     "picks": [(ONLINE, "Objects from Cameroon, from the museum's provenance research.")]},
    {"id": 17, "x": 59.1, "y": 90.9, "w": 5.1, "h": 16.2, "name": "West Africa: large masks", "short": "West Africa",
     "intro": "Some West African masks are huge: the D'mba of the Baga in Guinea, an ideal of a wise and "
              "powerful woman, or tall masks from Burkina Faso that helpers kept upright with ropes.",
     "picks": [(lambda o: culture(o) == "Kurumba" and o["kind"] == "mask", 2, TEXT,
                "The room text is about large masks from Burkina Faso."),
               (lambda o: culture(o) in ("Lobi", "Asante", "Fante", "Djimini", "Tura"), 4, GUESS,
                "Placed by region: West Africa."),
               (lambda o: o["kind"] == "gold weight", 3, GUESS, "Placed by region: West Africa.")]},
    {"id": 18, "x": 69.7, "y": 90.9, "w": 5.6, "h": 16.2, "name": "African artists", "short": "Artists",
     "intro": "Tro, a Dan master carver in Liberia around 1950, said he carved so that people would ask "
              "who made a work, and his name would travel. For a long time Western museums treated "
              "African artists as anonymous; many are in fact known by name.",
     "picks": [(lambda o: culture(o) == "Yoruba", 2, TEXT, "The room text is about Yoruba sculptors known by name."),
               (lambda o: has_maker(o) and culture(o) in ("Dan", "We"), 4, TEXT,
                "The room is about African artists known by name, and opens with a Dan carver."),
               (lambda o: has_maker(o), 3, TEXT, "The room is about African artists known by name.")]},
    {"id": 21, "x": 59.1, "y": 107.1, "w": 5.1, "h": 16.1, "name": "Mali: Dogon art", "short": "Mali",
     "intro": "For the Dogon, the prayer for rain and a good harvest is at the centre of life. Family altars "
              "hold small figures; two of the figures in the museum are among the oldest wooden sculptures "
              "from Africa.",
     "picks": [(lambda o: culture(o) == "Dogon", 2, TEXT, "The room text is about Dogon art."),
               (lambda o: culture(o) == "Bamana" or o["place"] == "Mali", 3, GUESS, "Placed by country: Mali.")]},
    {"id": 19, "x": 64.2, "y": 107.1, "w": 11.1, "h": 6.4, "name": "Côte d'Ivoire: Guro, Dan and Baule masks", "short": "Masks",
     "intro": "In many Guro, Dan and Baule villages, masks still dance. Some entertain and may be seen by "
              "everyone; others belong to families or men's societies. The gentle Dan mask deangle visits the "
              "village during boys' initiation camps and collects food for them.",
     "picks": [(lambda o: "deangle" in o["name"].lower(), 3, TEXT, "The room text describes the Dan mask deangle."),
               (lambda o: o["kind"] == "mask" and culture(o) in ("Dan", "Guro", "Baule"), 8, TEXT,
                "The room text is about Guro, Dan and Baule masks."),
               (lambda o: o["kind"] == "mask" and culture(o) == "We", 2, GUESS,
                "Placed by region: We masks, neighbours of the Dan.")]},
    {"id": 20, "x": 64.2, "y": 113.5, "w": 11.1, "h": 9.7, "name": "Côte d'Ivoire: the Senufo", "short": "Senufo",
     "intro": "Among the Senufo, the poro society of men looks after the balance of village life. It appears "
              "in public at funerals, with impressive masks and figures that are stamped on the ground.",
     "picks": [(lambda o: culture(o) == "Senufo" and o["kind"] in ("mask", "figure"), 5, TEXT,
                "The room is about the Senufo and their masks and figures."),
               (lambda o: culture(o) == "Senufo", 2, TEXT, "The room is about the Senufo."),
               (lambda o: o["kind"] == "weaving pulley" and culture(o) in ("Guro", "Baule", "Senufo"), 3, GUESS,
                "Placed by country: Côte d'Ivoire."),
               (lambda o: o["kind"] in INSTRUMENTS and culture(o) in ("Dan", "Guro", "Baule", "Senufo")
                and not any(w in o["name"].lower() for w in ("drinking", "pendant", "half of", "powder", "dog bell")), 3,
                GUESS, "Placed by country: Côte d'Ivoire.")]},
]

# Parts of the floor that are not collection rooms.
AREAS = [
    {"name": "Special exhibition", "x": 42.5, "y": 75.0, "w": 16.6, "h": 32.5},
    {"name": "Stairs", "x": 48.3, "y": 57.0, "w": 5.0, "h": 14.0},
    {"name": "Stairs", "x": 48.5, "y": 111.0, "w": 4.8, "h": 12.5},
    {"name": "WC · Lift", "x": 26.0, "y": 123.5, "w": 49.3, "h": 6.0},
]

# Doors: (room a, room b, x, y[, width]) - the gaps in the walls on the museum's plan.
# A wide gap marks rooms that share one open hall on the plan.
DOORS = [
    (1, 2, 42.5, 116.0), (2, 3, 31.0, 116.0), (2, 4, 34.2, 107.5), (4, 5, 34.2, 91.5),
    (5, 8, 34.2, 75.0), (6, 8, 33.0, 67.0), (8, 7, 42.5, 67.0), (7, 9, 53.3, 73.0),
    (9, 10, 59.0, 67.0), (9, 11, 64.5, 71.0), (10, 12, 64.5, 63.0), (11, 12, 70.0, 67.0),
    (11, 13, 66.0, 75.0),
    (13, 15, 63.0, 83.0, 6.0), (13, 14, 67.0, 79.0, 6.0), (15, 14, 67.0, 87.0, 6.0),   # one open hall
    (15, 16, 66.0, 90.9), (16, 17, 64.2, 99.0), (16, 18, 69.7, 99.0), (16, 19, 66.9, 107.1),
    (19, 20, 69.7, 113.5, 9.0), (20, 21, 64.2, 115.1), (1, 21, 59.1, 115.1),   # 19 and 20: one open hall
]
ENTRANCE = {"room": 1, "x": 50.9, "y": 112.0, "label": "Stairs from the Smaragd entrance hall"}

# Not shown in a family game.
UNSUITABLE = ("lovemaking", "erotic", "sexual", "phallus", "genital", "naked")
STOP = {"with", "in", "the", "of", "a", "an", "and", "form", "shape", "on", "gold", "weight", "figure", "mask"}


def side(room, x, y):
    """Which wall of a room a door is on."""
    edges = {"west": abs(x - room["x"]), "east": abs(x - room["x"] - room["w"]),
             "north": abs(y - room["y"]), "south": abs(y - room["y"] - room["h"])}
    return min(edges, key=edges.get)


def similar(a, b):
    """Two titles that share three or more meaningful words, e.g. three leopard-tooth chains."""
    words = lambda o: {w.strip("(),?").lower() for w in o["name"].split()} - STOP
    base = lambda o: re.sub(r"[a-z]?(-[a-z0-9]+)?$", "", o["inventory"].strip().lower())  # 2018.688a-b -> 2018.688
    return len(words(a) & words(b)) >= 3 or a["name"] == b["name"] or base(a) == base(b)


def score(o):
    """Prefer objects that are easy to spot and talk about."""
    s = 0
    s += 2 if o["shows"] else 0
    s += 1 if 12 < len(o["name"]) < 60 else -1
    s -= 3 if "replica" in o["name"].lower() else 0
    return s


def case_spots(room, n):
    """Spread n cases evenly over a room, below its number and name in the top-left corner."""
    if n == 0:
        return []
    rows = 1 if room["h"] < 7 else max(1, round(math.sqrt(n * room["h"] / room["w"])))
    cols = math.ceil(n / rows)
    top = 2.6 / room["h"]                       # the label takes about 2.6 units
    spots = []
    for i in range(n):
        r, c = divmod(i, cols)
        in_row = min(cols, n - r * cols)        # centre a shorter last row
        spots.append(((c + 0.5) / in_row, top + (1 - top) * (r + 0.5) / rows))
    return spots


def main():
    objects = [museum.english(r) for r in museum.query_rows(None, 5000)]
    objects = [o for o in objects if o.get("image_url") and "fragment" not in o["name"].lower()
               and not any(w in o["name"].lower() for w in UNSUITABLE)]
    rng = random.Random(7)
    rng.shuffle(objects)
    objects.sort(key=score, reverse=True)

    # Picks backed by a room text go first (deangle masks to Room 19 before Room 18 can take
    # them as works by named artists), then the guesses.
    # Room 18 ("African artists", any work with a known maker) goes last: its test is the broadest.
    rooms = sorted(ROOMS, key=lambda r: r["id"] == 18)
    for room in ROOMS:      # objects collected for this room by tools/fetch_rooms.py
        # Himmelheber picks only take Himmelheber objects (which have no "room").
        room["picks"] = [(lambda o, r=room["id"]: o.get("room") == r, MAX_PER_ROOM, TEXT, p[1]) if p[0] == ONLINE
                         else ((lambda o, t=p[0]: o.get("room") is None and t(o)),) + tuple(p[1:])
                         for p in room.get("picks", [])]
    picks = [(room, pick) for evidence in (TEXT, GUESS) for room in rooms
             for pick in room.get("picks", []) if pick[2] == evidence]
    used, chosen_by_room, placement = set(), {r["id"]: [] for r in ROOMS}, {}
    for room, (test, n, evidence, why) in picks:
        chosen = chosen_by_room[room["id"]]
        n = min(n, MAX_PER_ROOM - len(chosen))     # at most 10 objects per room
        hits = []
        for o in objects:                           # no near-duplicates within a room
            if (len(hits) < n and o["id"] not in used and test(o)
                    and not any(similar(o, other) for other in chosen + hits)):
                hits.append(o)
        used.update(o["id"] for o in hits)
        chosen += hits
        placement.update({o["id"]: {"evidence": evidence, "why": why} for o in hits})

    rooms = []
    for room in ROOMS:
        chosen = chosen_by_room[room["id"]]
        groups = [chosen[k:k + 3] for k in range(0, len(chosen), 3)]
        cases = [{"id": f"{room['id']}.{i + 1}", "x": x, "y": y, "objects": [o["id"] for o in group]}
                 for i, ((x, y), group) in enumerate(zip(case_spots(room, len(groups)), groups))]
        rooms.append({k: room[k] for k in ("id", "name", "intro", "x", "y", "w", "h")} | {"short": room.get("short")}
                     | {"cases": cases, "story": bool(cases),
                        "source": "Summarised from Museum Rietberg's room text"})
        if chosen:
            print(f"Room {room['id']} {room['name']}: {len(chosen)} objects")
            for o in chosen:
                print(f"    {placement[o['id']]['evidence']:<9} {o['id']:<10} {o['kind']:<14} {culture(o):<10} {o['name']}")

    by_id = {r["id"]: r for r in ROOMS}
    exhibition = {
        "title": "Museum Rietberg · Smaragd, level −1",
        "note": "Rooms, doors and room themes follow the floor plan in Museum Rietberg's room-text booklet "
                "(Saaltexte Sammlung, 2014); the layout may have changed since. Which object stands in which "
                "room and case is simulated: the museum publishes no object locations.",
        "entrance": ENTRANCE,
        "rooms": rooms,
        "areas": AREAS,
        "placement": placement,
        "doors": [{"a": a, "b": b, "x": x, "y": y, "width": rest[0] if rest else 2.2, "side": side(by_id[a], x, y)}
                  for a, b, x, y, *rest in DOORS],
    }
    json.dump(exhibition, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(f"wrote {OUT}: {len(used)} objects in {sum(1 for r in rooms if r['cases'])} rooms")


if __name__ == "__main__":
    main()
