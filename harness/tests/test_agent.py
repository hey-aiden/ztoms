from types import SimpleNamespace
import json

from harness.app.agent import build_system_prompt, run_agent_turn
from harness.app.tools.base import ToolResult


def test_build_system_prompt_mentions_assets():
    prompt = build_system_prompt(["/ztoms/assets/logo.png"])
    assert "/ztoms/preview/" in prompt
    assert "/ztoms/preview/api/" in prompt
    assert "/ztoms/assets/logo.png" in prompt


def test_turn_streams_text():
    class FakeClient:
        def chat(self, messages, tools):
            yield SimpleNamespace(content="Hello", tool_calls=None)

    events = []
    result = run_agent_turn(
        "t1", FakeClient(), [{"role": "user", "content": "hi"}], [], emit=events.append, tool_registry={}
    )
    assert [e.type for e in events] == ["text_delta", "status", "done"]
    assert events[0].data["content"] == "Hello"
    assert events[1].data["stage"] == "done"
    assert events[2].data["files_changed"] == []
    assert events[2].data["summary"] == "Hello"
    assert result.summary == "Hello"


def test_turn_executes_tool_then_loops():
    seen = []

    class FakeClient:
        def __init__(self):
            self.count = 0

        def chat(self, messages, tools):
            self.count += 1
            seen.append(list(messages))
            if self.count == 1:
                yield SimpleNamespace(
                    content=None,
                    tool_calls=[{"id": "c1", "name": "write_file", "arguments": {"path": "app/frontend/src/App.tsx", "content": "x"}}],
                )
            else:
                yield SimpleNamespace(content="Done", tool_calls=None)

    client = FakeClient()

    def fake_write(args):
        return ToolResult(ok=True, summary="created", data={"path": args["path"], "status": "created"})

    events = []
    result = run_agent_turn(
        "t1",
        client,
        [{"role": "user", "content": "make a site"}],
        [],
        emit=events.append,
        tool_registry={"write_file": fake_write},
    )
    assert [e.type for e in events] == ["status", "tool_call", "tool_result", "file_change", "text_delta", "status", "done"]
    assert result.files_changed == ["app/frontend/src/App.tsx"]
    assert events[-1].data["files_changed"] == ["app/frontend/src/App.tsx"]
    second_msgs = seen[1]
    assert [m["role"] for m in second_msgs] == ["user", "assistant", "tool"]
    assistant = second_msgs[1]
    tc0 = assistant["tool_calls"][0]
    assert tc0["type"] == "function"
    assert tc0["function"]["name"] == "write_file"
    assert json.loads(tc0["function"]["arguments"]) == {"path": "app/frontend/src/App.tsx", "content": "x"}
    assert second_msgs[-1]["role"] == "tool"
    assert "app/frontend/src/App.tsx" in second_msgs[-1]["content"]


def test_tool_result_data_reaches_model():
    seen = []

    class FakeClient:
        def chat(self, messages, tools):
            seen.append(list(messages))
            if len(seen) == 1:
                yield SimpleNamespace(
                    content=None,
                    tool_calls=[{"id": "c1", "name": "read_file", "arguments": {"path": "a"}}],
                )
            else:
                yield SimpleNamespace(content="ok", tool_calls=None)

    def fake_read(args):
        return ToolResult(ok=True, summary="read a", data={"content": "hello world"})

    run_agent_turn(
        "t1",
        FakeClient(),
        [{"role": "user", "content": "x"}],
        [],
        emit=lambda e: None,
        tool_registry={"read_file": fake_read},
    )
    assert "hello world" in seen[1][-1]["content"]


def test_unknown_tool_returns_error_not_raise():
    class FakeClient:
        def __init__(self):
            self.count = 0

        def chat(self, messages, tools):
            self.count += 1
            if self.count == 1:
                yield SimpleNamespace(
                    content=None,
                    tool_calls=[{"id": "c1", "name": "edit_file", "arguments": {"path": "x"}}],
                )
            else:
                yield SimpleNamespace(content="ok", tool_calls=None)

    events = []
    result = run_agent_turn(
        "t1",
        FakeClient(),
        [{"role": "user", "content": "x"}],
        [],
        emit=events.append,
        tool_registry={},
    )
    tool_results = [e for e in events if e.type == "tool_result"]
    assert tool_results[0].data["ok"] is False
    assert "unknown tool" in tool_results[0].data["summary"]
    assert result.summary == "ok"
