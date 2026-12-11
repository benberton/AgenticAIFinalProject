"""A fictional mission played with evidence from the mapped collection."""

import json
import logging
import threading
import time
from collections import deque
from random import Random

import adventure_cards
import adventure_story
import collection
import exhibition
from session import Session
from story import clue_for_app


logger = logging.getLogger(__name__)

ROUTE_PROMPT = """You plan the plot of a short quest before anyone writes it. In real life,
the player studies one museum object at each stop and answers a question about it. In the
story, the player is "you", never named and never given a role, and helps one companion. The
story world has no museum and the objects never appear in it: what the player learns at an
object becomes their own idea, and the pair act on it with things from their own world.

Choose exactly stops_needed different candidate IDs. The candidates come in no particular
order; "matches" says whether one is about the interest itself, a related topic, or only near
it in meaning. Read their names, passages, "shows" and "used_for" first, then:
- If enough candidates about the interest have facts that can carry one story, choose them:
  the objects fit the interest.
- If not, let the interest shape the story (companion, goal, world) and choose the objects,
  from related topics or by meaning, whose facts serve that story best: the story fits the
  interest.
- Fit both where it comes naturally, but never force either: a weak object only because it
  matches the interest, or a step bent so the interest appears in it, is worse than a good
  object from a related topic.
Each chosen object is the natural next step of the same quest. Prefer objects whose visible features or plain use are exactly what the pair
need; leave out objects whose only usable facts are moods, titles, meanings or dates.

Plan:
- companion: one character for the audience brief, with a fresh name: avoid
  recent_companions and stock names (Elara, Elias, Lyra, Kael, Mira, Luna, Pip, Marta, Maren,
  Tess, Dara, Kenji, Odessa). Take the kind or role from the inspiration (for companion_role,
  pick a fresh, specific role of that kind) and the setting from settings_to_choose_from.
- world: one of worlds_to_choose_from, copied exactly: the time and place most of the chosen
  objects come from (see their "made_in" and "date"), or the nearest one. The setting is a
  place in that world, so the objects' facts belong there naturally.
  The companion is the only named character in the story; anyone else is unnamed and only
  mentioned.
- goal: one concrete moment the companion longs for, with a visible finish and something good
  it makes possible for them and others. Let the interest shape the companion, goal and world
  where that comes naturally (cooking: a cook preparing a feast;
  football: a team before its big match). After that, each step follows from the goal and
  from its object's fact alone. Never bend a step so the interest shows up in it (a cloth
  border shaped like a horse because the visitor likes horses).
Keep the plot simple: one goal, one line of events, and at each stop one obstacle solved by
one action; no side errands, second problems or extra twists.
- place: the one place where the whole story happens (it may have a few spots, like a kitchen
  and its storeroom).
- props: the two to four things of the story world the plot needs (the raft, the honey cake,
  the broken bell). Nothing else gets introduced, and every prop is used by a stop or the
  ending.
- premise: who the companion is and what they love, why the goal matters to them, the
  happy outcome for them and for others (one group, unnamed) once it works, told as events,
  a first attempt that goes wrong, and their request for help. Never a threat, a loss, or
  someone looking unready or being sad.
- stops, in story order. Each stop has a type:
  - "search" (most stops): in the story world there are two or three similar things, places,
    paths or people, and the pair must find the right one. The fact is the visible feature or
    plain use that marks it (the gate with lion faces, the boat painted with two fish, the
    house with a three-legged pot by the door). The found thing itself moves the quest on;
    nothing has to be built, sealed or warmed.
  - "practical": the pair use something as the passage says such objects were used, or apply
    a method the passage records. Only where the object really records that use or method.
  At least half of the stops are searches.
  Each obstacle is the next step toward the goal: it follows from what the pair just
  did or what the goal still needs, so a reader of the opening could have seen it coming.
  Never a sudden accident (wind, a jammed tool, a breakage) the opening did not set up, and
  never a sub-problem invented to fit an object.
  - passage: the number of the passage the fact comes from; evidence: the words of that
    passage, copied exactly (one clause, 4 to 25 words), that settle the step. Start from a
    fact that tells one thing apart from similar ones, then build the obstacle where exactly
    that difference matters.
  - action: what the pair then do and what changes. It must really work, in the story's own
    world and, for ordinary things, in real life, and be safe for the audience (no wine, knives
    or fire for children).
  - why: one plain sentence on why exactly that fact, and not another, solves the step (not
    "it matches" or "it fits").

The fact must do its work literally: it identifies the right thing, place or way; the pair use
something as the passage says such objects were used; they give a thing of the same kind a
real feature of the object; or they apply a method the passage records to the same kind of
material. Never invent science or history the passage does not state: a colour, number or
symbol makes nothing stronger, warmer or steadier, and a passage that says something cannot
be known settles nothing. Treat sacred and ritual objects with respect: use their meaning and
use, never their mechanics. If no fact fits a step literally, choose another object. Nothing
unlocks by magic or password.

Figures, masks, paintings, prints and screens show something. Use them only for what the real
thing they show does or is (riders played flutes on horseback; grooms led horses by the
reins), and bring that real thing into the story as a prop or an unnamed person: a real
musician on horseback, never the figure. Never build a step on the work itself: its pose,
expression, face, colours, decoration, material or size.

Return {"companion":{"name":"","kind":""},"world":"","goal":"","place":"","props":[""],"premise":"",
"stops":[{"id":"exact candidate ID","type":"search","obstacle":"","passage":1,"evidence":"","action":"","why":""}]}."""

