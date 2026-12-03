"""Look up one object and ask about it.

    find     a name or inventory number -> the best matching objects on display
    photo    a photo of an object or its label -> what the model sees, then the best matches.
             The visitor confirms which object it is: the photo is never trusted on its own.
    open     an object -> its facts, its room, and a session for questions
    ask      a question -> an answer built only from the object's facts and its room text,
             as story text and fact references (the same checks as the story)

The photo is sent to the model once, to describe it; it is not stored.
"""

import base64
import re

import agent
import checks
import exhibition
import llm
import museum
import prompts
import templates
from session import Session
from story import render

MAX_PHOTO_BYTES = 4_000_000
PHOTO = re.compile(r"^data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)$")
SUGGESTIONS = ["Who made it?", "What was it used for?", "How did it come to the museum?"]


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


def open_object(sessions, inventory, age=None):
    """The object's page, and a session that keeps the questions and answers."""
    found = museum.get_objects([str(inventory)])
    if not found or not exhibition.room_of(found[0]["id"]):
        raise KeyError(inventory)
    o = found[0]
    s = Session("", age, 1, mode="ask")
    s.add([o])
    s.visited = [o["id"]]
    s.title = o["name"]
    sessions[s.id] = s
    room = exhibition.room_of(o["id"])
    facts = [{"id": f["id"], "text": f["text"], "source": o["source"]} for f in s.facts(o["id"])]
    return {"session": s.id, "object": card(o), "facts": facts,
            "room": {"room": room, "name": exhibition.ROOMS[room]["name"], "text": exhibition.ROOMS[room]["intro"],
                     "source": exhibition.room_source(room)},
            "suggestions": SUGGESTIONS}


def ask(s, question):
    question = re.sub(r"\s+", " ", str(question or "")).strip()[:300]
    if not question:
        raise ValueError("Ask a question.")
    inventory = s.visited[0]
    o = s.pool[inventory]
    room = exhibition.room_of(inventory)
    facts = s.facts(inventory) + s.room_facts(room)
    allowed = {inventory, f"room{room}"}

    def check(answer):
        return checks.check_segments(s, answer.get("answer"), allowed)

    answer, log = agent.run(s, prompts.ask_task(question, o["name"], facts), check, label=f"Question: {question}")
    if answer:
        segments = render(s, answer["answer"])
    else:
        useful = [f for f in s.facts(inventory) if not f["text"].startswith("It comes from")][:2]
        segments = [templates.story("Here is what the museum's records say about it.")] + render(
            s, [{"fact": f["id"]} for f in useful])
    s.history += [f"[visitor asks] {question}", "[you answered] " + " ".join(x["text"] for x in segments)]
    return {"answer": segments, "agent": agent.info(log)}
