"""Semantic search over the museum objects.

    python search.py "something about dragons"
    python search.py --collection patolu --k 3 "red silk with elephants"
"""

import argparse
import json
import os
import urllib.request

import psycopg

DB_URL = os.environ.get("DATABASE_URL", "postgresql://storyagent:storyagent@localhost:5433/museum")
OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("EMBED_MODEL", "bge-m3")


def embed(text):
    req = urllib.request.Request(
        f"{OLLAMA}/api/embed",
        data=json.dumps({"model": MODEL, "input": [text]}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.load(resp)["embeddings"][0]


def search(query, k=5, collection=None):
    vector = str(embed(query))
    sql = """
        SELECT collection, inventory, title, culture, date_label, content,
               1 - (embedding <=> %s::vector) AS score
        FROM objects
        WHERE (%s::text IS NULL OR collection = %s)
        ORDER BY embedding <=> %s::vector
        LIMIT %s
    """
    with psycopg.connect(DB_URL) as conn:
        return conn.execute(sql, (vector, collection, collection, vector, k)).fetchall()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("query", nargs="+")
    p.add_argument("--k", type=int, default=5)
    p.add_argument("--collection", choices=["patolu", "drenowatz", "himmelheber", "kamerun"])
    a = p.parse_args()
    for coll, inv, title, culture, date, content, score in search(" ".join(a.query), a.k, a.collection):
        print(f"\n[{score:.3f}] {title}  ({coll} {inv})")
        print(f"        {culture or ''} · {date or ''}")
        snippet = content.split("\n", 1)[1] if "\n" in content else ""
        print("        " + snippet.replace("\n", " | ")[:220])