STEP_FIELDS = ("obstacle", "evidence", "action")
START_SECONDS = 13   # a new adventure is ready within about this long (see Adventure.start)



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
        self.tiers = {}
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
            self.tiers[i] = tier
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
        candidates = [self.candidate(i) for i in shortlist]
        request = {"interest": self.interest, "audience": adventure_story.AUDIENCE_STYLES[self.age],
                   "recent_companions": adventure_story.recent_companions(),
                   "inspiration": adventure_story.inspiration(self.age, self.interest),
                   "stops_needed": self.count, "candidates": candidates}
        self.story_plan = {}
        messages = [{"role": "system", "content": ROUTE_PROMPT},
                    {"role": "user", "content": json.dumps(request, ensure_ascii=False)}]
        # The whole story depends on this plan, so a rejected plan gets up to two more tries.
        for attempt in range(3):
            try:
                reply = adventure_story.schema_json(messages, "route_plan", self.plan_schema(shortlist),
                                                    timeout=30 + 4 * self.count)
                route = self.accept_plan(reply, shortlist, strict=attempt < 2)
                remember_planned(route)
                return route
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as error:
                logger.warning("Route plan attempt %d failed (%s: %s).", attempt + 1, type(error).__name__, error)
                if adventure_story.time_left() < 9:  # no time for another plan and the story after it
                    break
                if isinstance(error, (ValueError, KeyError, TypeError)):
                    retry = f"That plan was rejected: {error}. Return the whole plan again in the required JSON shape."
                    messages = messages[:2] + [{"role": "user", "content": retry}]
        logger.warning("Using interest-ranked route after planning failed.")
        return shortlist[:self.count]

    def candidate(self, i):
        obj = self.pool[i]
        profile = obj.get("profile") or {}
        tier = self.tiers.get(i, 0)
        return {"id": i, "matches": "interest" if tier >= 2 else "related topic" if tier == 1 else "by meaning",
                "name": obj["name"], "kind": obj["kind"], "shows": profile.get("shows", [])[:6],
                "used_for": profile.get("uses", []), "made_in": obj["place"], "date": obj["date"], "tags": obj["tags"],
                "passages": dict(enumerate(adventure_cards.evidence_passages(obj), start=1)), "recent": i in self.recent}

    def plan_schema(self, shortlist):
        record, text = adventure_story.record_schema, {"type": "string"}
        stop = record({"id": {"type": "string", "enum": list(shortlist)}, "obstacle": text,
                       "passage": {"type": "integer"}, "evidence": text, "action": text, "why": text,
                       "type": {"type": "string", "enum": ["search", "practical"]}})
        return record({"companion": record({"name": text, "kind": text}), "goal": text, "premise": text,
                       "world": {"type": "string", "enum": adventure_story.WORLDS},
                       "place": text, "props": {"type": "array", "items": text, "maxItems": 4},
                       "stops": {"type": "array", "items": stop, "minItems": self.count, "maxItems": self.count}})

    def accept_plan(self, plan, shortlist, strict=True):
        stops = plan.get("stops") if isinstance(plan, dict) else None
        if not isinstance(stops, list) or not all(isinstance(s, dict) for s in stops):
            raise ValueError("stops must be a list of objects")
        # Drop repeats and unknown IDs.
        seen = set()
        stops = [s for s in stops if str(s.get("id")) in shortlist and not (str(s.get("id")) in seen or seen.add(str(s.get("id"))))]
        ids = [str(stop.get("id")) for stop in stops]
        if len(ids) != self.count:
            raise ValueError(f"choose exactly {self.count} different stops, each candidate ID at most once "
                             f"(you gave {len(ids)} usable ones)")
        if not all(isinstance(plan.get(k), str) and plan[k].strip() for k in ("premise", "goal")):
            raise ValueError("give a premise and a goal")
        if not all(isinstance(s.get(k), str) and s[k].strip() for s in stops for k in STEP_FIELDS):
            raise ValueError("give every stop an obstacle, evidence and action")
        searches = sum(s.get("type") == "search" for s in stops)
        if strict and searches < (self.count + 1) // 2:
            raise ValueError(f"make at least {(self.count + 1) // 2} of the stops searches (you made {searches}): "
                             "the pair find the right one of two or three similar things by the object's feature")
        for stop, inventory in zip(stops, ids):
            stop["id"] = inventory
            if strict and not quoted_passage(stop["evidence"], adventure_cards.evidence_passages(self.pool[inventory])):
                raise ValueError(f"the evidence for {inventory} must be copied exactly from one of its passages")
        self.story_plan = {"goal": plan["goal"], "premise": plan["premise"],
                           "place": str(plan.get("place") or ""),
                           "world": plan.get("world") if plan.get("world") in adventure_story.WORLDS else "",
                           "props": [str(p) for p in plan.get("props") or [] if str(p).strip()][:4],
                           "stops": [{k: s[k] for k in ("id", *STEP_FIELDS, "why", "type") if k in s}
                                     | self.planned_passage(s)
                                     for s in stops]}
        companion = plan.get("companion")
        if adventure_story.companion_fits(companion, self.age):
            name, kind = companion["name"].strip(), companion["kind"].strip()
            if self.age == "child":
                self.story_plan["companion"] = {"name": name, "kind": kind}
                adventure_story.remember_kind(kind)  # at plan time, so the next plan already avoids it
            else:  # the planner gives a role (a cook, a ferry pilot); the story form wants "human"
                self.story_plan["companion"] = {"name": name, "kind": "human", "role": kind}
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
        return [self.story_stop(i) | {k: planned[i][k] for k in ("obstacle", "action", "why", "type")
                                         if k in planned.get(i, {})}
                for i in self.route]

    def material(self, inventory):
        return collection.material(self.pool[inventory])

    def start(self):
        if not adventure_story.llm.configured():
            raise adventure_story.StoryUnavailable("Adventure needs a connected story model.")
        # The visitor waits for all of this: leave the optional review rounds out once 13 s have passed.
        adventure_story.DEADLINE.set(time.time() + START_SECONDS)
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
        order = list(range(len(puzzle["options"])))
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
