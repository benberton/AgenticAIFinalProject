"""Story parts written by code, not by the agent: fallbacks, used when the agent can't deliver a
step (LLM down, checks keep failing). A fallback arrival has no guess: the app shows the evidence
straight away.
"""


# ---------------------------------------------------------------- fallbacks

def opening(s, mode="case"):
    if mode == "tour":
        topic = s.interest or "the collection"
        return {"title": f"{topic.capitalize()} across three continents"[:60],
                "question": f"What did people in China, Japan and Africa make around {topic}?",
                "briefing": ("This tour takes you from China to Japan to Africa, one object in each part of the floor. "
                             "Your first stop is close to the stairs.")}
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


def arrival(s, o, facts, visited, candidates=None, mode="case"):
    """Evidence without the agent: where it comes from and how it reached the museum."""
    pick = [f["id"] for f in facts if f["text"].startswith(("It comes from", "It came to", "It is linked"))][:2]
    return {"guess": None,
            "evidence": pick or [facts[0]["id"]],
            "deduction": ("Keep this one in mind for the next stop." if mode == "tour"
                          else "Another piece for the case file. Lina writes it down."),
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


def ending(s, mode="case"):
    if mode == "tour":
        return {"narration": [story(f"You have seen {len(s.visited)} objects from different parts of the world. "
                                    f"Each was made for its own people and purpose, and each came a long way to Zurich.")],
                "next_question": "Which other objects on this floor would you add to this tour?"}
    return {"narration": [story(f"You have {len(s.visited)} pieces of evidence. Each object came a long way, "
                                f"from the places on its label to a case in Zurich."),
                          story("Lina has her answer for the tour.")],
            "next_question": "Who were the people who made these objects, and what did they call them?"}


def story(text):
    return {"kind": "story", "text": text}
