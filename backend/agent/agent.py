"""The agent loop: one run of the agent writes one step of the story.

    messages = [system prompt, task]
    up to MAX_CALLS times:
        ask the model
        it asked for a tool?   run the tool, add the result, ask again
        it answered?           read it as JSON (unclosed brackets are repaired), check it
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
from tools import TOOLS, offered, run_tool

MAX_CALLS = 5   # model calls per run (tool calls and retries included)

# Set to True while a step is written ahead in the background (see session.py),
# so the log can say so.
AHEAD = threading.local()


def estimate_tokens(messages, tools=None):
    """Roughly how many input tokens a request costs (about 3.5 characters a token)."""
    return int(len(json.dumps(messages, ensure_ascii=False) + (json.dumps(tools) if tools else "")) / 3.5)


def run(session, task, check, label, tools=TOOLS, max_calls=MAX_CALLS, budget=None):
    """Run the agent on one task. `check(answer)` returns a list of errors.
    Returns (answer or None, log of this run).

    budget = (input tokens, output tokens) for the whole run: a call is only made if it fits, tools
    are only offered while there is room left for the answer after them, and the answer's length is
    capped to what is left. When nothing fits any more the run ends without an answer."""
    messages = [
        {"role": "system", "content": prompts.system_prompt(session)},
        {"role": "user", "content": task},
    ]
    log = start_log(session, label, messages)
    started = time.time()

    try:
        if not llm.configured():
            return None, log

        broken_json = False                 # its last answer wasn't JSON, even repaired
        used_in = used_out = 0              # tokens so far, for the budget
        for n in range(1, max_calls + 1):
            # On the last call, or after a reply that wasn't JSON: no tools, and the model must
            # reply in JSON (the API constrains its output)
            last_call = n == max_calls or broken_json
            max_tokens = None
            if budget:
                with_tools = estimate_tokens(messages, offered(session, tools))
                without = estimate_tokens(messages)
                if used_in + without > budget[0] or budget[1] - used_out < 120:
                    log["outcome"] = "token budget used up"
                    return None, log
                # Room for this call with tools, and for the answer call after it (a little longer)?
                # (a tool's result is counted as up to about 1,200 tokens)
                last_call = last_call or used_in + with_tools + without + 1500 > budget[0]
                max_tokens = budget[1] - used_out
            call = {"n": n, "tools_offered": not last_call}
            log["calls"].append(call)

            # 1. Ask the model.
            call_started = time.time()
            try:
                reply = llm.chat(messages, tools=None if last_call else offered(session, tools), json_mode=last_call,
                                 max_tokens=max_tokens)
            except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as e:
                call["outcome"] = f"LLM error: {e}"
                return None, log
            finally:
                call["seconds"] = round(time.time() - call_started, 1)
            text = reply.get("content") or ""
            used_in += reply.get("usage", {}).get("prompt_tokens") or 0
            used_out += reply.get("usage", {}).get("completion_tokens") or 0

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
            answer = llm.parse_json(text)           # repairs unclosed brackets (llm.repair_json)
            broken_json = answer is None
            errors = check(answer) if answer is not None else ["Reply was not a JSON object."]
            if not errors:
                call["outcome"] = "passed checks"
                log["passed"] = True
                return answer, log

            # 4. The answer failed: send the errors back and ask again.
            call["outcome"] = "failed checks"
            call["errors"] = errors
            call["sent_back"] = prompts.check_failed(errors)
            if budget:  # cheaper: the rejected reply is not sent back, only what was wrong with it
                messages.pop()
                call["sent_back"] = "Your last reply was rejected. " + call["sent_back"]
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
