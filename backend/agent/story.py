"""The four steps of a story. Each one:

  1. builds its task prompt (prompts.py),
  2. defines the checks its answer must pass (checks.py),
  3. runs the agent (agent.py),
  4. falls back to templates (templates.py) if the agent can't deliver.

    opening   -> the case: title, question, briefing, first object and its clue
    clue      -> the clue that leads the visitor to the lead they chose
    arrival   -> a guess the evidence settles, the evidence (museum facts), the deduction, 2 leads
    ending    -> the solution, built on the evidence, and a question to keep thinking about

On a tour (session.mode "tour") the same steps write a tour: the question is the tour's thread,
the briefing its introduction, and an arrival has no guess: the evidence comes with a short
commentary that links the stop to the thread.

They only read the session. server.py records what the visitor was actually shown.
"""

import random
import re

import agent
import checks
import exhibition
import museum
import prompts
import templates
from tools import summary


# Facts the label in the app already shows: not something a guess can teach.
LABEL_FACTS = ("It comes from", "It was made in", "It was made around", "It was made before",
               "It was made after", "It is dated", "It was made probably")


def write_opening(s):
    def check(answer):
        first = answer.get("first_object")
        errors = []
        title = str(answer.get("title", "")).strip()
        if not title or len(title.split()) > 7:
            errors.append("'title' must be 1-7 words.")
        errors += checks.check_text(answer.get("question"), what="question", max_words=16)
        errors += checks.check_text(answer.get("briefing"), what="briefing", max_words=70)
        if first not in s.pool or first not in exhibition.WHERE:
            errors.append("'first_object' must be an inventory number from the candidates.")
        elif wing_now and exhibition.wing(exhibition.room_of(first)) != wing_now:
            errors.append(f"'first_object' must be in the {wing_now} rooms: the case starts there.")
        else:
            errors += checks.check_text(answer.get("clue"), [s.pool[first]], what="clue", max_words=25)
            errors += checks.check_looks(str(answer.get("clue", "")), s.pool[first])
        return errors

    wing_now = next_wing(s, [])
    candidates = [c | {"facts": [f["text"] for f in s.facts(c["inventory"])][:6]} for c in nearby(s, [], limit=15)]
    rooms = {f"Room {r}": [f["id"] + ": " + f["text"] for f in s.room_facts(r)]
             for r in sorted({exhibition.room_of(c["inventory"]) for c in candidates})}
    task = (prompts.tour_opening_task if s.mode == "tour" else prompts.opening_task)(s.count, candidates, rooms, s.tour)
    answer, log = agent.run(s, task, check, label="Opening")

    if answer:
        return {"title": answer["title"].strip(), "question": answer["question"].strip(),
                "briefing": answer["briefing"].strip(), "first": answer["first_object"],
                "clue_text": answer["clue"].strip(), "agent": agent.info(log)}
    first = next(i for i in s.order if not wing_now or exhibition.wing(exhibition.room_of(i)) == wing_now)
    return templates.opening(s, s.mode) | {"first": first, "clue_text": templates.clue(s.pool[first]),
                                   "agent": agent.info(log)}


def write_clue(s, inventory):
    if inventory not in s.pool:
        s.add(museum.get_objects([inventory]))
    o = s.pool[inventory]

    def check(answer):
        clue = str(answer.get("clue", "")).strip()
        return checks.check_text(clue, [o], what="clue", max_words=25) + checks.check_looks(clue, o)

    nth = len(s.visited) + 1
    label = f"Clue for {inventory} (would be object {nth} of {s.count})"
    answer, log = agent.run(s, prompts.clue_task(inventory, summary(o)), check, label)

    text = answer["clue"].strip() if answer else templates.clue(o)
    return {"text": text, "agent": agent.info(log)}


