"""The read-only tools the agent can call, and the code that runs them.

`TOOLS` is sent to the model with each request. The model never runs anything
itself: it asks for a tool by name, `run_tool` does the work, and the result is
sent back to the model as a "tool" message.
"""

import exhibition
import collection
import museum
import wikipedia

TOOLS = [
    {"type": "function", "function": {
        "name": "search_collection",
        "description": "Search the objects on display in the exhibition (China, Japan, West and "
                       "Central Africa, Cameroon) by meaning. Returns short summaries with inventory numbers.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string"}, "k": {"type": "integer", "minimum": 1, "maximum": 8}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "get_object",
        "description": "Read one object's numbered facts by inventory number. "
                       "Only these fact ids may be used as facts in the story.",
        "parameters": {"type": "object", "properties": {"inventory": {"type": "string"}},
                       "required": ["inventory"]}}},
]


# The guide also finds objects near the visitor.
GUIDE_TOOLS = TOOLS + [
    {"type": "function", "function": {
        "name": "find_nearby",
        "description": "Objects on display the visitor hasn't seen, matching a topic, closest to the "
                       "visitor first. Use it to suggest where to go next.",
        "parameters": {"type": "object", "properties": {
            "topic": {"type": "string"}, "k": {"type": "integer", "minimum": 1, "maximum": 8}},
            "required": ["topic"]}}},
    {"type": "function", "function": {
        "name": "background_search",
        "description": "Search English Wikipedia for background the museum's records don't give "
                       "(a dynasty, a religion, a technique, a people's history). Returns passages "
                       "with a source id to cite in a background segment.",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}},
                       "required": ["query"]}}},
]


def summary(o):
    """What the agent sees of an object before reading its facts."""
    out = {k: o[k] for k in ("inventory", "name", "kind", "shows", "culture", "place", "date") if o.get(k)}
    room = exhibition.room_of(o["id"])
    if room:
        out["room"] = f"Room {room} ({exhibition.ROOMS[room]['name']})"
    return out


def run_tool(session, name, args):
    if name == "search_collection":
        query, k = str(args.get("query", "")), max(1, min(int(args.get("k") or 5), 8))
        found = (collection.find(query, k) if session.mode == "guide"
                 else museum.story_objects(query, k, only=exhibition.objects()))
        session.add(found)
        return [summary(o) | {"visited": o["id"] in session.visited} for o in found]
    if name == "get_object":
        # Exact lookup by inventory number, returning the numbered facts.
        inv = str(args.get("inventory", ""))
        if session.mode == "guide" and collection.known(inv):
            session.add([collection.get(inv)])
        elif session.mode != "guide" and inv not in session.pool:
            session.add(museum.get_objects([inv]))
        if inv not in session.pool:
            return {"error": f"No object with inventory {inv}"}
        session.read.add(inv)
        room = exhibition.room_of(inv)
        out = summary(session.pool[inv]) | {"facts": session.facts(inv)}
        if session.mode == "guide" and room:
            out["room_text"] = session.room_facts(room)
        return out
    if name == "find_nearby":
        return nearby(session, str(args.get("topic", "")), int(args.get("k") or 5))
    if name == "background_search":
        session.searches = getattr(session, "searches", 0) + 1
        if session.searches > MAX_SEARCHES:
            return {"error": "No more searches for this answer: use what you found, or say the records don't say."}
        page = wikipedia.search(str(args.get("query", "")))
        if "error" in page:
            return page
        source = next((k for k, v in session.background.items() if v["title"] == page["title"]),
                      f"wiki:{len(session.background) + 1}")
        session.background[source] = page
        return {"source": source, "title": page["title"], "passages": page["passages"]}
    return {"error": f"Unknown tool {name}"}


MAX_SEARCHES = 2     # Wikipedia searches per answer


def offered(session, tools):
    """The tools the agent may still use: Wikipedia goes once its searches are used up."""
    if getattr(session, "searches", 0) < MAX_SEARCHES:
        return tools
    return [t for t in tools if t["function"]["name"] != "background_search"] or None
ROOM_COST = 1.0      # fit lost per room of walking, when suggesting the next stop (a word match is worth 4-6)


def nearby(session, topic, k=5):
    """Unseen objects on display that match a topic, closest to the visitor first."""
    here = session.here()
    if session.mode == "guide":
        # Best fit first, a little less for each room away; among equals the must-see objects.
        unseen = [o for i, o in collection.objects().items() if i not in session.visited]
        unseen.sort(key=lambda o: (-(collection.fit(o, topic) - ROOM_COST * exhibition.distance(here, exhibition.room_of(o["id"]))),
                                   collection.rank(o)))
        found = unseen[:k]
        session.add(found)
        return [summary(o) | {"where": exhibition.where_label(here, o["id"])} for o in found]
    found = museum.story_objects(topic, k + len(session.visited) + 4, only=exhibition.objects())
    session.add(found)
    fresh = [o for o in found if o["id"] not in session.visited and o["id"] != session.at][:k]
    fresh.sort(key=lambda o: exhibition.distance(here, exhibition.room_of(o["id"])))
    return [summary(o) | {"where": exhibition.where_label(here, o["id"])} for o in fresh]
