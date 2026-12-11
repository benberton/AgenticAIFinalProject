"""The guide: walks through the visit with the visitor, about the objects on display.

Code answers what it can without a model, from the museum database (collection.py):
  - the greeting, arriving at an object, and naming one ("tell me about the jade turtle pendant")
    show the object's stored text;
  - "I see a turtle bowl" shows the objects that fit, as photo cards: the visitor picks one.

Everything else goes to one agent run (agent.py), with the prompt in prompts.guide_system_prompt.
The agent reads what it needs with tools, answers from the museum's records as story text and
fact references (Wikipedia background in its own box when the records don't cover a question),
updates the visitor's interests, and suggests what to see: up to 2 next stops, or up to 4
recommendation cards when the visitor asks what to see.

Code checks every reply (check_reply): facts only from objects the agent read, suggestions only
of unseen objects on display, short own text with no invented details. A reply that fails goes
back to the agent with the errors; if it keeps failing, or there is no model, the stored text answers.

    start(sessions, interest)       -> a session, the greeting and first suggestions
    message(session, text, at)      -> the answer, the object the visitor is at, and what to see
"""

import difflib
import re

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
MAX_PICKS = 4      # objects recommended in the answer, when the visitor asks what to see
MAX_CALLS = 7      # model calls per turn: the guide may read a few objects before it answers
TOKEN_BUDGET = (6000, 400)   # input and output tokens per visitor message, all calls together


def start(sessions, interest=""):
    """One guide for every visitor: its tone adapts to how they write, not to an age they pick."""
    s = Session(str(interest or "").strip()[:100], None, 0, mode="guide")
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

    named = collection.named_in(text) if text else None
    if named:
        s.add([collection.get(named)])
        s.focus = named
        s.read.add(named)
    here = s.here()
    current = s.pool.get(s.focus)
    topic = " ".join(s.interests) or s.interest     # none: the must-see objects, closest first
    wants = asks_what_to_see(text) and not named
    asked = wanted_topic(text) if wants else ""
    # Asking what to see: objects for what they asked about; else for their interests and question
    like = current["name"] if wants and current and not asked else ""     # "anything like this?"
    candidates = (by_age(s, AGE.search(text).group(1), 8) if AGE.search(text)
                  else nearby(s, asked or f"{topic} {like} {text}".strip(), 8 if wants else 6))

    seeing = sees(text) if text and not named and not wants else ""
    if seeing:                                      # "I see a turtle bowl": which one? They pick, then arrive
        choices = which_one(seeing)
        if choices:
            s.history += [f"[visitor] {text}", "[guide] Which one is it?"]
            return {"ask": "Which one are you looking at?", "read": seeing,
                    "objects": [card(o) for o in choices]}

    answer = None
    if text and llm.configured():     # the visitor's own question
        answer = ask_agent(s, text, current, candidates)
    if answer:
        picks = [{"object": n["object"], "why": n["why"].strip()} for n in answer.get("picks") or []]
        if current and not wants and not ELSEWHERE.search(text):
            picks = []                              # a question about the object in view: answer it, no cards
        # Asked what to see, and the model suggested objects whose reasons all failed the checks: the
        # closest fits instead. If it suggested none on purpose ("there is no dog on display"), none.
        if wants and not picks and answer.get("picks_offered"):
            picks = [{"object": c["inventory"], "why": collection.clue(s.pool[c["inventory"]])}
                     for c in candidates[:MAX_PICKS]]
        # With cards, the cards are the answer: object facts above them would read as one more,
        # unnamed object. Room texts stay, they say where the cards are.
        segments = render(s, [x for x in answer["answer"]
                              if not picks or not x.get("fact") or str(x["fact"]).startswith("room")])
        if picks:                                   # the cards name the objects: the intro is one sentence
            segments = [x | {"text": first_sentence(x["text"])} if x["kind"] == "story" else x
                        for x in segments][:2]
        segments = [x for x in segments if x["kind"] != "fact" or x["text"] not in s.facts_shown]
        interests = answer.get("interests") if isinstance(answer.get("interests"), list) else s.interests
        s.interests = [" ".join(str(i).split()[:4]) for i in interests if str(i).strip()][:5]
        nexts = [{"object": n["object"], "why": n["why"].strip()} for n in answer.get("next") or []]
    elif wants:                                     # no model: the closest fits, from the database
        segments = [{"kind": "story", "text": f"Here are objects on this floor for “{asked}”."
                                              if asked else "Here are objects on this floor to look for."}]
        picks = [{"object": c["inventory"], "why": collection.clue(s.pool[c["inventory"]])}
                 for c in candidates[:MAX_PICKS]]
        nexts = []
    else:
        segments = stored_answer(s, text, current, opening, named)
        nexts = [{"object": c["inventory"], "why": collection.clue(s.pool[c["inventory"]])}
                 for c in candidates[:MAX_NEXT]]
        picks = []
    if picks:                                       # the recommendations are where to go next
        nexts = []

    s.facts_shown |= {x["text"] for x in segments if x["kind"] == "fact"}
    s.history += [*([f"[visitor] {text}"] if text else []),
                  "[guide] " + " ".join(x["text"] for x in segments),
                  *(f"[suggested {n['object']}: {s.pool[n['object']]['name']}]" for n in picks + nexts)]
    return {"answer": segments, "at": card(s.pool[s.at]) if at else None,
            "next": [next_card(s, n, here) for n in nexts],
            "picks": [next_card(s, n, here) for n in picks], "interests": s.interests,
            "focused": bool(s.focus),
            "seen": len(s.visited)} | ({"agent": answer["agent"]} if answer else {})


