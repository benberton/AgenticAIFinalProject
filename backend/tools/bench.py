"""Time one full 3-object story with each model given on the command line (nothing
written ahead), so models can be compared. Prints one JSON line per model.

    docker compose run --rm --entrypoint sh server \
        -c "pip install -q 'psycopg[binary]' && python ../tools/bench.py <model> [<model> ...]"

Leave a minute between models: the proxy allows 30 requests a minute.
"""

import json
import os
import sys
import time

sys.path[:0] = [os.path.join(os.path.dirname(__file__), "..", folder) for folder in ("agent", "rag")]

import llm
import museum
import story
from session import Session


def play_one_story():
    s = Session("parrots", "child", 3)
    s.add(museum.story_objects(s.interest, s.count + 6))
    steps = []          # the "agent" summary of every step
    started = time.time()

    r = story.write_opening(s)
    steps.append(r["agent"])
    s.title = r["title"]
    s.history += [x["text"] for x in r["narration"]]
    sample = {"title": r["title"], "opening": " ".join(x["text"] for x in r["narration"]), "clue": r["clue_text"]}

    inventory = r["first"]
    for i in range(s.count):
        is_last = i == s.count - 1
        a = story.write_arrival(s, inventory, is_last)
        steps.append(a["agent"])
        s.visited.append(inventory)
        s.history += [x["text"] for x in a["narration"]]
        if i == 0:
            sample["arrival"] = " ".join(("[F] " if x["kind"] == "fact" else "") + x["text"] for x in a["narration"])
            sample["choices"] = [c["text"] for c in a["choices"]]
        if not is_last:
            inventory = a["choices"][0]["object"]
            steps.append(story.write_clue(s, inventory)["agent"])

    steps.append(story.write_ending(s)["agent"])

    print(json.dumps({
        "model": llm.LLM_MODEL,
        "total": round(time.time() - started, 1),
        "opening": steps[0]["seconds"],
        "avg_step": round(sum(x["seconds"] for x in steps) / len(steps), 1),
        "max_step": max(x["seconds"] for x in steps),
        "fallbacks": sum(x["used_fallback"] for x in steps),
        "tool_calls": sum(x["tool_calls"] for x in steps),
        "retries": sum(x["retries"] for x in steps),
        "sample": sample,
    }, ensure_ascii=False), flush=True)


for model in sys.argv[1:] or [llm.LLM_MODEL]:
    llm.LLM_MODEL = model
    try:
        play_one_story()
    except Exception as e:
        print(json.dumps({"model": model, "error": repr(e)}), flush=True)
