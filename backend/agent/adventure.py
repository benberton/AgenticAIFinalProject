"""A fictional mission played with evidence from the curated objects."""

from random import Random

import exhibition
import highlights
from session import Session
from story import clue_for_app, lead_for_app

MISSIONS = {
    "animals": {
        "topics": "animals dragons fish turtle camels elephant frogs monkeys birds lions",
        "title": "The Night the Animals Escaped",
        "objective": "Collect the letters and spell the word that brings the animals back into their book.",
        "briefing": {
            "child": "A fox no bigger than your hand tugs your sleeve. ‘I’m Pip. Can you help me find my friends?’ "
                     "He shows you a storybook full of empty pictures. There’s a pond with no frogs and a branch "
                     "with nobody sitting on it. Then you notice tiny wet footprints heading into the gallery.\n\n"
                     "Pip says the book has a word for calling the animals home. When they escaped, its letters "
                     "scattered among the objects they passed. Solve a clue at each stop and a letter will light up. "
                     "Pip will keep the book open while you work out what to say.",
            "teen": "Noor opens a book on the stairs and something with claws scrambles over their thumb. "
                    "By the time you look up, all that’s left on the page is a pond and a row of empty branches. "
                    "An ink-black pawprint leads around the corner. Another is drying fast.\n\n"
                    "A note in the margin says the book can call its creatures back, if someone speaks the right word. "
                    "The letters scattered when the creatures bolted. Solve the clues along the trail to uncover them. "
                    "Noor holds the book open while you follow the tracks.",
            "adult": "At twilight a book on the stairs begins to shed its illustrations. A fish flicks out of a pool "
                     "of ink and slips over the edge of the page. All it leaves is a ripple. Across the landing, "
                     "a fox watches you from a doorway, then vanishes between two cases.\n\n"
                     "A note on the inside cover explains how to call the creatures home. The word has broken apart, "
                     "and its letters surface when you identify details along the animals’ route. Find the letters, "
                     "then speak the word over the open book before the last tracks dry.",
        },
        "first": "Something rustles just out of sight. Look closely at the object before you take another step.",
        "last": "Pawprints stop beside the last object. One more clue and you can call the animals home.",
        "codes": {
            3: ("DEN", "What do you call the snug place a fox goes to sleep?",
                "You whisper the word and a little burrow opens on the page. Pip ducks inside. The other animals hurry after him."),
            5: ("TRAIL", "What word means a path you can follow by looking for tracks?",
                "At your word, a trail of tiny pawprints winds back into the book. The animals follow it home."),
            8: ("FOOTSTEP", "What do you call the sound made by one foot touching the ground?",
                "You say the word. One soft footstep sounds from inside the book, then a stampede of little feet races back onto the page."),
        },
    },
    "performance": {
        "topics": "masks theatre music dance sound performance flute",
        "title": "The Silent Parade",
        "objective": "Collect the letters and spell the word that starts the lantern parade.",
        "briefing": {
            "child": "A little moon moth lands on your shoulder. Through an iron gate you can see dancers holding "
                     "paper lanterns shaped like stars. They’re waiting to carry the lights across the river. "
                     "At the front, a drummer raises her sticks. Everyone is listening for the bell.\n\n"
                     "The moth flutters up to show you a crack in it. ‘It won’t ring,’ she says. ‘But the gate listens "
                     "for a magic word too. I hid its letters around the gallery in case we ever needed them.’ "
                     "She gives you the first clue. Solve one at each object to earn a letter, then say the word at the gate. "
                     "When it opens, the moth will fly beside the very first lantern.",
            "teen": "Just before midnight, the first dancer lifts a lantern made of folded paper. Behind her, "
                    "a line of lights stretches back into the street. Across the river, the windows go dark so people "
                    "can see the parade. Then the bell’s rope comes down and the bell makes a sound like a dropped spoon. "
                    "The gate stays shut.\n\n"
                    "The parade leader shows you a second way to open it. The old gate also listens for a spoken cue, "
                    "and its letters were tucked away along the gallery route in case the bell failed. Solve the clue at "
                    "each object and a letter will appear. Bring the whole word back to the gate and the dancers can move.",
            "adult": "Across the river, neighbours turn out their house lights so they can see the lantern procession "
                     "cross the bridge. The bearers have taken their places. At the gate, the bell rope drops, but all "
                     "you hear is a dry clack from the cracked rim. The familiar signal never comes.\n\n"
                     "The keeper remembers an older way to open the gate. Before there was a bell, the procession "
                     "began with a spoken word. The letters were saved in a trail of object clues for just such a night. "
                     "Recover them, work out the word, and give the waiting procession a signal it can follow.",
        },
        "first": "The lanterns are ready and the gate is still closed. Solve this object’s clue to recover the first part of the signal.",
        "last": "The first dancer is watching the gate. Solve the last clue so you can give her a signal she’ll recognise.",
        "codes": {
            3: ("TAP", "What do you call a quick, light knock?",
                "You say the word. Three taps ring against the iron, and the gate swings open. The front row takes one step, then the whole parade follows."),
            5: ("DRUMS", "Which instruments do you strike with sticks or your hands to play a rhythm?",
                "The gate swings open at your word. The drummer brings down her sticks, and the dancers take their first step together."),
            8: ("DRUMBEAT", "Join the name of an instrument you can hit with the word for a steady pulse.",
                "The word lands like the first drumbeat and the gate swings open. Lanterns sway in time as the parade heads for the bridge."),
        },
    },
    "making": {
        "topics": "making clay stone wood patterns printing metal beads jewellery gold craft",
        "title": "The Lantern with No Flame",
        "objective": "Collect the letters and spell the word that relights the lantern so the boats can find the landing.",
        "briefing": {
            "child": "A tiny dragon on the stairs is blowing hard into a lantern. All that comes out is a puff "
                     "of smoke. ‘My light went out,’ he says. ‘Boats use it to find the landing. In this fog they can’t see it, "
                     "and they’ve been calling to ask where to steer.’ You listen and hear a voice far off over the water.\n\n"
                     "The dragon shows you a row of empty spaces carved into the lantern’s handle. That’s where the letters "
                     "of its lighting word go. When the flame went out, the letters hid in clues about how things were made. "
                     "Find them in the gallery, then say the word so the dragon can lift his lantern for the boats.",
            "teen": "The storm has passed, but the lantern across from the ferry landing is dark. Two boats keep calling "
                    "to each other in the fog. A soaked dragon hands you the lantern and points to a row of tiny "
                    "indentations in its handle. He strikes a match. The wick doesn’t even smoke.\n\n"
                    "The lantern lights at a word, he explains, and the letters fled when the flame went out. They’ve hidden "
                    "among the objects. Solve the clues to find them and sort out the word before the boats mistake "
                    "each other’s voices for the landing.",
            "adult": "You can hear oars in the fog, but the landing lantern is cold. A boatman calls from beyond the "
                     "bank and asks if he’s reached the landing. His voice comes from the wrong direction. Beside you, "
                     "the lantern’s keeper runs her finger along several empty spaces in its handle.\n\n"
                     "The lamp was built to be lit by a word, so it could never run out of oil. When the flame failed, "
                     "its letters scattered into the collection. Look for answers in how the objects were shaped, joined, "
                     "or decorated. Each clue gives you a letter. Speak the word to get the light back on the river.",
        },
        "first": "The lantern is cold. Look closely at the first object and see what the maker left for you to notice.",
        "last": "The last piece of the spell is close. Find it before the boats lose sight of the landing.",
        "codes": {
            3: ("LIT", "Fill in the gap: ‘The lantern was dark, and now it’s ___.’",
                "You say the word and the wick catches. On the far bank, a traveller raises a hand and the first boat sets out."),
            5: ("SHINE", "What does a light do when it sends out a bright, steady glow?",
                "The lantern shines through the fog. A boat that was drifting turns toward the landing."),
            8: ("RADIANCE", "What eight-letter word means bright, glowing light?",
                "As you say the word, bright light pours across the river. The boats make for the landing, one after another."),
        },
    },
    "travel": {
        "topics": "travel trade mountains landscape history court food ritual games",
        "title": "The Map That Lost the Way",
        "objective": "Collect the letters and spell the word that draws the ferry route back onto the map.",
        "briefing": {
            "child": "A paper boat bumps against your shoe. There’s a little sailor inside, holding a map upside down. "
                     "You turn it the right way up for her, but the page is blank. ‘I threw open the window to see the moon, "
                     "and the wind took the whole route!’ she says. ‘Now we can’t find the ferry to get home.’\n\n"
                     "She shows you a note on the back. It says a word can draw the route again, but the gust scattered "
                     "its letters among the objects in the gallery. Solve the clues and put the letters in order. "
                     "Once the line shows up, you’ll both know where to catch the ferry.",
            "teen": "The last ferry leaves at moonrise from a landing you’ve never been to. You unfold the station’s map "
                    "and the route slides off the paper like a loose thread. It whips down the corridor and disappears. "
                    "The ferryman has already called that he won’t wait long.\n\n"
                    "On the back of the map is a note for stranded passengers. A missing route can be redrawn with the "
                    "right word, and its letters appear when you solve clues along the route. Work through the objects, "
                    "then say the word over the blank page before you miss the last boat.",
            "adult": "A ferry ticket folds itself into a little chart in your hand. It shows a path to the landing and a "
                     "line across the water. As you reach for the door, both lines fade. From somewhere below the hill comes "
                     "a horn, the signal that the last ferry has started boarding. You can hear it, but can’t see the landing.\n\n"
                     "Instructions printed on the reverse say the chart responds to a word. The letters surface when "
                     "you solve clues along the old route. Recover them and speak the word over the chart. "
                     "It will show you where to board and where the ferry can take you.",
        },
        "first": "The first stretch of the map is blank. Study the object before you mark where to go.",
        "last": "You can hear water lapping at the ferry landing. Find the last clue to bring the route into view.",
        "codes": {
            3: ("MAP", "What do you call a drawing that shows where places are and how to get there?",
                "At your word the blank map fills in. You reach the landing just as the ferry lowers its ramp."),
            5: ("SHORE", "What do you call the land right at the water’s edge?",
                "The shore appears on the map, then the pier and the path to it. You make it aboard with seconds to spare."),
            8: ("CROSSING", "What eight-letter word means a journey from one side of a river to the other?",
                "The word draws a line right across the river. The ferry captain salutes you and follows the restored route."),
        },
    },
}

