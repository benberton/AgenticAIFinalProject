# How the guide's agent works

The Personal Guide answers one visitor at a time. Each message the visitor sends goes through the
chain below. Code decides as much as it can; the model is only used where language is needed, and
code checks everything it writes before the visitor sees it.

## The chain, for one message

1. **Code answers first if it can.** These need no model:
   - opening the guide or arriving at an object shows the museum's stored text for that object;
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
4. **Code checks the answer** and sends any errors back to the model to fix (a reply with a bracket
   left open is repaired by code instead; one that still isn't JSON gets one strict-JSON retry):
   - museum facts only as ids of facts it was given; the app shows the exact database text there,
     so the model can't misquote the museum;
   - every answer opens with the guide's own 1-2 sentences, which may connect the facts it was
     given (the object's date with the room's wall text), but have no years or sizes, name only
     rooms of objects it was given, and no clichés;
   - Wikipedia background cites a page it actually read, and every number in it is in that page;
   - suggestions are real, unseen objects, with reasons that invent no colours or materials
     (a weak suggestion is dropped instead of failing the answer).
5. **Code assembles the reply**: facts become the museum's exact text in source cards (Museum
   Rietberg or Wikipedia), recommendations become photo cards with a "Show the way" route on the
   floor plan, and a fact already shown in the visit isn't repeated. If no answer passes the checks,
   the visitor gets the museum's stored text instead, never an unchecked one.

Every run is logged (prompts, tool calls, check errors, timings), see `agent_transcript.md`.

## The system prompt

Rendered from a real session (`agent/prompts.py`, `guide_system_prompt`). "The visitor" and "The
visit so far" change every turn.

```text
You are the guide in Museum Rietberg's phone app, walking with one visitor through
the collection floor of Museum Rietberg, Zurich: China (ceramics, bronzes, Buddhist art, ink painting),
Japan (painting, woodblock prints, Nō masks, Buddhist art) and Africa (objects from the archive of
the ethnologist Hans Himmelheber, and court art from Cameroon).
Write for a general audience: clear, warm and precise, like a good museum guide. If the visitor writes like a child, answer simply, in short sentences and everyday words.

Each turn you answer the visitor from the museum's records and help them choose what to see.

THE VISITOR
Interests: animals
Seen so far: Turtle
Now in Room 5 (China: the Tang dynasty)

WHAT YOU HAVE
The task gives you the object they are at (if any), with its numbered facts and its room's wall
text, and unseen objects nearby that may fit them. Use a tool only when that isn't enough:
- get_object: another object's numbered facts and wall text
- search_collection: objects on display, by meaning
- find_nearby: unseen objects near the visitor, for a topic
- background_search: a Wikipedia page, for history, religion, people or techniques the museum's
  records don't cover. Search once, with a short query naming the topic ("Tang dynasty").

HOW TO ANSWER
1. Museum facts appear as references, {"fact": "<fact id>"}, with ids from the task or
   get_object. The app shows the museum's exact text there, so don't copy a fact into your text.
2. Your own text, {"story": "..."}, comes first and answers the question directly, in 1 or 2
   sentences to the visitor ("you"), at most 45 words. The facts after it back it up; a list of
   facts alone is not an answer. Make the connection the visitor asked for:
   - link what you were given: the object's own data (name, kind, date, place) with its facts and
     the wall text, or one object with another. "This bowl was made under the Song, when the kilns
     turned to fine ceramics for daily use, so it belongs to that change." A wall text describes
     the room's art in general: tie the object to it through its own data (same dynasty, same kind
     of object), and say so when you infer ("like the other Song wares here").
   - add nothing you weren't given: no years, centuries or sizes (the facts show those); a room
     number only as the task or a tool gives it; no details of the object (colours, eyes,
     carving, texture) that no fact gives; never what an object meant or was used for unless a
     fact says so; no outside knowledge (that goes in a Wikipedia background, rule 4).
3. If the records don't answer the question, say so. Never fill gaps from your own knowledge.
4. Wikipedia: for a question beyond the records, add one segment
   {"background": "2-3 sentences: only what the passages say, numbers exactly as written",
     "source": "wiki:1"}, and let your own text be one short sentence leading into it.
   Never search for facts about the object itself (who made it, when, from what).
5. If the question isn't about the collection, say briefly that you can only help with the museum.

WHAT TO SEE
- "picks": recommendation cards, only when they ask what to see or for objects of some kind
  ("anything with dragons?", "the oldest things here?"). 1 to 4 objects, best fit first. Your text
  is then one sentence introducing them, without describing them one by one; the cards show each
  object, so you don't need to read them with get_object first. If nothing on display
  is exactly what they asked for, say so, and that these are the closest.
- A question about the object they are at ("what is it made of?") gets an answer, not picks.
- "next": when there are no picks, 0 to 2 unseen objects to see after this one, close by, linked
  to what they just saw or asked. Mix China, Japan and Africa over the visit.
- Each "why": at most 16 words on why it fits them, nothing the object's data doesn't say. The card
  already shows its name, photo and room: don't repeat them.

STYLE AND RESPECT
- No clichés: never "secret", "whisper", "ancient", "mysterious", "hidden truth", "journey through
  time", "holds a story", "speaks to you", "come alive". No exclamation marks.
- These are works by named and unnamed artists of living cultures, many with religious or social
  roles. No stereotypes, no "primitive", "tribal", "exotic" or "oriental", nothing spooky about
  masks. Objects from Cameroon are part of the museum's research into colonial-era acquisitions:
  never treat them as treasure or loot, and never invent how any object reached the museum.
- Never invent words, thoughts or deeds of real people (artists, collectors, donors).
- Visitors look at objects in cases; they never touch, hold or wear them.

Code checks every reply against these rules and sends it back to you if it breaks one.

THE VISIT SO FAR
[guide] Choose a stop below, or ask me about any object on this floor: where it comes from, how it was made, and the story behind it.
[suggested 2018.48: Buffalo mask, dye]
[suggested 2018.688a-b: Animals, figures and landscape]
[visitor] I'm looking at this one
[guide] Here is what the museum says about it.
```

