# Story Agent for Museum Rietberg

A phone web app for the collection floor of Museum Rietberg in Zurich (the Smaragd, rooms 1–21:
China, Japan and Africa). Visitors either ask a **Personal Guide** about any of the 189 objects on
display, or play an **Adventure**: a story written for them that leads from object to object.
An AI agent writes the answers and stories, and code checks that every museum fact it shows comes
from the museum's own records.

ETH Zurich course project, *Building Agentic AI Systems for Industry Transformation*, autumn 2026.
Not affiliated with or endorsed by Museum Rietberg.

---

## How to run it

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/), git, and an API key
for Nebius Token Factory (the language model). Ask the team for one if you don't have it.

**1. Get the code**

```bash
git clone https://github.com/benberton/AgenticAIFinalProject.git
cd AgenticAIFinalProject/backend
```

**2. Add your API key.** Copy the example settings and put your key after `LLM_API_KEY=`:

```bash
cp .env.example .env
```

**3. Start everything** (with Docker Desktop open). The first start downloads the containers and
takes a few minutes:

```bash
docker compose up -d
```

**4. The first time only, load the museum data and the search model:**

```bash
docker compose exec -T db pg_restore -U storyagent -d museum --clean --if-exists --no-owner < db/museum.dump
```

```bash
docker compose exec ollama ollama pull bge-m3
```

```bash
docker compose restart server
```

The first command fills the database from `db/museum.dump` (all 189 objects with their texts and
search data). The second downloads the search model, about 1 GB.

**5. Open http://localhost:8000** in a browser. It is made for phones: in Chrome or Safari, open
the developer tools and pick a phone size. (The server only accepts connections from the same
computer. To try it on a phone on the same Wi-Fi, change `127.0.0.1:8000:8000` to `8000:8000` in
`docker-compose.yml`, run `docker compose up -d`, and open `http://<your computer's IP>:8000`.)

To stop it: `docker compose stop`. To start it again later: `docker compose up -d` (steps 1, 2 and
4 are only needed once).

### If something goes wrong

