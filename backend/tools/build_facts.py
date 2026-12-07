"""Give every object on the exhibition floor guide text in the database, for the guide and search.

    docker compose exec server python ../tools/build_facts.py --curated     the 20 written by hand
    docker compose exec server python ../tools/build_facts.py               all others still missing
    docker compose exec server python ../tools/build_facts.py --limit 10    a sample spread over the floor
    docker compose exec server python ../tools/build_facts.py --ids "RCH 129" --force

--curated   copies rag/data/highlights.json (written by a person) into the database as
            guide_status 'curated', and makes those objects the priority list, in file order.
default     synthetic guide text: the model gets the museum record, the object's online page,
            the room text and the photo, and writes three short guide notes (look, context,
            detail), tags, aliases and a visual hint. This is demo content: plausible and based
            on the record, but not checked fact by fact (guide_status 'synthetic').

Each object's searchable `content` gets the guide text appended and is embedded again
(bge-m3 through Ollama), so the RAG search finds it. See rag/guide_text.py.
Uses the BUILD_LLM_* settings in .env (the ETH Student Project House proxy), falling back to
the app's LLM_* settings.
"""

import argparse
import base64
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "rag", "data")


def use_build_model():
    """Point llm.py at the BUILD_LLM_* settings before it is imported."""
    settings = {}
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            m = re.match(r"\s*(BUILD_LLM_[A-Z_]+)\s*=\s*(.*)", line)
            if m:
                settings[m.group(1)] = m.group(2).strip()
    settings |= {k: v for k, v in os.environ.items() if k.startswith("BUILD_LLM_")}
    if settings.get("BUILD_LLM_API_KEY"):
        for name in ("API_KEY", "BASE_URL", "MODEL"):
            os.environ[f"LLM_{name}"] = settings.get(f"BUILD_LLM_{name}", "")
        os.environ["LLM_EXTRA_BODY"] = settings.get("BUILD_LLM_EXTRA_BODY", "{}")
        os.environ["LLM_REQUESTS_PER_MINUTE"] = settings.get("BUILD_LLM_REQUESTS_PER_MINUTE", "28")


use_build_model()
sys.path[:0] = [os.path.join(ROOT, "agent"), os.path.join(ROOT, "rag")]
import psycopg  # noqa: E402

import guide_text  # noqa: E402
import ingest  # noqa: E402  (embed, ensure_model)
import llm  # noqa: E402

DB_URL = os.environ.get("DATABASE_URL", "postgresql://storyagent:storyagent@localhost:5433/museum")
AGENT = "museum-guide-student-project/0.1 (educational prototype)"


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def page_text(url):
    """The readable text of the object's online catalogue page."""
    try:
        raw = fetch(url).decode("utf-8", "ignore")
    except Exception:
        return ""
    raw = re.sub(r"(?s)<(script|style|nav|footer).*?</\1>", " ", raw)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", raw))
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    text = "\n".join(l for l in lines if l not in {"Zur Merkliste hinzufügen", "Ist auf der Merkliste"})
    for end in ("Nach Inventar-Nr. Suchen", "Kunst der Welt in Zürich"):
        text = text.split(end)[0]
    return re.sub(r"\n(?=[,?])|(?<=,)\n", " ", text)[:3000]


def photo(url):
    try:
        data = fetch(url)
    except Exception:
        return None
    kind = "png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "jpeg"
    return f"data:image/{kind};base64,{base64.b64encode(data).decode()}" if len(data) < 4_000_000 else None


def ask(prompt, image=None):
    content = [{"type": "text", "text": prompt}]
    if image:
        content.append({"type": "image_url", "image_url": {"url": image}})
    for attempt in range(5):                 # the proxy also limits tokens a minute: back off
        try:
            message = llm.chat([{"role": "user", "content": content}], json_mode=True)
            return llm.parse_json(message.get("content")) or {}
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 4:
                raise
            time.sleep(20 * (attempt + 1))


WRITE_TASK = """You write guide notes for a museum guide app. Visitors read them on their phone while
standing in front of the object. This is demo content for a student prototype: make it vivid,
plausible and specific, based on the material below. Where the record is thin, you may add
general background about the culture, period or object type.

The object: {name}
Museum record:
{record}

Online catalogue page:
{page}

Room it is shown in: {room}
{room_text}

The museum photo is attached{no_photo}.

Write in English (translate German), for curious adults:
- look: what to look for on the object, from the photo. 1-2 sentences, concrete.
- context: why it matters: its use, meaning, period or culture. 2-3 sentences.
- detail: one detail that is easy to miss: size compared with something familiar, technique,
  maker or how it reached the museum. 1-2 sentences.
- tags: 3-6 lowercase interest words (e.g. animals, clay, masks, ritual, buddhism, trade)
- aliases: other names a visitor might search for (e.g. the German title, the object type)
- visual_hint: under 12 words, what makes it recognisable across the room

JSON: {{"look": "...", "context": "...", "detail": "...", "tags": [...], "aliases": [...], "visual_hint": "..."}}"""


