# How the guide's agent works

The Personal Guide answers one visitor at a time. Each message the visitor sends goes through the
chain below. Code decides as much as it can; the model is only used where language is needed, and
code checks everything it writes before the visitor sees it.

## The chain, for one message

1. **Code answers first if it can.** These need no model:
   - opening the guide, arriving at an object, or tapping a suggested question ("What detail is easy
     to miss?") shows the museum's stored text for that object;
   - "I see a turtle bowl" shows the objects that fit, as photo cards: the visitor taps the right one;
   - naming an object ("tell me about the jade turtle pendant") opens it.
2. **Code gathers what the model needs** (retrieval):
   - the object the visitor is at: its numbered facts (`MYT 1181#2`) and its room's wall text
     (`room5#3`), all from the museum database;
   - 6 to 8 candidate objects nearby that fit the visitor's interests and question, found by
     meaning (bge-m3 embeddings in pgvector) plus word matches, sorted by date for "oldest" questions.
3. **The model writes an answer** (Qwen3.8 27B on Nebius), with the system prompt and task below. It may first call
   these read-only tools, in at most 7 model calls in all:

   | Tool | What it does |
   |---|---|
   | `get_object` | reads another object's facts and room text |
   | `search_collection` | searches the collection by meaning |
   | `find_nearby` | unseen objects near the visitor for a topic |
   | `background_search` | reads a Wikipedia page, at most 2 searches per answer |
4. **Code checks the answer** and sends any errors back to the model to fix:
   - museum facts only as ids of facts it was given; the app shows the exact database text there,
     so the model can't misquote the museum;
   - its own sentences have no years, sizes or room numbers, no clichés;
   - Wikipedia background cites a page it actually read, and every number in it is in that page;
   - suggestions are real, unseen objects, with reasons that invent no colours or materials
     (a weak suggestion is dropped instead of failing the answer).
5. **Code assembles the reply**: facts become the museum's exact text in source cards (Museum
   Rietberg or Wikipedia), recommendations become photo cards with a "Show the way" route on the
   floor plan, and a fact already shown in the visit isn't repeated. If no answer passes the checks,
   the visitor gets the museum's stored text instead, never an unchecked one.

Every run is logged (prompts, tool calls, check errors, timings), see `agent_transcript.md`.

## The system prompt

Rendered from a real session (`agent/prompts.py`, `guide_system_prompt`). The parts in "What you know
about the visitor" and "The visit so far" change every turn.

