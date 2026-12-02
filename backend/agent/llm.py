"""Talking to the language model through the ETH LiteLLM proxy (OpenAI-style API)."""

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections import deque

LLM_URL = os.environ.get("LITELLM_BASE_URL", "").rstrip("/")
LLM_KEY = os.environ.get("LITELLM_API_KEY", "")
LLM_MODEL = os.environ.get("LITELLM_MODEL", "")


def configured():
    return bool(LLM_URL and LLM_KEY and LLM_MODEL)


# The ETH proxy allows 30 requests a minute per key. Stay just under it, so
# requests wait for a free slot instead of being rejected.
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
    body = {"model": LLM_MODEL, "messages": messages}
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
                return json.load(resp)["choices"][0]["message"]
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt:
                raise
            # Rate limited anyway (e.g. the key is shared): wait a little, try once more.
            time.sleep(min(int(e.headers.get("retry-after") or 10), 15))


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
