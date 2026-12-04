"""Talking to the language model through any OpenAI-style API: the ETH LiteLLM proxy, or
Nebius Token Factory (open models such as Qwen). Which one is set in .env (see .env.example)."""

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


def wait_for_slot():
    while True:
        with _rate_lock:
            now = time.time()
            while _recent and now - _recent[0] > 60:
                _recent.popleft()
            if len(_recent) < RPM:
                _recent.append(now)
                return
            wait = 60 - (now - _recent[0]) + 0.05
        time.sleep(wait)


def chat(messages, tools=None, json_mode=False):
    """One request to the model. Returns its message: text in `content`, or
    `tool_calls` when it wants to use a tool."""
    body = {"model": LLM_MODEL, "messages": messages, **EXTRA_BODY}
    if tools:
        body["tools"] = tools
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    data = json.dumps(body).encode()
    for attempt in range(2):
        wait_for_slot()
        req = urllib.request.Request(
            f"{LLM_URL}/chat/completions", data=data,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {LLM_KEY}"})
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                message = json.load(resp)["choices"][0]["message"]
            if message.get("content"):        # a reasoning model may still write <think>...</think>
                message["content"] = THINKING.sub("", message["content"]).strip()
            return message
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt:
                raise
            # Rate limited anyway (e.g. the key is shared): wait a little, try once more.
            time.sleep(min(int(e.headers.get("retry-after") or 10), 15))


THINKING = re.compile(r"<think>.*?</think>", re.S)


def parse_json(text):
    """The model's reply as a dict, tolerating ```json fences around it."""
    if not text:
        return None
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M)
    start, end = text.find("{"), text.rfind("}")
    try:
        return json.loads(text[start:end + 1]) if start >= 0 else None
    except json.JSONDecodeError:
        return None
