"""DeepSeek (OpenAI-compatible) streaming client adapter."""
from __future__ import annotations

import json
from types import SimpleNamespace


def _parse_args(s: str) -> dict:
    s = s.strip()
    if not s:
        return {}
    return json.loads(s)


def accumulate_chunks(deltas):
    """Yield (content, tool_calls) chunks from an iterable of OpenAI-style deltas."""
    tool_acc: dict[int, dict] = {}
    for delta in deltas:
        content = getattr(delta, "content", None)
        if content:
            yield SimpleNamespace(content=content, tool_calls=None)
        for tc in getattr(delta, "tool_calls", None) or []:
            acc = tool_acc.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
            if getattr(tc, "id", None):
                acc["id"] = tc.id
            fn = tc.function
            if getattr(fn, "name", None):
                acc["name"] = fn.name
            if getattr(fn, "arguments", None):
                acc["arguments"] += fn.arguments
    if tool_acc:
        complete = [
            {"id": a["id"], "name": a["name"], "arguments": _parse_args(a["arguments"])}
            for a in tool_acc.values()
        ]
        yield SimpleNamespace(content=None, tool_calls=complete)


def make_client(config):
    from openai import OpenAI

    return OpenAI(api_key=config.deepseek_api_key, base_url=config.deepseek_base_url)


class DeepSeekAgentClient:
    def __init__(self, openai_client, model: str):
        self._client = openai_client
        self._model = model

    def chat(self, messages, tools):
        stream = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            tools=tools or None,
            stream=True,
        )
        return accumulate_chunks(_deltas(stream))


def _deltas(stream):
    for part in stream:
        if part.choices:
            yield part.choices[0].delta
