"""Find an object the visitor is looking at, by name or photo.

    find     a name or inventory number -> the best matching objects on display
    photo    a photo of an object or its label -> what the model sees, then the best matches.
             The model gets the guide's objects and picks the ones in the photo; if it picks
             none, its description is searched by words. The visitor confirms which object it
             is: the photo is never trusted on its own.

The guide (guide.py) then tells the visitor about the object they picked and answers questions.

The photo is sent to the model once, to describe it; it is not stored.
"""

import base64
import re

import exhibition
import collection
import llm
import prompts

MAX_PHOTO_BYTES = 4_000_000
MAX_MATCHES = 8        # photos to choose from: the visitor picks theirs by eye
SHORT_LOOKS = 8        # words of an object's look in the whole floor's list
PHOTO = re.compile(r"^data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)$")


def card(o):
    """An object as the app shows it: in search results, at an object and as a next stop."""
    room = exhibition.room_of(o["id"])
    return {"id": o["id"], "name": o["name"], "place": o.get("place"), "date": o.get("date"),
            "url": o.get("url"), "image_url": o.get("image_url"), "room": room,
            "room_name": (exhibition.ROOMS[room].get("short") or exhibition.ROOMS[room]["name"]) if room else None}


def find(query, k=5):
    query = str(query or "").strip()[:200]
    if not query:
        return []
    by_number = [o for i, o in collection.objects().items() if i.casefold() == query.casefold()]
    if by_number:                                   # an inventory number, e.g. "RJP 4018.1"
        return [card(o) for o in by_number]
    # An exact name first, then other objects whose words match
    return [card(o) for o in collection.find(query, k, require_match=True)]


def photo(data_url, room=None, confirmed=False, anywhere=False):
    """What the model sees in the photo, and the objects on display that match it best.

    The model compares the photo with the objects in the visitor's room and the rooms next to it:
    few look-alikes and a short list. Without a room, or when the app's room gave no clear match,
    the reply asks the visitor which room they are in ({"ask_room": true, ...}); the app then sends
    the photo again with the room they chose (confirmed=True), or with anywhere=True if they are
    not sure, which compares it with the whole floor in brief."""
    m = PHOTO.match(str(data_url or ""))
    if not m or len(m.group(2)) * 3 // 4 > MAX_PHOTO_BYTES:
        raise ValueError("Send a JPEG, PNG or WebP photo under 4 MB.")
    base64.b64decode(m.group(2), validate=True)     # rejects anything that isn't base64
    if not llm.configured():
        raise ValueError("Photo look-up needs the language model, which is not configured.")

    def look(objects, numbered=False):
        # The whole floor's list goes by number (1, 2, …) instead of inventory number: fewer tokens.
        ids = {str(n): inv for n, (inv, _) in enumerate(objects, 1)} if numbered else {}
        listed = [(n, text) for n, (_, text) in zip(ids, objects)] if numbered else objects
        reply = llm.chat([{"role": "user", "content": [
            {"type": "text", "text": prompts.photo_task(listed)},
            {"type": "image_url", "image_url": {"url": data_url}}]}], json_mode=True)
        seen = llm.parse_json(reply.get("content")) or {}
        if numbered and isinstance(seen.get("matches"), list):
            seen["matches"] = [ids.get(str(n).strip(), "") for n in seen["matches"]]
        return seen

    near = None if anywhere else nearby_rooms(room)
    if anywhere:
        seen = look(choices(short=True), numbered=True)
    elif not near:
        return ask_room()
    else:
        seen = look(choices(near))
        read = str(seen.get("label_text") or "")
        exact = any(read and inventory_in(i, read) for i in collection.objects())   # a label's number
        unsure = (seen.get("museum_object") is not False and not exact
                  and (not seen.get("matches") or seen.get("in_list") is False))
        if unsure and not confirmed:   # the app's room may be out of date: ask the visitor
            return ask_room(str(seen.get("describe") or "").strip()[:300])
    label = str(seen.get("label_text") or "").strip()[:300]
    describe = str(seen.get("describe") or "").strip()[:300]
    if seen.get("museum_object") is False and not label:
        return {"read": describe, "objects": []}
    # An inventory number read on a label is exact; then the model's picks; then word matches.
    on_label = [i for i in collection.objects() if label and inventory_in(i, label)]
    picked = list(dict.fromkeys(on_label + [i for i in map(str, seen.get("matches") or [])
                                            if collection.known(i)]))[:MAX_MATCHES]
    objects = [card(collection.get(i)) for i in picked]
    for o in find(label, k=MAX_MATCHES) + find(describe, k=MAX_MATCHES):
        if len(objects) < MAX_MATCHES and o["id"] not in {x["id"] for x in objects}:
            objects.append(o)
    return {"read": describe or label, "objects": objects}


def inventory_in(inventory, text):
    """Whether a label's text has this inventory number, e.g. "RJP 4018.1" or "rjp4018.1"."""
    pattern = r"\s*".join(re.escape(part) for part in inventory.casefold().split())
    return re.search(rf"(?<!\w){pattern}(?![\w.]*\d)", text.casefold()) is not None


def ask_room(read=""):
    """The reply that asks which room the visitor is in, with the rooms to choose from."""
    rooms = [{"id": r, "name": exhibition.ROOMS[r].get("short") or exhibition.ROOMS[r]["name"]}
             for r in exhibition.STORY_ROOMS]
    return {"ask_room": True, "read": read, "rooms": rooms, "objects": []}


def nearby_rooms(room):
    """The objects in the visitor's room and the rooms next to it, or None if the room is unknown."""
    if room not in exhibition.ROOMS:
        return None
    return {i for i in collection.objects()
            if exhibition.room_of(i) and exhibition.distance(room, exhibition.room_of(i)) <= 1}


def choices(only=None, short=False):
    """The objects on display (or only those given), each as one line the model can compare a photo
    with. Short lines (the whole floor's) keep within the token budget: the name and the first words
    of what it looks like."""
    def line(o):
        if short:
            looks = " ".join((o.get("hint") or "").split()[:SHORT_LOOKS])
            return f'{o["name"]}: {looks}' if looks else o["name"]
        details = dict.fromkeys([o.get("kind"), collection.material(o), o.get("culture"), o.get("place")])
        hint = f' {o["hint"].rstrip(".")}.' if o["hint"] else ""
        return f'{o["name"]} ({", ".join(d for d in details if d)}).{hint}'
    return [(inv, line(o)) for inv, o in collection.objects().items() if only is None or inv in only]
