"""The agent loop: one run of the agent writes one step of the story.

    messages = [system prompt, task]
    up to MAX_CALLS times:
        ask the model
        it asked for a tool?   run the tool, add the result, ask again
        it answered?           check the answer
            checks pass        done: return the answer
            checks fail        add the errors, ask again
    nothing usable             return None (the step is then written from templates)

Every run is also recorded in `session.trace`, so the log can show exactly
what happened (see tools/transcript.py and GET /story/trace).
"""

import json
import threading
import time
import urllib.error

import llm
import prompts
from tools import TOOLS, run_tool

MAX_CALLS = 5   # model calls per run (tool calls and retries included)

# Set to True while a step is written ahead in the background (see session.py),
# so the log can say so.
AHEAD = threading.local()


def run(session, task, check, label, tools=TOOLS, max_calls=MAX_CALLS):
    """Run the agent on one task. `check(answer)` returns a list of errors.
    Returns (answer or None, log of this run)."""
    messages = [
        {"role": "system", "content": prompts.system_prompt(session)},
        {"role": "user", "content": task},
    ]
    log = start_log(session, label, messages)
    started = time.time()

    try:
        if not llm.configured():
            return None, log

        for n in range(1, max_calls + 1):
            last_call = n == max_calls      # on the last call: no tools, it must answer
            call = {"n": n, "tools_offered": not last_call}
            log["calls"].append(call)

            # 1. Ask the model.
            call_started = time.time()
            try:
                reply = llm.chat(messages, tools=None if last_call else tools, json_mode=last_call)
            except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as e:
                call["outcome"] = f"LLM error: {e}"
                return None, log
            finally:
                call["seconds"] = round(time.time() - call_started, 1)
            text = reply.get("content") or ""

            # 2. It asked for tools: run them, give it the results, ask again.
            if reply.get("tool_calls"):
                messages.append({"role": "assistant", "content": text, "tool_calls": reply["tool_calls"]})
                call["outcome"] = "asked for tools"
                call["thinking"] = text
                call["tool_calls"] = []
                for tool_call in reply["tool_calls"]:
                    name = tool_call["function"]["name"]
                    args = json.loads(tool_call["function"].get("arguments") or "{}")
                    result = run_tool(session, name, args)
                    call["tool_calls"].append({"name": name, "arguments": args, "result": result})
                    messages.append({"role": "tool", "tool_call_id": tool_call["id"],
                                     "content": json.dumps(result, ensure_ascii=False)})
                continue

            # 3. It answered: check the answer.
            messages.append({"role": "assistant", "content": text})
            call["reply"] = text
            answer = llm.parse_json(text)
            errors = check(answer) if answer is not None else ["Reply was not a JSON object."]
            if not errors:
                call["outcome"] = "passed checks"
                log["passed"] = True
                return answer, log

            # 4. The answer failed: send the errors back and ask again.
            call["outcome"] = "failed checks"
            call["errors"] = errors
            call["sent_back"] = prompts.check_failed(errors)
            messages.append({"role": "user", "content": call["sent_back"]})

        return None, log
    finally:
        log["seconds"] = round(time.time() - started, 1)


def start_log(session, label, messages):
    """Start the record of one run and add it to the session's trace."""
    log = {
        "label": label,                                   # e.g. "Clue for 2009.120"
        "written_ahead": getattr(AHEAD, "on", False),
        "started": round(time.time() - session.started, 1),
        "seconds": 0,
        "passed": False,                                  # did an answer pass the checks?
        "calls": [],                                      # one entry per model call
        "messages": messages,                             # the whole conversation
    }
    with session.lock:
        log["n"] = len(session.trace) + 1                 # run number
        session.trace.append(log)
    return log


def info(log):
    """Short summary of a run, sent to the app with each step."""
    return {
        "run": log["n"],
        "seconds": log["seconds"],
        "used_fallback": not log["passed"],
        "tool_calls": sum(len(c.get("tool_calls", [])) for c in log["calls"]),
        "retries": sum(1 for c in log["calls"] if c.get("outcome") == "failed checks"),
    }
