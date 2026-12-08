"""Give every object on the exhibition floor a story profile, for finding objects by interest.

    docker compose exec server python ../tools/build_profiles.py               all still missing
    docker compose exec server python ../tools/build_profiles.py --limit 5     a sample
    docker compose exec server python ../tools/build_profiles.py --ids "MYT 1437" --force

The catalogue and guide text say what an object is and where it comes from, but little about
what is on it, what people did with it, or which everyday interests it touches. For each
object the model gets the museum photo and the text already in the database, and writes:

    shows     what can be seen on it (animals, people, plants, scenes, patterns)
    uses      what people did with it (pouring wine, dancing, weighing gold)
    themes    everyday interests it connects to (food and drink, sport, animals, music…)
    features  a few visible details a visitor can check
    summary   one plain sentence: what it is, what it shows and what it was for

The profile is stored in `objects.profile` and embedded on its own (`profile_embedding`), so
an interest like "cats" or "cooking" is compared with what an object shows and does rather
than with art-historical prose. It is used for search and story planning only, never shown
to visitors as a museum fact. Uses the app's model settings (LLM_* in .env).
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from build_facts import DATA, DB_URL, ask, ingest, photo, psycopg  # noqa: E402  (same photo and model calls)

LISTS = ("shows", "uses", "themes", "features")

TASK = """You index museum objects so visitors can find them by their own interests (a child
who loves cats, a teenager into football, an adult who cooks). Look at the photo and read the
museum text, then describe the object plainly.

The object: {name}
Museum text:
{text}

The museum photo is attached{no_photo}.

- shows: everything that can be seen on or in it, in plain words: animals, people, plants,
  objects, scenes, patterns (e.g. "two fish", "a man riding a horse", "net pattern").
- uses: what people did with it, as stated or plainly implied by its kind (e.g. "pouring
  wine", "dancing at funerals", "weighing gold dust"); [] if unknown.
- themes: 4-8 everyday interests it connects to, lowercase (e.g. food and drink, animals,
  music, games and sport, family, clothing and fashion, nature, water and sea, travel, gods
  and spirits, writing, building, farming, war and warriors, death, magic, dance, children).
- features: 2-4 short visible details a visitor can check in front of it.
- summary: one plain sentence: what it is, what it shows and what it was for.

Only state what the photo shows or the text says. JSON:
{{"shows": [], "uses": [], "themes": [], "features": [], "summary": ""}}"""


def profile(row):
    inventory, title, content, image_url = row
    image = photo(image_url) if image_url else None
    written = ask(TASK.format(name=title, text=content[:4000],
                              no_photo="" if image else " (no photo available: use only the text)"), image)
    result = {k: [str(x).strip() for x in written.get(k) or [] if str(x).strip()][:10] for k in LISTS}
    result["summary"] = str(written.get("summary") or "").strip()
    result["themes"] = [t.lower() for t in result["themes"]]
    if not result["summary"] or not result["shows"] or not result["themes"]:
        raise ValueError(f"incomplete profile: {sorted(k for k in written if written[k])}")
    result["photo"] = bool(image)
    return result


def profile_text(title, p):
    """What is embedded: the object as an interest would describe it."""
    return (f"{title}. {p['summary']} Shows: {', '.join(p['shows'])}. Used for: {', '.join(p['uses'])}. "
            f"Themes: {', '.join(p['themes'])}.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--ids", nargs="*")
    ap.add_argument("--force", action="store_true", help="rewrite objects that already have a profile")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()

    plan = json.load(open(os.path.join(DATA, "exhibition.json"), encoding="utf-8"))
    floor = [i for r in plan["rooms"] for c in r["cases"] for i in c["objects"]]
    ingest.ensure_model()
    with psycopg.connect(DB_URL) as conn:
        conn.execute("ALTER TABLE objects ADD COLUMN IF NOT EXISTS profile jsonb, "
                     "ADD COLUMN IF NOT EXISTS profile_embedding vector(1024)")
        conn.commit()
        rows = {r[0]: r for r in conn.execute(
            "SELECT inventory, title, content, image_url FROM objects WHERE inventory = ANY(%s)", (floor,))}
        have = {r[0] for r in conn.execute("SELECT inventory FROM objects WHERE profile IS NOT NULL")}
        wanted = args.ids or [i for i in floor if i in rows and (args.force or i not in have)]
        if args.limit:
            wanted = wanted[:: max(1, len(wanted) // args.limit)][: args.limit]
        print(f"Writing profiles for {len(wanted)} objects")
        started, failed = time.time(), []

        def one(inventory):
            try:
                return inventory, profile(rows[inventory]), None
            except Exception as e:                       # one bad object should not stop the run
                return inventory, None, repr(e)[:200]

        with ThreadPoolExecutor(args.workers) as pool:
            for n, (inventory, p, error) in enumerate(pool.map(one, wanted), 1):
                if p:
                    vector = ingest.embed([profile_text(rows[inventory][1], p)])[0]
                    conn.execute("UPDATE objects SET profile=%s, profile_embedding=%s::vector WHERE inventory=%s",
                                 (json.dumps(p, ensure_ascii=False), str(vector), inventory))
                    conn.commit()
                else:
                    failed.append(inventory)
                print(f"{n:3}/{len(wanted)} {'failed ' + error if error else 'ok':10} {inventory:14} "
                      f"{(p or {}).get('summary', rows[inventory][1])[:90]}", flush=True)
        print(f"\nDone in {time.time() - started:.0f} s.")
        if failed:
            print("Failed (re-run to retry):", " ".join(f'"{i}"' for i in failed))


if __name__ == "__main__":
    main()
