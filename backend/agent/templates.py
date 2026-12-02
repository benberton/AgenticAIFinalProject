"""Story parts written by code, not by the agent:

  - fallbacks, used when the agent can't deliver a step (LLM down, checks keep failing)
  - the "look closely" question, made from the data so its answer is always right
"""

import random


# ---------------------------------------------------------------- "look closely"

SHOWS = ["a bird", "an elephant", "a snake", "a buffalo", "a horse", "a monkey", "a crocodile", "a dog",
         "a fish", "a chicken", "a goat", "a woman", "a man", "a child", "twins"]
KINDS = ["mask", "spoon", "figure", "comb", "stool", "drum", "bowl", "pot", "necklace", "ring",
         "textile", "horn", "doll", "headdress", "basket", "rattle", "bell", "gold weight", "hairpin",
         "pendant", "bracelet", "sword", "pipe", "cup", "box"]


CULTURES = ["Dan", "We", "Baule", "Guro", "Senufo", "Kuba", "Pende", "Yaka", "Songye", "Lobi"]


def check_question(o):
    """One question to answer at the object, made from the data so the answer is right:
    what it shows, or what kind of object it is. None if the data gives neither."""
    if o.get("shows"):
        wrong = random.sample([x for x in SHOWS if x not in o["shows"]], 2)
        return question("What does it show?", o["shows"][0], wrong)
    if o.get("kind") in KINDS:
        wrong = random.sample([k for k in KINDS if k != o["kind"]], 2)
        return question("What kind of object is it?", o["kind"], wrong)
    return None


def question(text, answer, wrong):
    cap = lambda w: w[0].upper() + w[1:]
    options = [cap(answer)] + [cap(w) for w in wrong]
    random.shuffle(options)
    return {"question": text, "options": options, "answer_index": options.index(cap(answer)),
            "explanation": [{"kind": "story", "text": f"{cap(answer)}. Well spotted."}]}


# ---------------------------------------------------------------- fallbacks

def opening(s):
    return {"title": "The Case of the Long Way Here",
            "question": "Where did these objects come from, and how did they reach Zurich?",
            "briefing": ("Lina, a new volunteer at the museum, has to answer one visitor question on her first tour: "
                         "how did these objects get here? She has asked you to find out. "
                         "Your first lead is close to the stairs.")}


def clue(o):
    hint = f"Look for the {o['kind']}" if o.get("kind") else f"Look for “{o['name']}”"
    if o.get("shows"):
        hint += f" that shows {o['shows'][0]}"
    return hint + ". The close-up and the map will help."


def arrival(s, o, facts, visited):
    """Evidence without the agent: where it comes from and how it reached the museum."""
    pick = [f["id"] for f in facts if f["text"].startswith(("It comes from", "It came to", "It is linked"))][:2]
    return {"look": "What is the first thing you notice when you look at it?",
            "evidence": pick or [facts[0]["id"]],
            "deduction": "Another piece for the case file. Lina writes it down.",
            "choices": choices(s, visited)}


def choices(s, visited):
    out, texts = [], set()
    for inventory in s.unvisited(visited):
        o = s.pool[inventory]
        text = f"Follow the {o['shows'][0]}" if o.get("shows") else f"Check the {o['kind']}"
        if text not in texts:
            texts.add(text)
            out.append({"text": text, "object": inventory})
        if len(out) == 2:
            break
    return out


def ending(s):
    return {"narration": [story(f"You have {len(s.visited)} pieces of evidence. Each object came a long way, "
                                f"from the places on its label to a case in Zurich."),
                          story("Lina has her answer for the tour.")],
            "next_question": "Who were the people who made these objects, and what did they call them?"}


def story(text):
    return {"kind": "story", "text": text}
