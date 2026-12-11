"""Prepare the factual object cards and puzzles before writing a visit's fictional story."""

import json
import logging
import re

import adventure_story
import collection
import llm

logger = logging.getLogger(__name__)

READING_LEVEL = {"child": "about six years old; use everyday words a six-year-old can understand in the question, options, hint and plain", "teen": "ages 12–17", "adult": "adult"}
MATERIAL_OR_SIZE = re.compile(r"\b(?:made (?:of|from)|materials?|fib(?:er|re)s?|what (?:wood|clay|metal|stone)|"
                              r"carved from|how (?:wide|tall|high|long|big|heavy)|centimet|grams?)\b", re.I)
COLOUR_QUESTION = re.compile(r"\b(?:colou?rs?|shades?)\b", re.I)
COLOURS = re.compile(r"\b(?:red|orange|yellow|green|blue|purple|violet|pink|brown|black|white|grey|gray|gold\w*|"
                     r"silver\w*|amber|cream|ivory|turquoise|indigo|ochre|beige|tan|olive|crimson|scarlet|"
                     r"dark|pale|light|bright|celadon|jade)\b", re.I)
# Words a retold fact or a hint may add without adding a fact about the object.
PLAIN_WORDS = set("very really little small big tiny long ago old people person use used made make makes thing things "
                  "one also just like here they someone because could would should might help helps shows see look "
                  "looks find notice think check closely carefully part parts top bottom side sides front back "
                  "edge object piece its it's has had very much many some".split())
NUMBER_WORDS = set("one two three four five six seven eight nine ten eleven twelve twenty hundred thousand "
                   "first second third half double single pair".split())
POINTING = re.compile(r"\s*(?:look|read|check|think|count|notice|consider|examine|find|compare|see|"
                      r"study|search|focus|remember|ask yourself|what|which|where|how)\b", re.I)
GIVEAWAY = re.compile(r"\b(?:card|label|caption|the text|passages?)\b", re.IGNORECASE)

CARD_PROMPT = """Write one question for each supplied object, for the stated audience. The app
shows the object's title, catalogue details and a factual label ("about"); each record lists
numbered passages, the only evidence you may use.

When a record has story_step, the pair in the story are stuck on its obstacle and then do its
action. Ask about the detail in story_step's passage that the action depends on, so the right
answer is exactly the fact they use next, never a neighbouring one. Otherwise, if
preferred_evidence is present, ask about the feature that matches its highlighted words.

A good question sends the player to look: at something they can see on the object (what
animal sits on the lid, how many legs it stands on, what the rider holds) or a plain fact the
passage states (what it was used for, who wore it). Ask it in one short, concrete sentence a
visitor would actually wonder about, about the object itself, in the voice of a museum card:
no story characters, plot or dialogue. Ask about the material or an exact measurement only
when the story step turns on it, and about how it was made only if a passage records the
technique. Never ask about the catalogue or the title, for an imagined resemblance or a guess
about the maker, or what something "evokes", "symbolises", "represents" or "likely" means.
Never require outside knowledge, and keep catalogue uncertainties.

Give three options of one to four words, correct first, all the same kind of thing and each
believable for this object, so a guess without looking fails. The question never contains the
answer's words and never mentions a card, label, passage or text. The correct answer is stated in
the evidence passage, in its words: never a number, colour, use or comparison the passage does
not state about this object. The hint says where to look without giving the answer away, and
claims nothing about the object.

Return JSON with "cards", one per record, with "id", "question", "options", "hint", "evidence"
(the number of the passage that settles the answer) and "plain": for children, that passage
retold in one or two short sentences a six-year-old understands, keeping every fact it needs
and adding none; otherwise ""."""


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
        record = {
            "id": inventory, "name": obj["name"], "place": obj["place"], "date": obj["date"],
            "about": catalogue_label(obj, age),
            "passages": {str(n): text for n, text in enumerate(passages, start=1)},
        }
        if not step:  # without a story step, the question may follow the visitor's interest
            record["preferred_evidence"] = [{"passage": fact, "words": sorted(match)} for fact in passages
                                            if (match := interest_words & collection.words(fact))]
        else:
            record["story_step"] = {"obstacle": step["obstacle"], "evidence": step["evidence"],
                                    "action": step["action"], "passage": step.get("passage")}
        records.append(record)
    if not records:
        return cards
    if not llm.configured():
        raise adventure_story.StoryUnavailable("Adventure needs a connected story model.")
    # An occasional malformed reply gets one more try before the visit is given up.
    problem = None
    for attempt in range(3):
        try:
            return cards | write_cards(records, age, pool, problem, strict=attempt == 0, last=attempt == 2)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError) as error:
            problem = f"Your previous cards were rejected: {error}. Fix that in every card."
            logger.warning("Adventure object cards attempt %d failed (%s: %s).", attempt + 1, type(error).__name__, error)
    raise adventure_story.StoryUnavailable("Your story couldn’t be created this time.")


