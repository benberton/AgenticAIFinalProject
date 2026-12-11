"""Story Agent server: the one thing the web app talks to.

    server.py     HTTP endpoints: which step runs when (this file)
    story.py      the four steps: opening, clue, arrival, ending
    agent.py      the agent loop
    prompts.py    every prompt the agent receives
    tools.py      the tools the agent can call
    checks.py     code checks on the agent's answers
    session.py    one visitor's story, and the steps written ahead
    templates.py  story parts written by code (fallbacks, questions)
    exhibition.py the simulated exhibition: rooms, cases, directions
    llm.py        the connection to the model (ETH LiteLLM proxy)
    ../rag/museum.py  the museum database: search by meaning, English facts

Each tap in the app calls one endpoint, and each endpoint runs one step:

    POST /story/start   {interest, age, count, mode} -> the case or tour (title, question, briefing) + first clue
    POST /story/arrive  {session, object, is_last}  -> a guess (cases only), evidence, deduction, leads

Two modes, the same steps: "tour" (default), a personal tour along a thread through the visitor's
topic, and "case", a detective case with a question the visitor solves.
    POST /story/clue    {session, object}           -> clue for the chosen lead
    POST /story/end     {session}                   -> the solution and a question to keep thinking about

The guide (guide.py): an agent that walks the visit with the visitor, and finding an object
by name or photo (lookup.py):

    POST /guide/start   {interest}                  -> a session, the greeting, the first suggestions
    POST /guide/message {session, text?, at?}       -> the answer, the object they're at, next stops
    POST /object/find   {query}                     -> objects on display matching a name or number
    POST /object/photo  {image}                     -> what the photo shows, and the matching objects

    GET /story/trace?session=...   every agent run of a session, for the log
    GET /exhibition                the simulated floor plan
    GET /                          the web app (../web/), e.g. http://localhost:8000
    GET /image?url=...             a museum photo, passed through (the Africa archive refuses browsers)
    GET /search?q=...&k=5   GET /story-objects?interest=...&count=6   GET /health
"""

import json
import os
import threading
import time
import uuid
import urllib.request
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from adventure import Adventure
from adventure_story import StoryUnavailable
import exhibition
import guide
import llm
import lookup
import museum
import story
import templates
from session import Session
from tools import TOOLS

PORT = int(os.environ.get("PORT", "8000"))
WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".svg": "image/svg+xml", ".jpg": "image/jpeg", ".png": "image/png"}
SESSIONS = {}
MAX_BODY = 8_000_000      # a photo for /object/photo, as base64

# Museum photos are passed through the server: the Africa archive answers 403 to browsers.
# Only these sites, so the server can't be used to fetch anything else.
IMAGE_HOSTS = ("https://africa-art-archive.ch/", "https://rietberg.ch/", "https://www.rietberg.ch/")
IMAGES = OrderedDict()    # url -> (content type, bytes), the most recent 300



def remember(s, narration):
    """Add what the visitor was shown to the story so far."""
    s.history += [f"[{segment['kind']}] {segment['text']}" for segment in narration]


# ---------------------------------------------------------------- the four endpoints

def start(body):
    count = max(1, min(int(body.get("count") or 3), 12))
    if body.get("mode") == "adventure":
        interest = body.get("interest")
        if not isinstance(interest, str) or not interest.strip():
            raise ValueError("Choose or enter an interest to start the adventure.")
        recent = body.get("recent", [])
        if not isinstance(recent, list) or not all(isinstance(i, str) for i in recent):
            raise ValueError("Recent objects must be a list of inventory numbers.")
        s = Adventure(interest.strip()[:100], body.get("age"), min(count, 8), recent[-24:])
        response = s.start()
        SESSIONS[s.id] = s
        # Questions and photos at a stop go to the guide, which needs a configured model for photos.
        return response | {"photo_available": guide.llm.configured()}
    mode = "case" if body.get("mode") == "case" else "tour"
    s = Session(str(body.get("interest") or "").strip(), body.get("age"), count, mode)
    SESSIONS[s.id] = s

    # Retrieval: in each section of the floor the case passes through, the objects on display that
    # best match the visitor's interest become the candidates.
    s.tour = exhibition.tour(count)
    for name in dict.fromkeys(s.tour):
        s.add(museum.story_objects(s.interest, s.tour.count(name) + 3, only=exhibition.objects(name)))

    r = s.take(("opening",), story.write_opening)
    s.title, s.case = r["title"], r["question"]
    s.history += [f"[case] {r['title']}: {r['question']}", f"[briefing] {r['briefing']}",
                  f"[clue for {r['first']}] {r['clue_text']}"]

    # Write ahead: the arrival at the first object.
    is_last = count == 1
    s.prefetch(("arrive", r["first"], is_last), story.write_arrival, r["first"], is_last)

    return {"session": s.id, "mode": s.mode, "title": s.title, "question": s.case, "briefing": r["briefing"],
            "clue": story.clue_for_app(s, r["first"], r["clue_text"]), "exhibition": exhibition.PLAN,
            "agent": r["agent"]}


