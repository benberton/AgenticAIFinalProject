"""The four steps of a story. Each one:

  1. builds its task prompt (prompts.py),
  2. defines the checks its answer must pass (checks.py),
  3. runs the agent (agent.py),
  4. falls back to templates (templates.py) if the agent can't deliver.

    opening   -> the case: title, question, briefing, first object and its clue
    clue      -> the clue that leads the visitor to the lead they chose
    arrival   -> a question to look closely, the evidence (museum facts), the deduction, 2 leads
    ending    -> the solution, built on the evidence, and a question to keep thinking about

They only read the session. server.py records what the visitor was actually shown.
"""

import agent
import checks
import exhibition
import museum
import prompts
import templates
from tools import summary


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
        else:
            errors += checks.check_text(answer.get("clue"), [s.pool[first]], what="clue", max_words=25)
            errors += checks.check_looks(str(answer.get("clue", "")), s.pool[first])
        return errors

    candidates = [c | {"facts": [f["text"] for f in s.facts(c["inventory"])][:6]} for c in nearby(s, [])]
    rooms = {f"Room {r}": [f["id"] + ": " + f["text"] for f in s.room_facts(r)]
             for r in sorted({exhibition.room_of(c["inventory"]) for c in candidates})}
    answer, log = agent.run(s, prompts.opening_task(s.count, candidates, rooms), check, label="Opening")

    if answer:
        return {"title": answer["title"].strip(), "question": answer["question"].strip(),
                "briefing": answer["briefing"].strip(), "first": answer["first_object"],
                "clue_text": answer["clue"].strip(), "agent": agent.info(log)}
    first = s.order[0]
    return templates.opening(s) | {"first": first, "clue_text": templates.clue(s.pool[first]),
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
    visited = s.visited if inventory in s.visited else s.visited + [inventory]
    candidates = [i for i in s.unvisited(visited) if i in exhibition.WHERE]
    room = exhibition.room_of(inventory)
    used = {f for i, ids in s.evidence.items() if i != inventory for f in ids}   # evidence already collected
    facts = [f for f in s.facts(inventory) + (s.room_facts(room) if room else []) if f["id"] not in used]
    ids = {f["id"] for f in facts}
    want = min(2, len(candidates))           # offer 2 leads (fewer if not enough objects are left)

    def check(answer):
        errors = checks.check_text(answer.get("look"), [o], what="look question", max_words=18)
        if not str(answer.get("look", "")).strip().endswith("?"):
            errors.append("'look' must be a question.")
        evidence = answer.get("evidence")
        if not isinstance(evidence, list) or not 1 <= len(evidence) <= 2 or not set(evidence) <= ids:
            errors.append(f"'evidence' must be 1 or 2 fact ids from {sorted(ids)}.")
        errors += checks.check_text(answer.get("deduction"), [o], what="deduction", max_words=45)
        if is_last:
            return errors

        choices = [c for c in answer.get("choices") or []]
        objects = [c.get("object") for c in choices if isinstance(c, dict)]
        if len(objects) != want or len(set(objects)) != want:
            errors.append(f"Give exactly {want} leads to different objects.")
        for c in choices:
            if (not isinstance(c, dict) or c.get("object") not in s.pool or c.get("object") in visited
                    or c.get("object") not in exhibition.WHERE):
                errors.append(f"Lead {c!r} must go to an unvisited candidate.")
                continue
            text = str(c.get("text", "")).strip()
            errors += checks.check_text(text, [s.pool[c["object"]]], what="lead", max_words=8)
            errors += checks.check_looks(text, s.pool[c["object"]], what="lead")
        return errors

    task = prompts.arrival_task(inventory, o["name"], facts, is_last, want, nearby(s, visited)[:8])
    label = f"Arrival at {inventory} (object {len(visited)} of {s.count}{', the last' if is_last else ''})"
    answer, log = agent.run(s, task, check, label)

    if answer:
        r = {"look": answer["look"].strip(), "evidence": answer["evidence"],
             "deduction": answer["deduction"].strip(),
             "choices": [{"text": c["text"].strip(), "object": c["object"]} for c in answer.get("choices") or []]}
    else:
        r = templates.arrival(s, o, facts, visited)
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
    answer, log = agent.run(s, prompts.ending_task(s.case, found), check, label="Ending")

    if answer:
        return {"narration": render(s, answer["narration"]), "next_question": answer["next_question"].strip(),
                "agent": agent.info(log)}
    return templates.ending(s) | {"agent": agent.info(log)}


def nearby(s, visited):
    """Unvisited candidates on display, each with where it is from the visitor.
    The best matches for the visitor's interest, closest first."""
    here = s.here(visited)
    best = [i for i in s.unvisited(visited) if i in exhibition.WHERE][:12]
    best.sort(key=lambda i: exhibition.distance(here, exhibition.room_of(i)))
    return [summary(s.pool[i]) | {"where": exhibition.where_label(here, i)} for i in best]


# ---------------------------------------------------------------- turning answers into what the app shows

def render(s, segments):
    """Checked segments -> app segments. Fact ids become the exact museum text."""
    out = []
    for segment in segments:
        if "fact" in segment:
            text, source = s.fact_text(str(segment["fact"]))
            out.append({"kind": "fact", "text": text, "source": source})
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
