# Story Agent backend

The web app and everything it talks to, running in Docker on your Mac:

```
backend/
  docker-compose.yml   the containers (database, embedding model, story server)
  .env                 LLM key and model (not in git; copy .env.example)
  agent/               the story server and the AI agent
    server.py            HTTP endpoints: which step runs when   ← start reading here
    story.py             the four steps: opening, clue, arrival, ending
    guide.py             the guide: stored texts at an object, the model for the visitor's own questions
    collection.py        the guide's objects, read from the museum database
    adventure.py         planned routes, object puzzles and endings
    adventure_story.py   the reusable Adventure writing prompt and response checks
    adventure_cards.py   prepares factual cards and questions for the selected stops
    lookup.py            find an object by name, or by a photo the visitor takes
    agent.py             the agent loop
    prompts.py           every prompt the agent receives
    tools.py             the tools the agent can call
    checks.py            code checks on the agent's answers
    session.py           one visitor's story, and the steps written ahead
    templates.py         story parts written by code (fallbacks)
    llm.py               connection to the model (Nebius Token Factory), rate limit
  rag/                 the museum database (retrieval)
    museum.py            search by meaning, lookup by inventory number, English facts
    ingest.py            loads the museum data into the database
    search.py            command-line search
    init.sql             database table
    data/highlights.json  hand-written guide text for 20 objects (copied into the database by build_facts.py)
    data/                the downloaded Museum Rietberg datasets
  tools/
    transcript.py        plays one story and writes agent_transcript.md (every prompt and reply)
    bench.py             times a full story per model
    translate_himmelheber.py  translates the catalogue text to English once (LLM)
    fetch_rooms.py       collects objects for the China, Japan and Cameroon rooms (online collection)
    build_exhibition.py  places the objects in the rooms of the floor plan
```

## Run it

With Docker Desktop open, in this folder:

```bash
docker compose up -d
```

The first time only, load the database from the dump in `db/museum.dump`. It holds all 189 objects
with their embeddings, guide text and story profiles, so you don't need to rebuild anything or have a model key:

```bash
docker compose exec -T db pg_restore -U storyagent -d museum --clean --if-exists --no-owner < db/museum.dump
docker compose exec ollama ollama pull bge-m3
```

The second line downloads the embedding model (about 1 GB) that search uses for visitors' questions.
Restart the server afterwards with `docker compose restart server`.

To rebuild the data from the museum's sources instead, run `docker compose run --rm ingest`, then
`tools/build_facts.py` and `tools/build_profiles.py` (see below). After changing the data, update the dump for everyone else:

```bash
docker compose exec -T db pg_dump -U storyagent -d museum -Fc --no-owner --no-privileges > db/museum.dump
```

The containers keep the project name `storyagent-rag`, e.g. `storyagent-rag-db-1`.

### Web app

The story server serves the app at http://localhost:8000 (made for a phone-sized screen; see the main README to open it on a phone).
The visitor picks **Personal Guide** or **Adventure**, a reading level, and optionally an interest.

- **Personal Guide** covers all 189 objects on display and reads them only from the museum database: catalogue data plus guide text (see "Guide text for the objects" below). At an object, its stored texts answer instantly; the visitor's own questions go to the model. Visitors can find any object by name or inventory number, search by photo, or ask free-form questions.
- **Adventure** requires an interest and treats every object on the floor alike: the only criteria are relevance to the interest and to the story. It ranks the whole floor for that interest; recent visits break ties between comparable objects. A planning step then picks the stops among the strongest matches and plans the plot: a companion, a goal from the same world as the objects, and for each stop the obstacle, the exact passage of the object's record the player checks, and what the pair do with it ([adventure.py](agent/adventure.py)). Each riddle is written from that passage and that action, and the card shows the passage, so the answer can be found on screen ([adventure_cards.py](agent/adventure_cards.py)). One [story prompt](agent/adventure_story.py) turns the plan into the opening, scenes and ending at the reading level. A playtest call reads the draft and lists breaks in continuity; the writer can revise linked scenes together, up to two rewrites per visit. If the model cannot produce a usable story, Adventure offers a retry.

The guide needs the museum data and guide text in the database (restore `db/museum.dump`, see above). Texts written by a model are simulated guide content: the app cites them as Museum Rietberg, and `guide_status` marks them synthetic in the database. The floor and object placements are a simulated route. The guide’s stored texts work without a model key. Adventure requires a connected model.

