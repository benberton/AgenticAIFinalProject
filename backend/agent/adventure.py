"""A fictional mission played with evidence from the mapped collection."""

import json
import re
import logging
import threading
from collections import deque
from random import Random

import adventure_cards
import adventure_story
import collection
import exhibition
from session import Session
from story import clue_for_app


logger = logging.getLogger(__name__)

ROUTE_PROMPT = """You plan the plot of a short quest before anyone writes it. In real life, the
player studies one object at each stop. In the story, the player is “you”, never named and
never given a role, and helps one companion in a fictional place. The story world has no museum, gallery, exhibition or display, and the
objects never appear in it: what the player learns at an object tells the pair what to do.

Choose exactly stops_needed different candidate IDs: that many stops, no more, no fewer. The
candidates all fit the interest and come in no particular order. Read their passages first and
choose the objects whose facts can carry one story together: each one's fact should be the
natural next step of the same quest, not a fact bent to fit. The best stops are ones where
what the object plainly shows ("looks", "shows") or what it was plainly used for ("used_for")
is exactly what the pair need (these help you choose; each stop's fact still comes from one
of its passages); leave out objects whose only usable facts are moods, titles, meanings or dates.
Then plan:
- companion: one character who fits the audience brief, with a fresh name and kind. Avoid
  recent_companions and stock names (Elara, Elias, Lyra, Kael, Mira, Luna, Pip, Marta,
  Maren, Tess, Dara, Kenji, Odessa). Take the
  companion's kind from the supplied inspiration (companion_kinds_to_choose_from,
  companion_role or companion_roles_to_choose_from; for companion_role pick a fresh, specific
  role of that kind) and the setting from settings_to_choose_from. Only when the
  interest names one particular animal, creature or kind of person (cats, dragons, horses,
  warriors, cooks) is the companion one of those instead; a broad interest such as "animals"
  or "music" still takes a kind from the list.
  The companion is the only named character in the whole story; others are unnamed and only
  mentioned.
- goal: one concrete moment the companion longs for, with a visible finish and someone or
  something that depends on it. The quest is about the visitor's interest: build the
  companion's passion, the goal and the world around it (an interest in cooking: a cook
  preparing a feast; in football: a team before its big match). Choose the objects that
  touch the interest most closely, and let each stop serve the interest-shaped goal.
- shape: most quests work best as a search. The pair must find, recognise, choose or match
  the right thing, place, person or way, and each fact is the clue that tells them which: the
  drum with two bells joined together, the boat that hides under the tallest cliff. Plan
  making or mending only for a stop whose object records a method or use the pair can follow.
- stops, in story order. Each obstacle is the next decision on the way to the same goal, set
  up in the opening. Never invent a random new flaw.
  - passage: the number of the one passage of that object the player reads; evidence: the
    words from that passage, copied exactly (one clause, 4 to 25 words), that settle the
    decision. Plan the decision from this fact, not the other way round: first find a fact
    that tells one thing apart from similar ones, then build the obstacle where exactly that
    difference matters.
  - choices: two or three concrete things, places or ways in the story world the pair must
    pick between, each a short phrase of the same kind. right: the one the fact proves, copied
    exactly. The others must look just as likely to someone who has not seen the object:
    each is a sensible option a careful person could pick, never silly, unsafe or obviously
    wrong, so common sense alone cannot choose. The evidence must name the very feature that
    marks the right choice; a fact that is merely about the same topic does not count.
  - question: the decision itself, as the player is asked it right after reading about the
    object, in one short sentence (Which path should you take?). Its options are the
    choices. A player who read the passage and looked at the object can tell; nobody can
    without it. The question never contains the answer's words.
  - hint: one sentence saying what to look at on the object, without giving the answer.
  - action: what the pair then do and what changes. why: one plain sentence on why that fact
    settles the decision.
  - plain: for children only, the passage retold in one or two short sentences a six-year-old
    understands, about the object alone: keep every fact the decision needs, add none, and
    leave out the story, its characters and its choices; otherwise "".

The fact must do its work literally, in one of these ways:
  recognise or choose: the fact identifies the right thing, place, person or way;
  use: the pair do what the passage says such objects were used for;
  copy: they deliberately give a thing of the same kind a real feature of the object;
  technique: they apply a method the passage itself records, to the same kind of material.
Never invent science, engineering or history the passage does not state. A colour, number
or symbol does not make anything stronger, warmer or steadier, and what an object symbolises
never settles a practical problem. A passage that says something cannot be known settles
nothing about it. Treat sacred and ritual objects
with respect: use what the passage says about their meaning and use, never their mechanics.
If no detail fits a step literally, choose another object or plan a different step.
Never require a password, a trade, an unseen audience, or an answer that magically unlocks
progress.

Return {"companion":{"name":"","kind":""},"goal":"","premise":"who the companion is
and what they love, why the goal matters to them, who depends on it and what is at stake,
a first attempt that fails, and their request for help","stops":[{"id":"exact candidate ID","obstacle":"","passage":1,"evidence":"",
"choices":["",""],"right":"","question":"","hint":"","action":"","why":"","plain":""}]}."""