def synthetic(row, room):
    inventory, title, content, url, image_url = row
    image = photo(image_url) if image_url else None
    written = ask(WRITE_TASK.format(
        name=title, record=guide_text.base(content), page=page_text(url) if url else "(none)",
        room=room["name"] if room else "(unknown)", room_text=room["intro"] if room else "",
        no_photo="" if image else " (no photo available: describe only what the record says)"), image)
    facts = {k: {"text": str(written[k]).strip()} for k in guide_text.LABELS if written.get(k)}
    if len(facts) < len(guide_text.LABELS):
        raise ValueError(f"model returned {sorted(written)}")
    return {"facts": facts, "tags": [str(t).lower() for t in written.get("tags") or []][:6],
            "aliases": [str(a) for a in written.get("aliases") or []][:5],
            "visual_hint": str(written.get("visual_hint") or "").strip(), "guide_status": "synthetic"}


def curated(record):
    facts = {k: {key: v[key] for key in ("text", "source", "url") if v.get(key)}
             for k, v in record["facts"].items()}
    return {"facts": facts, "tags": record.get("tags") or [], "aliases": record.get("aliases") or [],
            "visual_hint": record.get("clue") or "", "guide_status": "curated"}


def save(conn, inventory, content, guide, priority=None):
    text = guide_text.combine(content, guide["facts"], guide["tags"], guide["aliases"], guide["visual_hint"])
    vector = ingest.embed([text])[0]
    conn.execute(
        "UPDATE objects SET facts=%s, tags=%s, aliases=%s, visual_hint=%s, guide_status=%s, "
        "priority=COALESCE(%s, priority), content=%s, embedding=%s::vector WHERE inventory=%s",
        (json.dumps(guide["facts"], ensure_ascii=False), guide["tags"], guide["aliases"],
         guide["visual_hint"], guide["guide_status"], priority, text, str(vector), inventory))
    conn.commit()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--curated", action="store_true", help="import the hand-written highlights")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--force", action="store_true", help="rewrite objects that already have guide text")
    ap.add_argument("--workers", type=int, default=2)
    args = ap.parse_args()

    plan = json.load(open(os.path.join(DATA, "exhibition.json"), encoding="utf-8"))
    rooms = {i: r for r in plan["rooms"] for c in r["cases"] for i in c["objects"]}
    highlights = json.load(open(os.path.join(DATA, "highlights.json"), encoding="utf-8"))
    ingest.ensure_model()

    with psycopg.connect(DB_URL) as conn:
        guide_text.ensure_columns(conn)
        rows = {r[0]: r for r in conn.execute(
            "SELECT inventory, title, content, url, image_url FROM objects WHERE inventory = ANY(%s)",
            (list(rooms),))}
        have = {r[0] for r in conn.execute("SELECT inventory FROM objects WHERE facts IS NOT NULL")}
        missing = [i for i in rooms if i not in rows]
        if missing:
            print("On the floor but not in the database:", ", ".join(missing))

        if args.curated:
            conn.execute("UPDATE objects SET priority = NULL")
            for rank, (inventory, record) in enumerate(highlights.items(), 1):
                if inventory in rows:
                    save(conn, inventory, rows[inventory][2], curated(record), priority=rank)
                    print(f"curated  {rank:2}  {inventory:14} {record['name']}")
            return

        wanted = args.ids or [i for i in rooms if i in rows and i not in highlights
                              and (args.force or i not in have)]
        if args.limit:
            wanted = wanted[:: max(1, len(wanted) // args.limit)][: args.limit]   # spread over the floor
        print(f"Writing guide text for {len(wanted)} objects")
        started, failed = time.time(), []

        def one(inventory):
            try:
                return inventory, synthetic(rows[inventory], rooms.get(inventory)), None
            except Exception as e:                       # one bad object should not stop the run
                return inventory, None, repr(e)[:200]

        with ThreadPoolExecutor(args.workers) as pool:
            for n, (inventory, guide, error) in enumerate(pool.map(one, wanted), 1):
                if guide:
                    save(conn, inventory, rows[inventory][2], guide)
                else:
                    failed.append(inventory)
                print(f"{n:3}/{len(wanted)} {'failed ' + error if error else 'ok':10} "
                      f"{inventory:14} {rows[inventory][1][:50]}", flush=True)

        counts = conn.execute("SELECT guide_status, count(*) FROM objects WHERE inventory = ANY(%s) "
                              "GROUP BY 1 ORDER BY 1", (list(rooms),)).fetchall()
        print(f"\nDone in {time.time() - started:.0f} s. Objects on the floor: "
              + ", ".join(f"{s or 'no guide text'} {c}" for s, c in counts))
        if failed:
            print("Failed (re-run to retry):", " ".join(f'"{i}"' for i in failed))


if __name__ == "__main__":
    main()
