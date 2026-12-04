"""A fictional mission played with evidence from the curated objects."""

from random import Random

import exhibition
import highlights
from session import Session
from story import clue_for_app, lead_for_app

# Each visitor chooses which evidence to pursue. The mission sets the framing and
# what the same object evidence will be used for.
MISSIONS = {
    "animals": (
        {"animals", "dragons", "fish", "turtle", "camels", "elephant", "frogs", "monkeys", "birds", "lions"},
        "The Runaway Bestiary", "How can a maker suggest an animal in just a few details?",
        "draw a page of animal portraits from the details you can defend",
        "Try drawing one animal with only three lines. Which line would you refuse to lose?",
        "animal shapes, poses and the materials that give them away",
    ),
    "performance": (
        {"masks", "theatre", "music", "dance", "sound", "performance", "flute"},
        "The Show Before the Doors Open", "How can still objects suggest sound, movement or a character?",
        "plan a scene an audience could understand without an explanation",
        "How could you stage your scene so a visitor understands it with their eyes closed?",
        "sounds, gestures and faces that can tell a story",
    ),
    "making": (
        {"making", "clay", "stone", "wood", "patterns", "printing", "metal", "beads", "jewellery", "gold", "craft"},
        "The Workshop Without Instructions", "What traces tell us how a maker made a choice?",
        "write instructions someone could follow in an imaginary workshop",
        "Which part of your instructions would be hardest to put into words?",
        "materials, shapes and traces of how things were made",
    ),
    "travel": (
        {"travel", "trade", "mountains", "landscape", "history", "court", "food", "ritual", "games"},
        "The Map With Missing Stops", "What can an object tell us about the world around it?",
        "build a trail that distinguishes what we can trace from what we can only imagine",
        "What document or image would you look for if one of your trail labels was missing?",
        "places, occasions and gaps in the objects’ stories",
    ),
}
STORY_BEATS = {
    "animals": (
        "The draft gives every animal the same outline. Find a detail that makes this one unmistakable.",
        "The next page has room for just one close-up. Decide what evidence it needs.",
        "One page is still blank. Find a final detail that changes how you’d draw the animals together.",
        "The animal page now starts with a detail the reader can hunt for in the picture.",
    ),
    "performance": (
        "The rehearsal has beautiful props and no opening cue. Look for something that could tell the audience when to pay attention.",
        "The audience in the back row can’t make out the action. Find another way to suggest what’s happening.",
        "The final cue has to land without an explanation. Choose one more piece of evidence for the stage.",
        "The scene starts with a cue drawn from an object you investigated. The audience has something to watch or listen for.",
    ),
    "making": (
        "The first page of the instructions just says ‘make it like this.’ Find a detail a maker could actually work from.",
        "The workshop now has a prototype. Check which observation or claim is worth keeping in the instructions.",
        "Someone else is about to try your instructions. Add one last clue they can check for themselves.",
        "A new maker can start with a real detail from the collection and see exactly what to look for.",
    ),
    "travel": (
        "The map starts with a confident label and almost no evidence. See which parts of the label can stay.",
        "The trail has reached a fork. Decide what this object can tell you and which claims still need checking.",
        "There’s room for one more signpost. Find a claim a visitor could follow back to its source.",
        "The first signpost links directly to your evidence. A reader can follow the trail and check it for themselves.",
    ),
}
PROFILES = {
    "child": (
        "Ari is making a fold-out book for a friend who can’t visit. The pages are blank. Help Ari",
        "Pick a detail for Ari’s book.",
        "Ari folds the pages together and tries them on a friend.",
    ),
    "teen": (
        "Your friend Noor has promised a pop-up show and the doors open soon. The draft is a mess. Help Noor",
        "Which clue should make the cut?",
        "Noor runs the final rehearsal with the clues you chose.",
    ),
    "adult": (
        "An editor called Sam has a gallery handout due today. The draft makes claims its editor can’t back up. Help Sam",
        "Which claim could you defend in print?",
        "Sam puts the evidence in order and sends the revised handout to the printer.",
    ),
}