def write_arrival(s, inventory, is_last):
    o = s.pool[inventory]
    tour = s.mode == "tour"
    visited = s.visited if inventory in s.visited else s.visited + [inventory]
    wing_next = next_wing(s, visited)
    candidates = [i for i in s.unvisited(visited)
                  if i in exhibition.WHERE and exhibition.wing(exhibition.room_of(i)) == wing_next]
    if not candidates:              # nothing left in that section: any unvisited object
        wing_next = None
        candidates = [i for i in s.unvisited(visited) if i in exhibition.WHERE]
    room = exhibition.room_of(inventory)
    used = {f for i, ids in s.evidence.items() if i != inventory for f in ids}   # evidence already collected
    facts = [f for f in s.facts(inventory) + (s.room_facts(room) if room else []) if f["id"] not in used]
    ids = {f["id"] for f in facts}
    want = min(2, len(candidates))           # offer 2 leads (fewer if not enough objects are left)

    # Facts the label already shows (place, date) can't be the answer to a guess.
    texts = {f["id"]: f["text"] for f in facts}
    learnable = {i for i, t in texts.items() if not t.startswith(LABEL_FACTS)}

    def check(answer):
        errors = []
        evidence = answer.get("evidence")
        if not isinstance(evidence, list) or not 1 <= len(evidence) <= 2 or not set(evidence) <= ids:
            errors.append(f"'evidence' must be 1 or 2 fact ids from {sorted(ids)}.")
        elif tour:
            pass                              # no guess on a tour
        elif learnable and evidence[0] not in learnable:
            errors.append(f"The first evidence fact answers the guess, so it must be one the label doesn't "
                          f"show (not where or when it was made): one of {sorted(learnable)}.")
        guess = answer.get("guess")
        if tour:
            pass
        elif not isinstance(guess, dict):
            errors.append("'guess' must be an object with 'question' and 'options'.")
        else:
            question = str(guess.get("question", "")).strip()
            errors += checks.check_text(question, [o], what="guess question", max_words=25)
            if not question.endswith("?"):
                errors.append("The guess 'question' must end with '?'.")
            options = guess.get("options")
            if (not isinstance(options, list) or len(options) != 3
                    or len({str(x).strip().lower() for x in options}) != 3):
                errors.append("The guess needs exactly 3 different 'options', the right one first.")
            else:
                for option in options:
                    errors += checks.check_text(str(option), [o], what="option", max_words=8)
        errors += checks.check_text(answer.get("deduction"), [o], what="deduction" if not tour else "commentary",
                                    max_words=60 if tour else 45)
        if is_last:
            return errors

        choices = [c for c in answer.get("choices") or []]
        objects = [c.get("object") for c in choices if isinstance(c, dict)]
        if len(objects) != want or len(set(objects)) != want:
            errors.append(f"Give exactly {want} leads to different objects.")
        for c in choices:
            if (not isinstance(c, dict) or c.get("object") not in s.pool or c.get("object") in visited
                    or c.get("object") not in candidates):
                errors.append(f"Lead {c!r} must go to an unvisited candidate"
                              f"{f' in the {wing_next} rooms' if wing_next else ''}.")
                continue
            text = str(c.get("text", "")).strip()
            errors += checks.check_text(text, [s.pool[c["object"]]], what="lead", max_words=8)
            errors += checks.check_looks(text, s.pool[c["object"]], what="lead")
        return errors

    write = prompts.tour_arrival_task if tour else prompts.arrival_task
    task = write(inventory, o["name"], facts, is_last, want, nearby(s, visited, wing_next)[:8],
                 wing_next, exhibition.wing(room))
    label = f"{'Stop' if tour else 'Arrival'} at {inventory} (object {len(visited)} of {s.count}{', the last' if is_last else ''})"
    answer, log = agent.run(s, task, check, label)

    if answer:
        guess = None
        if not tour:
            options = [str(x).strip().rstrip(".") for x in answer["guess"]["options"]]
            order = random.sample(range(3), 3)        # the agent writes the right answer first
            guess = {"question": answer["guess"]["question"].strip(),
                     "options": [options[i] for i in order], "answer_index": order.index(0)}
        r = {"guess": guess,
             "evidence": answer["evidence"],
             "deduction": answer["deduction"].strip(),
             "choices": [{"text": c["text"].strip(), "object": c["object"]} for c in answer.get("choices") or []]}
    else:
        r = templates.arrival(s, o, facts, visited, candidates, s.mode)
    if is_last:
        r["choices"] = []
    return r | {"agent": agent.info(log)}


