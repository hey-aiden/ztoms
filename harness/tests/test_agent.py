from types import SimpleNamespace

from harness.app.agent import build_system_prompt, run_agent_turn
from harness.app.tools.base import ToolResult


def test_build_system_prompt_mentions_assets():
    prompt = build_system_prompt(["/assets/logo.png"])
    assert "/preview/" in prompt
    assert "/preview/api/" in prompt
    assert "/assets/logo.png" in prompt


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
    assert second_msgs[-1]["role"] == "tool"
    assert second_msgs[-1]["content"] == "created"