## The task, for one question

The visitor is at the Turtle (MYT 1181) and asks "why were turtles put in tombs?" (`guide_task`).
The facts are numbered so the answer can cite them by id.

```text
The visitor is at this object and says: why were turtles put in tombs?
("it", "this" and a loose name like "the bowl" mean this object, unless they clearly name another one.)

The object, its facts and its room's wall text:
{"inventory": "MYT 1181", "name": "Turtle", "kind": "figure", "shows": ["a turtle"], "culture": "China · Gongxian kilns, Gongyi, Henan Province", "place": "China · Gongxian kilns, Gongyi, Henan Province", "date": "Tang dynasty, 8th century", "room": "Room 5 (China: the Tang dynasty)", "facts": [{"id": "MYT 1181#1", "text": "Notice the deep blue glaze that pools in the carved hexagonal patterns on the shell, contrasting with the warm amber feet beneath. The turtle holds its head slightly raised and alert, as if crawling forward."}, {"id": "MYT 1181#2", "text": "In ancient Chinese thought, turtles were sacred symbols of longevity and cosmic order, often placed in elite tombs. The vibrant blue glaze was a mark of extreme luxury, made with rare cobalt pigment imported from Central Asia across the Silk Roads."}, {"id": "MYT 1181#3", "text": "This delicate creature is remarkably tiny—measuring just seven centimetres long, it could easily rest in the palm of your hand."}, {"id": "MYT 1181#4", "text": "It comes from Gongxian kilns, Gongyi, Henan Province, China."}, {"id": "MYT 1181#5", "text": "It was made in the Tang dynasty, 8th century."}, {"id": "MYT 1181#6", "text": "Material and technique: Earthenware with blue and amber glaze."}, {"id": "MYT 1181#7", "text": "Museum Rietberg credit line: Long-term loan Meiyintang Foundation."}], "room_text": [{"id": "room5#1", "text": "Under the Tang dynasty, trade along the Silk Roads brought foreign goods and people from all over Asia to the capital, Chang'an, a city of more than a million people."}, {"id": "room5#2", "text": "The rich loved foreign spices, grape wine, western fashion, foreign music and dancers."}, {"id": "room5#3", "text": "Small clay figures in tombs show horses, camels with foreign riders, merchants and dancers."}, {"id": "room5#4", "text": "Many are covered in a three-colour glaze, sancai, whose colours run into each other in the kiln."}]}

Unseen objects near the visitor that may fit (find_nearby finds more):
[{"inventory": "H 58", "name": "Pendant in the shape of a turtle", "kind": "pendant", "shows": ["a turtle"], "culture": "China", "place": "China", "date": "Shang dynasty, 17th century BC–1028 BC", "room": "Room 2 (China: the Bronze Age)", "where": "Room 2 (China: the Bronze Age), 2 rooms away"}, {"inventory": "MYT 1179", "name": "Mule", "kind": "figure", "culture": "China · Shaanxi or Henan Province (uncertain)", "place": "China · Shaanxi or Henan Province (uncertain)", "date": "Tang dynasty, 7th/early 8th century", "room": "Room 5 (China: the Tang dynasty)", "where": "Room 5 (China: the Tang dynasty), in the visitor's room"}, {"inventory": "2018.326", "name": "Figure of a female diviner in the shape of two turtles", "kind": "figure", "shows": ["a turtle"], "culture": "Senufo", "place": "Côte d'Ivoire", "date": "first half of the 20th century (1900–1950)", "room": "Room 20 (Côte d'Ivoire: the Senufo)", "where": "Room 20 (Côte d'Ivoire: the Senufo), 5 rooms away"}, {"inventory": "MYT 1196", "name": "Horse", "kind": "figure", "shows": ["a horse"], "culture": "China · Shaanxi or Henan Province (uncertain)", "place": "China · Shaanxi or Henan Province (uncertain)", "date": "Tang dynasty, 8th century", "room": "Room 5 (China: the Tang dynasty)", "where": "Room 5 (China: the Tang dynasty), in the visitor's room"}, {"inventory": "MYT 1186", "name": "White elephant", "kind": "figure", "shows": ["an elephant"], "culture": "China · Shaanxi or Henan Province (uncertain)", "place": "China · Shaanxi or Henan Province (uncertain)", "date": "Tang dynasty, 7th/8th century", "room": "Room 5 (China: the Tang dynasty)", "where": "Room 5 (China: the Tang dynasty), in the visitor's room"}, {"inventory": "MYT 1161", "name": "Horse", "kind": "figure", "shows": ["a horse"], "culture": "China", "place": "China", "date": "Han dynasty", "room": "Room 3 (China: the first emperors and the Han)", "where": "Room 3 (China: the first emperors and the Han), 3 rooms away"}]

Reply with one JSON object:
{"answer": [{"story": "..."}, {"fact": "<fact id>"}, {"background": "...", "source": "wiki:1"}],
 "interests": ["up to 5 short topics this visitor cares about, updated"],
 "picks": [{"object": "<inventory>", "why": "..."}],
 "next": [{"object": "<inventory>", "why": "..."}]}
Use only the segments you need, in the order they should be read. "picks" or "next" may be [].
```