STEP_FIELDS = ("obstacle", "evidence", "right", "question", "hint", "action")


AGES = {"child", "teen", "adult"}
# Nearby themes for a short interest, so a small collection still offers enough matches.
RELATED_TOPICS = {
    "dragon": "mythical animals",
    "mask": "theatre performance",
    "music": "instrument sound musician dance performance",
    "animal": "bird fish horse turtle monkey buffalo elephant leopard antelope",
    "making": "craft carving clay pottery weaving metalwork",
    "travel": "trade mountains landscape",
}


def age_group(age):
    if age == "older_child":  # Settings from the former 9–11 group.
        return "child"
    return age if isinstance(age, str) and age in AGES else "adult"


_planned = deque(maxlen=40)   # objects in the latest plans on this server, across visitors
_planned_lock = threading.Lock()


def recently_planned():
    with _planned_lock:
        return list(_planned)


def remember_planned(ids):
    with _planned_lock:
        _planned.extend(ids)


TERMS_PROMPT = """A museum visitor typed an interest. List 12 to 20 single English words for
things, materials, animals, activities and uses that a collection of Chinese, Japanese and
African art could show and that belong to this interest, most important first (for cooking:
food, cooking, kitchen, pot, bowl, cup, wine, rice, feast, meal, serving, eating). No generic
art words that fit any object (motif, ornament, pattern, decoration, design, arrangement,
style, art).
Return {"words": []}."""
_terms = {}


def interest_terms(interest):
    """Words for a visitor's own interest in the collection's vocabulary, so an interest outside
    the offered ones still finds its objects. Asked once per interest; none if the model fails."""
    key = interest.strip().casefold()
    if key not in _terms:
        try:
            reply = adventure_story.schema_json(
                [{"role": "system", "content": TERMS_PROMPT}, {"role": "user", "content": interest}], "interest_terms",
                adventure_story.record_schema({"words": {"type": "array", "items": {"type": "string"}}}), timeout=10)
            _terms[key] = [w for w in reply.get("words", []) if isinstance(w, str) and w.strip()][:20]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            logger.warning("Interest terms failed (%s: %s).", type(error).__name__, error)
            return []
    return _terms[key]


def relative(similarities):
    """Meaning scores as distance from the average, in standard deviations: for a broad interest
    every object scores about the same, so only how far one stands out says anything."""
    if len(similarities) < 2:
        return similarities
    values = list(similarities.values())
    mean = sum(values) / len(values)
    spread = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5 or 1
    return {i: max(0.0, (v - mean) / spread) for i, v in similarities.items()}


def quoted_passage(evidence, passages):
    """The passage the evidence was copied from: it holds nearly all of the evidence's words."""
    wanted = collection.words(evidence)
    if not wanted:
        return None
    best = max(passages, key=lambda p: len(wanted & collection.words(p)), default=None)
    return best if best and len(wanted & collection.words(best)) >= 0.75 * len(wanted) else None


def decision_problem(stop):
    """Check a planned decision; put the right choice first, as the cards expect."""
    choices = [c.strip() for c in stop.get("choices") or [] if isinstance(c, str) and c.strip()]
    if not 2 <= len(choices) <= 3 or len({c.casefold() for c in choices}) != len(choices):
        raise ValueError(f"give {stop['id']} two or three different choices")
    right = next((c for c in choices if c.casefold() == stop["right"].strip().casefold()), None)
    if right is None:
        raise ValueError(f"copy the right choice for {stop['id']} exactly from its choices")
    question = stop["question"].strip()
    if not question.endswith("?"):
        raise ValueError(f"ask the decision for {stop['id']} as a question")
    answer = collection.words(right)
    if answer and answer <= collection.words(question):
        raise ValueError(f"the question for {stop['id']} gives away “{right}”")
    if answer and answer <= collection.words(stop["hint"]):
        stop["hint"] = "Look closely at the object before you choose."  # The planned hint gave it away.
    stop["choices"] = [right] + [c for c in choices if c != right]


