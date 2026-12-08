"""Write a complete fictional arc once, before a visitor sees the first stop."""

import json
import random
import logging
import re
from collections import deque
from threading import Lock
from urllib.error import HTTPError

import collection
import llm

logger = logging.getLogger(__name__)
_recent_companions = deque(["Pip"], maxlen=20)
_companion_lock = Lock()


def recent_companions():
    with _companion_lock:
        return list(_recent_companions)


# Seeds against the model's habits (raccoons, festivals, workshops in crisis). The planner may
# depart from them when the objects call for something else.
SETTINGS = ["a fishing village on stilts", "a mountain pass in early snow", "a river market at dawn",
            "an island after a storm", "a desert caravan camp", "a rice-terrace hamlet", "a city rooftop garden",
            "a forest clearing at dusk", "a harbour on a feast day", "a farm at harvest", "a night train",
            "a lakeside camp", "a hillside tea garden", "a family courtyard before a wedding",
            "a school on the last day of term", "a ferry crossing a wide river", "a quiet temple garden",
            "a bustling kitchen before guests arrive", "a valley where a road is being built"]
CHILD_KINDS = ["otter", "hedgehog", "tortoise", "goat", "penguin", "frog", "badger", "crane", "mole", "lynx",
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
    named = [w.removesuffix("s") for w in re.findall(r"[a-z]+", interest.casefold())
             if w.removesuffix("s") in NAMED_KINDS or w in NAMED_KINDS]
    if age == "child" and named:
        seed = {"companion_kinds_to_choose_from": named[:1]}
    elif age == "child":
        kinds = [k for k in CHILD_KINDS if k not in recent and k != "raccoon"]
        seed = {"companion_kinds_to_choose_from": rng.sample(kinds, 4)}
    elif interest.strip():
        # The role comes from the interest (music: a musician, a dancer, an instrument maker), so a
        # random role never pulls the quest away from it.
        seed = {"companion_role": f"someone whose work or passion is {interest.strip()}"}
    else:
        seed = {"companion_roles_to_choose_from": rng.sample(OLDER_ROLES, 4)}
    return seed | {"settings_to_choose_from": rng.sample(SETTINGS, 3)}

class StoryUnavailable(Exception):
    """Adventure could not generate a story for this visit."""

SYSTEM_PROMPT = """Write a short illustrated quest about the visitor's interest. Tell it in
English as “you”: the player is always “you”, never named, never described from outside,
and is one of exactly two main characters with the companion. Imagine writing a book someone will want to turn the page of.

Follow the supplied plan: its companion, goal, and the obstacle, action and why at each stop,
in order. It is the plot; your job is to make it vivid and clear. The story world has no
museum, and the objects of the route never appear in it: no pictures, records or references
of them. The player brings what they noticed into the story as their own idea, spoken or acted on
in the story world, and the pair act on it with things from their own world. The idea must
agree with the fact on the card, never bend it.

The opening has three paragraphs and takes its time, so the reader cares before the quest
starts. First, meet the companion in their own world: who they are, what they love or are
known for, one small specific detail that makes them likeable, and the place around them.
Second, the quest: what they long for and why it matters to them personally, who else
depends on it, what will be lost if it fails, and a first attempt that goes wrong. Third,
their request to you in their own voice, what the goal needs, and why you must set off now.
Keep the opening focused: the companion is the only character with a name and the only one
who acts; anyone who waits for the goal is mentioned in passing, unnamed (her grandmother,
the village). One place, one goal, one problem. Mention only things the quest uses later or
that show why the goal matters; leave out side details that go nowhere.
Make clear what the goal needs, so every later step belongs to it. Before
each question, show the planned obstacle in one to three sentences, ending just before the
pair notice what they need. Right after the setup the app shows the object's card and asks
its question about the object, so never hint the answer. After the question, show the
planned action, built on that stop's answer and nothing else: you take the very thing the
answer says (a fish that drips water, a weight for gold, a tool hung at eye level) and do the
same in the story world with your own things, say in a few words why, and show what changes.
Name the answer's idea plainly in the scene after it, so the reader sees the link. Never
mention the objects, or that you saw or learned something, inside the story. Each stop's
setup leads straight from the scene before; bring in no new character or problem the
reader has not met. Keep every detail
consistent with what came before: the same place, tools and materials. If there is magic,
show the reader how it works before relying on it.

End with the moment promised in the opening, as a scene that happens now: people, a few
lines of dialogue, what is at stake and how it turns out, what it means to the companion,
and a closing image. Do not list the earlier steps; at most one may be glimpsed in action.

Return the supplied story form filled with finished prose. The app shows the facts and the
question itself. Leave the answer a discovery."""


PLAYTEST_PROMPT = """Read the supplied visit in order as a first-time player. Check the opening,
each question and its consequence, and the ending. Do not write a new story. Identify up to
three specific places where you would stop and say “but how?” or “why?”. Check movement,
materials, who is present, what the picture proves, and whether the ending fulfils the
opening wish. Check that each answer is what the pair needed at that moment and that the
action uses it literally (recognising, using, copying a real feature, or a recorded
technique), without a loose metaphor or invented science. Flag any museum object, picture or
record appearing inside the story world, and any scene that does not match its stop. Flag an
ending that sums up or lists the earlier steps instead of playing out the final moment, and
any action that contradicts or changes the fact on its card. Check that what each answer shows
is exactly what the pair use next, and that it really decides the step: a reader must see
why that answer, and not another, solves the problem. Flag a step where the answer only
decorates the action (a material that "matches the elegance", a width that "fits"), and any
action that would be wrong or unsafe in real life (gripping reins hard to calm a horse). Check that no two stops solve the
same problem, and that later scenes do not contradict the opening's place, tools or materials. For each real problem, give its location and the smallest concrete repair
that works through the ending. When an object is a loose fit, prefer a visual comparison
over inventing an ability, historical use or magical unlock. Return {"fixes":[...]}.
Report genuine contradictions that affect understanding. Leave stylistic preferences alone.
A coherent story should have an empty list."""


REVIEW_PROMPT = """You are editing a story after a playtest. Carry out the specific repairs
in the reader's notes. Change linked passages together. Keep the two-character cast, intact
facts, fixed questions and answer order. Use the pair's own tools to act; the picture can
suggest an idea. The opening should read as three full paragraphs of the actual story.
Remove dialogue that announces an answer and keep answers out of setups. Preserve good prose.
Return the complete revised manuscript as JSON with title, companion, companion_kind,
briefing (three paragraphs), scenes (the same IDs, each with before and after), and payoff."""


YOUNG_STYLE = """Choose an animal or a magical creature with an animal or human-like body.
Introduce the animal or creature by name and species using words a six-year-old knows.
Let the child hear the companion say what they want and why. Plants belong in the scenery. Use familiar animal names. Write like a good picture book read
aloud to a six- to eight-year-old: natural, flowing sentences of varied length (most about
8 to 15 words, joined with "and", "but", "because" or "so" where it reads well), everyday
words, and a little warmth and humour. Never write a run of three- or four-word sentences,
and don't repeat the companion's name in every sentence. Give the quest one simple goal a small child knows from their own life (a party,
a present, a lost thing, a home, a friend who is sad) and one clear problem. Name only the
companion. Keep history, rituals and symbols out of the story; show
things a child can see, touch or hear. Say things plainly: no metaphors, similes or poetic
images ("the sky wept", "hope bloomed", "a heart of gold", "as quiet as a secret"), no
feelings described through objects, and nothing a child must decode. Keep the magic and
adventure in what happens, not in the wording: a talking animal, a glowing door, a river that
must be crossed, a clear goal, a little danger and a happy, surprising ending. Every step says
plainly what the problem is, what you do and what happens next. Aim for 170–220 words in the opening, one or two
sentences before each question, two or three after, and 70–100 words in the ending."""

HUMAN_COMPANION = """Use the literal value "human" for companion_kind. Your companion may be an adult. Give them a specific role
that matters to the problem. Show it through something they know how to do. Write plain,
concrete prose: specific nouns and verbs, short natural dialogue, and the reader trusted to
feel things without being told. Avoid stock phrasing such as “a testament to”, “the weight
of”, “held breath”, “the goal is clear”, “I need your eyes”, “we must start now”, trembling hands, “not just X
but Y”, and things that whisper or breathe. Give the companion a voice of their own: their
own turns of phrase, humour or bluntness, not a narrator's. In scenes, never explain the
decision (“You must decide whether…”) and never point at the answer before it is chosen."""

AUDIENCE_STYLES = {
    "child": YOUNG_STYLE,
    "teen": HUMAN_COMPANION + " Write for a teenager. Leave room to draw conclusions from evidence. Aim for 260–300 words in the opening and 130–160 in the ending.",
    "adult": HUMAN_COMPANION + " Write for an adult. Give the reader room to reason from evidence. Aim for 270–310 words in the opening and 140–170 in the ending.",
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
    context = {"interest": interest, "recent_companions": recent,
               "plan": {k: plan[k] for k in ("companion", "goal", "premise") if k in plan} if plan else None,
               "route": stops, "story_form": manuscript}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT + "\n\n" + AUDIENCE_STYLES[age]},
        {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
    ]
    try:
        draft = manuscript_json(messages, age, stops, timeout=34 + 4 * len(stops))
        if not isinstance(draft, dict):
            raise ValueError("Missing manuscript")
        return review_story(draft, age, stops, interest, plan)
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        logger.warning("Adventure story unavailable (%s): %s", type(error).__name__, error)
        raise StoryUnavailable("Your story couldn’t be created this time.") from error


def story_json(messages, timeout):
    reply = llm.chat(messages, json_mode=True, timeout=timeout, retry_rate_limit=False)
    return llm.parse_json(reply.get("content"))


def record_schema(fields):
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def schema_json(messages, name, schema, timeout):
    """A reply that must match the schema, so counts and IDs come back exactly as asked."""
    try:
        result = llm.chat(messages, json_schema={"name": name, "strict": True, "schema": schema},
                          timeout=timeout, retry_rate_limit=False)
    except HTTPError as error:
        # The app also supports OpenAI-compatible servers that offer plain JSON mode only.
        if error.code not in (400, 422):
            raise
        return story_json(messages, timeout)
    return llm.parse_json(result.get("content"))


def manuscript_json(messages, age, stops, timeout):
    def record(fields):
        return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}

    text = {"type": "string"}
    scene = record({"id": {"type": "string", "enum": [s["id"] for s in stops]},
                    "before": text, "after": text})
    fields = {
        "title": text, "companion": text, "companion_kind": text if age == "child" else {"type": "string", "enum": ["human"]},
        "briefing": {"type": "array", "items": text, "minItems": 3, "maxItems": 3},
        "scenes": {"type": "array", "items": scene, "minItems": len(stops), "maxItems": len(stops)},
        "payoff": text,
    }
    try:
        result = llm.chat(messages, json_schema={"name": "adventure", "strict": True, "schema": record(fields)},
                          timeout=timeout, retry_rate_limit=False)
    except HTTPError as error:
        # The app also supports OpenAI-compatible servers that offer plain JSON mode only.
        if error.code not in (400, 422):
            raise
        return story_json(messages, timeout)
    return llm.parse_json(result.get("content"))