class Adventure(Session):
    def __init__(self, interest, age, count):
        super().__init__(interest, highlights.age_group(age), count, "adventure")
        terms = highlights.words(interest)
        # Prefer the more specific theme when a word fits multiple themes.
        scores = {name: len(terms & highlights.words(" ".join(mission[0])))
                  for name, mission in MISSIONS.items()}
        theme = max(scores, key=scores.get) if any(scores.values()) else "making"
        self.mission = MISSIONS[theme]
        self.beats = STORY_BEATS[theme]
        self.title, self.case = self.mission[1:3]
        self.profile = PROFILES[self.age]
        self.add(highlights.search(interest, len(highlights.RECORDS)))
        self.allowed = []
        self.target = None
        self.answers = {}
        self.ending = None

    def choices(self):
        """Keep the existing three-wing route and rank choices within the current wing."""
        wing = exhibition.tour(self.count)[len(self.visited)]
        candidates = [i for i in self.unvisited(self.visited) if exhibition.wing(exhibition.room_of(i)) == wing]
        return sorted(candidates, key=lambda i: (
            -highlights.relevance(i, self.interest),
            exhibition.distance(self.here(), exhibition.room_of(i)),
        ))[:2]

    def start(self):
        _, _, _, goal, _, hunt = self.mission
        self.target = self.choices()[0]
        interest = f" Your interest in {self.interest} is your first lead." if self.interest else ""
        return {"session": self.id, "mode": self.mode, "title": self.title, "question": self.case,
                "briefing": f"{self.profile[0]} {goal}. Look for {hunt}.{interest}",
                "clue": self.clue(self.target), "exhibition": highlights.plan()}

    def clue(self, inventory):
        clue = clue_for_app(self, inventory, highlights.RECORDS[inventory]["clue"])
        # Send the card, without the research or puzzle solution, to the visitor.
        clue["object"] = {k: clue["object"][k] for k in ("id", "name", "image_url", "place", "date")}
        return clue

    def follow(self, inventory):
        with self.lock:
            if self.ending or (inventory not in self.allowed and
                                  (inventory != self.target or inventory in self.answers)):
                raise ValueError("Choose one of the offered leads.")
            self.target = inventory
            self.allowed = []
            return {"clue": self.clue(inventory)}

    def puzzle(self, inventory):
        record = highlights.RECORDS[inventory]
        question, options, field = record["puzzles"]["child" if self.age == "child" else "older"]
        order = [0, 1, 2]
        Random(self.id + inventory).shuffle(order)
        return {"question": question, "options": [options[i] for i in order],
                "hint": record["facts"]["look"]["text"] if self.age != "adult" else None}, order.index(0), field

    def arrive(self, inventory):
        with self.lock:
            if inventory != self.target or inventory in self.answers or self.ending:
                raise ValueError("Follow a lead to this object first.")
            guess, _, _ = self.puzzle(inventory)
            beat = 0 if not self.visited else 2 if len(self.visited) + 1 == self.count else 1
            return {"guess": guess, "scene": self.profile[1], "chapter": self.beats[beat], "choices": []}

    def answer(self, inventory, choice):
        with self.lock:
            if inventory in self.answers:
                return self.answers[inventory]
            if self.ending or inventory != self.target:
                raise ValueError("Follow a lead to this object first.")
            if choice is not None and (type(choice) is not int or not 0 <= choice <= 2):
                raise ValueError("Choose an answer or look at the clue.")
            _, correct, field = self.puzzle(inventory)
            record = highlights.RECORDS[inventory]
            self.visited.append(inventory)
            is_last = len(self.visited) == self.count
            self.allowed = [] if is_last else self.choices()
            # Save the accepted response. Retrying a request cannot collect a stop twice.
            result = {"answer_index": correct,
                      "evidence": [highlights.fact(inventory, field)],
                      "deduction": self.reaction(record["token"], choice, correct),
                      "choices": [lead_for_app(self, {"object": i, "text": highlights.RECORDS[i]["clue"]})
                                  for i in self.allowed],
                      "finale": [{"id": i, "name": self.pool[i]["name"],
                                  "image_url": self.pool[i]["image_url"]} for i in self.visited] if is_last else [],
                      "solved": choice == correct}
            self.answers[inventory] = result
            return result

    def reaction(self, token, choice, correct):
        if choice is None:
            opening = "You check the source before deciding."
        elif choice == correct:
            opening = "Your clue checks out."
        else:
            opening = "The evidence gives you a reason to revise your choice."
        line = {"child": f"Draw the {token} on Ari’s next page.",
                "teen": f"Put the {token} into Noor’s rehearsal notes.",
                "adult": f"Use the {token} as a concrete example in Sam’s handout."}[self.age]
        return f"{opening} {line}"

    def finish(self, feature):
        with self.lock:
            if self.ending:
                return self.ending
            if len(self.visited) != self.count:
                raise ValueError("Collect a clue from each stop first.")
            if feature not in self.answers:
                raise ValueError("Choose a clue from your field notes.")
            solved = sum(answer["solved"] for answer in self.answers.values())
            closing = ("Every first choice held up against the evidence." if solved == self.count else
                       "The revised clues stay in the final version, marked with the evidence that changed them.")
            name = self.pool[feature]["name"]
            self.ending = {"question": self.case, "narration": [
                {"kind": "story", "text": f"{self.profile[2]} You chose {name} to open. {self.beats[3]} {closing}"},
            ], "featured": self.answers[feature]["evidence"][0], "next_question": self.mission[4]}
            return self.ending