def unsupported(text, passages):
    """The words of text that say something the object's own texts do not: content words with no
    match there (a shared first five letters counts, weigh/weighing), and any number."""
    have = collection.words(" ".join(passages))
    found = []
    for word in collection.words(text) | {w for w in re.findall(r"[a-z]+|\d+", text.casefold()) if w in NUMBER_WORDS or w.isdigit()}:
        if word in have or (word in PLAIN_WORDS and word not in NUMBER_WORDS):
            continue
        if len(word) >= 4 and any(h.startswith(word[:5]) or word.startswith(h[:5]) or
                                  (len(h) >= 4 and (h.startswith(word) or word.startswith(h))) for h in have):
            continue
        found.append(word)
    return found


def grounded_sentences(text, passages):
    """Only the sentences of text that add no fact the object's texts lack ("" if none)."""
    return " ".join(x for x in re.split(r"(?<=[.!?])\s+", text.strip()) if x and not unsupported(x, passages))


def where_card(inventory, pool):
    """A question the database answers by itself, for an object whose written card kept stating
    something its texts do not: the country it comes from."""
    country = lambda o: (o.get("place") or "").split("·")[0].strip()
    here = country(pool[inventory])
    others = list(dict.fromkeys(c for c in [*map(country, pool.values()), "China", "Japan", "Cameroon",
                                              "Côte d'Ivoire", "Democratic Republic of the Congo"]
                                if c and c != here))
    return {"question": "Where does this object come from?", "options": [here, *others[:2]],
            "hint": "Look at where the museum says it was made."}


def write_cards(records, age, pool, problem=None, strict=True, last=False):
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
        sources = [*evidence_passages(pool[inventory]), pool[inventory]["name"]]
        plain = item.get("plain")
        if age == "child" and isinstance(plain, str) and plain.strip() and not unsupported(plain, sources):
            passage = plain.strip()  # The same fact in a six-year-old's words, if it adds nothing.
        about = with_evidence(record["about"], passage)
        options = item["options"]
        if not isinstance(options, list) or len(options) != 3 or not all(isinstance(o, str) and o.strip() for o in options):
            raise ValueError("Invalid choices")
        if len({o.strip().casefold() for o in options}) != 3:
            raise ValueError("Repeated choices")
        if not all(isinstance(item[k], str) and item[k].strip() for k in ("question", "hint")):
            raise ValueError("Incomplete object card")
        # A hint sentence that names the card or "passage 3" is dropped (a question may not name them), and so is one that states something about the
        # object its texts do not ("Look at…", "Count…" only point, so they may use their own words).
        hint = " ".join(x for x in re.split(r"(?<=[.!?])\s+", item["hint"].strip())
                        if not GIVEAWAY.search(x)
                        and (POINTING.match(x) or not unsupported(x, sources + [item["question"]])))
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
        if last and (unsupported(options[0], sources) or (COLOUR_QUESTION.search(item["question"])
                                                          and not COLOURS.search(options[0]))):
            item |= where_card(inventory, pool)  # out of tries: a question the record answers
            options = item["options"]
        if extra := unsupported(options[0], sources):
            raise ValueError(f"The answer for {inventory} (“{options[0]}”) says {', '.join(extra)}, which its passages do "
                             "not: ask about something a passage states, with the answer in its words")
        if COLOUR_QUESTION.search(item["question"]) and not COLOURS.search(options[0]):
            raise ValueError(f"The question for {inventory} asks for a colour, but its answer “{options[0]}” is not one")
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
