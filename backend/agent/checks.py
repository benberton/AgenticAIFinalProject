"""Code checks on the agent's answers. Each returns a list of errors (empty = OK).
The errors are sent back to the model so it can fix its answer.

  - Facts about objects only as references to numbered facts from the database
    ({"fact": "2009.129#3"}). story.render swaps in the exact text, so every fact
    the app shows is verbatim museum data.
  - Story text may not contain dates, sizes or room numbers.
  - Clues and choices may not invent colours or materials the data doesn't give.
"""

import re

# Years (1900, 1900s), centuries, sizes (425 cm), rooms or galleries with a number.
FORBIDDEN_IN_STORY = re.compile(
    r"\b1\d{3}s?\b|\b\d{1,2}(st|nd|rd|th) century\b|\b\d+\s?(cm|mm|m)\b|\b(room|gallery|floor) \d", re.I)

COLOUR_WORDS = re.compile(
    r"\b(red|green|yellow|blue|white|black|turquoise|purple|orange|pink|brown|crimson|scarlet|"
    r"indigo|violet|gold|golden|silver|bronze|brass|copper|iron|ivory|glass)\b", re.I)


def check_segments(session, segments, allowed_objects, min_facts=0, also_given="", rooms=None):
    """Narration is a list of {"story": text} and {"fact": id} segments."""
    if not isinstance(segments, list) or not segments:
        return ["The text must be a non-empty list of segments."]

    errors = []
    facts = 0
    for segment in segments:
        if not isinstance(segment, dict):
            errors.append(f"Each segment must be an object, got {segment!r}.")

        elif len({"story", "fact", "background"} & set(segment)) > 1:
            errors.append(f"Segment {segment!r} mixes kinds: give each story, fact and background "
                          f"its own segment, e.g. {{'story': text}}, {{'fact': id}}.")

        elif "fact" in segment:
            facts += 1
            fact_id = str(segment["fact"])
            inventory = fact_id.split("#")[0]
            if not session.fact_text(fact_id) or inventory not in allowed_objects:
                errors.append(f"Fact id {fact_id} is not a fact of the allowed objects {sorted(allowed_objects)}.")

        elif "background" in segment:
            errors += check_background(session, segment)

        elif isinstance(segment.get("story"), str) and segment["story"].strip():
            objects = [session.pool[i] for i in allowed_objects if i in session.pool]
            errors += check_text(segment["story"], objects, max_words=45, also_given=also_given, rooms=rooms)

        else:
            errors.append(f"Segment {segment!r} must be {{'story': text}} or {{'fact': id}}.")

    if facts < min_facts:
        errors.append(f"Use at least {min_facts} fact references about the object.")
    return errors


def check_background(session, segment):
    """Background from a page the agent read: in its own words, short, and every number in it
    (years, centuries, counts) is in that page's passages."""
    page = getattr(session, "background", {}).get(str(segment.get("source", "")))
    if not page:
        return [f"Background {segment!r} must cite a source id returned by background_search this visit."]
    text = str(segment.get("background", "")).strip()
    if not text:
        return ["A background segment needs text."]
    errors = []
    passages = " ".join(page["passages"])
    for number in set(re.findall(r"\d+", text)):
        if not re.search(rf"(?<!\d){number}(?!\d)", passages):
            errors.append(f"The background says '{number}', but the Wikipedia passages don't. Use only what they say.")
    cliche = CLICHES.search(text)
    if cliche:
        errors.append(f"The background uses '{cliche.group(0)}'. Avoid clichés and exclamation marks.")
    return errors       # its length is trimmed when shown (story.render)


def check_looks(text, obj, what="clue"):
    """Clues and choices help the visitor find an object by its look, so they may
    only name colours or metals that the object's name or facts give."""
    data = " ".join([obj.get("name", ""), *(str(f) for f in obj.get("facts") or [])])
    allowed = {word.lower() for word in COLOUR_WORDS.findall(data)}
    if "gold" in allowed:
        allowed.add("golden")
    named = {word.lower() for word in COLOUR_WORDS.findall(text or "")}
    wrong = sorted(named - allowed)
    if not wrong:
        return []
    return [f"The {what} for {obj['id']} names {', '.join(wrong)}, but the data says nothing about "
            f"that for this object. Describe it only by its name, kind and what it shows."]


# Clichés that make every story sound the same.
CLICHES = re.compile(r"\b(secrets?|whisper\w*|ancient|myster\w*|hidden truth|journey through time|"
                     r"holds? (a|its|their) stor\w*|speaks? to you|comes? alive|primitive|tribal|exotic)\b|!", re.I)

# Details nobody gave the agent: they may be asked about, not stated.
DETAILS = re.compile(r"\b(eyes?|mouth|lips|nose|teeth|ears?|forehead|cheeks?|chin|beard|hair|horns?|beak|"
                     r"wings?|feathers?|tail|scars?|patterns?|texture|smooth|rough|shiny|"
                     r"polished|carved|painted|dyed|calm|serene|broad|narrow|fierce|proud|gentle|stern|sad|smil\w*|gaz\w*|star(e|ing)|frown\w*)\b", re.I)


ROOM_NUMBER = re.compile(r"\b(?:room|gallery) (\d+)", re.I)


def check_text(text, objects=(), what="story text", max_words=None, also_given="", rooms=None):
    """Own text (story, clue, deduction): no dates or room numbers, no clichés, no invented
    details in statements (questions may ask about anything), and short. `also_given` is other
    text the details may come from, e.g. the visitor's own question or a room text."""
    errors = []
    if not text or not str(text).strip():
        return [f"The {what} is missing."]
    text = str(text)
    found = FORBIDDEN_IN_STORY.search(text)
    if found and rooms is not None and ROOM_NUMBER.fullmatch(found.group(0)):
        # The guide may say where things are: only rooms it was given, checked one by one
        found = None
        wrong = sorted({n for n in ROOM_NUMBER.findall(text) if int(n) not in rooms})
        if wrong:
            errors.append(f"The {what} names Room {', '.join(wrong)}, but none of the objects you were "
                          f"given is there. Name only rooms from the task or your tools.")
        found = FORBIDDEN_IN_STORY.search(ROOM_NUMBER.sub("", text))
    if found:
        errors.append(f"The {what} contains '{found.group(0)}': dates, sizes and rooms may only come from facts.")
    cliche = CLICHES.search(text)
    if cliche:
        errors.append(f"The {what} uses '{cliche.group(0)}'. Avoid clichés and exclamation marks.")
    given = " ".join(" ".join([o.get("name", ""), o.get("kind", ""), " ".join(o.get("shows") or []),
                               " ".join(o.get("facts") or [])]) for o in objects).lower()
    given += " " + str(also_given).lower()
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        if sentence.strip().endswith("?"):
            continue
        for word in {m.group(0).lower() for m in DETAILS.finditer(sentence)}:
            if word not in given:
                errors.append(f"The {what} states '{word}' ({sentence.strip()!r}), but the data doesn't say so. "
                              f"Ask the visitor about it instead, or leave it out.")
    if max_words and len(text.split()) > max_words:
        errors.append(f"The {what} has {len(text.split())} words; the limit is {max_words}.")
    return errors
