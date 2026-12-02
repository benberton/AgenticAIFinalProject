"""The read-only tools the agent can call, and the code that runs them.

`TOOLS` is sent to the model with each request. The model never runs anything
itself: it asks for a tool by name, `run_tool` does the work, and the result is
sent back to the model as a "tool" message.
"""

import exhibition
import museum

TOOLS = [
    {"type": "function", "function": {
        "name": "search_collection",
        "description": "Search the objects on display in the exhibition (West and Central Africa, "
                       "Hans Himmelheber archive) by meaning. Returns short summaries with inventory numbers.",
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


def summary(o):
    """What the agent sees of an object before reading its facts."""
    out = {k: o[k] for k in ("inventory", "name", "kind", "shows", "culture", "place") if o.get(k)}
    room = exhibition.room_of(o["id"])
    if room:
        out["room"] = f"Room {room} ({exhibition.ROOMS[room]['name']})"
    return out


def run_tool(session, name, args):
    if name == "search_collection":
        # Search by meaning in the vector database (RAG).
        found = museum.story_objects(str(args.get("query", "")), int(args.get("k") or 5), only=exhibition.objects())
        session.add(found)
        return [summary(o) | {"visited": o["id"] in session.visited} for o in found]
    if name == "get_object":
        # Exact lookup by inventory number, returning the numbered facts.
        inv = str(args.get("inventory", ""))
        if inv not in session.pool:
            session.add(museum.get_objects([inv]))
        if inv not in session.pool:
            return {"error": f"No object with inventory {inv}"}
        return summary(session.pool[inv]) | {"facts": session.facts(inv)}
    return {"error": f"Unknown tool {name}"}