def write_ending(s):
    allowed = set(s.visited) | {f"room{exhibition.room_of(i)}" for i in s.visited}

    def check(answer):
        errors = checks.check_segments(s, answer.get("narration"), allowed, min_facts=1)
        errors += checks.check_text(answer.get("next_question"), what="next_question", max_words=18)
        return errors

    found = [summary(s.pool[i]) | {"evidence": [{"id": f, "text": s.fact_text(f)[0]} for f in s.evidence.get(i, [])],
                                   "other facts": s.facts(i)} for i in s.visited]
    task = (prompts.tour_ending_task if s.mode == "tour" else prompts.ending_task)(s.case, found)
    answer, log = agent.run(s, task, check, label="Ending")

    if answer:
        return {"narration": render(s, answer["narration"]), "next_question": answer["next_question"].strip(),
                "agent": agent.info(log)}
    return templates.ending(s, s.mode) | {"agent": agent.info(log)}


def next_wing(s, visited):
    """The section of the floor the next object is in, following the case's tour."""
    return s.tour[len(visited)] if len(visited) < len(s.tour) else None


def nearby(s, visited, in_wing=None, limit=12):
    """Unvisited candidates on display (in one section of the floor, if given), each with where it
    is from the visitor. The best matches for the visitor's interest, closest first."""
    here = s.here(visited)
    best = [i for i in s.unvisited(visited) if i in exhibition.WHERE
            and (in_wing is None or exhibition.wing(exhibition.room_of(i)) == in_wing)][:limit]
    best.sort(key=lambda i: exhibition.distance(here, exhibition.room_of(i)))
    return [summary(s.pool[i]) | {"where": exhibition.where_label(here, i)} for i in best]


# ---------------------------------------------------------------- turning answers into what the app shows

def whole_sentences(text, most):
    """The text's first sentences, up to `most` words (at least the first sentence)."""
    kept = []
    for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
        if kept and len(" ".join(kept + [sentence]).split()) > most:
            break
        kept.append(sentence)
    return " ".join(kept)


def render(s, segments):
    """Checked segments -> app segments. Fact ids become the exact museum text; a fact cited
    twice is shown once."""
    out, cited = [], set()
    for segment in segments:
        if "fact" in segment:
            fact_id = str(segment["fact"])
            if fact_id in cited:
                continue
            cited.add(fact_id)
            inventory, _, index = fact_id.partition("#")
            details = s.pool.get(inventory, {}).get("fact_details")
            if details:
                out.append(details[int(index) - 1])
            else:
                text, source = s.fact_text(fact_id)
                room = inventory[4:]
                label = exhibition.room_label(int(room)) if inventory.startswith("room") and room.isdigit() else None
                out.append({"kind": "fact", "text": text, "source": source} | ({"label": label} if label else {}))
        elif "background" in segment:
            page = s.background[str(segment["source"])]
            out.append({"kind": "background", "text": whole_sentences(str(segment["background"]), 70),
                        "source": f"Wikipedia · {page['title']}", "url": page["url"]})
        else:
            out.append({"kind": "story", "text": segment["story"].strip()})
    return out


def evidence_for_app(s, ids):
    out = []
    for fact_id in ids:
        found = s.fact_text(fact_id)
        if found:
            out.append({"id": fact_id, "text": found[0], "source": found[1]})
    return out


def lead_for_app(s, choice):
    """A lead with what the app shows on its card: the photo and where it is."""
    o = s.pool[choice["object"]]
    room = exhibition.room_of(choice["object"])
    n = exhibition.distance(s.here(), room)
    near = "this room" if n == 0 else "next room" if n == 1 else f"{n} rooms away"
    short = exhibition.ROOMS[room].get("short", exhibition.ROOMS[room]["name"])
    return choice | {"name": o["name"], "image_url": o.get("image_url"), "where": f"Room {room} · {short} · {near}"}


def clue_for_app(s, inventory, text):
    """The clue with its object, where it is, and how to get there from the visitor's room."""
    here = s.here()
    where = exhibition.location(inventory)
    return {"object": s.pool[inventory], "text": text, "location": where["label"],
            "directions": exhibition.directions(here, inventory), "steps": exhibition.steps(here, inventory),
            "from_room": here, "room": where["room"], "case": where["case"], "placement": where["placement"],
            "room_name": exhibition.ROOMS[where["room"]].get("short", where["room_name"])}
