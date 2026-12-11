"""Write a complete fictional arc once, before a visitor sees the first stop."""

import contextvars
import json
import random
import time
import logging
import re
from collections import deque
from threading import Lock
from urllib.error import HTTPError

import collection
import llm

logger = logging.getLogger(__name__)
_recent_companions = deque(maxlen=20)
_companion_lock = Lock()


def recent_companions():
    with _companion_lock:
        return list(_recent_companions)


# Seeds against the model's habits (raccoons, festivals, workshops in crisis). The planner may
# depart from them when the objects call for something else.
SETTINGS = ["a fishing village on stilts", "a mountain pass in early snow", "a river market at dawn",
            "an island after a storm", "a desert caravan camp", "a rice-terrace hamlet", "a city rooftop garden",
            "a forest clearing at dusk", "a harbour on a feast day", "a farm at harvest", "a potters' yard",
            "a lakeside camp", "a hillside tea garden", "a family courtyard before a wedding",
            "a roadside inn", "a ferry crossing a wide river", "a quiet temple garden",
            "a bustling kitchen before guests arrive", "a valley where a road is being built"]
# The times and places the collection comes from; every story happens in one of them.
WORLDS = ["a Neolithic farming village by the Yellow River in China, about 5,000 years ago",
          "a Shang dynasty town of bronze casters in China, about 3,000 years ago",
          "a Han dynasty river town in China, about 2,000 years ago",
          "a Tang dynasty town on the Silk Road in China, around the year 700",
          "a Song dynasty town of potters and tea houses in China, around the year 1100",
          "a Ming dynasty port in China, around the year 1550",
          "a temple town in Kamakura-period Japan, around the year 1300",
          "a post town on a highway in Edo-period Japan, around the year 1800",
          "a village of the Kuba kingdom in Central Africa, around the year 1900",
          "a kingdom of the Cameroon Grassfields, around the year 1900",
          "a village in the forests of Côte d'Ivoire or Liberia, around the year 1900"]
CHILD_KINDS = ["otter", "hedgehog", "tortoise", "goat", "frog", "badger", "crane", "mole", "lynx",
               "elephant calf", "small dragon", "camel", "owl", "beaver", "panda", "seal", "kingfisher",
               "snail", "monkey", "fox", "duck", "bear cub", "rabbit", "mouse", "squirrel", "turtle"]
OLDER_ROLES = ["cook", "ferry pilot", "midwife", "shepherd", "journalist", "student", "grandparent",
               "musician", "dancer", "gardener", "trader", "letter carrier", "carpenter", "healer",
               "teacher", "festival organiser", "translator", "child minder", "fisher", "storyteller"]
_recent_kinds = deque(maxlen=8)


def remember_kind(kind):
    with _companion_lock:
        if kind.strip().casefold() != "human":
            _recent_kinds.append(kind.strip().casefold())


# Animals a child might type as their interest; the companion is then one of them.
NAMED_KINDS = set(CHILD_KINDS) | {"cat", "kitten", "dog", "puppy", "horse", "pony", "dragon", "bird", "fish",
                                  "lion", "tiger", "elephant", "unicorn", "dinosaur", "parrot", "butterfly",
                                  "bee", "whale", "dolphin", "shark", "snake", "cow", "pig", "sheep", "chicken"}


def inspiration(age, interest=""):
    rng = random.Random()
    with _companion_lock:
        recent = set(_recent_kinds)
    singular = lambda w: w[:-3] + "y" if w.endswith("ies") else w[:-1] if w.endswith("s") else w
    named = [singular(w) for w in re.findall(r"[a-z]+", interest.casefold()) if singular(w) in NAMED_KINDS]
    if age == "child" and named:
        seed = {"companion_kinds_to_choose_from": named[:1]}
    elif age == "child":
        kinds = [k for k in CHILD_KINDS if k not in recent]
        seed = {"companion_kinds_to_choose_from": rng.sample(kinds, 4)}
    elif interest.strip():
        # The role comes from the interest (music: a musician, a dancer, an instrument maker), so a
        # random role never pulls the quest away from it.
        seed = {"companion_role": f"someone whose work or passion is {interest.strip()}"}
    else:
        seed = {"companion_roles_to_choose_from": rng.sample(OLDER_ROLES, 4)}
    return seed | {"worlds_to_choose_from": WORLDS, "settings_to_choose_from": rng.sample(SETTINGS, 3)}

class StoryUnavailable(Exception):
    """Adventure could not generate a story for this visit."""

