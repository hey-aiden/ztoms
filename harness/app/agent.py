"""DeepSeek agent loop: streaming text + tool calling."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable

from harness.app.events import Event, make_event
from harness.app.tools.base import ToolResult


@dataclass
class TurnResult:
    files_changed: list[str] = field(default_factory=list)
    summary: str = ""


def build_system_prompt(assets: list[str]) -> str:
    asset_lines = "\n".join(f"- {a}" for a in assets) if assets else "(none)"
    return (
        "You are an AI site builder that generates a full-stack site into a shared workspace.\n"
        "Conventions:\n"
        "- Frontend: app/frontend (Vite + React, base '/ztoms/preview/'), build output in app/frontend/dist.\n"
        "- Backend: independent Node/Express service in app/backend, port 3000, routes /health and /api/*.\n"
        "- Database: idempotent SQL in app/db/init/*.sql.\n"
        "- The site is exposed at /ztoms/preview/ (static) and /ztoms/preview/api/ (proxied to backend) behind one nginx origin.\n"
        "- The standard /ztoms/preview/ and /ztoms/preview/api/ nginx routes are already configured; use write_nginx_config only for additional custom locations.\n"
        "\nAvailable assets (use these public paths in generated code):\n"
        f"{asset_lines}\n"
        "\nUse the provided tools to write files, run SQL, configure nginx, build, and probe health."
    )


def run_agent_turn(
    turn_id: str,
    client,
    messages: list[dict],
    tools: list[dict],
    emit: Callable[[Event], None],
    tool_registry: dict[str, Callable[[dict], ToolResult]] | None = None,
) -> TurnResult:
    registry = tool_registry or {}
    files_changed: list[str] = []
    working = list(messages)
    summary = ""

    while True:
        text_parts: list[str] = []
        tool_calls = None
        for chunk in client.chat(working, tools):
            content = getattr(chunk, "content", None)
            if content:
                text_parts.append(content)
                emit(make_event(turn_id, "text_delta", content=content))
            tc = getattr(chunk, "tool_calls", None)
            if tc:
                tool_calls = tc

        if not tool_calls:
            summary = "".join(text_parts).strip()
            break

        # Append the assistant message that carries the tool_calls, so the
        # following `role=tool` messages are a valid response to it.
        working.append(
            {
                "role": "assistant",
                "content": "".join(text_parts) or None,
                "tool_calls": [
                    {
                        "id": tc.get("id", f"call_{tc['name']}"),
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": json.dumps(tc.get("arguments") or {}),
                        },
                    }
                    for tc in tool_calls
                ],
            }
        )

        emit(make_event(turn_id, "status", stage="running_tools"))
        for tc in tool_calls:
            name = tc["name"]
            args = tc.get("arguments") or {}
            call_id = tc.get("id", f"call_{name}")
            emit(make_event(turn_id, "tool_call", tool=name, args=args))
            if name in registry:
                result = registry[name](args)
            else:
                # 模型偶尔会编造不存在的工具名；返回失败而非抛异常，让它自纠
                result = ToolResult(ok=False, summary=f"unknown tool: {name}")
            emit(make_event(turn_id, "tool_result", tool=name, ok=result.ok, summary=result.summary))
            data = result.data
            if isinstance(data, dict) and "path" in data:
                files_changed.append(data["path"])
                emit(make_event(turn_id, "file_change", path=data["path"], status=data.get("status", "modified")))
            content = json.dumps(result.data, ensure_ascii=False) if result.data is not None else result.summary
            working.append({"role": "tool", "tool_call_id": call_id, "content": content})

    emit(make_event(turn_id, "status", stage="done"))
    emit(make_event(turn_id, "done", files_changed=files_changed, summary=summary))
    return TurnResult(files_changed=files_changed, summary=summary)