The app uses plain HTML, CSS and JavaScript modules in `web/`, with no build step.

    app.js        state and what each button does
    views.js      the screens, as markup (every server value is escaped by the `html` template tag)
    floorplan.js  the floor plan drawing, as SVG
    api.js        the story server's endpoints, with a timeout
    util.js       escaping and small helpers

Tests for the parts that need no browser (escaping, links, photo addresses, the floor plan route), in `web/`:

```bash
node --test
```

## Legacy story endpoints

The original story API is still available for the transcript and benchmark tools. A **detective case** is one of its modes. The visitor is the detective; an invented client (never a real
person) asks one question, e.g. "Who was allowed to see masks like these?". Every object the visitor
finds gives one or two pieces of **evidence**: museum facts, quoted exactly. The ending answers the
question with that evidence.

1. **Retrieval.** The visitor's topic is embedded with `bge-m3` (in the Ollama container) and
   compared with every object in Postgres/pgvector. The closest ones become the candidates.
   A case leads through the **whole floor** in walking order: China (where the stairs arrive),
   then Japan, then Africa, whose Room 21 leads back to the stairs. `exhibition.tour(count)` gives
   each object its section (3 objects: one per section; 5: China, China, Japan, Japan, Africa), the
   candidates are retrieved per section, and code checks that the first object and every lead are
   in the right section. So the question has to work across cultures.
2. **The agent** (`agent/agent.py`) writes each step:
   - opening: the case (title, question, client), the first object and its clue
   - clue: how to recognise the lead the visitor picked
   - arrival: a guess the visitor makes, the evidence (fact ids) that settles it, what it means for
     the case, 2 leads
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
   - The guess at an object has 3 options, and the fact that answers it can't be one the label
     already shows (where or when it was made), so the visitor learns something they couldn't see.

   A reply that fails goes back to the agent with the errors. If it still fails, or the LLM is
   down, that step is written from templates.
5. **Writing ahead.** While the visitor walks to an object, the server already writes the arrival,
   the clues behind both leads and the ending, so most taps are answered at once.

At each object the visitor guesses first: the client's question about that object, with 3 answers
(the agent writes the right one first; the server shuffles them). Any answer reveals the evidence,
which shows whether the guess was right. Guessing before reading makes the fact stick, and it
keeps each object a step of the case rather than a quiz about the photo.

To see exactly what the agent did, run `python3 tools/transcript.py` and open
`agent_transcript.md`, or open `http://localhost:8000/story/trace?session=<id>`.

## Model

Set in `.env` (`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`; the older `LITELLM_*` names still work).
Any OpenAI-style API works; `.env.example` has the settings for Nebius Token Factory
(Qwen3.8-27B: tools, JSON and photos; hidden reasoning switched off through `LLM_EXTRA_BODY`).
`LLM_REQUESTS_PER_MINUTE` keeps the server under the provider's rate limit.

## Guide text for the objects

The database holds only the 189 objects on the exhibition floor (`rag/data/exhibition.json`).
Each has guide text in its row: three short notes (look, context, detail), tags, other names and
a visual hint (`rag/guide_text.py`). The text is also appended to the row's searchable `content`
and embedded, so the search finds objects by it.

- **Curated:** the 20 objects in `rag/data/highlights.json`, written by hand, are also the
  priority list (`priority` 1-20): the objects the museum wants visitors to see.
- **Synthetic:** the other 169 were written once by a model from the museum record, the
  object's online page, the room text and the photo. This is demo content: plausible, not
  checked fact by fact (`guide_status = 'synthetic'`).

```bash
docker compose exec server python ../tools/build_facts.py --curated   # copy the curated 20 in
docker compose exec server python ../tools/build_facts.py             # write the missing ones
```

**Story profiles** help find objects by a visitor's own interest. The catalogue and guide text
say what an object is and where it comes from, but little about what is on it or what people
did with it. `tools/build_profiles.py` gives the model each object's photo and text and stores
what it shows, what it was used for, the everyday themes it touches (food and drink, sport,
animals…) and a few visible features in `objects.profile`, embedded on its own in
`profile_embedding`. Adventure ranks objects by an interest against these profiles, and the
planner sees them when it chooses stops. They are written by a model and used for search and
planning only, never shown to visitors as museum facts.

```bash
docker compose exec server python ../tools/build_profiles.py           # all objects still missing one
```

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

