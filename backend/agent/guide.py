"""The guide: an agent that walks through the visit with the visitor.

Its goal is a good visit around the visitor's interests. Each time the visitor says something
or reaches an object, one agent run:

  - reads what it needs with tools (search the collection, read an object's facts and room
    text, find unseen objects near the visitor),
  - answers from the museum's records only, as story text and fact references,
  - updates what it remembers about the visitor's interests,
  - suggests up to 2 objects to see next, close by, with a reason.

Code checks every reply: facts only from objects the agent read this visit, suggestions only to
objects on display the visitor hasn't seen, short text with no invented details. A reply that
fails goes back to the agent with the errors (agent.py); if it keeps failing, a template answers.

    start(age, interest)            -> a session, the greeting and first suggestions
    message(session, text, at)      -> the answer, what the visitor is looking at, and next stops
"""

import agent
import checks
import exhibition
import highlights
import llm
import prompts
from session import Session
from story import render
from tools import GUIDE_TOOLS, nearby, summary

MAX_NEXT = 2
MAX_CALLS = 7      # model calls per turn: the guide may read a few objects before it answers


def start(sessions, age=None, interest=""):
    s = Session(str(interest or "").strip()[:100], highlights.age_group(age), 0, mode="guide")
    s.interests = [s.interest] if s.interest else []
    s.focus = None
    sessions[s.id] = s
    return {"session": s.id, "exhibition": highlights.plan(),
            "photo_available": llm.configured()} | message(s, "", None, opening=True)


def message(s, text, at, opening=False):
    text = " ".join(str(text or "").split())[:400]
    if at:
        arrive(s, str(at))
    if not (text or at or opening):
        raise ValueError("Say something, or pick an object.")

    field = question_field(text)
    named = highlights.named_object(text) if text and not field else None
    if named:
        s.add([highlights.object_data(named)])
        s.focus = named
        s.read.add(named)
    here = s.here()
    current = s.pool.get(s.focus)
    looking = None
    if current:                       # what they're standing at, so questions about "it" need no tool
        room = exhibition.room_of(current["id"])
        looking = summary(current) | {"facts": s.facts(current["id"]), "room_text": s.room_facts(room)}
    topic = " ".join(s.interests) or s.interest or "highlights of the collection"
    candidates = nearby(s, topic + (" " + text if text else ""), 6)

    def check(answer):
        return check_reply(s, answer, need_fact=bool(at), visitor_said=text)

    task = prompts.guide_task(text, looking, candidates, opening, arrived=bool(at) and not text)
    label = "Greeting" if opening else f"Visitor at {at}" if at and not text else f"Visitor: {text or at}"
    # The researched object introduction and the guide's own questions have
    # predictable answers. Let the agent handle free-form follow-ups.
    if opening or at or field or not llm.configured():
        answer, log = None, None
    else:
        answer, log = agent.run(s, task, check, label, tools=GUIDE_TOOLS, max_calls=MAX_CALLS)

    if answer:
        segments = render(s, answer["answer"])
        fields = tuple(highlights.FACT_LABELS)
        for index, segment in enumerate(answer["answer"]):
            inventory, _, number = str(segment.get("fact", "")).partition("#")
            if inventory in highlights.RECORDS:
                segments[index] = guide_fact(s, inventory, fields[int(number) - 1])
        s.interests = [str(i).strip() for i in answer.get("interests") or s.interests][:5]
        nexts = [{"object": n["object"], "why": n["why"].strip()} for n in answer.get("next") or []]
    else:
        segments, nexts = curated_answer(s, text, current, candidates, opening)

    s.history += [*([f"[visitor] {text}"] if text else []),
                  "[guide] " + " ".join(x["text"] for x in segments),
                  *(f"[suggested {n['object']}: {s.pool[n['object']]['name']}]" for n in nexts)]
    return {"answer": segments, "at": card(s, s.pool[s.at]) if at else None,
            "next": [next_card(s, n, here) for n in nexts], "interests": s.interests,
            "focus": s.focus, "questions": follow_ups(s.age) if s.focus else [],
            "seen": len(s.visited)} | ({"agent": agent.info(log)} if log else {})


def arrive(s, inventory):
    """The visitor is at an object: it becomes what they're looking at, and their room."""
    if inventory not in highlights.RECORDS:
        raise KeyError(inventory)
    if inventory not in s.pool:
        s.add([highlights.object_data(inventory)])
    s.at = inventory
    s.focus = inventory
    s.read.add(inventory)
    if inventory not in s.visited:
        s.visited.append(inventory)