def ask_agent(s, text, current, candidates):
    """One agent run for the visitor's own question; None if it found no answer that passes the checks."""
    looking = None
    if current:                       # what they're looking at, so questions about "it" need no tool
        room = exhibition.room_of(current["id"])
        looking = summary(current) | {"facts": s.facts(current["id"]), "room_text": s.room_facts(room)}
    s.searches = 0                    # Wikipedia searches in this answer (tools.MAX_SEARCHES)
    task = prompts.guide_task(text, looking, candidates)
    answer, log = agent.run(s, task, lambda a: check_reply(s, a, visitor_said=text),
                            f"Visitor: {text}", tools=GUIDE_TOOLS, max_calls=MAX_CALLS, budget=TOKEN_BUDGET)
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


# "the oldest thing here?": a meaning search can't sort by age, so these are sorted by date
AGE = re.compile(r"\b(oldest|earliest|most ancient|newest|youngest|latest|most recent)\b", re.I)


def by_age(s, word, k):
    """Unseen objects on display, oldest first (or newest first)."""
    newest = word.casefold() in ("newest", "youngest", "latest", "most recent")
    dated = [o for i, o in collection.objects().items() if i not in s.visited and collection.year(o) is not None]
    dated.sort(key=lambda o: (-collection.year(o) if newest else collection.year(o), collection.rank(o)))
    found = dated[:k]
    s.add(found)
    here = s.here()
    return [summary(o) | {"where": exhibition.where_label(here, o["id"])} for o in found]


def check_reply(s, answer, visitor_said=""):
    """Errors that send the reply back to the model. Suggestions whose reason fails a check are
    dropped from `answer` instead: a weak suggestion shouldn't cost a good answer."""
    # A segment with two kinds in it ({"story": …, "fact": …}) is split by code, not sent back.
    if isinstance(answer.get("answer"), list):
        answer["answer"] = [{kind: x[kind], **({"source": x["source"]} if kind == "background" and "source" in x else {})}
                            for x in answer["answer"]
                            for kind in (("story", "fact", "background") if isinstance(x, dict) else ())
                            if kind in x] + [x for x in answer["answer"] if not isinstance(x, dict)]
    checked = answer
    if answer.get("picks"):                 # only the intro's first sentence is shown with cards
        checked = answer | {"answer": [x | {"story": first_sentence(str(x["story"]))}
                                       if isinstance(x, dict) and "story" in x else x
                                       for x in answer.get("answer") or []]}
    rooms = {exhibition.room_of(i) for i in s.read if exhibition.room_of(i)}
    allowed = s.read | {f"room{r}" for r in rooms}
    # Words the guide may use besides the objects' own data: the visitor's question, the room texts it read
    given = " ".join([visitor_said] + [" ".join(exhibition.room_sentences(r)) for r in rooms])
    shown = {exhibition.room_of(i) for i in s.pool} - {None}     # rooms of objects the agent was given
    errors = checks.check_segments(s, checked.get("answer"), allowed, min_facts=0, also_given=given, rooms=shown)
    segments = checked.get("answer") if isinstance(checked.get("answer"), list) else []
    if segments and not (isinstance(segments[0], dict) and "story" in segments[0]):
        errors.append("Start with your own answer to the question, {\"story\": \"...\"}, in 1 or 2 sentences; "
                      "the facts come after it to back it up.")
    for key, most in (("next", MAX_NEXT), ("picks", MAX_PICKS)):
        stops = answer.get(key, [])
        if not isinstance(stops, list) or len(stops) > most:
            errors.append(f"'{key}' must be a list of 0 to {most} suggestions.")
            continue
        if key == "picks":
            answer["picks_offered"] = len(stops)
        answer[key] = [n for n in stops if not stop_errors(s, n, given)]
        if len({n["object"] for n in answer[key]}) != len(answer[key]):
            errors.append(f"Each suggestion in '{key}' must be a different object.")
    return errors


def stop_errors(s, n, given):
    """A suggested object: on display, not seen yet, with a short reason that invents nothing."""
    inv = n.get("object") if isinstance(n, dict) else None
    if inv not in s.pool or not exhibition.room_of(inv) or inv in s.visited:
        return ["not an unseen object on display"]
    why = str(n.get("why", "")).strip()
    room_text = " ".join(exhibition.room_sentences(exhibition.room_of(inv)))
    known = f"{given} {room_text} {s.pool[inv].get('date', '')}"
    return (checks.check_text(why, [s.pool[inv]], what="reason", max_words=16, also_given=known,
                              rooms={exhibition.room_of(inv)})
            + checks.check_looks(why, s.pool[inv], what="reason"))


