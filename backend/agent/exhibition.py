"""The exhibition: Museum Rietberg's real collection floor (rooms, doors, themes),
with the Himmelheber objects placed in its Africa rooms (simulated).

Read from rag/data/exhibition.json (made by tools/build_exhibition.py). Directions
are worked out here, by code, so they are always right; the agent never writes them.
"""

import json
import os
from collections import deque

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "rag", "data", "exhibition.json")
OPPOSITE = {"north": "south", "south": "north", "east": "west", "west": "east"}

with open(PATH, encoding="utf-8") as f:
    PLAN = json.load(f)

ROOMS = {r["id"]: r for r in PLAN["rooms"]}
ENTRANCE = PLAN["entrance"]["room"]
PLACEMENT = PLAN.get("placement", {})   # inventory -> {"evidence": "room text"|"guess", "why": ...}
STORY_ROOMS = [r["id"] for r in PLAN["rooms"] if r.get("story")]    # the Africa rooms

# inventory -> (room id, case id)
WHERE = {inv: (room["id"], case["id"])
         for room in PLAN["rooms"] for case in room["cases"] for inv in case["objects"]}

# room -> [(side of this room the door is on, next room)]
EXITS = {r: [] for r in ROOMS}
for door in PLAN["doors"]:
    EXITS[door["a"]].append((door["side"], door["b"]))
    EXITS[door["b"]].append((OPPOSITE[door["side"]], door["a"]))


def objects():
    """Every object on display."""
    return list(WHERE)


def room_of(inventory):
    return WHERE[inventory][0] if inventory in WHERE else None


def location(inventory):
    room, case = WHERE[inventory]
    return {"room": room, "room_name": ROOMS[room]["name"], "case": case,
            "label": f"Room {room} · {ROOMS[room]['name']} · Case {case}",
            "placement": PLACEMENT.get(inventory)}


def route(start, goal):
    """Shortest list of (door side, room) steps from one room to another."""
    seen, queue = {start: []}, deque([start])
    while queue:
        room = queue.popleft()
        if room == goal:
            return seen[room]
        for side, nxt in EXITS[room]:
            if nxt not in seen:
                seen[nxt] = seen[room] + [(side, nxt)]
                queue.append(nxt)
    return []


def distance(start, goal):
    return len(route(start, goal))


def directions(start, inventory):
    """Plain directions from a room to the case an object is in."""
    room, case = WHERE[inventory]
    if room == start:
        return f"It's here in Room {room}, in case {case}."
    steps = route(start, room)
    parts = [f"go through the {side} door into Room {nxt}" for side, nxt in steps]
    text = ", then ".join(parts)
    return f"From Room {start}, {text} ({ROOMS[room]['name']}). Look in case {case}."


def steps(start, inventory):
    """The way as short steps for the app, e.g. ["East door into Room 21 · Mali", ..., "Case 19.4"]."""
    room, case = WHERE[inventory]
    out = [f"{side.capitalize()} door into Room {nxt} · {ROOMS[nxt].get('short', ROOMS[nxt]['name'])}"
           for side, nxt in route(start, room)] if room != start else []
    return out + [f"Case {case}"]


def where_label(start, inventory):
    """Short note for the agent: which room, and how far from the visitor."""
    room = room_of(inventory)
    n = distance(start, room)
    near = "in the visitor's room" if n == 0 else "1 room away" if n == 1 else f"{n} rooms away"
    return f"Room {room} ({ROOMS[room]['name']}), {near}"


def room_sentences(room):
    """A room text split into sentences, so each one can be cited as a fact."""
    import re
    intro = ROOMS.get(room, {}).get("intro", "")
    return [s.strip() for s in re.split(r"(?<=[.;])\s+(?=[A-Z])", intro) if s.strip()]


def room_source(room):
    r = ROOMS.get(room, {})
    return f"{r.get('source', 'Room text')}, Room {room} ({r.get('name', '')})"
