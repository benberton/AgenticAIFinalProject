"""One visitor's story: what they've seen so far, and the steps written ahead.

Writing ahead: while the visitor walks to an object, the server already writes
the steps that could come next (`prefetch`). When the app asks for a step,
`take` hands over the one written ahead, or writes it now.
"""

import contextvars
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import agent
import exhibition

BACKGROUND = ThreadPoolExecutor(max_workers=16)


class Session:
    def __init__(self, interest, age, count, mode="tour"):
        self.id = uuid.uuid4().hex[:12]
        self.mode = mode              # "tour" (a personal tour) or "case" (a detective case)
        self.interest = interest      # what the visitor typed, e.g. "parrots"
        self.age = age                # "child", "teen" or "adult"; None in the guide (one voice for all)
        self.count = count            # how many objects the story has
        self.title = None
        self.case = None              # the case question, or the tour's thread, the story answers
        self.evidence = {}            # inventory -> fact ids collected there

        self.pool = {}                # inventory -> object: every object the agent has seen
        self.order = []               # the pool's objects, best match for the visitor first
        self.visited = []             # objects the visitor has found, in order
        self.tour = []                # section of the floor for each object, e.g. ["China", "Japan", "Africa"]
        self.at = None                # guide: the object the visitor is standing at
        self.focus = None             # guide: the object the conversation is about (where they are, or one they named)
        self.interests = []           # guide: what the visitor is interested in, kept up to date by the agent
        self.read = set()             # objects whose facts the agent has read (it may only quote those)
        self.background = {}          # guide: "wiki:1" -> Wikipedia page the agent read this visit
        self.facts_shown = set()      # guide: fact texts the visitor has been shown already
        self.rooms_seen = set()       # rooms whose intro the visitor has been shown
        self.history = []             # story so far, as shown to the visitor (fed to the prompt)

        self.trace = []               # log of every agent run (see agent.start_log)
        self.shown = set()            # numbers of the runs whose result the visitor saw
        self.started = time.time()

        self.ahead = {}               # steps written ahead: key -> Future
        self.lock = threading.Lock()

    # ---------------------------------------------------------------- objects and facts

    def add(self, objects):
        with self.lock:
            for o in objects:
                if o["id"] not in self.pool:
                    self.pool[o["id"]] = o
                    self.order.append(o["id"])

    def facts(self, inventory):
        """An object's facts with ids, as the agent sees them: {"id": "2009.120#1", "text": ...}."""
        return [{"id": f"{inventory}#{n}", "text": text}
                for n, text in enumerate(self.pool[inventory]["facts"], start=1)]

    def room_facts(self, room):
        """A room text's sentences as facts: {"id": "room19#2", "text": ...}."""
        return [{"id": f"room{room}#{n}", "text": text}
                for n, text in enumerate(exhibition.room_sentences(room), start=1)]

    def fact_text(self, fact_id):
        """The exact museum text for a fact id, with its source; None if the id is invalid.
        Object facts look like "2009.120#3", room-text facts like "room19#2"."""
        key, _, n = fact_id.partition("#")
        if key.startswith("room") and key[4:].isdigit() and n.isdigit():
            room = int(key[4:])
            sentences = exhibition.room_sentences(room)
            if 1 <= int(n) <= len(sentences):
                return sentences[int(n) - 1], exhibition.room_source(room)
            return None
        o = self.pool.get(key)
        if not o or not n.isdigit() or not 1 <= int(n) <= len(o["facts"]):
            return None
        return o["facts"][int(n) - 1], o["source"]

    def here(self, visited=None):
        """The room the visitor is in: where they found their last object, or the entrance."""
        if self.mode == "guide" and self.at is not None and visited is None:
            return exhibition.room_of(self.at)
        visited = self.visited if visited is None else visited
        return exhibition.room_of(visited[-1]) if visited else exhibition.ENTRANCE

    def unvisited(self, visited):
        return [inventory for inventory in self.order if inventory not in visited]

    # ---------------------------------------------------------------- writing ahead

    def prefetch(self, key, write_step, *args):
        """Start writing a step in the background, e.g. key ("clue", "2009.120")."""
        def in_background():
            agent.AHEAD.on = True
            try:
                return write_step(self, *args)
            finally:
                agent.AHEAD.on = False

        with self.lock:
            if key not in self.ahead:
                # The copied context keeps the request's meter (llm.METER), so this work is counted for it.
                self.ahead[key] = BACKGROUND.submit(contextvars.copy_context().run, in_background)

    def take(self, key, write_step, *args):
        """The step written ahead if there is one (waiting if it's not finished);
        otherwise write it now. Marks the run as shown to the visitor."""
        with self.lock:
            future = self.ahead.pop(key, None)

        result = None
        if future:
            try:
                result = future.result() | {"prefetched": True}
            except Exception as e:
                print(f"writing ahead {key} failed: {e!r}", flush=True)
        if result is None:
            result = write_step(self, *args) | {"prefetched": False}

        self.shown.add(result["agent"]["run"])
        return result

    def drop_ahead(self, kind):
        """Forget steps written ahead that can't be used any more,
        e.g. the clue behind the choice the visitor didn't take."""
        with self.lock:
            for key in [k for k in self.ahead if k[0] == kind]:
                del self.ahead[key]
