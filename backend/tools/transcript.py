"""Play one story against the running server, then write everything the agent
did to backend/agent_transcript.md: every run, every model call, every prompt,
tool call, tool result, check and reply.

    python3 transcript.py [interest] [age] [count]

Pauses a few seconds between steps, like a visitor walking to the next object,
so the steps written ahead in the background have time to finish.
"""

import json
import os
import sys
import time
import urllib.request

BASE = "http://localhost:8000"
interest = sys.argv[1] if len(sys.argv) > 1 else "parrots"
age = sys.argv[2] if len(sys.argv) > 2 else "child"
count = int(sys.argv[3]) if len(sys.argv) > 3 else 3
WALK = 8   # seconds "walking" between steps


def call(path, body=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=600))


# ---------------------------------------------------------------- play a story

visit = []   # what the visitor did, for the summary
print("start…", flush=True)
r = call("/story/start", {"interest": interest, "age": age, "count": count})
sid, obj = r["session"], r["clue"]["object"]["id"]
visit.append(f"Starts the story (interest “{interest}”, {age}, {count} objects) → run {r['agent']['run']}")
for i in range(count):
    time.sleep(WALK)
    print(f"arrive {obj}…", flush=True)
    a = call("/story/arrive", {"session": sid, "object": obj, "is_last": i == count - 1})
    visit.append(f"Finds {obj} → run {a['agent']['run']}")
    if i < count - 1:
        options = " / ".join(f"“{c['text']}” ({c['object']})" for c in a["choices"])
        obj = a["choices"][0]["object"]
        time.sleep(2)
        print(f"clue {obj}…", flush=True)
        c = call("/story/clue", {"session": sid, "object": obj})
        visit.append(f"Chooses {obj} from {options} → run {c['agent']['run']}")
time.sleep(WALK)
print("end…", flush=True)
e = call("/story/end", {"session": sid})
visit.append(f"Asks for the ending → run {e['agent']['run']}")
t = call(f"/story/trace?session={sid}")

# ---------------------------------------------------------------- write it out


def block(text, lang=""):
    fence = "````" if "```" in text else "```"   # model replies can contain ``` themselves
    return f"\n{fence}{lang}\n{text}\n{fence}\n"


def pretty(value):
    return json.dumps(value, indent=2, ensure_ascii=False)


runs = t["trace"]
out = [f"# Agent transcript\n",
       f"Visitor: interest **{interest}**, age group **{age}**, **{count}** objects. Session `{sid}`.\n",
       "## How to read this\n",
       "- The story is written in **runs**. Each run is one fresh conversation with the model for one "
       "step: the opening, a clue, an arrival at an object, or the ending. The model remembers nothing "
       "between runs; the system prompt's STORY SO FAR is its only memory.",
       "- Inside a run, the model may be **called several times**: when it asks for a tool, the result is "
       "sent back and it is called again; when its reply fails a check, the errors are sent back and it "
       "tries again. Each model call receives everything shown above it in the same run.",
       "- **Written ahead** runs happened in the background while the visitor was walking, before they "
       "tapped. The clue behind the choice the visitor didn't take is written too, but never shown.\n",
       "## What the visitor did\n"]
out += [f"{n}. {v}" for n, v in enumerate(visit, 1)]
out += ["\n## All runs\n",
        "| Run | Step | Started | Took | Model calls | Written ahead | Result |",
        "|---|---|---|---|---|---|---|"]
for run in runs:
    outcome = run["calls"][-1].get("outcome", "") if run["calls"] else "no LLM"
    used = "template" if "passed" not in outcome else "agent"
    out.append(f"| {run['n']} | {run['label']} | {run['started']} s | {run['seconds']} s | {len(run['calls'])} | "
               f"{'yes' if run['written_ahead'] else 'no'} | {run['status']} ({used}) |")
out += ["\n## Tools the model can use\n",
        "Sent with every model call except a run's last allowed call (then it must answer).",
        block(pretty(t["tools"]), "json")]

for run in runs:
    msgs = run["messages"]
    out.append(f"\n---\n\n## Run {run['n']} · {run['label']}\n")
    out.append(f"{'Written ahead in the background' if run['written_ahead'] else 'Written when the app asked'} · "
               f"started {run['started']} s into the story · took {run['seconds']} s · "
               f"**{run['status']}**\n")
    out.append("### Sent to the model at the start of the run\n")
    out.append("**System prompt**" + block(msgs[0]["content"]))
    out.append("**Task**" + block(msgs[1]["content"]))
    total = len(run["calls"])
    for c in run["calls"]:
        tools = "tools offered" if c["tools_offered"] else "no tools: must answer"
        out.append(f"### Model call {c['n']} of {total} ({tools}, {c.get('seconds', '?')} s)\n")
        if c.get("tool_calls"):
            if c.get("thinking"):
                out.append("The model said:" + block(c["thinking"]))
            out.append(f"The model asked to use {len(c['tool_calls'])} tool(s). The server ran them and "
                       f"sent the results back:\n")
            for tc in c["tool_calls"]:
                out.append(f"**{tc['name']}**`({json.dumps(tc['arguments'], ensure_ascii=False)})` returned:"
                           + block(pretty(tc["result"]), "json"))
        elif "reply" in c:
            out.append("The model replied:" + block(c["reply"]))
            if c["outcome"] == "passed checks":
                out.append("**Checks: passed.** This reply is used.\n")
            else:
                out.append("**Checks: failed.** Sent back to the model:" + block(c["sent_back"]))
        else:
            out.append(f"**{c.get('outcome', 'no reply')}**\n")
    if not run["calls"] or run["calls"][-1].get("outcome") != "passed checks":
        out.append("**No usable reply: this step was written from templates.**\n")

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent_transcript.md")
open(path, "w").write("\n".join(out))
print(f"wrote agent_transcript.md with {len(runs)} runs")