def check_reply(s, answer, need_fact, visitor_said=""):
    rooms = {exhibition.room_of(i) for i in s.read if exhibition.room_of(i)}
    allowed = s.read | {f"room{r}" for r in rooms}
    # Words the guide may use besides the objects' own data: the visitor's question, the room texts it read
    given = " ".join([visitor_said] + [" ".join(exhibition.room_sentences(r)) for r in rooms])
    errors = checks.check_segments(s, answer.get("answer"), allowed, min_facts=1 if need_fact else 0,
                                   also_given=given)
    interests = answer.get("interests")
    if not isinstance(interests, list) or len(interests) > 5 or any(len(str(i).split()) > 4 for i in interests):
        errors.append("'interests' must be a list of at most 5 short topics (max 4 words each).")
    nexts = answer.get("next")
    if not isinstance(nexts, list) or len(nexts) > MAX_NEXT:
        errors.append(f"'next' must be a list of 0 to {MAX_NEXT} suggestions.")
        return errors
    objects = [n.get("object") for n in nexts if isinstance(n, dict)]
    if len(set(objects)) != len(nexts):
        errors.append("Each suggestion in 'next' must be a different object.")
    for n in nexts:
        inv = n.get("object") if isinstance(n, dict) else None
        if inv not in s.pool or not exhibition.room_of(inv) or inv in s.visited:
            errors.append(f"Suggestion {n!r} must be an object on display the visitor hasn't seen "
                          f"(from the candidates or find_nearby).")
            continue
        why = str(n.get("why", "")).strip()
        room_text = " ".join(exhibition.room_sentences(exhibition.room_of(inv)))
        errors += checks.check_text(why, [s.pool[inv]], what="reason", max_words=16, also_given=given + " " + room_text)
        errors += checks.check_looks(why, s.pool[inv], what="reason")
    return errors


QUESTIONS = {
    "child": {"What can I spot?": "look", "Where is it from?": "origin", "Tell me a fun detail": "detail"},
    "teen": {"What should I notice?": "look", "What's the backstory?": "context", "Surprise me": "detail"},
    "adult": {"What's the historical context?": "context", "Where and when was it made?": "catalogue",
              "What detail is easy to miss?": "detail"},
}


def follow_ups(age):
    return [{"id": field, "label": label} for label, field in QUESTIONS[age].items()]


def follow_up(s, inventory, field):
    if not isinstance(field, str) or field not in QUESTIONS[s.age].values():
        raise ValueError("Choose one of the guide’s questions.")
    if inventory != s.focus or inventory not in highlights.RECORDS:
        raise ValueError("Choose an object before asking a follow-up.")
    return {"answer": [guide_fact(s, inventory, field)]}


def question_field(text):
    return next((field for questions in QUESTIONS.values() for question, field in questions.items()
                 if question.casefold() == text.casefold()), None)


def curated_answer(s, text, current, candidates, opening):
    """Answer from the compact catalogue, including when the language model is offline."""
    if opening:
        greetings = {
            "child": "Pick something to go and see. I’ll give you a detail to look for and tell you what we know about it.",
            "teen": "Pick a stop and see what jumps out. Ask me how it was made or what the label leaves open.",
            "adult": "Choose a stop or name an object. I can share where it came from, what it was made of, and the history behind it.",
        }
        segments = [{"kind": "story", "text": greetings[s.age]}]
    else:
        if text and not question_field(text):
            matches = highlights.search(text, 1, require_match=True)
            if matches and current is None:
                s.add(matches)
                s.focus = matches[0]["id"]
                current = matches[0]
        if current:
            segments = object_answer(s, current, text)
        else:
            segments = [{"kind": "story", "text": "Try asking about a named object, or choose one of these stops."}]
    nexts = [{"object": c["inventory"], "why": highlights.RECORDS[c["inventory"]]["clue"]}
             for c in candidates[:MAX_NEXT]]
    return segments, nexts


def visitor_topics(s):
    return highlights.words(" ".join(s.interests))


def guide_fact(s, inventory, field):
    return highlights.fact_for_visitor(inventory, field, s.age, visitor_topics(s))


def object_answer(s, current, text):
    field = question_field(text)
    if text and not field:
        low = text.casefold()
        if "where" in low and "when" not in low:
            field = "origin"
        elif any(word in low for word in ("when", "material", "made of", "who made", "how old")):
            field = "catalogue"
        elif any(word in low for word in ("spot", "look", "see", "show")):
            field = "look"
        elif any(word in low for word in ("fun", "surpris", "size", "tall", "weigh", "detail")):
            field = "detail"
        elif any(word in low for word in ("why", "histor", "used", "use ", "mean", "context", "what is")):
            field = "context"
    defaults = {"child": ("look", "detail"), "teen": ("look", "context"), "adult": ("context", "detail")}
    inventory = current["id"]
    fields = defaults[s.age]
    if field:
        fields = (field,)
    elif not text:
        metadata = highlights.RECORDS[inventory]["guide"]
        interest = visitor_topics(s)
        lead = fields[0]
        follow = max((name for name in ("detail", "context", "look") if name != lead),
                     key=lambda name: (len(interest & highlights.words(" ".join(metadata[name]["topics"]))),
                                       name == fields[1]))
        fields = (lead, follow)
    return [guide_fact(s, inventory, name) for name in fields]


def card(s, o):
    room = exhibition.room_of(o["id"])
    return {"id": o["id"], "name": o["name"], "place": o.get("place"), "date": o.get("date"), "url": o.get("url"),
            "image_url": o.get("image_url"), "room": room,
            "room_name": exhibition.ROOMS[room].get("short") or exhibition.ROOMS[room]["name"]}


def next_card(s, n, here):
    """A suggested stop with the way there from the visitor's room."""
    o = s.pool[n["object"]]
    room = exhibition.room_of(o["id"])
    d = exhibition.distance(here, room)
    near = "this room" if d == 0 else "next room" if d == 1 else f"{d} rooms away"
    return card(s, o) | {"why": n["why"], "near": near, "from_room": here,
                         "steps": exhibition.steps(here, o["id"])}