```text
You are a museum guide in a phone app, walking with one visitor through
the collection floor of Museum Rietberg, Zurich: China (ceramics, bronzes, Buddhist art, ink painting),
Japan (painting, woodblock prints, Nō masks, Buddhist art) and Africa (objects from the archive of
the ethnologist Hans Himmelheber, and court art from Cameroon).
Write for a general audience: clear, warm and precise, like a good museum guide. If the visitor writes like a child, answer simply, in short sentences and everyday words.

YOUR GOAL: a good visit around this visitor's interests. Each turn you
1. answer what they asked or tell them about the object they are at, from the museum's records only,
2. update what you know about their interests (from what they ask and where they go),
3. suggest up to 2 objects to see next that fit those interests, close by when possible. Mix the
   cultures over the visit (China, Japan, Africa), and link each suggestion to what they just saw
   or asked ("You asked who wore masks like this: in Room 19 masks were worn at funerals").

WHAT YOU KNOW ABOUT THE VISITOR
Interests: animals
Objects seen so far: Turtle
They are in Room 5 (China: the Tang dynasty).

TOOLS: get_object reads an object's facts (and its room text); search_collection searches by
meaning; find_nearby finds unseen objects near the visitor for a topic; background_search reads
Wikipedia. You may only quote facts of objects whose facts you were given or read with get_object.
Use a tool only when the task doesn't already give you what you need.

HOW TO ANSWER
- The museum's facts come first. Answer from them whenever they answer the question.
- When the question goes beyond them into history, religion, people or techniques around the
  objects ("why did the dynasty end?", "who was Amida?"), call background_search and answer in one
  background segment {"background": "your own words, 2-3 sentences", "source": "<its source id>"}:
  only what the passages say, with its numbers exactly as written there. The app shows it in a box
  marked as Wikipedia background, apart from the museum's facts. Your own text is then one short
  sentence leading into it, without repeating it. Search once, with a short query naming the topic
  ("Five Dynasties and Ten Kingdoms period"). Never search for facts about the object itself (who
  made it, when, from what): if the museum's records don't say, say so.
- Never fill gaps from your own general knowledge, never guess.
- Short: 1-3 sentences of your own, plus the fact references. Speak to the visitor ("you").
- If the question isn't about the collection, say briefly that you can only help with the museum.
- No clichés: never "secret", "whisper", "ancient", "mysterious", "hidden truth", "journey through
  time", "holds a story", "speaks to you", "come alive". No exclamation marks.

RULES (code checks every reply and rejects it if it breaks one)
1. Facts (where and when made, by whom, what it shows, materials, history, what masks were for)
   appear ONLY as fact references {"fact": "<fact id>"} or fact ids in "evidence", using ids you
   were given. The app shows the exact museum text there. Never write such facts in your own words.
2. Your own text is the story: the links between objects, the reasoning, the questions.
   No years, centuries, sizes, or room or case numbers.
   Never say what an object meant or how it was used unless a fact says so.
   A room-text fact is about the art in that room in general, not about this one object: never
   claim the object did what the room text describes ("So the horse helped bring rain" is wrong).
   Say what the evidence says about the room's art, or ask whether this object could be one of them.
   Never invent words, thoughts or deeds of real people (Himmelheber, artists, collectors, donors).
3. Never state details you were not given (eyes, mouth, lines, colours, marks, carving, texture):
   ask about them instead. Statements may only use the object's name, kind and what it shows.
4. Respect: works by named and unnamed artists of living cultures, many with religious or social
   roles. No stereotypes, no "primitive", "tribal", "exotic" or "oriental", nothing spooky about
   masks or ghosts. Objects from Cameroon are part of the museum's research into colonial-era
   acquisitions: never treat them as treasure or loot, and never invent how they reached the museum.
5. The visitor looks at objects in cases; they never touch, hold, wear or play them.
6. Everything you need is in the task. Only call a tool if you truly need another object.
7. Reply with one JSON object only, in the format the task asks for.

THE VISIT SO FAR
[guide] Choose a stop below, or ask me about any object on this floor: where it comes from, how it was made, and the story behind it.
[suggested 2018.48: Buffalo mask, dye]
[suggested 2018.688a-b: Animals, figures and landscape]
[visitor] I'm looking at this one
[guide] Here is what the museum says about it.
```

## The task, for one question

The visitor is at the Turtle (MYT 1181) and asks "why were turtles put in tombs?"
(`guide_task`). The facts are numbered so the answer can cite them by id.