MIDPOINT = {
    "animals": "The book’s pages flutter when you bring a letter near. Find the next piece of the call.",
    "performance": "One performer has spotted your letters and waved the others closer. The next object holds another part of the cue.",
    "making": "A spark jumps inside the lantern when you bring a letter near. Find the next part of the spell.",
    "travel": "Your letters leave a faint mark on the map. The route will only stay when you have the whole word.",
}


class Adventure(Session):
    def __init__(self, interest, age, count):
        super().__init__(interest, highlights.age_group(age), count, "adventure")
        terms = highlights.words(interest)
        scores = {name: len(terms & highlights.words(mission["topics"])) for name, mission in MISSIONS.items()}
        self.theme = max(scores, key=scores.get) if any(scores.values()) else "making"
        self.mission = MISSIONS[self.theme]
        self.title = self.mission["title"]
        self.case = self.mission["objective"]
        length = next(length for length in (3, 5, 8) if count <= length)
        self.word, self.word_clue, self.payoff = self.mission["codes"][length]
        letters = list(self.word)
        Random(self.id).shuffle(letters)
        if "".join(letters) == self.word:
            letters = letters[1:] + letters[:1]
        self.letters_at_stop = [letters[i::count] for i in range(count)]
        self.add(highlights.search(interest, len(highlights.RECORDS)))
        self.allowed = []
        self.target = None
        self.hint_seen = False
        self.answers = {}
        self.rewards = {}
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
        self.target = self.choices()[0]
        return {"session": self.id, "mode": self.mode, "title": self.title, "question": self.case,
                "briefing": self.mission["briefing"][self.age],
                "clue": self.clue(self.target), "exhibition": highlights.plan()}

    def clue(self, inventory):
        clue = clue_for_app(self, inventory, highlights.RECORDS[inventory]["trail_clue"])
        # The artwork is an observation aid. The name and date can give a
        # puzzle away, so save the object label for after the answer.
        clue["object"] = {k: clue["object"][k] for k in ("id", "image_url")}
        return clue

    def follow(self, inventory):
        with self.lock:
            if self.ending or (inventory not in self.allowed and
                               (inventory != self.target or inventory in self.answers)):
                raise ValueError("Choose one of the offered leads.")
            if inventory != self.target:
                self.at = None
                self.hint_seen = False
            self.target = inventory
            self.allowed = []
            return {"clue": self.clue(inventory)}

    def puzzle(self, inventory):
        puzzle = highlights.RECORDS[inventory]["puzzles"]["child" if self.age == "child" else "older"]
        order = [0, 1, 2]
        Random(self.id + inventory).shuffle(order)
        guess = {k: puzzle[k] for k in ("prompt", "question")}
        guess["options"] = [puzzle["options"][i] for i in order]
        return guess, order.index(0), puzzle

    def arrive(self, inventory):
        with self.lock:
            if inventory != self.target or inventory in self.answers or self.ending:
                raise ValueError("Follow a lead to this object first.")
            self.at = inventory
            guess, _, _ = self.puzzle(inventory)
            if len(self.visited) + 1 == self.count:
                chapter = self.mission["last"]
            elif not self.visited:
                chapter = self.mission["first"]
            else:
                chapter = MIDPOINT[self.theme]
            return {"guess": guess, "chapter": chapter, "choices": []}

    def hint(self, inventory):
        with self.lock:
            self.check_puzzle(inventory)
            if inventory in self.answers:
                raise ValueError("This clue is already collected.")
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
            if choice is not None and (type(choice) is not int or not 0 <= choice <= 2):
                raise ValueError("Choose an answer or ask for a hint.")
            _, correct, puzzle = self.puzzle(inventory)
            if choice is None and not self.hint_seen:
                raise ValueError("Read the hint before revealing the answer.")
            if choice is not None and choice != correct:
                self.hint_seen = True
                return {"hint": puzzle["hint"], "try_again": True}

            field = puzzle["fact"]
            extra = "detail" if field == "context" or (self.age == "child" and field == "look") else "context"
            fields = ("origin", field, extra)
            interests = highlights.words(self.interest)
            result = {"answer_index": correct,
                      "object": {k: self.pool[inventory][k] for k in ("id", "name", "image_url", "place", "date")},
                      "facts": [highlights.fact_for_visitor(inventory, f, self.age, set() if f == field else interests)
                                for f in fields],
                      "letter_count": len(self.letters_at_stop[len(self.visited)])}
            self.answers[inventory] = result
            return result

    def collect_letters(self, inventory):
        with self.lock:
            if inventory in self.rewards:
                return self.rewards[inventory]
            self.check_puzzle(inventory)
            if inventory not in self.answers:
                raise ValueError("Answer the object’s question before revealing the letter.")

            letters = self.letters_at_stop[len(self.visited)]
            self.visited.append(inventory)
            is_last = len(self.visited) == self.count
            self.allowed = [] if is_last else self.choices()
            reward = {"letters": letters, "choices": [self.lead(i) for i in self.allowed],
                      "final_word_clue": self.word_clue if is_last else None}
            self.rewards[inventory] = reward
            return reward

    def lead(self, inventory):
        choice = lead_for_app(self, {"object": inventory, "text": highlights.RECORDS[inventory]["trail_clue"]})
        return {k: choice[k] for k in ("object", "text", "image_url", "where")}

    def finish(self, word):
        with self.lock:
            if self.ending:
                return self.ending
            if len(self.visited) != self.count:
                raise ValueError("Collect a clue from each stop first.")
            if not isinstance(word, str) or len(word.strip()) != len(self.word):
                raise ValueError("Use all your letters to make a word.")
            if word.strip().upper() != self.word:
                return {"solved": False, "hint": f"Try starting with {self.word[0]}."}
            self.ending = {"solved": True, "word": self.word, "question": self.case,
                           "narration": [{"kind": "story", "text": self.payoff}]}
            return self.ending