## Scope

The prototype covers the **Smaragd collection floor** (level −1, rooms 1–21: China, Japan, Africa),
one loop from the entrance stairs and back. The rest of the museum's collection display is not
included: the Villa Wesendonck (rooms 22–41: India, Himalaya, Southeast Asia, Indonesia, Swiss masks,
the Americas, Oceania) and the mezzanine and Schaudepot (rooms 42–47 and about 4,000 objects in open
storage). A full version would add them, with multi-floor directions (the Wesendonck lift and the
passage to the villa) and, above all, the museum's real object locations instead of simulated ones,
and the rights to its online collection photos.

## Data

Every room of the collection floor has objects, at most 10 per room:

| Rooms | Objects | Source |
|---|---|---|
| Africa 13–15, 17–21 | Hans Himmelheber archive: 932 objects from West and Central Africa (masks, figures, spoons, gold weights…) | Museum Rietberg open data on data.stadt-zuerich.ch (CC BY); photos from africa-art-archive.ch |
| China 8 | Chinese ink paintings, Charles A. Drenowatz collection | open data (catalogue) + photo from the online collection |
| Cameroon 16 | objects from Rietberg's provenance research on colonial-era acquisitions | open data (catalogue) + photo from the online collection |
| China 1–7, Japan 9–12 | objects that fit each room's text (Neolithic pottery, Shang bronzes, Han and Tang tomb art, Song ceramics, cloisonné, Buddhist art, painting, woodblock prints, Nō masks) | Museum Rietberg's online collection, rietberg.ch/sammlungen |

The open data only covers Africa, Chinese painting and Indian textiles, so
`tools/fetch_rooms.py` searches the museum's online collection for each other room (e.g. Japan +
masks for the Nō room, the text search "Shang-Dynastie" for the Bronze Age room), reads each
object's page (photo, maker, place, date, type, material, credit line) and translates those fields
to English once with the LLM. It keeps 14 candidates per room in `rag/data/rooms_objects.json`
(reviewable; pages read are cached in `rooms_pages.json`). It waits 3 s between requests, as the
site's robots.txt asks. Photos are linked from rietberg.ch, not copied. For a public app, the rights
to the online collection's photos would need to be cleared with the museum.

    docker compose exec server python ../tools/fetch_rooms.py      # about 10 minutes
    docker compose run --rm ingest
    docker compose exec server python ../tools/build_exhibition.py

The welcome screen's photo of the Smaragd is by Andreas Praefcke, CC BY 3.0, from Wikimedia
Commons ("Zürich Museum Rietberg Haus Smaragd.jpg"); the app credits it under the image.

The catalogue is in German. `tools/translate_himmelheber.py` translated the Himmelheber titles,
dates, places, cultures, makers and credit lines to English once with the LLM, saved in
`rag/data/himmelheber_en.json`. `rag/museum.py` builds the English facts from these fields, so each
fact only restates the catalogue. The app says the catalogue text is translated.

The Cameroon objects are flagged `sensitive_provenance`: one of their facts says the museum is
researching how they were acquired, and the prompt tells the agent never to treat them as
treasure or invent how they reached the museum. The Patolu (Indian textiles) reader in
`rag/ingest.py` is not used: India has no room on this floor.

### The exhibition layout

`rag/data/exhibition.json` (made by `tools/build_exhibition.py`) is Museum Rietberg's real
collection floor: the Smaragd, level −1, rooms 1–21, traced from the floor plan in the museum's
room-text booklet (rietberg.ch › Medien › Downloads › Saaltexte, "Saaltexte Sammlung", file dated
2014, so the layout may have changed). Real: room numbers and outlines, doors, the stairs from the
Smaragd entrance hall (where the visitor starts, in Room 1), and each room's theme (China 1–8,
Japan 9–12, Africa 13–21). Every room's intro summarises the museum's room text, in English.
Simulated: which object stands in which room, so the app only points to the room (the clue and a
close-up photo help pick the object out there). Himmelheber objects are placed by culture
and country into the matching Africa room (e.g. Dan and Guro masks in Room 19, Senufo in Room 20,
objects with a named maker in Room 18, "African artists"); the other rooms get the objects
`fetch_rooms.py` found for their room text. At most 10 objects per room. Directions are computed from the doors by
`agent/exhibition.py`; the agent never writes them.

    docker compose exec server python ../tools/build_exhibition.py   # rebuild the layout