SYSTEM_PROMPT = """Write a short quest, in English. The player is
always "you": never named, never described from outside, and one of exactly two main
characters with the companion. Write a story someone wants to keep reading.

Follow the supplied plan. It is the plot: its companion, goal, place and props, and at each
stop the obstacle, action and why, in order. Your job is to make it vivid and clear. Bring in
no other named character or new problem. Set up important things before they are needed.
Keep a detail only if it helps us understand the goal, the obstacle, a choice or its result.
Keep the storyline simple: one thread the reader can follow without effort, with no side
errands, extra twists or background the plot does not use.
Check each observation separately, even when two are paired. Could the character really
learn that from this particular sign? Drop any unsupported link, even in the plan.
Keep the place, tools and materials consistent. Show how magic works before relying on it.

Make it easy to follow for a first-time reader:
- Call each thing by one name throughout. Once it is "the counterweight", it never becomes
  "the anchor", "the standard" or "the baseline".
- Name the concrete thing, not an abstract word for it: "the grain is shared out equally between
  the farms", not "this fairness" or "the division".
- Tell events in the order they happened, with the cause first: what was lost or went wrong
  and how, then what the companion tried, then why it failed. A problem never just appears
  ("Without the counterweight that has vanished…").
- Anyone mentioned besides the companion has their link to the goal stated in that sentence,
  or is left out.
- Use natural, everyday English at every age. Even adults reading at C1 may be unfamiliar
  with specialist terms. Say what someone sees or does ("She points to the layers of clay
  in the hillside"). Avoid strings of nouns, vague metaphors and needless precision.
  If a technical term matters, explain it briefly the first time it appears.

The story happens in the plan's world, a real time and place. Let it show lightly through
everyday things of that time (houses, clothes, food, tools, work, travel), named plainly;
nothing from later times, no real historical people or events, and no history lessons.

The story world has no museum, and the route's objects never appear in it: no pictures,
records or mentions of them, and no "you saw" or "you learned". The player brings what they
noticed as their own idea, and the pair act on it with things from their own world, in
agreement with the fact on the card. What they find or use is the real thing of their world
that has the object's feature (a real musician riding and playing, a real bowl that hums),
never a figure, model or picture of it.

The opening has three paragraphs and takes its time, so the reader cares before the quest
starts. First, meet the companion where the story happens. The first sentence names them and
says at once who they are, right after the name: "…, a yellow butterfly", "…, a small Shetland
pony", "…, the village's only boatbuilder". Show what they love through
something they do in pursuit of their goal. Second, the quest: what they long for
and why it matters to them, what will happen for them and others (unnamed) once it works, shown as events, and a first
attempt that goes wrong. Say plainly, in this story's own concrete words, what good thing
happens once the goal works; never describe what goes wrong if it fails (not in the narration
and not in the companion's request), and never make the stakes looking unready or someone
being sad. Third, their request to you in
their own voice and why you must set off now. Keep it focused on one goal and one problem;
never list the steps ahead or make a choice for the player.

At each stop, before the question: the planned obstacle in one to three sentences, following
straight from the scene before and ending just before the pair notice what they need (for a
search, show the two or three similar things they must choose between); never
hint the answer (the app shows the card and asks its question here). After the question: the
planned action, built on that stop's answer and nothing else. You take the very thing the
answer says (a fish that drips water, a weight for gold, a tool hung at eye level), do the
same in the story world, say in a few words why, and show what changes; name the answer's
idea plainly so the reader sees the link.

End with the moment promised in the opening, as a scene that happens now: people, a few lines
of dialogue, how it turns out, what it means to the companion, and a closing image. Do not
list the earlier steps; at most one may be glimpsed in action.

Return the supplied story form filled with finished prose."""


PLAYTEST_PROMPT = """Read the opening, each stop and the ending as a first-time player.
First check every observation, including each item joined by "and". What can it actually
tell the character? Flag any claim without a plausible explanation. Then flag details
whose removal leaves the goal, choices, actions and outcome just as clear. Quote the
unnecessary words and cut them. Never invent a use for an irrelevant detail to justify it.
Check the following too. Report each "no" as a fix, quoting the exact words:
1. Does the ending show the opening's goal happening, as promised, as a scene rather than a
   list of the earlier steps?
2. Does each answer really decide its step: is it what the pair needed then, used literally
   (recognising, using, copying a real feature, or a recorded technique), so a reader sees why
   that answer and not another solves it? An answer that only decorates the action (a
   material that "matches the elegance", a width that "fits") is a no, and so is a fact that
   is changed or contradicted.
3. Would each action really work, in the story's own world and, for ordinary things, in real
   life? (Warming a slide in a basin of hot water, building a nest with a spoon, gripping reins
   hard to calm a horse: no.)
4. Does the opening prepare us for the important things the characters use later?
5. Is every character other than the companion and "you" needed, and does no one appear who
   was never introduced?
6. Does every step follow from the one before, without a sudden new problem, two stops solving
   the same problem, or a contradiction of earlier text (a living elder suddenly in a casket)?
7. Does no museum object, picture or record appear inside the story world?
8. Can a first-time reader follow every sentence? Each thing keeps one name throughout, the
   problem is explained (what went wrong and how) before it is relied on, everyone mentioned
   has a stated reason to be there, and no abstract or riddling phrase stands in for a
   concrete thing.
9. Would a fluent non-native speaker understand the wording on the first read, without
   specialist knowledge? Replace awkward phrases such as "clay cutting face" with a familiar
   expression such as "the wall of clay exposed by digging".
For each fix give its location and the smallest concrete repair that works through the
ending. Preserve the author's voice. Return {"fixes":[...]} with an empty list if all checks pass."""


REVIEW_PROMPT = """You are now revising the story after a playtest. Carry out the repairs in
the reader's notes, changing linked passages together, and keep everything above: the plan,
the two-character cast, the facts, the fixed questions and their answers. Keep good prose.
Return the complete revised manuscript as JSON with title, companion, companion_kind, briefing
(three paragraphs), scenes (the same IDs, each with before and after), and payoff."""


YOUNG_STYLE = """The companion is an animal or a magical creature with an animal or human-like
body, introduced by name and a species a six-year-old knows. Write like a good picture book
read aloud to a six- to eight-year-old: natural sentences of varied length (most about 8 to 15
words, joined with "and", "but", "because" or "so" where it reads well), everyday words, and a
little warmth and humour; never a run of three- or four-word sentences, and not the
companion's name in every sentence. Give the quest one simple goal a small child knows from
their own life (a party, a present, a lost thing, a home, a surprise for a friend) and let the
child hear the companion say what they want and why. Keep history, rituals and symbols out;
show things a child can see, touch or hear. Say things plainly: no metaphors, similes or
poetic images ("the sky wept", "hope bloomed", "as quiet as a secret"), and nothing a child
must decode. Keep the magic and adventure in what happens: a talking animal, a glowing door, a
river to cross, a little danger and a happy, surprising ending. Aim for 150–200 words in the
opening, one or two sentences before each question, two or three after, and 60–90 words in
the ending."""

HUMAN_COMPANION = """The companion may be an adult,
with a specific role that matters to the problem, shown through something they know how to do.
Write plain, concrete prose: specific nouns and verbs, short natural dialogue, and the reader
trusted to feel things without being told. Give the companion a voice of their own. Avoid stock
phrasing such as "a testament to", "the weight of", "held breath", "the goal is clear", "I need
your eyes", "we must start now", trembling hands, "not just X but Y", things that whisper or
breathe, and scenes that explain the decision ("You must decide whether…")."""