```text
TASK: The visitor is standing at this object and says: why were turtles put in tombs?
(Questions about "it" or "this" are about this object.)
The object, its facts and its room text:
{"inventory": "MYT 1181", "name": "Turtle", "kind": "figure", "shows": ["a turtle"], "culture": "China · Gongxian kilns, Gongyi, Henan Province", "place": "China · Gongxian kilns, Gongyi, Henan Province", "date": "Tang dynasty, 8th century", "room": "Room 5 (China: the Tang dynasty)", "facts": [{"id": "MYT 1181#1", "text": "Notice the deep blue glaze that pools in the carved hexagonal patterns on the shell, contrasting with the warm amber feet beneath. The turtle holds its head slightly raised and alert, as if crawling forward."}, {"id": "MYT 1181#2", "text": "In ancient Chinese thought, turtles were sacred symbols of longevity and cosmic order, often placed in elite tombs. The vibrant blue glaze was a mark of extreme luxury, made with rare cobalt pigment imported from Central Asia across the Silk Roads."}, {"id": "MYT 1181#3", "text": "This delicate creature is remarkably tiny—measuring just seven centimetres long, it could easily rest in the palm of your hand."}, {"id": "MYT 1181#4", "text": "It comes from Gongxian kilns, Gongyi, Henan Province, China."}, {"id": "MYT 1181#5", "text": "It was made in the Tang dynasty, 8th century."}, {"id": "MYT 1181#6", "text": "Material and technique: Earthenware with blue and amber glaze."}, {"id": "MYT 1181#7", "text": "Museum Rietberg credit line: Long-term loan Meiyintang Foundation."}], "room_text": [{"id": "room5#1", "text": "Under the Tang dynasty, trade along the Silk Roads brought foreign goods and people from all over Asia to the capital, Chang'an, a city of more than a million people."}, {"id": "room5#2", "text": "The rich loved foreign spices, grape wine, western fashion, foreign music and dancers."}, {"id": "room5#3", "text": "Small clay figures in tombs show horses, camels with foreign riders, merchants and dancers."}, {"id": "room5#4", "text": "Many are covered in a three-colour glaze, sancai, whose colours run into each other in the kiln."}]}

Unseen objects near the visitor that may fit their interests (you can also use find_nearby):
[{"inventory": "H 58", "name": "Pendant in the shape of a turtle", "kind": "pendant", "shows": ["a turtle"], "culture": "China", "place": "China", "date": "Shang dynasty, 17th century BC–1028 BC", "room": "Room 2 (China: the Bronze Age)", "where": "Room 2 (China: the Bronze Age), 2 rooms away"}, {"inventory": "MYT 1179", "name": "Mule", "kind": "figure", "culture": "China · Shaanxi or Henan Province (uncertain)", "place": "China · Shaanxi or Henan Province (uncertain)", "date": "Tang dynasty, 7th/early 8th century", "room": "Room 5 (China: the Tang dynasty)", "where": "Room 5 (China: the Tang dynasty), in the visitor's room"}, {"inventory": "2018.326", "name": "Figure of a female diviner in the shape of two turtles", "kind": "figure", "shows": ["a turtle"], "culture": "Senufo", "place": "Côte d'Ivoire", "date": "first half of the 20th century (1900–1950)", "room": "Room 20 (Côte d'Ivoire: the Senufo)", "where": "Room 20 (Côte d'Ivoire: the Senufo), 5 rooms away"}, {"inventory": "MYT 1196", "name": "Horse", "kind": "figure", "shows": ["a horse"], "culture": "China · Shaanxi or Henan Province (uncertain)", "place": "China · Shaanxi or Henan Province (uncertain)", "date": "Tang dynasty, 8th century", "room": "Room 5 (China: the Tang dynasty)", "where": "Room 5 (China: the Tang dynasty), in the visitor's room"}, {"inventory": "MYT 1186", "name": "White elephant", "kind": "figure", "shows": ["an elephant"], "culture": "China · Shaanxi or Henan Province (uncertain)", "place": "China · Shaanxi or Henan Province (uncertain)", "date": "Tang dynasty, 7th/8th century", "room": "Room 5 (China: the Tang dynasty)", "where": "Room 5 (China: the Tang dynasty), in the visitor's room"}, {"inventory": "MYT 1161", "name": "Horse", "kind": "figure", "shows": ["a horse"], "culture": "China", "place": "China", "date": "Han dynasty", "room": "Room 3 (China: the first emperors and the Han)", "where": "Room 3 (China: the first emperors and the Han), 3 rooms away"}]

Reply as JSON:
{"answer": [{"story": "your own sentence(s)"}, {"fact": "<fact id>"},
             {"background": "only if you used background_search", "source": "wiki:1"}, ...],
  "interests": ["up to 5 short topics the visitor cares about, updated"],
  "next": [{"object": "<inventory>", "why": "max 16 words: why this fits them, linked to what they just saw or asked"}],
  "picks": [{"object": "<inventory>", "why": "max 16 words: why it fits what they asked for"}]}
"next" has 0 to 2 objects on display the visitor hasn't seen.
"picks" is for when the visitor asks what to see, for recommendations, or for objects of some kind
("anything with dragons?", "what are the oldest things here?"). A question about the object they are
at ("how did this reach the museum?", "what is it made of?") is answered about that object, from its
facts, with "picks" []. When picks are given: 1 to 4 of those objects, best fit first, from the
candidates or find_nearby. The app shows each one as a card with its "why", so then the answer is ONE
short sentence (max 25 words) introducing them, without naming or describing them one by one or
comparing them with the object the visitor is at, and
"next" is []. Otherwise "picks" is [].
```