def review_story(draft, age, stops, interest, plan=None):
    references = [{"id": s["id"], "picture": s["object"], "facts": s["about"], "question": s["question"],
                   "answer": s["answer"],
                   **{k: s[k] for k in ("obstacle", "action", "why") if k in s}}
                  for s in stops]
    context = {"interest": interest, "audience": age, "fixed_cards": references,
               "goal": (plan or {}).get("goal")}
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
        if story and (attempt == 0 or (attempt == 1 and not fixes)):
            fixes.extend(playtest(context, draft, len(stops)))
        if story and not fixes:
            with _companion_lock:
                fresh = all(story["companion"].casefold() != name.casefold() for name in _recent_companions)
            if fresh:
                return finish_story(story, stops)
            fixes.append("Give the companion a fresh name throughout. Avoid: " + ", ".join(recent_companions()))
        if attempt == last:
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
        if story["companion_kind"].casefold() not in list(_recent_kinds)[-1:]:
            _recent_kinds.append(story["companion_kind"].casefold())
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
        {"role": "system", "content": "Repair the passages identified by the playtester. "
         "Return JSON with edits, a list of replacements. For title, briefing, payoff, companion "
         "or companion_kind use {field,text}; for before or after, use {id,field,text} with the "
         "exact scene ID. For briefing return three full paragraphs. Change related passages "
         "together when needed. " + AUDIENCE_STYLES[age]},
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
        {"role": "system", "content": REVIEW_PROMPT + "\n\n" + AUDIENCE_STYLES[age]},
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
    return (age == "child") != bool(human)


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
    shortest = 50 if age == "child" else 100
    if not lenient and len(story["payoff"].split()) < shortest:
        raise ValueError(f"The ending is too short. Write it as a full final scene of about {shortest + 40} words: "
                         "the goal happening, how the pair's earlier steps come together, and a closing image.")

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
    max_length = 270 if age == "child" else 380
    if not lenient and not (140 if age == "child" else 190) <= length <= max_length:
        raise ValueError(f"The opening is {length} words. Revise it to about {200 if age == 'child' else 280} words: who the companion is, why the goal matters to them, what is at stake, and their request.")
    if not lenient and age == "child":
        sentences = [x for x in re.split(r"(?<=[.!?”])\s+", " ".join(paragraphs)) if x.strip()]
        average = length / max(1, len(sentences))
        if average > 17:
            raise ValueError("The opening is too hard for a six-year-old. Use sentences of about "
                             "ten words and only everyday words.")
        if average < 7:
            raise ValueError("The opening reads choppy: join the very short sentences into natural "
                             "picture-book sentences of about ten words.")
    story["briefing"] = "\n\n".join(" ".join(p.split()) for p in paragraphs)
    if ASSUMED_FRIEND.search(story["briefing"]):
        raise ValueError("Let the reader meet the companion for the first time instead of calling them their friend.")
    name = candidate.get("companion")
    if not isinstance(name, str) or not 1 <= len(name.split()) <= 2 or len(name) > 32:
        raise ValueError("Include a short companion name and introduce them in the opening.")
    name = name.strip()
    if not re.search(rf"\b{re.escape(name)}\b", story["briefing"], re.IGNORECASE):
        raise ValueError("Use the companion's name in the opening.")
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
        if match := BREAKS_IMMERSION.search(all_text):
            raise ValueError(f"Revise the passage containing “{match.group()}”.")
        return story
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
    """Where the setup already states the answer, if it does. A decision's setup names all its
    choices on purpose, so only a question about the object itself is checked."""
    if stop.get("choices"):
        return None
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
                       "the", "with", "and", "for", "from", "pair", "large", "small", "seated", "standing"}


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
        if (stop.get("object", "").lower().startswith("water dropper")
                and re.search(r"\b(?:clay|ceramic|stoneware|porcelain)\b",
                              stop.get("material", "") + " " + stop["about"], re.I)):
            passage = scene["before"] + " " + scene["after"]
            if re.search(r"\b(?:squeez\w*|pinch\w*) (?:it|the (?:little |clay |tiny )?(?:creature|dropper|body))\b|"
                         r"\b(?:dropper|creature)\b[^.!?]{0,60}\b(?:squirt\w*|spray\w*|mist)\b", passage, re.I):
                raise ValueError(f"Repair {index}: this rigid ceramic vessel releases drops when tilted. "
                                 "Keep it pictured. Have the pair tilt their own cup or wet a brush instead.")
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