class Adventure(Session):
    def __init__(self, interest, age, count, recent=()):
        super().__init__(interest, age_group(age), count, "adventure")
        self.add(collection.objects().values())
        self.recent = set(recent)
        self.rng = Random()
        self.hint_seen = False
        self.answers = {}
        self.ending = None

    def plan_route(self):
        """Find interest matches across the floor, then plan the story among comparable matches."""
        related = " ".join(RELATED_TOPICS.get(w, "") for w in collection.words(self.interest))
        related = f"{related} {' '.join(interest_terms(self.interest))}".strip()
        query = f"{self.interest} {related}".strip()
        similarities = relative(collection.profile_closeness(query, timeout=8) or collection.closeness(query, timeout=8))
        scores = {}
        for i, obj in self.pool.items():
            direct = collection.score(obj, self.interest)
            nearby = collection.score(obj, related) if related else 0
            semantic = similarities.get(i) or 0
            # Name/tag matches outrank mentions in longer notes, then related themes.
            tier = (4 if collection.is_named(self.interest, obj) else 3 if direct >= 4
                    else 2 if direct else 1 if nearby else 0)
            # A little chance, so close matches take turns instead of the same few winning every
            # visit; an object the visitor saw recently drops a tier unless nothing else fits.
            strength = direct + min(nearby, 12) / 2 + 3 * semantic + self.rng.uniform(0, 1)
            scores[i] = (tier - (i in self.recent and tier > 0), strength)
        self.order = sorted(scores, key=lambda i: scores[i], reverse=True)
        # The planner picks the objects that fit one story best from a varied shortlist: the
        # closest matches the visitor (or recent visits to this server) haven't just seen, drawn at
        # random from a wider circle, so the same few well-described objects don't win every time.
        size = max(12, 3 * self.count)
        seen = self.recent | set(recently_planned())
        relevant = self.order[:size + 2 * self.count + 6]
        fresh = [i for i in relevant if i not in seen]
        circle = fresh if len(fresh) >= size else fresh + [i for i in relevant if i in seen]
        # The strongest few always make it; the rest of the places rotate among the next closest.
        keep = circle[:self.count + 2]
        rest = circle[len(keep):]
        shortlist = keep + self.rng.sample(rest, min(size - len(keep), len(rest)))
        required = []
        candidates = []
        for i in shortlist:
            obj = self.pool[i]
            profile = obj.get("profile") or {}
            candidate = {"id": i, "name": obj["name"], "looks": obj["hint"], "shows": profile.get("shows", [])[:6],
                         "used_for": profile.get("uses", []), "place": obj["place"], "tags": obj["tags"],
                         "passages": dict(enumerate(adventure_cards.evidence_passages(obj), start=1)), "recent": i in self.recent}
            candidates.append(candidate)
        request = {"interest": self.interest, "audience": adventure_story.AUDIENCE_STYLES[self.age],
                   "recent_companions": adventure_story.recent_companions(),
                   "inspiration": adventure_story.inspiration(self.age, self.interest),
                   "stops_needed": self.count, "required": required, "candidates": candidates}
        self.story_plan = {}
        messages = [{"role": "system", "content": ROUTE_PROMPT},
                    {"role": "user", "content": json.dumps(request, ensure_ascii=False)}]
        # The whole story depends on this plan, so a rejected plan gets up to two more tries.
        for attempt in range(3):
            try:
                reply = adventure_story.schema_json(messages, "route_plan", self.plan_schema(shortlist),
                                                    timeout=30 + 4 * self.count)
                route = self.accept_plan(reply, required, shortlist, strict=attempt < 2)
                remember_planned(route)
                return route
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as error:
                logger.warning("Route plan attempt %d failed (%s: %s).", attempt + 1, type(error).__name__, error)
                if isinstance(error, (ValueError, KeyError, TypeError)):
                    messages = messages[:2] + [{"role": "user", "content": f"That plan was rejected: {error}. "
                                                "Return the whole plan again in the required JSON shape."}]
        logger.warning("Using interest-ranked route after planning failed.")
        return shortlist[:self.count]

    def plan_schema(self, shortlist):
        record, text = adventure_story.record_schema, {"type": "string"}
        stop = record({"id": {"type": "string", "enum": list(shortlist)}, "obstacle": text,
                       "passage": {"type": "integer"}, "evidence": text,
                       "choices": {"type": "array", "items": text, "minItems": 2, "maxItems": 3},
                       "right": text, "question": text, "hint": text, "action": text, "why": text,
                       "plain": text})
        return record({"companion": record({"name": text, "kind": text}), "goal": text, "premise": text,
                       "stops": {"type": "array", "items": stop, "minItems": self.count, "maxItems": self.count}})

    def accept_plan(self, plan, required, shortlist, strict=True):
        stops = plan.get("stops") if isinstance(plan, dict) else None
        if not isinstance(stops, list) or not all(isinstance(s, dict) for s in stops):
            raise ValueError("stops must be a list of objects")
        # Drop repeats and unknown IDs; a plan with too many stops loses its weakest extras.
        seen = set()
        stops = [s for s in stops if str(s.get("id")) in shortlist and not (str(s.get("id")) in seen or seen.add(str(s.get("id"))))]
        while len(stops) > self.count:
            extra = next((s for s in reversed(stops[:-1]) if str(s["id"]) not in required), None)
            if extra is None:
                break
            stops.remove(extra)
        ids = [str(stop.get("id")) for stop in stops]
        if len(ids) != self.count:
            raise ValueError(f"choose exactly {self.count} different stops, each candidate ID at most once "
                             f"(you gave {len(ids)} usable ones)")
        if missing := set(required) - set(ids):
            raise ValueError(f"include every required ID ({', '.join(sorted(missing))})")
        if unknown := set(ids) - set(shortlist):
            raise ValueError(f"use only candidate IDs, exactly as given (not {', '.join(sorted(unknown))})")
        if not all(isinstance(plan.get(k), str) and plan[k].strip() for k in ("premise", "goal")):
            raise ValueError("give a premise and a goal")
        if not all(isinstance(s.get(k), str) and s[k].strip() for s in stops for k in STEP_FIELDS):
            raise ValueError("give every stop an obstacle, evidence and action")
        for stop, inventory in zip(stops, ids):
            stop["id"] = inventory
            decision_problem(stop)
            points_to = max(stop["choices"], key=lambda c: len(collection.words(c) & collection.words(stop["evidence"])))
            if (collection.words(points_to) & collection.words(stop["evidence"])) - collection.words(stop["right"]) \
                    and points_to != stop["choices"][0]:
                # The quoted fact describes another option better than the planned answer.
                raise ValueError(f"at {inventory} the evidence describes “{points_to}”, not the right choice "
                                 f"“{stop['choices'][0]}”: make right the option the evidence proves")
            if strict and not quoted_passage(stop["evidence"], adventure_cards.evidence_passages(self.pool[inventory])):
                raise ValueError(f"the evidence for {inventory} must be copied exactly from one of its passages")
            plain = stop.get("plain") or ""
            name = (plan.get("companion") or {}).get("name") or "\0"
            if re.search(r"\b(?:you|your|so|should)\b", plain, re.I) or name.casefold() in plain.casefold():
                stop["plain"] = ""  # It told the story instead of the object; the card shows the passage.
        self.story_plan = {"goal": plan["goal"], "premise": plan["premise"],
                           "stops": [{k: s[k] for k in ("id", *STEP_FIELDS, "why", "choices", "plain") if k in s}
                                     | self.planned_passage(s)
                                     for s in stops]}
        companion = plan.get("companion")
        if adventure_story.companion_fits(companion, self.age):
            self.story_plan["companion"] = {"name": companion["name"].strip(), "kind": companion["kind"].strip()}
            adventure_story.remember_kind(companion["kind"])  # now, so the next plan already avoids it
        return ids

    def planned_passage(self, stop):
        """The exact passage the planner chose, so the question and the object card use the same evidence.
        If the number is off, the passage that best matches the planned evidence."""
        passages = adventure_cards.evidence_passages(self.pool[stop["id"]])
        if quoted := quoted_passage(stop.get("evidence", ""), passages):
            return {"passage": quoted}  # The passage that holds the quoted proof.
        number = stop.get("passage")
        if type(number) is int and 1 <= number <= len(passages):
            return {"passage": passages[number - 1]}
        wanted = collection.words(stop.get("evidence", ""))
        best = max(passages, key=lambda p: len(wanted & collection.words(p)), default=None)
        return {"passage": best} if best and wanted & collection.words(best) else {}

    def story_stop(self, inventory):
        obj = self.pool[inventory]
        card = self.cards[inventory]
        return {
            "id": inventory, "object": obj["name"], "kind": obj["kind"], "place": obj["place"], "date": obj["date"],
            "material": self.material(inventory), "about": card["about"],
            "question": card["question"], "answer": card["options"][0],
        }

    def story_steps(self):
        """The planned obstacle and action at each stop, with the card's question and answer."""
        planned = {stop["id"]: stop for stop in self.story_plan.get("stops", [])}
        return [self.story_stop(i) | {k: planned[i][k] for k in ("obstacle", "action", "why")
                                         if k in planned.get(i, {})}
                for i in self.route]

    def material(self, inventory):
        return collection.material(self.pool[inventory])

    def start(self):
        if not adventure_story.llm.configured():
            raise adventure_story.StoryUnavailable("Adventure needs a connected story model.")
        self.route = self.plan_route()
        self.target = self.route[0]
        steps = {stop["id"]: stop for stop in self.story_plan.get("stops", [])}
        self.cards = adventure_cards.prepare(self.route, self.age, self.pool, self.interest, steps)
        self.narrative = adventure_story.write_story(
            interest=self.interest, age=self.age,
            stops=self.story_steps(), plan=self.story_plan,
        )
        self.title = self.narrative["title"]
        return {"session": self.id, "mode": self.mode, "title": self.title,
                "briefing": self.narrative["briefing"],
                "clue": self.clue(self.target), "exhibition": exhibition.PLAN}

    def clue(self, inventory):
        record = self.pool[inventory]
        clue = clue_for_app(self, inventory, self.cards[inventory]["clue"])
        distance = exhibition.distance(clue["from_room"], clue["room"])
        near = "this room" if distance == 0 else "next room" if distance == 1 else f"{distance} rooms away"
        # The official title sometimes gives away the answer. Use the short description on the way there.
        card = {"id": inventory, "name": self.cards[inventory]["label"],
                "image_url": record["image_url"], "place": record["place"], "date": record["date"],
                "material": self.material(inventory), "why": clue["text"], "near": near}
        return clue | card | {"object": card}

    def follow(self, inventory):
        with self.lock:
            if self.ending or inventory != self.target or inventory in self.answers:
                raise ValueError("Follow the next stop in the story.")
            return {"clue": self.clue(inventory)}

    def puzzle(self, inventory):
        puzzle = self.cards[inventory]
        order = list(range(len(puzzle["options"])))  # A story decision may have two choices or three.
        Random(self.id + inventory).shuffle(order)
        guess = {"question": puzzle["question"], "options": [puzzle["options"][i] for i in order]}
        return guess, order.index(0), puzzle

    def arrive(self, inventory):
        with self.lock:
            if inventory != self.target or inventory in self.answers or self.ending:
                raise ValueError("Follow a lead to this object first.")
            self.at = inventory
            guess, _, _ = self.puzzle(inventory)
            obj = self.pool[inventory]
            about = {
                "kind": "fact", "label": "About this object", "text": self.cards[inventory]["about"],
                "url": obj["url"], "source": f"Museum Rietberg · {inventory}",
            }
            return {"guess": guess, "about": [about],
                    "scene": self.narrative["scenes"][len(self.visited)]["before"]}

    def hint(self, inventory):
        with self.lock:
            self.check_puzzle(inventory)
            if inventory in self.answers:
                raise ValueError("This question has already been answered.")
            _, _, puzzle = self.puzzle(inventory)
            self.hint_seen = True
            return {"hint": puzzle["hint"]}

    def check_puzzle(self, inventory):
        if self.ending or inventory != self.target or inventory != self.at:
            raise ValueError("Find this object before trying the puzzle.")

    def answer(self, inventory, choice):
        with self.lock:
            if inventory in self.answers:
                return self.answers[inventory]
            self.check_puzzle(inventory)
            if choice is not None and (type(choice) is not int or not 0 <= choice < len(self.cards[inventory]["options"])):
                raise ValueError("Choose an answer or ask for a hint.")
            _, correct, puzzle = self.puzzle(inventory)
            if choice is None and not self.hint_seen:
                raise ValueError("Read the hint before revealing the answer.")
            if choice is not None and choice != correct:
                self.hint_seen = True
                return {"hint": puzzle["hint"], "try_again": True}

            index = len(self.visited)
            self.visited.append(inventory)
            is_last = len(self.visited) == self.count
            self.target = None if is_last else self.route[index + 1]
            self.at = None
            self.hint_seen = False
            result = {
                "answer_index": correct,
                "object": {k: self.pool[inventory][k] for k in ("id", "name", "image_url", "place", "date")}
                          | {"material": self.material(inventory)},
                "chapter": {"scene": self.narrative["scenes"][index]["after"],
                            "next": None if is_last else self.clue(self.target)},
            }
            self.answers[inventory] = result
            return result

    def finish(self):
        with self.lock:
            if self.ending:
                return self.ending
            if len(self.visited) != self.count:
                raise ValueError("Finish the last stop before reading the ending.")
            self.ending = {"narration": [{"kind": "story", "text": self.narrative["payoff"]}]}
            return self.ending
