"""Prepare the factual object cards and puzzles before writing a visit's fictional story."""

import json
import logging
import re

import adventure_story
import collection
import llm

logger = logging.getLogger(__name__)

READING_LEVEL = {"child": "about six years old; use everyday words a six-year-old can understand for the riddle, choices, hint and plain", "teen": "ages 12–17", "adult": "adult"}
MATERIAL_OR_SIZE = re.compile(r"\b(?:made (?:of|from)|materials?|fib(?:er|re)s?|what (?:wood|clay|metal|stone)|"
                              r"carved from|how (?:wide|tall|high|long|big|heavy)|centimet|grams?)\b", re.I)
GIVEAWAY = re.compile(r"\b(?:card|label|caption|the text|passages?)\b", re.IGNORECASE)

CARD_PROMPT = """Write one riddle for each supplied object, for the stated audience. The app
already displays its factual label ("about"), title and catalogue details. Each record lists
numbered passages: the only evidence you may use.

When a record has story_step, the riddle is the observation the player makes at that moment
of the story. The obstacle and action are context only: the pair are stuck on the obstacle,
and the action is what they do once they know the answer. Ask about the detail in
story_step's passage that the action depends on, so the correct answer is exactly the fact
the pair use next. Give that passage's number as evidence. If the passage has several
details, choose the one the action uses, never a neighbouring one. Otherwise, when
preferred_evidence is present, ask about the feature in that passage which matches the
highlighted words.

A good question sends the player to look: at something they can see on the object (what
animal sits on the lid, how many legs it stands on, what the rider holds) or a plain fact
the passage states (what it was used for, what it is made of, who wore it). Ask in one short,
concrete sentence a visitor would actually wonder about. Never ask about the catalogue or its title, and ask for an
exact measurement or the material only when the story step itself turns on size or material.
Never ask what something "evokes",
"symbolises", "represents" or "likely" means, about its "true nature", or anything abstract
or vague. Options are one to four words each, the same kind of thing, and each believable
for this object, so a guess without looking fails; never pad with silly or opposite options. The question never contains the answer's words
and never mentions a card, label or text. The two wrong options come from the same category
as the answer and sound plausible, so the player has to check. The hint says where to look
without giving the answer away. If a visual detail is needed to solve it, include that detail in the riddle. Never
ask for an imagined resemblance or a guess about the maker. Never require outside knowledge.
Preserve catalogue uncertainties. Only ask how an object was made if a passage records the
technique. Write in the voice of the object card and ask about the object itself. Keep all
fictional characters, plot narration and dialogue out of the question, options and hint.
Avoid speaking as the artifact or asking for the title. Give one useful hint.

Return JSON with "cards", one per record, with "id", "question", "options" (three distinct
short answers, correct first), "hint", "evidence" (the number of the passage that settles
the answer) and "plain": for children, that passage retold in one or two short sentences a
six-year-old understands, keeping every fact it needs and adding none; otherwise ""."""


def evidence_passages(obj):
    """What a visitor can check at the object: its look, the guide texts and the catalogue record."""
    guide = obj.get("guide", {})
    passages = [obj.get("hint", ""), *(guide.get(k, {}).get("text", "") for k in ("look", "detail", "context")),
                *(f["text"] for f in obj["catalogue"] if not f["text"].startswith("Museum Rietberg credit"))]
    return list(dict.fromkeys(p.strip() for p in passages if p and p.strip()))


def catalogue_label(obj, age):
    """Use recorded statements, independently of the story, hint and question."""
    facts = [f["text"] for f in obj["catalogue"]]
    # Start with what can be attributed or recognised, then add place or period.
    preferred = ("It was made by ", "It shows ", "The museum attributes", "The museum lists")
    facts.sort(key=lambda text: (not text.startswith(preferred),
                                 text.startswith(("Museum Rietberg credit", "It came to Museum"))))
    chosen = facts[:1 if age == "child" else 3]
    # Some source records carry an open-ended range such as “1975 (1975–null)”.
    return " ".join(re.sub(r" \([^()]*\bnull\b[^()]*\)", "", text) for text in chosen) or obj["name"]


