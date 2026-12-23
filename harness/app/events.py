"""SSE event model and serialization."""
from __future__ import annotations

import json
from dataclasses import dataclass, field


@dataclass
class Event:
    type: str
    data: dict = field(default_factory=dict)


def make_event(turn_id: str, type: str, **data) -> Event:
    return Event(type=type, data={"turn_id": turn_id, **data})


def to_sse(event: Event) -> str:
    payload = {"type": event.type, **event.data}
    return "data: " + json.dumps(payload, ensure_ascii=False) + "\n\n"
