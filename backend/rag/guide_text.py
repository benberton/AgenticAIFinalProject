"""The guide text stored with each object on the exhibition floor.

Columns (added to `objects` by ensure_columns, and in init.sql for a new database):

    facts         {"look": {...}, "context": {...}, "detail": {...}}, each {"text", "source"?, "url"?}
    tags          interest words, e.g. {animals, clay, masks}
    aliases       other names a visitor might search for
    visual_hint   what makes the object recognisable across the room (for clues)
    guide_status  curated (written by a person) | synthetic (written by a model, not checked)
    priority      the museum's must-see objects: 1 first; NULL for the rest

The guide text is appended to `content` after MARKER, so search (embeddings and full text)
finds it. ingest.py keeps it when it reloads the catalogue.
"""

MARKER = "\n--- Guide ---\n"
LABELS = {"look": "Look closely", "context": "Why it matters", "detail": "A closer look"}
COLUMNS = "facts, tags, aliases, visual_hint, guide_status, priority"


def ensure_columns(conn):
    conn.execute("""
        ALTER TABLE objects
            ADD COLUMN IF NOT EXISTS facts        jsonb,
            ADD COLUMN IF NOT EXISTS tags         text[],
            ADD COLUMN IF NOT EXISTS aliases      text[],
            ADD COLUMN IF NOT EXISTS visual_hint  text,
            ADD COLUMN IF NOT EXISTS guide_status text,
            ADD COLUMN IF NOT EXISTS priority     int""")
    conn.commit()


def base(content):
    """The catalogue part of `content`, without the guide text."""
    return (content or "").split(MARKER)[0]


def section(facts, tags=None, aliases=None, visual_hint=None):
    lines = [f"{LABELS[k]}: {facts[k]['text']}" for k in LABELS if (facts or {}).get(k, {}).get("text")]
    if visual_hint:
        lines.append(f"Recognise it by: {visual_hint}")
    if aliases:
        lines.append("Also called: " + ", ".join(aliases))
    if tags:
        lines.append("Topics: " + ", ".join(tags))
    return MARKER + "\n".join(lines) if lines else ""


def combine(content, facts, tags=None, aliases=None, visual_hint=None):
    return base(content) + section(facts, tags, aliases, visual_hint)
