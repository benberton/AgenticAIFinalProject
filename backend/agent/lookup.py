"""Find an object the visitor is looking at, by name or photo.

    find     a name or inventory number -> the best matching objects on display
    photo    a photo of an object or its label -> what the model sees, then the best matches.
             The visitor confirms which object it is: the photo is never trusted on its own.

The guide (guide.py) then tells the visitor about the object they picked and answers questions.

The photo is sent to the model once, to describe it; it is not stored.
"""

import base64
import re

import exhibition
import llm
import museum
import prompts

MAX_PHOTO_BYTES = 4_000_000
PHOTO = re.compile(r"^data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)$")


def card(o):
    """An object as the search results show it."""
    room = exhibition.room_of(o["id"])
    return {"id": o["id"], "name": o["name"], "place": o.get("place"), "date": o.get("date"),
            "image_url": o.get("image_url"), "room": room,
            "room_name": exhibition.ROOMS[room].get("short") if room else None}


def find(query, k=5):
    query = str(query or "").strip()[:200]
    if not query:
        return []
    exact = museum.get_objects([query])            # an inventory number, e.g. "RJP 4018.1"
    found = exact or museum.story_objects(query, k, only=exhibition.objects())
    return [card(o) for o in found if exhibition.room_of(o["id"])][:k]


def photo(data_url):
    """What the model sees in the photo, and the objects on display that match it best."""
    m = PHOTO.match(str(data_url or ""))
    if not m or len(m.group(2)) * 3 // 4 > MAX_PHOTO_BYTES:
        raise ValueError("Send a JPEG, PNG or WebP photo under 4 MB.")
    base64.b64decode(m.group(2), validate=True)     # rejects anything that isn't base64
    if not llm.configured():
        raise ValueError("Photo look-up needs the language model, which is not configured.")

    reply = llm.chat([{"role": "user", "content": [
        {"type": "text", "text": prompts.PHOTO_TASK},
        {"type": "image_url", "image_url": {"url": data_url}}]}], json_mode=True)
    seen = llm.parse_json(reply.get("content")) or {}
    label = str(seen.get("label_text") or "").strip()[:300]
    describe = str(seen.get("describe") or "").strip()[:300]
    if seen.get("museum_object") is False and not label:
        return {"read": describe, "objects": []}
    return {"read": describe or label, "objects": find(" ".join(x for x in (label, describe) if x), k=4)}
