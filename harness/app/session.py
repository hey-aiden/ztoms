"""Session persistence (single active session per workspace)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Session:
    messages: list[dict] = field(default_factory=list)
    assets: list[str] = field(default_factory=list)


def load_session(path: Path) -> Session:
    if not path.exists():
        return Session()
    data = json.loads(path.read_text())
    return Session(messages=data.get("messages", []), assets=data.get("assets", []))


def save_session(path: Path, s: Session) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps({"messages": s.messages, "assets": s.assets}, ensure_ascii=False))
    tmp.replace(path)
