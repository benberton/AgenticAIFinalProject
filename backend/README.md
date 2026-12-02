# Story Agent backend

Everything the iOS app talks to, running in Docker on your Mac:

```
backend/
  docker-compose.yml   the containers (database, embedding model, story server)
  .env                 LLM key and model (not in git; copy .env.example)
  agent/               the story server and the AI agent
    server.py            HTTP endpoints: which step runs when   ← start reading here
    story.py             the four steps: opening, clue, arrival, ending
    agent.py             the agent loop
    prompts.py           every prompt the agent receives
    tools.py             the tools the agent can call
    checks.py            code checks on the agent's answers
    session.py           one visitor's story, and the steps written ahead
    templates.py         story parts written by code (fallbacks, "look closely")
    llm.py               connection to the model (ETH LiteLLM proxy), rate limit
  rag/                 the museum database (retrieval)
    museum.py            search by meaning, lookup by inventory number, English facts
    ingest.py            loads the museum data into the database
    search.py            command-line search
    init.sql             database table
    data/                the downloaded Museum Rietberg datasets
  tools/
    transcript.py        plays one story and writes agent_transcript.md (every prompt and reply)
    bench.py             times a full story per model
    translate_himmelheber.py  translates the catalogue text to English once (LLM)
```

## Run it

With Docker Desktop open, in this folder:

```bash
docker compose up -d
```

The first time only, load the museum data:

```bash
docker compose run --rm ingest
```

The containers keep the project name `storyagent-rag`, e.g. `storyagent-rag-db-1`.

## How a story is written

The story is a **detective case**. The visitor is the detective; an invented client (never a real
person) asks one question, e.g. "Who was allowed to see masks like these?". Every object the visitor
finds gives one or two pieces of **evidence**: museum facts, quoted exactly. The ending answers the
question with that evidence.

1. **Retrieval.** The visitor's topic is embedded with `bge-m3` (in the Ollama container) and
   compared with every object in Postgres/pgvector. The closest ones become the candidates.
2. **The agent** (`agent/agent.py`) writes each step:
   - opening: the case (title, question, client), the first object and its clue
   - clue: how to recognise the lead the visitor picked
   - arrival: a question to look closely, the evidence (fact ids), what it means for the case, 2 leads
   - ending: the answer, built on the evidence, and a question to keep thinking about

   Each run gets the system prompt (role, how to tell the case, rules, the case so far) and a task
   prompt (`agent/prompts.py`). It may call two read-only tools (`agent/tools.py`):
   `search_collection` (search by meaning) and `get_object` (an object's numbered facts).
3. **Evidence** is either an object's catalogue fact (`2009.120#3`) or a sentence of the room text
   of the room it stands in (`room19#2`). The room texts are the richest evidence: they say what
   masks and figures were for.
4. **Checks** (code, not the model):
   - Facts can only be references to numbered facts. The server swaps in the exact text.
   - No dates, sizes or room numbers in the agent's own text, and word limits per part.
   - No clichés ("secret", "ancient", "whisper", exclamation marks).
   - No stated details the data doesn't give (eyes, mouth, carved, calm...): those may only be asked.
   - No colours or materials in clues and leads that the object's name doesn't give.
   - Objects must be real and not yet visited; evidence can't be collected twice.

   A reply that fails goes back to the agent with the errors. If it still fails, or the LLM is
   down, that step is written from templates.
5. **Writing ahead.** While the visitor walks to an object, the server already writes the arrival,
   the clues behind both leads and the ending, so most taps are answered at once.

The question at each object ("What does it show?") is made by code from the data, so its answer is
always right. Answering it unlocks the evidence.

To see exactly what the agent did, run `python3 tools/transcript.py` and open
`agent_transcript.md`, or open `http://localhost:8000/story/trace?session=<id>`.

## Model

Set in `.env` (`LITELLM_MODEL`). The ETH proxy allows **30 requests a minute** per key; the server
stays under it. In the case design (Dec 2026), **gemini-3.7-flash** (used) opened a case in about
16 s and answered other steps in 2-8 s. deepseek-v4-flash wrote cases of similar quality but often
took 60-90 s to open one; gemini-3.5-flash-lite took 3 s but picked dull questions.

## Searching the database

- Command line: `docker compose run --rm search "elephants and parrots"`
- Browser: `http://localhost:8000/search?q=elephants&k=5`
- SQL: `docker exec -it storyagent-rag-db-1 psql -U storyagent -d museum`, then e.g.
  `SELECT inventory, title FROM objects WHERE content ILIKE '%mask%';`

## How the embeddings are made

`rag/ingest.py` turns each object into one English text (title, culture, place, date, maker,
keywords, Himmelheber's journey). `bge-m3` turns it into 1,024 numbers that capture its meaning,
stored in the `embedding` column (pgvector, HNSW index, cosine distance). A search embeds the
query the same way and returns the closest texts.

## Data

The app uses the **Hans Himmelheber archive** at Museum Rietberg: 932 objects from West and
Central Africa (masks, figures, spoons, gold weights, jewellery, textiles…), each with a photo
(Museum Rietberg open data on data.stadt-zuerich.ch, CC BY; photos from africa-art-archive.ch).

The catalogue is in German. `tools/translate_himmelheber.py` translated titles, dates, places,
cultures, makers and credit lines to English once with the LLM, saved in
`rag/data/himmelheber_en.json` (reviewable, and re-used by every ingest). `rag/museum.py` builds the
English facts from those fields, so each fact only restates the catalogue. The app says the
catalogue text is translated.

`rag/ingest.py` also has readers for the Patolu, Drenowatz and Cameroon datasets in `rag/data/`;
change the marked line in `main()` to load them. The Cameroon set comes from Rietberg's colonial
provenance research and is flagged `sensitive_provenance`. The data has no gallery or room locations.

### The exhibition layout

`rag/data/exhibition.json` (made by `tools/build_exhibition.py`) is Museum Rietberg's real
collection floor: the Smaragd, level −1, rooms 1–21, traced from the floor plan in the museum's
room-text booklet (rietberg.ch › Medien › Downloads › Saaltexte, "Saaltexte Sammlung", file dated
2014, so the layout may have changed). Real: room numbers and outlines, doors, the stairs from the
Smaragd entrance hall (where the visitor starts, in Room 1), and each room's theme (China 1–8,
Japan 9–12, Africa 13–21). The Africa room intros summarise the museum's room texts.
Simulated: which object stands in which room and case. Objects are placed by culture and country
into the matching Africa room (e.g. Dan and Guro masks in Room 19, Senufo in Room 20, objects with a
named maker in Room 18, "African artists"). Directions are computed from the doors by
`agent/exhibition.py`; the agent never writes them.

    docker compose exec server python ../tools/build_exhibition.py   # rebuild the layout