| What you see | What to do |
|---|---|
| "No objects in the museum database" in the server log | Step 4 hasn't run: do it, then restart the server |
| Errors about a `profile` column in the server log | Your database is older than the code: run step 4 again |
| The guide only shows stored texts; Adventure won't start | The model isn't connected: check the key in `backend/.env`, then `docker compose restart server` |
| Wikipedia cards stop appearing for a minute | Wikipedia limits quick repeated requests; wait a minute |
| Port 8000 is already in use | Stop the other program using it, or change the first `8000` in `127.0.0.1:8000:8000` in `docker-compose.yml` (e.g. to `8080`, then open http://localhost:8080) |

See what the server is doing with `docker compose logs -f server`.

---

## What the app does

The visitor picks **Personal Guide** or **Adventure**, and optionally an interest ("animals",
"masks"…).

### Personal Guide

- **At an object** (chosen from the map, found by name, or recognised from a photo), the visitor
  sees its photo and the museum's texts about it, straight away.
- **Any question** ("what is it made of?", "why were turtles put in tombs?") goes to the AI agent.
  Its answer starts with a sentence or two in its own words, then shows the museum's facts as
  cards, word for word, with their source.
- **Questions the museum's records don't cover** ("why did the Tang dynasty end?") can get a
  Wikipedia card, marked "Not checked by the museum, may contain errors".
- **"What should I see?"** ("anything with dogs?") gives up to four recommended objects with a
  photo and a "Show the way" button. If nothing fits exactly, it says so.
- **"I see a turtle bowl"** asks which one when several objects match.

### Adventure

The visitor gives an interest. The agent picks a few objects that fit it, plans a story around them
(a companion, a goal, an obstacle at each stop) and writes it at the visitor's reading level. At
each object the visitor solves a short question whose answer is in the museum text shown on the
card, then the story continues to the next object. A second AI call proofreads the story for
breaks before the visitor sees it.

---

## How it works

```
 phone (web app)  ──►  story server (Python)  ──►  AI agent (Qwen 3.8 on Nebius)
                              │                         │  uses read-only tools:
                              │                         │  look up an object, search the
                              │                         │  collection, find nearby objects,
                              ▼                         ▼  search Wikipedia
                       museum database  ◄───────────────┘
                (Postgres + pgvector, 189 objects)
                              ▲
                 search model (bge-m3, local)
```

1. **Code answers what it can first.** Greetings, arriving at an object, naming an object and "I
   see X" are handled by code, instantly and without AI.
2. **Retrieval.** For everything else the server gathers what the agent needs: the object the
   visitor is at, with its numbered facts and its room's wall text, plus nearby objects that fit
   the visitor's interest. Objects are found by meaning (search model) and by shared words.
3. **The agent** reads that, may call its tools for more, and replies in a fixed JSON format. It
   refers to museum facts by number (`2009.120#3`) instead of retelling them.
4. **Code checks the reply**: facts must exist, objects must be on display, no invented dates or
   details, no clichés, Wikipedia numbers must match the page. A reply that fails goes back to the
   agent with the errors; if it fails again, the museum's stored text is shown instead.
5. **The app** swaps every fact number for the museum's exact text and shows it as a card with
   its source.

So the AI writes the connecting sentences and chooses what to show, and the facts themselves always
come word for word from the museum's database.

More detail: [backend/GUIDE_AGENT.md](backend/GUIDE_AGENT.md) (the guide's agent chain, with its
full prompt) and [backend/README.md](backend/README.md) (every part of the backend).

---

## What's in the repository

```
backend/
  docker-compose.yml   the containers: database, search model, story server, data tools
  .env.example         settings for the language model (copy to .env)
  db/museum.dump       the museum database, ready to load
  agent/               the story server and the AI agent
    server.py            the web addresses the app calls  ← start reading here
    guide.py             Personal Guide
    adventure.py         Adventure (with adventure_story.py and adventure_cards.py)
    agent.py             the agent loop: model call, tool calls, retries
    prompts.py           every prompt the guide's agent receives
    checks.py            the code checks on the agent's replies
    collection.py        the objects, read from the database; search
    wikipedia.py         background from Wikipedia
    llm.py               connection to the language model
  rag/                 loading and searching the museum data
    data/                Museum Rietberg's open data and the floor layout
  tools/               one-off scripts that built the data (see backend/README.md)
  web/                 the app: plain HTML, CSS and JavaScript, no build step
```

---

## The data

- **189 objects** on the collection floor, at most 10 per room. Catalogue data comes from Museum
  Rietberg's open data (Hans Himmelheber archive, Chinese painting, Cameroon) and its online
  collection (the other China and Japan rooms). Photos are linked from rietberg.ch, not copied.
- **Guide texts** (what to look at, why it matters, a closer detail): 20 objects written by hand,
  the other 169 written by an AI model from the museum's records. These are demo content,
  plausible but not checked fact by fact; the database marks them `synthetic`.
- **Story profiles** (what an object shows, what it was used for, its themes): written by an AI
  model from the photo and the texts, used only to find objects for an interest, never shown as
  facts.
- **The floor plan** is the museum's real one (rooms 1–21, doors, stairs). Which object stands in
  which room is simulated.
- **Room wall texts** are summaries of the museum's own room texts, in English.

To rebuild the data from the sources instead of loading the dump, see
[backend/README.md](backend/README.md#run-it).

---

## Models

| Model | What it does | Where it runs |
|---|---|---|
| Qwen 3.8 27B (`Qwen/Qwen3.8-27B`) | Writes answers and stories, recognises photos | Nebius Token Factory (API key in `.env`) |
| bge-m3 | Turns objects and questions into numbers for search by meaning | Locally, in the `ollama` container |

Any OpenAI-compatible model API works: change `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` in
`backend/.env`.

---

## Useful commands

All in `backend/`:

```bash
docker compose logs -f server                      # watch the server
docker compose restart server                      # reload after changing Python code
docker compose run --rm search "elephants"         # search the collection from the terminal
cd web && node --test                              # run the app's tests
```

After changing the data, save a new dump for the rest of the team:

```bash
docker compose exec -T db pg_dump -U storyagent -d museum -Fc --no-owner --no-privileges > db/museum.dump
```

---

## Limits of the prototype

- Covers only the Smaragd floor (rooms 1–21), not the Villa Wesendonck or the open storage.
- Object locations are simulated; a real version needs the museum's own.
- 169 of the guide texts are AI-written demo content, not checked by curators.
- English only.
- Wikipedia background is not checked by the museum, and the app says so.
- Photo rights for a public app would need to be cleared with the museum.