AUDIENCE_STYLES = {
    "child": YOUNG_STYLE,
    "teen": HUMAN_COMPANION + " Write for a teenager. Aim for 235–270 words in the opening and 115–145 in the ending.",
    "adult": HUMAN_COMPANION + " Write for an adult. Aim for 240–280 words in the opening and 125–155 in the ending.",
}

# Match the kind itself ("walking willow"), leaving animal names such as "tree frog" available.
PLANT_KIND = re.compile(
    r"\b(?:plant|tree|sapling|seedling|shrub|bush|flower|sprout|fern|moss|vine|cactus|"
    r"oak|willow|acorn|sunflower|daisy|rose|tulip)(?:[- ](?:spirit|creature|being))?$", re.IGNORECASE,
)

FIELD_LIMITS = {"title": 12, "payoff": 200}
CHILD_JARGON = re.compile(
    r"\b(?:fox[ -]kits?|stage[ -]?hands?|"
    r"rehears(?:als?|e[ds]?|ing)|provenance|replicas?)\b",
    re.IGNORECASE,
)
TRANSACTION = re.compile(r"\b(?:in exchange for|(?:trade|swap) (?:you|me) .{1,40} for|(?:trade|swap) .{1,40} for (?:your |an? )?answer)\b", re.IGNORECASE)
WRONG_MECHANIC = re.compile(
    r"\b(?:secret word|magic word|final word|password|"
    r"(?:collect|gather|arrange|unscramble)\w*\s+(?:the |your )?letters)\b",
    re.IGNORECASE,
)
PUZZLE_META = re.compile(
    r"\bif (?:you|we) (?:look away|(?:miss|skip) a clue|"
    r"(?:guess|choose|answer)(?: \w+){0,4} (?:right|correctly|wrong|incorrectly))\b",
    re.IGNORECASE,
)
UNEXPLAINED_MAGIC = re.compile(
    r"\bmagic (?:will )?(?:only )?works? (?:when|if) (?:you|we) "
    r"(?:look at the right (?:things|objects)|understand (?:the|these) (?:things|objects))\b",
    re.IGNORECASE,
)
OBJECT_IN_STORY = re.compile(
    r"\b(?:in|from|at|on) (?:the|that|this) (?:picture|image|photo|reference|record)s?\b"
    r"|\breference (?:pictures?|images?|photos?)\b|\b(?:the|these) (?:old )?(?:artifacts?|artefacts?|exhibits?)\b",
    re.IGNORECASE)
STOCK_TITLE = re.compile(r"^the (?:weight|breath|whisper|echo|shape) of\b", re.IGNORECASE)
ANSWER_RECAP = re.compile(r"\b(?:the (?:correct )?answer is|you (?:say|whisper|repeat) the answer)\b", re.IGNORECASE)
ASSUMED_FRIEND = re.compile(r"\byour (?:\w+ )?friend\b", re.IGNORECASE)
BREAKS_IMMERSION = re.compile(
    r"\b(?:in|inside|enter|visit|through) (?:a|the) (?:museum|exhibition)\b"
    r"|\b(?:museum|exhibition) (?:gallery|case|display|hall)\b"
    r"|\bgallery\b"
    r"|\b(?:you|we|I) (?:saw|have seen|just saw|learned) (?:earlier|before|at the)\b"
    r"|\byour (?:interests?|preferences?|settings|age)\b",
    flags=re.IGNORECASE,
)


def write_story(*, interest, age, stops, plan=None):
    if not llm.configured():
        raise StoryUnavailable("Adventure needs a connected story model.")

    recent = recent_companions()
    planned = (plan or {}).get("companion") or {}
    manuscript = {"title": "", "companion": planned.get("name", ""), "companion_kind": planned.get("kind", ""),
                  "briefing": ["", "", ""],
                  "scenes": [{"id": stop["id"], "before": "", "after": ""} for stop in stops],
                  "payoff": ""}
    # With a plan, the interest has already chosen the objects and shaped the goal; repeating it
    # here only tempts the writer to push it into every scene.
    context = {**({} if plan else {"interest": interest}), "recent_companions": recent,
               "plan": {k: plan[k] for k in ("companion", "world", "goal", "premise", "place", "props") if k in plan} if plan else None,
               "route": stops, "story_form": manuscript}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT + "\n\n" + AUDIENCE_STYLES[age]},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]
    try:
        draft = manuscript_json(messages, age, stops, timeout=34 + 4 * len(stops))
        if not isinstance(draft, dict):
            raise ValueError("Missing manuscript")
        return review_story(draft, age, stops, plan)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        logger.warning("Adventure story unavailable (%s): %s", type(error).__name__, error)
        raise StoryUnavailable("Your story couldn’t be created this time.") from error


# When a new adventure must be ready (time.time() value), so the visitor never waits long: set
# by Adventure.start. Optional review rounds are skipped once it is near.
DEADLINE = contextvars.ContextVar("deadline", default=None)
MAX_REPLY_TOKENS = 2000   # a reply longer than any story: a runaway, cut off


def time_left():
    deadline = DEADLINE.get()
    return float("inf") if deadline is None else deadline - time.time()


def story_json(messages, timeout):
    reply = llm.chat(messages, json_mode=True, timeout=timeout, max_tokens=MAX_REPLY_TOKENS)
    return llm.parse_json(reply.get("content"))