ARRIVAL = "Here is what the museum says about it."
FIRST_LOOK = ("look", "context")
GREETING = ("Choose a stop below, or ask me about any object on this floor: where it comes from, "
            "how it was made, and the story behind it.")


# Asking what to see, e.g. "anything with dragons?", "what should I look at next?"
WHAT_TO_SEE = re.compile(
    r"\b(recommend\w*|suggest\w*|what (else )?(should|can|could|do) i (see|look|visit)|what to (see|look)"
    r"|where (can|do|could) i (find|see)|where (are|is) the|show me|(is|are) there (any|other|more)|anything (with|about|like|on)"
    r"|(something|objects?|things?) (with|about|like|on)|\bwant\w* (?:to see )?\w+ (with|about|like|showing)|worth (seeing|a look)|must.?see|look at next|any\b.*\b(see|look at|find)|what else"
    r"|(other|more|some|similar) (objects?|things?|pieces?|works?)|(want|like|trying) to (find|see)|(objects?|things?) (i|we) (could|can|should|might))\b",
    re.I)
ASKING_WORDS = set("recommend recommendation suggest suggestion see look visit find show anything something "
                   "object thing else other more next worth must any here floor museum should could like interested one some similar piece work".split())


# Words that point away from the object in view ("where are the others?", "anything similar?")
ELSEWHERE = re.compile(r"\b(other|others|more|similar|else|where|which|any|oldest|newest|earliest|latest)\b", re.I)


# The visitor says what they're in front of: "I see a turtle bowl", "I'm at the horse"
SEES = re.compile(r"\b(?:i (?:can |now )?see|and see|seeing|looking at|in front of|standing (?:at|by|next to)"
                  r"|i'?m at|i am at|i found|there'?s)\s+(?:an?|the|this|some|one)?\s*([^.?!,]{3,60})", re.I)
MAX_CHOICES = 4


def sees(text):
    m = SEES.search(text or "")
    return m.group(1).strip() if m else ""


def which_one(description):
    """The objects on display that fit what the visitor sees, best first: those sharing most
    words with it, then closest in meaning."""
    found = collection.find(description, 40)
    said = collection.words(description)
    named = lambda o: len(said & collection.words(" ".join([o["name"], *o["aliases"]])))
    return sorted(found, key=lambda o: (-named(o), -collection.fit(o, description)))[:MAX_CHOICES]


def asks_what_to_see(text):
    return bool(text and WHAT_TO_SEE.search(text))


def wanted_topic(text):
    """What a visitor asking for recommendations wants to see: "anything with dragons?" -> "dragons".
    Typos of the asking words ("somethign") are dropped too."""
    asking = {w.removesuffix("s") for w in ASKING_WORDS}
    def topical(w):
        found = collection.words(w)
        return bool(found - asking) and not difflib.get_close_matches(w.casefold(), asking, n=1, cutoff=0.8)
    return " ".join(w for w in re.findall(r"[^\W_]+", text) if topical(w))


def first_sentence(text, most=35):
    """The intro above recommendation cards: its first sentence, and the second too if both are
    short ("There's no dog on display. These animal figures come closest.")."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    two = " ".join(parts[:2])
    return two if len(parts) > 1 and len(two.split()) <= most else parts[0]


def stored_answer(s, text, current, opening, named=None):
    """The answer from the objects' stored guide text: no model needed."""
    if opening:
        return [{"kind": "story", "text": GREETING}]
    first_look = [entry for f in FIRST_LOOK for entry in collection.fact(current, f)] if current else []
    if not text:                                    # arriving at it
        return [{"kind": "story", "text": ARRIVAL}, *first_look]
    if named:                                       # the visitor named it
        return [{"kind": "story", "text": f"{current['name']}. {ARRIVAL}"}, *first_look]
    if current:                                     # the model couldn't answer the visitor's question
        return [{"kind": "story", "text": f"I can’t answer that just now. Here is what I know about the "
                                          f"{current['name']}."}, *first_look]
    if llm.configured():                            # the model couldn't answer, and no object is in view
        return [{"kind": "story", "text": "I can’t answer that just now. Try asking again, or ask about one "
                                          "of these stops."}]
    found = collection.find(text, 1, require_match=True)    # no model: find the object by its words
    if not found:
        return [{"kind": "story", "text": "Try asking about a named object, or choose one of these stops."}]
    s.add(found)
    s.focus = found[0]["id"]
    return [{"kind": "story", "text": f"{found[0]['name']}. {ARRIVAL}"},
            *(entry for f in FIRST_LOOK for entry in collection.fact(found[0], f))]


def next_card(s, n, here):
    """A suggested stop with the way there from the visitor's room."""
    o = s.pool[n["object"]]
    room = exhibition.room_of(o["id"])
    d = exhibition.distance(here, room)
    near = "this room" if d == 0 else "next room" if d == 1 else f"{d} rooms away"
    return card(o) | {"why": n["why"], "near": near, "from_room": here,
                         "steps": exhibition.steps(here, o["id"])}