def prepare(route, age, pool, interest, steps=None):
    cards = {}
    records = []
    interest_words = collection.words(interest)
    for inventory in route:
        step = (steps or {}).get(inventory)
        obj = pool[inventory]
        passages = evidence_passages(obj)
        preferred = [{"passage": fact, "words": sorted(match)} for fact in passages
                     if (match := interest_words & collection.words(fact))]
        record = {
            "id": inventory, "name": obj["name"], "place": obj["place"], "date": obj["date"],
            "about": catalogue_label(obj, age),
            "passages": {str(n): text for n, text in enumerate(passages, start=1)},
            "preferred_evidence": preferred,
        }
        if step:
            record["story_step"] = {"obstacle": step["obstacle"], "evidence": step["evidence"],
                                    "action": step["action"], "passage": step.get("passage")}
        records.append(record)
    if not records:
        return cards
    if not llm.configured():
        raise adventure_story.StoryUnavailable("Adventure needs a connected story model.")
    # An occasional malformed reply gets one more try before the visit is given up.
    problem = None
    for attempt in range(2):
        try:
            return cards | write_cards(records, age, pool, problem, strict=attempt == 0)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
            problem = f"Your previous cards were rejected: {error}. Fix that in every card."
            logger.warning("Adventure object cards attempt %d failed (%s: %s).", attempt + 1, type(error).__name__, error)
    raise adventure_story.StoryUnavailable("Your story couldn’t be created this time.")


def write_cards(records, age, pool, problem=None, strict=True):
    cards = {}
    request = {"age": READING_LEVEL[age], "records": records} | ({"note": problem} if problem else {})
    response = adventure_story.story_json([
        {"role": "system", "content": CARD_PROMPT},
        {"role": "user", "content": json.dumps(request, ensure_ascii=False)},
    ], timeout=35)
    entries = response["cards"]
    if not isinstance(entries, list) or len(entries) != len(records):
        raise ValueError("Missing object cards")
    pending = {item["id"]: item for item in records}
    for item in entries:
        inventory = item["id"]
        record = pending.pop(inventory)
        planned = record.get("story_step", {}).get("passage")
        passage = planned or record["passages"].get(str(item.get("evidence")))
        plain = item.get("plain")
        if age == "child" and isinstance(plain, str) and plain.strip():
            passage = plain.strip()  # The same fact in a six-year-old's words.
        about = with_evidence(record["about"], passage)
        options = item["options"]
        if not isinstance(options, list) or len(options) != 3 or not all(isinstance(o, str) and o.strip() for o in options):
            raise ValueError("Invalid choices")
        if len({o.strip().casefold() for o in options}) != 3:
            raise ValueError("Repeated choices")
        if not all(isinstance(item[k], str) and item[k].strip() for k in ("question", "hint")):
            raise ValueError("Incomplete object card")
        # A hint that points to "the card" or "passage 3" loses that sentence; a question may not.
        hint = " ".join(x for x in re.split(r"(?<=[.!?])\s+", item["hint"].strip()) if not GIVEAWAY.search(x))
        item["hint"] = hint or "Look closely at the object itself."
        if GIVEAWAY.search(item["question"]):
            raise ValueError(f"The question for {inventory} mentions the card or a passage; "
                             "ask about the object instead")
        step = record.get("story_step") or {}
        if strict and step and MATERIAL_OR_SIZE.search(item["question"]) and not (
                collection.words(options[0]) & collection.words(f"{step['obstacle']} {step['action']}")):
            # What it is made of, or how big, only decorates the story unless the step turns on it.
            raise ValueError(f"The question for {inventory} asks what it is made of or how big it is, but the "
                             "story step does not depend on that. Ask about what the step uses instead")
        answer_words = collection.words(options[0])
        if answer_words and answer_words <= collection.words(item["question"]) | collection.words(item["hint"]):
            raise ValueError(f"The question or hint for {inventory} contains its answer “{options[0]}”")
        cards[inventory] = {
            "about": about, "label": pool[inventory]["name"], "clue": collection.clue(pool[inventory]),
            "question": item["question"], "hint": item["hint"], "options": options,
        }
    return cards


def with_evidence(label, passage):
    """The card must show the passage the riddle rests on, so the player can answer from it."""
    if not passage or passage in label:
        return label
    new = collection.words(passage) - collection.words(label)
    if len(new) <= len(collection.words(passage)) // 3:
        return label  # The label already says it in other words.
    passage = passage.strip()
    return f"{passage}{'' if passage[-1] in '.!?' else '.'} {label}"