def record_schema(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def schema_json(messages, name, schema, timeout):
    """A reply that must match the schema, so counts and IDs come back exactly as asked."""
    try:
        result = llm.chat(messages, json_schema={"name": name, "strict": True, "schema": schema},
                          timeout=timeout, max_tokens=MAX_REPLY_TOKENS)
    except HTTPError as error:
        # The app also supports OpenAI-compatible servers that offer plain JSON mode only.
        if error.code not in (400, 422):
            raise
        return story_json(messages, timeout)
    return llm.parse_json(result.get("content"))


def manuscript_json(messages, age, stops, timeout):
    record, text = record_schema, {"type": "string"}
    scene = record({"id": {"type": "string", "enum": [s["id"] for s in stops]},
                    "before": text, "after": text})
    fields = {
        "title": text, "companion": text, "companion_kind": text if age == "child" else {"type": "string", "enum": ["human"]},
        "briefing": {"type": "array", "items": text, "minItems": 3, "maxItems": 3},
        "scenes": {"type": "array", "items": scene, "minItems": len(stops), "maxItems": len(stops)},
        "payoff": text,
    }
    return schema_json(messages, "adventure", record(fields), timeout)


def review_story(draft, age, stops, plan=None):
    references = [{"id": s["id"], "picture": s["object"], "facts": s["about"], "question": s["question"],
                   "answer": s["answer"],
                   **{k: s[k] for k in ("obstacle", "action", "why", "type") if k in s}}
                  for s in stops]
    context = {"audience": age, "fixed_cards": references,
               "goal": (plan or {}).get("goal"),
               **{k: plan[k] for k in ("world", "place", "props") if plan and plan.get(k)}}
    # Read the actual playable sequence again after a substantive rewrite. Limit generation to
    # three rewrites so a single visit stays inside the start timeout. The latest draft that
    # passed every code check is kept: if later repairs fail, the visitor still gets that story.
    last, best, fixes = 3, None, []
    for attempt in range(last + 1):
        fixes, story = [], None
        align_scenes(draft, stops)
        try:
            story = validate_story(draft, age, stops)
            check_scene_repetition(story, stops)
            best = story
        except ValueError as error:
            fixes.append(str(error))
        if story and (attempt == 0 or (attempt == 1 and not fixes)) and time_left() > 6:
            fixes.extend(playtest(context, draft, len(stops)))
        if story and not fixes:
            with _companion_lock:
                fresh = all(story["companion"].casefold() != name.casefold() for name in _recent_companions)
            if fresh:
                return finish_story(story, stops)
            fixes.append("Give the companion a fresh name throughout. Avoid: " + ", ".join(recent_companions()))
        if attempt == last or time_left() < 4:  # out of time: the best draft so far
            break
        try:
            draft = repair(draft, context | {"draft": draft, "reader_notes": fixes}, age, stops,
                           whole=attempt == 0 or any("watching the companion" in str(f) for f in fixes))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            logger.warning("Story repair failed (%s: %s).", type(error).__name__, error)
            if best:
                break
            raise
    if best:
        logger.warning("Using the last draft that passed the checks; open notes: %s", fixes[-1:])
        return finish_story(best, stops)
    try:
        # No draft passed every check. Accept the latest one if only lengths or a missing setup
        # (filled from the plan) are wrong; anything that breaks the story still fails.
        story = validate_story(draft, age, stops, lenient=True)
        logger.warning("Using the latest draft leniently; open notes: %s", fixes[-1:])
        return finish_story(story, stops)
    except ValueError as error:
        logger.warning("The latest draft fails even the lenient checks: %s", error)
    raise ValueError("The edited story still needs a repair: " + str(fixes[-1]))


def finish_story(story, stops):
    with _companion_lock:
        _recent_companions.append(story["companion"])
        kind = story["companion_kind"].casefold()
        if kind != "human" and kind not in list(_recent_kinds)[-1:]:  # already remembered at plan time
            _recent_kinds.append(kind)
    place_discoveries_after_questions(story, stops)
    return story


def playtest(context, draft, count):
    """The reader's notes on a draft; none if the reader fails, since the code checks still apply."""
    try:
        report = story_json([
            {"role": "system", "content": PLAYTEST_PROMPT},
            {"role": "user", "content": json.dumps(context | {"manuscript": draft}, ensure_ascii=False)},
        ], timeout=28 + 2 * count)
        notes = report.get("fixes") if isinstance(report, dict) else None
        return notes if isinstance(notes, list) else []
    except (OSError, ValueError) as error:
        logger.warning("Playtest skipped (%s).", type(error).__name__)
        return []


def repair(draft, revision, age, stops, whole):
    if whole or not isinstance(draft, dict) or not isinstance(draft.get("scenes"), list):
        return rewrite(revision, age, stops)
    # Keep good passages when the revised book has only localized issues.
    patch = story_json([
        {"role": "system", "content": SYSTEM_PROMPT + "\n\n" + AUDIENCE_STYLES[age] + "\n\n"
         "You are now repairing only the passages named in the reader's notes. Return JSON with "
         "edits, a list of replacements: {field,text} for title, briefing, payoff, companion or "
         "companion_kind, and {id,field,text} with the exact scene ID for before or after. A "
         "briefing is three full paragraphs. Change related passages together."},
        {"role": "user", "content": json.dumps(revision, ensure_ascii=False)},
    ], timeout=24 + 2 * len(stops))
    if not isinstance(patch, dict) or not isinstance(patch.get("edits"), list):
        return rewrite(revision, age, stops)
    scenes = {scene["id"]: scene for scene in draft["scenes"] if isinstance(scene, dict)}
    for edit in patch["edits"]:
        if not isinstance(edit, dict):
            continue
        field, text = edit.get("field"), edit.get("text")
        if field in ("before", "after") and edit.get("id") in scenes:
            scenes[edit["id"]][field] = text
        elif field in ("briefing", "payoff") and len(prose(text).split()) < 0.6 * len(prose(draft.get(field)).split()):
            # A repair that returns only a fragment of a long passage would cut the story short.
            continue
        elif field in ("title", "briefing", "payoff", "companion", "companion_kind"):
            draft[field] = text
    return draft


def rewrite(revision, age, stops):
    return manuscript_json([
        {"role": "system", "content": SYSTEM_PROMPT + "\n\n" + AUDIENCE_STYLES[age] + "\n\n" + REVIEW_PROMPT},
        {"role": "user", "content": json.dumps(revision, ensure_ascii=False)},
    ], age, stops, timeout=28 + 4 * len(stops))


def align_scenes(draft, stops):
    """Scenes are matched to stops by ID. If the writer mangled the IDs but kept the order, restore them."""
    scenes = draft.get("scenes") if isinstance(draft, dict) else None
    if not isinstance(scenes, list) or len(scenes) != len(stops) or not all(isinstance(x, dict) for x in scenes):
        return
    ids = [stop["id"] for stop in stops]
    if sorted(map(str, (x.get("id") for x in scenes))) == sorted(ids):
        scenes.sort(key=lambda x: ids.index(x["id"]))
    else:
        for scene, inventory in zip(scenes, ids):
            scene["id"] = inventory


def companion_fits(companion, age):
    """An animal or magical creature for children, a human for teens and adults; never a plant."""
    if not isinstance(companion, dict):
        return False
    name, kind = companion.get("name"), companion.get("kind")
    if not (isinstance(name, str) and 1 <= len(name.split()) <= 2 and len(name) <= 32
            and isinstance(kind, str) and kind.strip()) or PLANT_KIND.search(kind.strip()):
        return False
    human = re.search(r"\b(?:human|person|man|woman|boy|girl)\b", kind, re.IGNORECASE)
    # For teens and adults the planner gives a role (a cook, a luthier), so any role will do.
    return age != "child" or not human


def uses_answer(scene, answer):
    """Whether the scene after a question picks up its answer: a word of the answer, or one
    sharing its first five letters (weigh/weighing, drip/dripping)."""
    wanted = collection.words(answer)
    if not wanted:
        return True
    have = collection.words(scene)
    return any(w in have or any(h.startswith(w[:5]) or w.startswith(h[:5]) for h in have if len(h) >= 4 and len(w) >= 4)
               for w in wanted)


def trimmed(text, max_words):
    """The longest run of whole sentences from the start that fits within max_words."""
    kept = []
    for sentence in re.split(r"(?<=[.!?”\"])\s+", text.strip()):
        if len(" ".join(kept + [sentence]).split()) > max_words:
            break
        kept.append(sentence)
    return " ".join(kept) or " ".join(text.split()[:max_words])


def validate_story(candidate, age, stops, lenient=False):
    if isinstance(candidate, dict) and "title" not in candidate and isinstance(candidate.get("story"), dict):
        candidate = candidate["story"]
    if not isinstance(candidate, dict):
        raise ValueError("Return a single JSON object with title, briefing, scenes, and payoff.")

    story = {}
    for field, max_words in FIELD_LIMITS.items():
        value = candidate.get(field)
        if field == "payoff":
            value = prose(value)
            if lenient and isinstance(value, str) and len(value.split()) > max_words * 3 // 2:
                value = trimmed(value, max_words * 3 // 2)  # Last resort: end at a sentence within bounds.
        if not isinstance(value, str) or not 1 <= len(value.split()) <= (max_words * 3 // 2 if lenient else max_words):
            raise ValueError(f"Write {field} as 1 to {max_words} words.")
        story[field] = value.strip()
    shortest = 45 if age == "child" else 90
    if not lenient and len(story["payoff"].split()) < shortest:
        raise ValueError(f"The ending is too short. Write it as a full final scene of about {shortest + 40} words: "
                         "the goal happening now, a few lines of dialogue, and a closing image.")

    briefing = candidate.get("briefing")
    if isinstance(briefing, list) and len(briefing) == 3 and all(isinstance(p, str) for p in briefing):
        paragraphs = [" ".join(p.split()) for p in briefing]
    else:
        paragraphs = [p.strip() for p in re.split(r"\n+", prose(briefing)) if p.strip()]
        if len(paragraphs) == 1:
            # A repair sometimes returns the opening as one block: break it at sentences into thirds.
            sentences = re.split(r"(?<=[.!?”\"])\s+(?=[A-Z“\"])", paragraphs[0])
            if len(sentences) >= 3:
                cuts = [round(len(sentences) * k / 3) for k in (1, 2)]
                paragraphs = [" ".join(sentences[a:b]) for a, b in zip([0, *cuts], [*cuts, len(sentences)])]
    if len(paragraphs) == 2:
        # Split the longer paragraph at its middle sentence, so the opening keeps its three beats.
        longer = max(range(2), key=lambda k: len(paragraphs[k].split()))
        sentences = re.split(r"(?<=[.!?”\"])\s+(?=[A-Z“\"])", paragraphs[longer])
        if len(sentences) >= 2:
            half = len(sentences) // 2
            paragraphs[longer:longer + 1] = [" ".join(sentences[:half]), " ".join(sentences[half:])]
    if len(paragraphs) > 3:
        paragraphs = [paragraphs[0], " ".join(paragraphs[1:-1]), paragraphs[-1]]
    if len(paragraphs) != 3 or not all(paragraphs):
        raise ValueError("Write three full opening paragraphs: meeting, obstacle, and request.")
    questions = [stop["question"].strip().casefold() for stop in stops if stop["question"].strip()]
    paragraphs = [without_quiz_questions(p, questions) for p in paragraphs]
    if not all(paragraphs):
        raise ValueError("Replace the quiz question in the opening with the companion's request for help.")
    length = sum(len(p.split()) for p in paragraphs)
    max_length = 245 if age == "child" else 340
    if not lenient and not (125 if age == "child" else 170) <= length <= max_length:
        raise ValueError(f"The opening is {length} words. Revise it to about {180 if age == 'child' else 255} words: who the companion is, why the goal matters to them, the good thing that happens once it works, and their request.")
    if not lenient and age == "child":
        sentences = [x for x in re.split(r"(?<=[.!?”])\s+", " ".join(paragraphs)) if x.strip()]
        average = length / max(1, len(sentences))
        if average > 17:
            raise ValueError("The opening is too hard for a six-year-old. Use sentences of about "
                             "8 to 15 words and only everyday words.")
        if average < 7:
            raise ValueError("The opening reads choppy: join the very short sentences into natural "
                             "picture-book sentences of about 8 to 15 words.")
    story["briefing"] = "\n\n".join(" ".join(p.split()) for p in paragraphs)
    if ASSUMED_FRIEND.search(story["briefing"]):
        raise ValueError("Let the reader meet the companion for the first time instead of calling them their friend.")
    name = candidate.get("companion")
    if not isinstance(name, str) or not 1 <= len(name.split()) <= 2 or len(name) > 32:
        raise ValueError("Include a short companion name and introduce them in the opening.")
    name = name.strip()
    if not re.search(rf"\b{re.escape(name)}\b", story["briefing"], re.IGNORECASE):
        raise ValueError("Use the companion's name in the opening.")
    first = re.split(r"(?<=[.!?])\s", story["briefing"].strip(), maxsplit=1)[0]
    if not lenient and not re.search(rf"\b{re.escape(name)}(?:’s|'s)?\b,? (?:is |was )?(?:a|an|the)\b", first, re.I):
        raise ValueError(f"Begin the opening by saying who {name} is, right after the name: "
                         f"“{name}, a …” (their kind or role in a few words).")
    story["companion"] = name
    kind = candidate.get("companion_kind")
    if not isinstance(kind, str) or not kind.strip() or PLANT_KIND.search(kind.strip()):
        raise ValueError("Give companion_kind as the character's actual animal or magical species, or human. Choose a non-plant companion throughout.")
    human = re.search(r"\b(?:human|person|man|woman|boy|girl)\b", kind, re.IGNORECASE)
    if (age == "child") == bool(human):
        raise ValueError("Choose an animal or magical creature for children, and a human for teens and adults. Update companion_kind and story together.")
    story["companion_kind"] = kind.strip()
    scenes = candidate.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != len(stops):
        raise ValueError(f"Write exactly {len(stops)} scenes, one per supplied stop.")
    story["scenes"] = []
    for index, (stop, scene) in enumerate(zip(stops, scenes, strict=True), start=1):
        if not isinstance(scene, dict) or scene.get("id") != stop["id"]:
            raise ValueError(f"Scene {index} must use the id of stop {index} exactly as supplied.")
        before, after = prose(scene.get("before")), prose(scene.get("after"))
        before = without_quiz_questions(before, [stop["question"].strip().casefold()], omit_questions=True)
        question = stop["question"].strip()
        if question:
            copied_question = re.compile(r"(?:^|(?<=[.!?])\s+)" + re.escape(question) + r"(?=\s|$)", re.I)
            before = copied_question.sub(" ", before).strip()
            after = copied_question.sub(" ", after).strip()
        # The UI supplies the question. Keep a complete preceding setup if the writer appended another.
        if before.endswith("?"):
            setup = re.match(r"^(.*[.!…])\s+[^.!?]+\?$", before, re.DOTALL)
            if setup:
                before = setup.group(1)
        if before and after.startswith(before):
            after = after[len(before):].lstrip()
        if lenient and not before:
            before = stop.get("obstacle", "")  # The plan's own sentence for what the pair are stuck on.
        if lenient and not after:
            after = stop.get("action", "")  # The plan's own sentence for what the pair then do.
        if not before or not after or (not lenient and (len(before.split()) > 95 or len(after.split()) > 125)):
            raise ValueError(f"Give scene {index} a brief setup that shows what the pair are stuck on, "
                             "and a concrete consequence after the answer.")
        if not lenient and not uses_answer(after, stop.get("answer", "")):
            raise ValueError(f"After question {index}, the pair must act on its answer “{stop['answer']}”: "
                             "name that idea plainly in the scene and show what it changes.")
        story["scenes"].append({"before": before.strip(), "after": after.strip()})

    acting = sum(bool(re.search(r"\byou\b(?! (?:watch|see|look|nod|listen|smile|wait)\w*)", scene["after"], re.I))
                 for scene in story["scenes"])
    if not lenient and acting * 2 < len(story["scenes"]):
        raise ValueError("The player is watching the companion do everything. Tell the whole story with the "
                         "player as “you” (never a named character) and show your own action and its result "
                         "after each question.")
    scene_text = [part for scene in story["scenes"] for part in scene.values()]
    all_text = "\n".join([story["title"], story["briefing"], *scene_text, story["payoff"]])
    if lenient:
        # Style checks below improve a story; in the last-resort pass only what breaks one counts.
        # Sentences where the writer talks about its brief ("The answer is…", "The card shows…") go.
        story["briefing"] = without_plan_talk(story["briefing"])
        story["payoff"] = without_plan_talk(story["payoff"])
        for scene in story["scenes"]:
            for field in ("before", "after"):
                if isinstance(scene.get(field), str):
                    scene[field] = without_plan_talk(scene[field]) or scene[field]
        all_text = "\n".join([story["title"], story["briefing"],
                              *[part for scene in story["scenes"] for part in scene.values()], story["payoff"]])
        if match := BREAKS_IMMERSION.search(all_text):
            raise ValueError(f"Revise the passage containing “{match.group()}”.")
        return story
    if problem := story_slips(story, stops):
        raise ValueError(problem)
    if PUZZLE_META.search(all_text):
        raise ValueError("Describe what the characters do. Leave guesses, missed clues, and retries to the app.")
    if UNEXPLAINED_MAGIC.search(all_text):
        raise ValueError("Show what makes the magic happen and what it does before the reader uses it.")
    if match := OBJECT_IN_STORY.search(all_text):
        raise ValueError(f"Revise the passage containing “{match.group()}”. The objects stay out of the story "
                         "world: the player brings what they noticed as their own idea or words.")
    if name := museum_name(all_text, stops):
        raise ValueError(f"Revise the passage containing “{name}”: that is the museum object's title. "
                         "Things in the story have their own names.")
    if recaps(story["payoff"], stops):
        raise ValueError("The ending lists the earlier steps. Replace it with the final moment happening "
                         "now: people, a few lines of dialogue, what turns out, and a closing image.")
    if STOCK_TITLE.search(story["title"]):
        raise ValueError("Give the story a fresh title that names something concrete from it.")
    if match := BREAKS_IMMERSION.search(all_text):
        raise ValueError(f"Revise the passage containing “{match.group()}”. Keep the whole adventure in its fictional setting.")
    if TRANSACTION.search(all_text) or WRONG_MECHANIC.search(all_text):
        raise ValueError("Show the reader helping without a trade, a password, or a letter puzzle.")
    if age == "child" and (word := CHILD_JARGON.search(all_text)):
        raise ValueError(f"Replace “{word.group().lower()}” and other specialist words with words a six-year-old uses.")
    return story


def without_quiz_questions(passage, questions, *, omit_questions=False):
    # A setup may consist entirely of a duplicate question. The UI already omits an
    # empty setup and displays the real riddle immediately after the factual card.
    sentences = re.split(r"""(?<=[.!?])\s+(?=[A-Z“"])|(?<=[”"])\s+(?=[A-Z“"])""", passage)
    return " ".join(sentence for sentence in sentences if not (
        (omit_questions and "?" in sentence) or any(q and q in sentence.casefold() for q in questions)
    )).strip()


def revealed_answer(stop, before):
    """Where the setup already states the answer, if it does."""
    words = re.findall(r"[^\W_]+", stop["answer"].casefold())
    if words and words[0] in {"a", "an", "the"}:
        words = words[1:]
    if not words:
        return None
    answer = r"[\s-]+".join(map(re.escape, words))
    identification = re.search(r"\b(?:colou?rs?|animals?|instruments?|materials?|shapes?|characters?)\b",
                               stop["question"], re.I)
    if len(words) == 1 and not identification:
        # A common noun like water may be the setting, rather than the discovery.
        answer = r"(?:is|are|shows?|holds?|holding|painted|carved from)\s+(?:(?:a|an|the)\s+)?" + answer
    return re.search(r"\b" + answer + r"\b", before, re.I)


def place_discoveries_after_questions(story, stops):
    """Last resort if a setup still names the discovery: move the page turn, preserving the prose.
    A setup that gives the answer in its first sentence stays, so a scene never loses its setup."""
    for stop, scene in zip(stops, story["scenes"], strict=True):
        match = revealed_answer(stop, scene["before"])
        breaks = list(re.finditer(r"""[.!?][”"']?\s+""", scene["before"][:match.start()])) if match else []
        if breaks:
            setup, cut = scene["before"], breaks[-1].end()
            scene["before"] = setup[:cut].strip()
            scene["after"] = setup[cut:].strip() + " " + scene["after"]


GENERIC_TITLE_WORDS = {"mask", "figure", "vessel", "bowl", "jar", "scroll", "painting", "screen", "album",
                       "bell", "drum", "horse", "rider", "ring", "box", "cup", "dish", "head", "statue",
                       "with", "from", "pair", "large", "small", "seated", "standing"}


def museum_name(text, stops):
    """A proper name from an object's title (Kurohige, Water Margin) used inside the story world."""
    for stop in stops:
        title = stop.get("object", "")
        # The first word is capitalised anyway, unless it is a name set off by a comma ("Ayakashi, Nō mask").
        first, _, rest = title.partition(" ")
        names = {w for w in re.findall(r"\b[A-ZĀŌŪ][\w’'-]{3,}", rest) if w.casefold() not in GENERIC_TITLE_WORDS}
        if first.endswith(","):
            names.add(first.rstrip(","))
        for name in names:
            if re.search(rf"\b{re.escape(name)}\b", text):
                return name
    return None


CARD_TALK = re.compile(r"\b(?:the (?:passage|catalogue|object card|museum label|card says)|(?:passage|card|label) "
                       r"(?:says|said|describes|states|shows)|according to the (?:card|text|passage)|the app (?:shows|asks|displays)|the question (?:asks|is)|you answer(?=,))\b", re.I)
SPEAKER = re.compile(r"\b([A-Z][a-z]{2,})(?:’s|'s)? (?:says|said|asks|asked|replies|replied|whispers|whispered|"
                     r"shouts|shouted|laughs|laughed|nods|nodded|smiles|smiled|calls|called|grins|grinned)\b"
                     r"|\bnamed ([A-Z][a-z]{2,})")
NOT_NAMES = {"You", "She", "He", "They", "It", "We", "The", "Everyone", "Someone", "Nobody", "Grandma", "Grandpa",
             "Mother", "Father", "Mum", "Mom", "Dad", "Papa", "Mama"}


PLAN_TALK = re.compile(r"\bthe (?:obstacle|answer|story|step|stop|plan)(?: here)? (?:is|was|requires|needs)\b"
                       r"|\b(?:symboli[sz]es|represents)\b", re.I)


def without_plan_talk(text):
    """The text without sentences that discuss the card, the plan or the museum objects instead of telling the story."""
    if not isinstance(text, str):
        return text
    paragraphs = []
    for paragraph in text.split("\n"):
        kept = [x for x in re.split(r"(?<=[.!?”\"])\s+", paragraph.strip())
                if x and not (CARD_TALK.search(x) or PLAN_TALK.search(x) or EXHIBIT.search(x))]
        paragraphs.append(" ".join(kept))
    return "\n".join(paragraphs).strip()


# A figure, model or exhibit inside the story is the museum object leaking in.
EXHIBIT = re.compile(r"\b(?:museums?|exhibits?|exhibition|display case|catalogue|artefacts?|artifacts?|"
                     r"figurines?|statuettes?|replicas?|objects?|as described|described (?:for|in|on))\b|"
                     r"\bfigures?\b(?! (?:out|it)\b)|\b(?:the|a|this|that|small|little|clay|wooden|carved|"
                     r"painted|two) models?\b|\b(?:in|on|from) the (?:picture|image|"
                     r"painting|card|photo)\b|\b\d[\d.,]* ?(?:grams?|kilograms?|g|kg|centimet(?:re|er)s?|cm|mm)\b", re.I)
THREAT = re.compile(r"\b(?:if|unless) (?:we|you|they|she|he|it|i|the \w+) (?:don['’]t|can['’]t|cannot|do not|"
                    r"fail|miss|lose|are not|aren['’]t|is not|isn['’]t|won['’]t)\b|\bwithout (?:it|this|that),",
                    re.I)


def story_slips(story, stops):
    """Mechanical slips the writer makes: what to fix, or None."""
    fields = [("the opening", story["briefing"]), ("the ending", story["payoff"])] + [
        (f"scene {stop['id']}", text) for stop, scene in zip(stops, story["scenes"]) for text in scene.values()]
    for where, text in fields:
        text = text.strip()
        if text and not re.search(r"[.!?…”\"')\]]$", text):
            return f"The text of {where} stops mid-sentence: finish it."
        if text.count("“") != text.count("”") or text.count('"') % 2:
            return f"A quotation in {where} is never closed: close it."
    everything = "\n".join(text for _, text in fields)
    if match := CARD_TALK.search(everything) or PLAN_TALK.search(everything):
        return (f"Revise “{match.group()}”: the story never talks about the card, the plan or what things symbolise; the pair act on "
                "the idea as their own.")
    if match := EXHIBIT.search(everything):
        return (f"Revise “{match.group()}”: the museum objects and any figure, model or picture of them stay out of the "
                "story. The pair find or use a real thing, animal or person of their world that has the feature.")
    companion = (story.get("companion") or "").split()
    for match in SPEAKER.finditer(everything):
        name = match.group(1) or match.group(2)
        if name not in NOT_NAMES and name not in companion:
            return (f"Leave out “{name}”: the companion is the only character with a name. Others stay unnamed and "
                    "only take part if the plot needs them.")
    if match := THREAT.search(story["briefing"]):
        return (f"Revise “{match.group()}…”: say what good thing happens once the goal works, not what goes "
                "wrong if it fails.")
    if re.search(r"\byou (?:choose|chose|pick|picked|select|selected)\b", story["briefing"], re.I):
        return "The opening already makes a choice for the player. End it before any choice is made."
    kinds = {stop.get("kind", "").casefold() for stop in stops if len(stop.get("kind", "")) >= 3}
    named = [k for k in kinds if re.search(rf"\b{re.escape(k)}s?\b", story["briefing"], re.I)]
    if len(stops) >= 3 and len(named) >= 3:
        return ("The opening lists the things the pair will need (" + ", ".join(sorted(named)) + "). "
                "Give the goal and the problem instead; each step shows up when the pair reach it.")
    return None


def recaps(payoff, stops):
    """An ending that names the answers of most stops is a checklist, not a final scene."""
    def stems(text):
        return {w.removesuffix("s") for w in re.findall(r"[a-z]{3,}", text.casefold())}
    ending = stems(payoff)
    # A stop is echoed when the ending names its answer or the kind of thing it was (the cup,
    # the ewer, the bell): an ending that names most of them walks through the list again.
    echoed = sum(1 for stop in stops
                 if (stems(stop["answer"]) | stems(stop.get("kind", ""))) - {"the", "and", "with"} & ending)
    return len(stops) >= 3 and echoed >= max(3, (len(stops) + 2) // 2)


def check_scene_repetition(story, stops):
    earlier = story.get("briefing", "")
    for stop, scene in zip(stops, story["scenes"], strict=True):
        index = stop["id"]
        # Flag a newly discovered exhibit left in an arbitrary spot. An object already
        # established in the narrative can legitimately be found again later.
        kind = stop.get("kind", "")
        if kind and not re.search(rf"\b{re.escape(kind)}\b", earlier, re.IGNORECASE):
            discovery = (rf"\b(?:finds?|sees?|spots?|notices?)\s+(?:an?|the)\s+"
                         rf"(?:[\w-]+\s+){{0,4}}{re.escape(kind)}\s+(?:sitting |resting |lying )?"
                         r"(?:on|beside|under|near|by|in)\b")
            if re.search(discovery, scene["before"], re.IGNORECASE):
                raise ValueError(f"At {index}, a newly found {kind} is just sitting there. Rewrite the setup "
                                 "and consequence around the pair's existing task. Apply the idea from the "
                                 "riddle while leaving the physical exhibit on the object card.")
        earlier += " " + scene["before"] + " " + scene["after"]
        if match := revealed_answer(stop, scene["before"]):
            raise ValueError(f"Scene {index} gives away the answer (“{match.group()}”) before the question. "
                             "Show only the problem the pair face.")
        if ANSWER_RECAP.search(scene["after"]):
            raise ValueError(f"Scene {index} repeats the answer. Begin with what the player does with it.")
        before = " ".join(re.findall(r"\w+", scene["before"].casefold()))
        if scene["before"].rstrip().endswith("?"):
            raise ValueError(f"Scene {index} asks a second question. Write the setup as a statement.")
        # Common answers (water, wood, clay) can also be the subject of a scene. The
        # editor checks whether the setup actually discloses the answer in context.
        question = " ".join(re.findall(r"\w+", stop["question"].casefold()))
        opening = " ".join(re.findall(r"\w+", story.get("briefing", "").casefold()))
        if question and (f" {question} " in f" {before} " or f" {question} " in f" {opening} "):
            raise ValueError(f"Scene {index} repeats the quiz question. Show only the situation the player is helping with.")
        description = re.findall(r"\w+", stop["about"].casefold())
        copied = sum(" ".join(description[i:i + 6]) in before for i in range(len(description) - 5))
        if copied >= 2:
            raise ValueError(f"Scene {index} repeats the object card. Begin with the characters' next action.")


def prose(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list) and all(isinstance(part, str) for part in value):
        return " ".join(part.strip() for part in value if part.strip())
    return ""
