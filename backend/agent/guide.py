"""The guide: walks through the visit with the visitor, about the objects on display.

Every object has guide text in the museum database (collection.py). The greeting, arriving at an
object and the suggested questions are answered from it, with no model call. The visitor's own
questions go to an agent run, whose goal is a good visit around the visitor's interests:

  - reads what it needs with tools (search the collection, read an object's facts and room
    text, find unseen objects near the visitor),
  - answers from the museum's records only, as story text and fact references,
  - updates what it remembers about the visitor's interests,
  - suggests up to 2 objects to see next, close by, with a reason.

Code checks every reply: facts only from objects the agent read this visit, suggestions only to
objects on display the visitor hasn't seen, short text with no invented details. A reply that
fails goes back to the agent with the errors (agent.py); if it keeps failing, or there is no
model, the object's stored text answers.

    start(age, interest)            -> a session, the greeting and first suggestions
    message(session, text, at)      -> the answer, what the visitor is looking at, and next stops
"""

import agent
import checks
import collection
import exhibition
import llm
import prompts
from lookup import card
from session import Session
from story import render
from tools import GUIDE_TOOLS, nearby, summary

MAX_NEXT = 2
MAX_CALLS = 7      # model calls per turn: the guide may read a few objects before it answers


def start(sessions, age=None, interest=""):
    s = Session(str(interest or "").strip()[:100], collection.age_group(age), 0, mode="guide")
    s.interests = [s.interest] if s.interest else []
    sessions[s.id] = s
    return {"session": s.id, "exhibition": exhibition.PLAN,
            "photo_available": llm.configured()} | message(s, "", None, opening=True)


def message(s, text, at, opening=False):
    text = " ".join(str(text or "").split())[:400]
    if at:
        arrive(s, str(at))
    if not (text or at or opening):
        raise ValueError("Say something, or pick an object.")

    field = question_field(text)            # one of the suggested questions
    named = collection.named_in(text) if text and not field else None
    if named:
        s.add([collection.get(named)])
        s.focus = named
        s.read.add(named)
    here = s.here()
    current = s.pool.get(s.focus)
    topic = " ".join(s.interests) or s.interest     # none: the must-see objects, closest first
    candidates = nearby(s, f"{topic} {text}".strip(), 6)

    answer = None
    if text and not field and llm.configured():     # the visitor's own question
        answer = ask_agent(s, text, current, candidates)
    if answer:
        segments = render(s, answer["answer"])
        s.interests = [str(i).strip() for i in answer.get("interests") or s.interests][:5]
        nexts = [{"object": n["object"], "why": n["why"].strip()} for n in answer.get("next") or []]
    else:
        segments = stored_answer(s, text, field, current, opening, named)
        nexts = [{"object": c["inventory"], "why": collection.clue(s.pool[c["inventory"]])}
                 for c in candidates[:MAX_NEXT]]

    s.history += [*([f"[visitor] {text}"] if text else []),
                  "[guide] " + " ".join(x["text"] for x in segments),
                  *(f"[suggested {n['object']}: {s.pool[n['object']]['name']}]" for n in nexts)]
    return {"answer": segments, "at": card(s.pool[s.at]) if at else None,
            "next": [next_card(s, n, here) for n in nexts], "interests": s.interests,
            "questions": follow_ups(s.age) if s.focus else [],
            "seen": len(s.visited)} | ({"agent": answer["agent"]} if answer else {})


def ask_agent(s, text, current, candidates):
    """One agent run for the visitor's own question; None if it found no answer that passes the checks."""
    looking = None
    if current:                       # what they're looking at, so questions about "it" need no tool
        room = exhibition.room_of(current["id"])
        looking = summary(current) | {"facts": s.facts(current["id"]), "room_text": s.room_facts(room)}
    task = prompts.guide_task(text, looking, candidates)
    answer, log = agent.run(s, task, lambda a: check_reply(s, a, visitor_said=text),
                            f"Visitor: {text}", tools=GUIDE_TOOLS, max_calls=MAX_CALLS)
    return answer | {"agent": agent.info(log)} if answer else None


def arrive(s, inventory):
    """The visitor is at an object: it becomes what they're looking at, and their room."""
    if not collection.known(inventory):
        raise KeyError(inventory)
    if inventory not in s.pool:
        s.add([collection.get(inventory)])
    s.at = inventory
    s.focus = inventory
    s.read.add(inventory)
    if inventory not in s.visited:
        s.visited.append(inventory)


def check_reply(s, answer, visitor_said=""):
    rooms = {exhibition.room_of(i) for i in s.read if exhibition.room_of(i)}
    allowed = s.read | {f"room{r}" for r in rooms}
    # Words the guide may use besides the objects' own data: the visitor's question, the room texts it read
    given = " ".join([visitor_said] + [" ".join(exhibition.room_sentences(r)) for r in rooms])
    errors = checks.check_segments(s, answer.get("answer"), allowed, min_facts=0,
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
    "child": {"What can I spot?": "look", "Where is it from?": "catalogue", "Tell me a fun detail": "detail"},
    "teen": {"What should I notice?": "look", "What's the backstory?": "context", "Surprise me": "detail"},
    "adult": {"What's the historical context?": "context", "Where and when was it made?": "catalogue",
              "What detail is easy to miss?": "detail"},
}


def follow_ups(age):
    return list(QUESTIONS[age])


def question_field(text):
    return next((field for questions in QUESTIONS.values() for question, field in questions.items()
                 if question.casefold() == text.casefold()), None)


GREETINGS = {
    "child": "Pick something to go and see. I’ll give you a detail to look for and tell you what we know about it.",
    "teen": "Pick a stop and see what jumps out. Ask me how it was made or what the label leaves open.",
    "adult": "Choose a stop or name an object. I can share where it came from, what it was made of, and the history behind it.",
}
FIRST_LOOK = {"child": ("look", "detail"), "teen": ("look", "context"), "adult": ("context", "detail")}


def stored_answer(s, text, field, current, opening, named=None):
    """The answer from the objects' stored guide text: no model needed."""
    if opening:
        return [{"kind": "story", "text": GREETINGS[s.age]}]
    if field and current:                           # a suggested question
        return [{"kind": "story", "text": current["name"]}, *collection.fact(current, field)]
    first_look = [entry for f in FIRST_LOOK[s.age] for entry in collection.fact(current, f)] if current else []
    if not text:                                    # arriving at it
        return first_look
    if named:                                       # the visitor named it
        return [{"kind": "story", "text": current["name"]}, *first_look]
    if current:                                     # the model couldn't answer the visitor's question
        return [{"kind": "story", "text": f"I can’t answer that just now. Here is what I know about the "
                                          f"{current['name']}."}, *first_look]
    found = collection.find(text, 1, require_match=True)    # no model: find the object by its words
    if not found:
        return [{"kind": "story", "text": "Try asking about a named object, or choose one of these stops."}]
    s.add(found)
    s.focus = found[0]["id"]
    return [{"kind": "story", "text": found[0]["name"]},
            *(entry for f in FIRST_LOOK[s.age] for entry in collection.fact(found[0], f))]


def next_card(s, n, here):
    """A suggested stop with the way there from the visitor's room."""
    o = s.pool[n["object"]]
    room = exhibition.room_of(o["id"])
    d = exhibition.distance(here, room)
    near = "this room" if d == 0 else "next room" if d == 1 else f"{d} rooms away"
    return card(o) | {"why": n["why"], "near": near, "from_room": here,
                         "steps": exhibition.steps(here, o["id"])}
