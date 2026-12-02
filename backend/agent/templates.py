"""Story parts written by code, not by the agent: fallbacks, used when the agent can't deliver a
step (LLM down, checks keep failing). A fallback arrival has no guess: the app shows the evidence
straight away.
"""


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


def arrival(s, o, facts, visited, candidates=None):
    """Evidence without the agent: where it comes from and how it reached the museum."""
    pick = [f["id"] for f in facts if f["text"].startswith(("It comes from", "It came to", "It is linked"))][:2]
    return {"guess": None,
            "evidence": pick or [facts[0]["id"]],
            "deduction": "Another piece for the case file. Lina writes it down.",
            "choices": choices(s, visited, candidates)}


def choices(s, visited, candidates=None):
    out, texts = [], set()
    for inventory in candidates if candidates is not None else s.unvisited(visited):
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