def arrive(body):
    s = SESSIONS[body["session"]]
    inventory = str(body["object"])
    if isinstance(s, Adventure):
        return s.arrive(inventory)
    is_last = bool(body.get("is_last"))
    if inventory not in s.pool:
        s.add(museum.get_objects([inventory]))

    r = s.take(("arrive", inventory, is_last), story.write_arrival, inventory, is_last)

    # Entering a room for the first time: show its introduction panel.
    room = exhibition.room_of(inventory)
    intro = None
    if room and room not in s.rooms_seen:
        s.rooms_seen.add(room)
        intro = {"room": room, "name": exhibition.ROOMS[room]["name"], "text": exhibition.ROOMS[room]["intro"],
                 "source": exhibition.ROOMS[room].get("source")}

    if inventory not in s.visited:
        s.visited.append(inventory)
    s.evidence[inventory] = r["evidence"]
    evidence = story.evidence_for_app(s, r["evidence"])
    s.history += [f"[detective found {inventory}: {s.pool[inventory]['name']}]",
                  *([f"[guess] {r['guess']['question']}"] if r.get("guess") else []),
                  *(f"[evidence] {e['text']}" for e in evidence), f"[deduction] {r['deduction']}"]

    # Write ahead: the clue behind each lead, or the ending after the last object.
    if is_last:
        s.prefetch(("end",), story.write_ending)
    else:
        for choice in r["choices"]:
            s.prefetch(("clue", choice["object"]), story.write_clue, choice["object"])

    return {"guess": r.get("guess"), "evidence": evidence, "deduction": r["deduction"], "room_intro": intro,
            "choices": [story.lead_for_app(s, c) for c in r["choices"]],
            "agent": r["agent"], "prefetched": r["prefetched"]}


def clue(body):
    s = SESSIONS[body["session"]]
    inventory = str(body["object"])
    if isinstance(s, Adventure):
        return s.follow(inventory)

    r = s.take(("clue", inventory), story.write_clue, inventory)
    s.drop_ahead("clue")                       # the clue behind the choice not taken
    s.history.append(f"[clue for {inventory}] {r['text']}")

    # Write ahead: the arrival at this object.
    is_last = len(s.visited) + 1 >= s.count
    s.prefetch(("arrive", inventory, is_last), story.write_arrival, inventory, is_last)

    return {"clue": story.clue_for_app(s, inventory, r["text"]), "agent": r["agent"], "prefetched": r["prefetched"]}


def end(body):
    s = SESSIONS[body["session"]]
    if isinstance(s, Adventure):
        return s.finish() | {"explore": explore(s)}
    r = s.take(("end",), story.write_ending)
    remember(s, r["narration"])
    return {"question": s.case, "narration": r["narration"], "next_question": r["next_question"],
            "explore": explore(s), "agent": r["agent"], "prefetched": r["prefetched"]}


def explore(s):
    """After the story: where to read more about what the visitor found, and what
    else in the exhibition fits their interest."""
    found = [{"id": i, "name": s.pool[i]["name"], "url": s.pool[i].get("url") or museum.page_url(i)}
             for i in s.visited]
    here = s.here()
    more = [i for i in s.unvisited(s.visited) if i in exhibition.WHERE][:3]
    more.sort(key=lambda i: exhibition.distance(here, exhibition.room_of(i)))   # closest first
    still = [{"id": i, "name": s.pool[i]["name"], "image_url": s.pool[i].get("image_url"),
              "where": exhibition.location(i)["label"], "directions": exhibition.directions(here, i)}
             for i in more]
    seen = {exhibition.room_of(i) for i in s.visited}
    unseen = sorted((r for r in exhibition.STORY_ROOMS if r not in seen),
                    key=lambda r: exhibition.distance(here, r))[:4]     # the 4 closest
    unseen = [{"room": r, "name": exhibition.ROOMS[r]["name"]} for r in unseen]
    return {"found": found, "still_to_discover": still, "rooms_not_visited": unseen}


def adventure_session(body):
    s = SESSIONS[body["session"]]
    if not isinstance(s, Adventure):
        raise ValueError("This session is not an adventure.")
    return s


def adventure_answer(body):
    return adventure_session(body).answer(str(body["object"]), body["choice"])


def adventure_hint(body):
    return adventure_session(body).hint(str(body["object"]))


# ---------------------------------------------------------------- one object: look up and ask

def object_find(body):
    return {"objects": lookup.find(body.get("query"))}


def object_photo(body):
    """The room narrows the search: the one the visitor chose (room_confirmed), else the app's own
    (the adventure's next object), else the guide's; "anywhere" when they are not sure."""
    room = body.get("room")
    s = SESSIONS.get(body.get("session")) if body.get("session") else None
    if room is None and s is not None and s.mode == "guide" and (s.at is not None or s.visited):
        room = s.here()
    return lookup.photo(body.get("image"), int(room) if str(room or "").isdigit() else None,
                        confirmed=bool(body.get("room_confirmed")), anywhere=bool(body.get("anywhere")))


def guide_start(body):
    return guide.start(SESSIONS, body.get("interest"))


