"""Talking to the language model through any OpenAI-style API, e.g. Nebius Token Factory
(open models such as Qwen). Set in .env (see .env.example)."""

import contextvars
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import deque


def _setting(name):
    """LLM_<name>, or the older LITELLM_<name>, so an existing .env keeps working."""
    return os.environ.get(f"LLM_{name}") or os.environ.get(f"LITELLM_{name}", "")


LLM_URL = _setting("BASE_URL").rstrip("/")
LLM_KEY = _setting("API_KEY")
LLM_MODEL = _setting("MODEL")
# Extra request fields the provider needs, as JSON. For Qwen3.5 on Nebius:
#   LLM_EXTRA_BODY={"chat_template_kwargs": {"enable_thinking": false}}
# (no hidden reasoning before each answer: faster and cheaper).
EXTRA_BODY = json.loads(os.environ.get("LLM_EXTRA_BODY") or "{}")


def configured():
    return bool(LLM_URL and LLM_KEY and LLM_MODEL)


# The ETH proxy allows 30 requests a minute per key. Stay just under it, so
# requests wait for a free slot instead of being rejected. Nebius allows more: raise it in .env.
RPM = int(os.environ.get("LLM_REQUESTS_PER_MINUTE", "28"))
_recent, _rate_lock = deque(), threading.Lock()


def wait_for_slot(*, wait=True):
    while True:
        with _rate_lock:
            now = time.time()
            while _recent and now - _recent[0] > 60:
                _recent.popleft()
            if len(_recent) < RPM:
                _recent.append(now)
                return
            if not wait:
                raise TimeoutError("The model request queue is full")
            wait = 60 - (now - _recent[0]) + 0.05
        time.sleep(wait)


# The visitor request being served, for measuring: each model call adds its tokens and time to it
# (see server.py). Work a request starts in the background counts toward the same request.
METER = contextvars.ContextVar("meter", default=None)


def measured(data, started):
    meter = METER.get()
    if meter is None:
        return
    usage = data.get("usage") or {}
    call = {"in": usage.get("prompt_tokens"), "out": usage.get("completion_tokens"),
            "seconds": round(time.time() - started, 2)}
    with meter["lock"]:
        meter["calls"].append(call)
        if meter["done"]:  # finished after the reply was sent: logged on its own
            print("KPI " + json.dumps({"request": meter["id"], "late": True, "path": meter["path"],
                                       "session": meter["session"], "calls": [call]}), flush=True)


def chat(messages, tools=None, json_mode=False, *, timeout=90, retry_rate_limit=True, json_schema=None, max_tokens=None):
    """One request to the model. Returns its message: text in `content`, or
    `tool_calls` when it wants to use a tool."""
    body = {"model": LLM_MODEL, "messages": messages, **EXTRA_BODY}
    if max_tokens:
        body["max_tokens"] = max_tokens
    if tools:
        body["tools"] = tools
    if json_schema:
        body["response_format"] = {"type": "json_schema", "json_schema": json_schema}
    elif json_mode:
        body["response_format"] = {"type": "json_object"}
    data = json.dumps(body).encode()
    for attempt in range(2):
        wait_for_slot(wait=retry_rate_limit)
        req = urllib.request.Request(
            f"{LLM_URL}/chat/completions", data=data,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {LLM_KEY}"})
        try:
            started = time.time()
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                reply = json.load(resp)
            measured(reply, started)
            message = reply["choices"][0]["message"]
            message["usage"] = reply.get("usage") or {}  # for callers that keep to a token budget
            if message.get("content"):        # a reasoning model may still write <think>...</think>
                message["content"] = THINKING.sub("", message["content"]).strip()
            return message
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt or not retry_rate_limit:
                raise
            # Rate limited anyway (e.g. the key is shared): wait a little, try once more.
            time.sleep(min(int(e.headers.get("retry-after") or 10), 15))


THINKING = re.compile(r"<think>.*?</think>", re.S)


def parse_json(text):
    """The model's reply as a dict, tolerating ```json fences around it."""
    if not text:
        return None
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M)
    start = text.find("{")
    if start < 0:
        return None
    for candidate in (text[start:text.rfind("}") + 1], repair_json(text[start:])):
        try:
            found = json.loads(candidate)
            return found if isinstance(found, dict) else None
        except json.JSONDecodeError:
            continue
    return None


def repair_json(text):
    """Closes brackets the model left open, the slip it makes most often:
    {"answer": [{"story": "...", {"fact": "..."}]}  ->  {"answer": [{"story": "..."}, {"fact": "..."}]}
    Text inside strings is never changed, so a repaired reply says exactly what the model wrote."""
    out, stack, in_string, escaped, expect_key = [], [], False, False, False
    closer = {"{": "}", "[": "]"}
    for ch in text:
        if in_string:
            out.append(ch)
            escaped = ch == "\\" and not escaped
            in_string = not (ch == '"' and not escaped)
            continue
        if ch == '"':
            in_string, expect_key = True, False
        elif ch in "{[":
            if expect_key and stack and stack[-1] == "{":       # an object where a key should be:
                i = len(out) - 1                                # the one before it wasn't closed
                while i >= 0 and out[i].isspace():
                    i -= 1
                if i >= 0 and out[i] == ",":
                    out.insert(i, "}")
                    stack.pop()
            stack.append(ch)
            expect_key = ch == "{"
        elif ch in "}]":
            while stack and closer[stack[-1]] != ch:            # close what was left open inside
                out.append(closer[stack.pop()])
            if not stack:
                break                                           # anything after the end is not JSON
            stack.pop()
            expect_key = False
        elif ch == ",":
            expect_key = bool(stack) and stack[-1] == "{"
        out.append(ch)
    if in_string:
        out.append('"')
    out += [closer[c] for c in reversed(stack)]
    return "".join(out)