def guide_message(body):
    s = SESSIONS[body["session"]]
    if s.mode != "guide":
        raise KeyError(body["session"])
    return guide.message(s, body.get("text"), body.get("at"))


ROUTES = {"/story/start": start, "/story/arrive": arrive, "/story/clue": clue, "/story/end": end,
          "/story/answer": adventure_answer, "/story/hint": adventure_hint,
          "/object/find": object_find, "/object/photo": object_photo,
          "/guide/start": guide_start, "/guide/message": guide_message}


# ---------------------------------------------------------------- the log

def trace(s):
    runs = []
    for log in s.trace:
        if log["n"] in s.shown:
            status = "shown to the visitor"
        elif log["label"].startswith("Clue"):
            status = "not shown: the visitor took the other choice"
        else:
            status = "not shown"
        runs.append(log | {"status": status})
    return {"title": s.title, "visited": s.visited, "tools": TOOLS, "trace": runs, "history": s.history}


def log_line(path, body, result, seconds):
    a = result["agent"]
    how = "written ahead" if result.get("prefetched") else "written now"
    template = ", used template" if a["used_fallback"] else ""
    session = body.get("session") or result.get("session")
    return (f"{path} session={session} run={a['run']} answered in {seconds:.1f}s "
            f"({how}, agent took {a['seconds']}s{template})")


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ROUTES:
            return self.send(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
            if length > MAX_BODY:
                return self.send(413, {"error": "request too large"})
            body = json.loads(self.rfile.read(length) or b"{}")
            started = time.time()
            meter = {"id": uuid.uuid4().hex[:12], "path": path, "session": body.get("session"),
                     "calls": [], "done": False, "lock": threading.Lock()}
            llm.METER.set(meter)
            result = ROUTES[path](body)
            with meter["lock"]:
                meter["done"] = True
                meter["session"] = body.get("session") or result.get("session")
                print("KPI " + json.dumps({"request": meter["id"], "path": path, "session": meter["session"],
                                           "seconds": round(time.time() - started, 2),
                                           "calls": meter["calls"]}), flush=True)
            if "agent" in result:
                print(log_line(path, body, result, time.time() - started), flush=True)
            else:
                print(f"{path} answered in {time.time() - started:.1f}s", flush=True)
            self.send(200, result)
        except StoryUnavailable as e:
            self.send(503, {"error": str(e)})
        except KeyError as e:
            self.send(400, {"error": f"unknown session or object: {e}"})
        except ValueError as e:
            self.send(400, {"error": str(e)})
        except Exception as e:  # keep the prototype server alive
            print(f"{path} error: {e!r}", flush=True)
            self.send(500, {"error": str(e)})

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/" or os.path.splitext(url.path)[1] in TYPES:
            return self.send_file(url.path)
        if url.path == "/image":
            return self.send_image(q.get("url", ""))
        try:
            if url.path == "/health":
                body = {"ok": True, "llm": llm.configured(), "model": llm.LLM_MODEL}
            elif url.path == "/search":
                rows = museum.query_rows(q.get("q"), int(q.get("k", 5)))
                body = [museum.english(r) | {"content": r[7]} for r in rows]
            elif url.path == "/story-objects":
                body = museum.story_objects(q.get("interest", "").strip(), min(int(q.get("count", 6)), 20))
            elif url.path == "/exhibition":
                body = exhibition.PLAN
            elif url.path == "/story/trace":
                body = trace(SESSIONS[q["session"]])
            else:
                return self.send(404, {"error": "not found"})
            self.send(200, body)
        except Exception as e:
            self.send(500, {"error": str(e)})

    def send_file(self, path):
        """A file of the web app, e.g. / or /app.js. Only files directly inside web/."""
        name = os.path.basename(path) or "index.html"
        file = os.path.join(WEB, name)
        if not os.path.isfile(file):
            return self.send(404, {"error": "not found"})
        data = open(file, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", TYPES[os.path.splitext(name)[1]])
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def send_image(self, address):
        if not address.startswith(IMAGE_HOSTS) or ".." in address:
            return self.send(400, {"error": "not a museum image"})
        if address not in IMAGES:
            try:
                with urllib.request.urlopen(address, timeout=20) as resp:
                    kind = resp.headers.get_content_type()
                    data = resp.read(10_000_000)
            except Exception as e:
                return self.send(502, {"error": f"image not available: {e}"})
            if not kind.startswith("image/"):
                return self.send(502, {"error": "not an image"})
            IMAGES[address] = (kind, data)
            if len(IMAGES) > 300:
                IMAGES.popitem(last=False)
        kind, data = IMAGES[address]
        IMAGES.move_to_end(address)
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    def send(self, status, body):
        data = json.dumps(body, ensure_ascii=False, indent=2).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def warm_up():
    """Load the embedding model now, so the first visitor doesn't wait for it (about 15 s)."""
    try:
        museum.embed("museum")
    except Exception as e:
        print(f"embedding model not ready: {e!r}", flush=True)


if __name__ == "__main__":
    threading.Thread(target=warm_up, daemon=True).start()
    print(f"Story server on port {PORT} · LLM: {llm.LLM_MODEL or 'not configured (templates only)'}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
